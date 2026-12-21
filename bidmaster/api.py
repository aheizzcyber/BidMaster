import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel, Field, SecretStr

from bidmaster.store import Store, User

bearer = HTTPBearer(auto_error=False)


class Login(BaseModel):
    username: str = Field(max_length=32)
    password: SecretStr | None = None
    demo: bool = False


def public(user: User) -> dict:
    return dict(username=user.username, name=user.name, role=user.role)


async def current_user(request: Request, auth: HTTPAuthorizationCredentials | None = Depends(bearer)) -> User:
    store = request.app.state.store
    if auth:
        try:
            claims = jwt.decode(auth.credentials,store.cfg["JWT_SECRET_KEY"],algorithms=["HS256"],
                                audience="bidmaster",options={"require_exp":True})
            async with store.session() as db:
                user = await db.get(User,(store.tenant,claims["sub"]))
                if user and claims["tenant"]==store.tenant and claims.get("environment")==store.runtime.environment:
                    return user
        except (JWTError,KeyError,ValueError):
            pass
    raise HTTPException(401,"请重新登录")


def roles(*allowed: str):
    async def verify(user: User=Depends(current_user)):
        if user.role not in allowed:
            raise HTTPException(403,"无操作权限")
        return user
    return verify


from bidmaster.workflow import Workflow, Job, Event, Snapshot, now
from bidmaster.retrieval import RetrievalService
from bidmaster.llm import deepseek, model_factory
from bidmaster.uploads import conflicts, receive, limits, estimate, historical, select_pages
from bidmaster.budget import CAP
from fastapi import UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select
import json


from bidmaster.materials import CATEGORIES,recommend_category,Classification
from bidmaster.company import CompanyProfile, read_profile, write_profile
from bidmaster import parse_review
from bidmaster.agents.parse import Batch


from bidmaster.scoring import WeightSource


class Review(BaseModel):
    weights: list[WeightSource] | None = None
    batch: int | None = None
    deadline: str | None = None
    correction: Batch | None = None
    edits: dict[str,str] | None = Field(None,max_length=5)
    body: str | None = Field(None,max_length=12000)
    action: str
    reason: str = Field(min_length=1,max_length=2000)
    target: str | None = None
    version: int


def summary(job: Job) -> dict:
    return dict(source=job.payload.get("source"),project_id=job.id,workflow_id=job.workflow_id,stage=job.stage,version=job.version,
                filename=job.payload["document"]["filename"],created=job.payload["created"],
                advice=job.payload.get("advice"),owner=job.owner)


def create_app(invoke=None) -> FastAPI:
    source = "deepseek" if invoke is None else "fixture"
    @asynccontextmanager
    async def lifespan(app):
        store = app.state.store = Store()
        try:
            service = app.state.retrieval = RetrievalService(store)
            async with Workflow(store,invoke or model_factory(),service if invoke is None else None,source=source) as workflow:
                app.state.workflow = workflow
                app.state.tasks = {}
                app.state.decisions = {}
                if invoke is None:
                    await service.index(store.tenant)
                try:
                    yield
                finally:
                    await asyncio.gather(*list(app.state.tasks.values()),return_exceptions=True)
        finally:
            await store.close()

    app = FastAPI(title="BidMaster",lifespan=lifespan)

    @app.get("/api/health")
    async def health():
        try:
            await app.state.workflow.health()
        except Exception:
            raise HTTPException(503,"数据库或检查点连接不可用") from None
        return {"database":"ok","checkpoints":"ok"}

    @app.post("/api/login")
    async def login(body: Login,request: Request):
        store = app.state.store
        async with store.session() as db:
            user = await db.get(User,(store.tenant,body.username))
        password = body.password.get_secret_value().encode() if body.password else b""
        if body.demo and not store.runtime.seed_demo:
            raise HTTPException(403,"正式环境不支持演示登录")
        if body.demo:
            if not request.client or request.client.host not in {"testclient","127.0.0.1","::1"}:
                raise HTTPException(403,"演示账号仅限本机")
            password = store.demo_password(body.username)
        if not user or len(password)>72 or not await asyncio.to_thread(
                bcrypt.checkpw,password,user.password_hash.encode()):
            raise HTTPException(401,"登录失败")
        token = jwt.encode(dict(sub=user.username,tenant=store.tenant,environment=store.runtime.environment,aud="bidmaster",
            exp=datetime.now(timezone.utc)+timedelta(hours=2)),store.cfg["JWT_SECRET_KEY"],algorithm="HS256")
        return dict(token=token,user=public(user))

    @app.get("/api/company")
    async def company(user: User=Depends(current_user)):
        return await read_profile(app.state.store,user.tenant)

    @app.put("/api/company")
    async def company_update(profile: CompanyProfile,user: User=Depends(roles("admin"))):
        await write_profile(app.state.store,user.tenant,profile)
        return profile

    @app.get("/api/me")
    async def me(user: User=Depends(current_user)):
        return public(user)

    @app.get("/api/admin/users")
    async def users(user: User=Depends(roles("admin"))):
        return [public(u) for u in await app.state.store.users(user.tenant)]

    async def authorized(id: str,user: User=Depends(current_user)):
        try:
            job = await app.state.workflow.get(id)
        except LookupError:
            raise HTTPException(404,"项目不存在")
        if job.payload.get("source") != source:
            raise HTTPException(404,"当前环境没有此项目")
        if job.tenant!=user.tenant or (user.role!="admin" and user.username not in {job.owner,job.reviewer}):
            raise HTTPException(403,"无项目访问权限")
        return job

    async def execute(key,decision,actor):
        wf = app.state.workflow
        try:
            await wf.run(key,decision,actor)
        except Exception as exc:
            import logging
            import traceback
            logging.getLogger(__name__).error("job=%s error=%s frames=%s",key,type(exc).__name__,
                [(frame.name,frame.lineno) for frame in traceback.extract_tb(exc.__traceback__)])
            async with wf.store.session.begin() as db:
                job = await db.get(Job,key,with_for_update=True)
                job.stage=job.stage if job.stage.startswith("WAITING") else "FAILED"
                hint = {"AuthenticationError":"模型鉴权失败，请检查本机密钥并重启服务",
                        "TimeoutError":"模型超时，请稍后恢复",
                        "ValueError":"请核验条款原文、否决依据与投标截止日期"}.get(type(exc).__name__,type(exc).__name__)
                if type(exc) is ValueError:
                    hint=str(exc)[:180]
                if isinstance(exc,RuntimeError) and str(exc) in {"DeepSeek 预算不足","本地模型未能可靠完成，请人工复核或重试"}:
                    hint=str(exc)
                job.payload = {**job.payload,"error":hint}
                db.add(Event(job_id=key,data=dict(stage=job.stage,time=now(),error=hint)))
        finally:
            app.state.decisions.pop(key,None)
            app.state.tasks.pop(key,None)

    def start(key,decision=None,actor=""):
        if key not in app.state.tasks:
            app.state.decisions[key] = (actor,decision)
            app.state.tasks[key] = asyncio.create_task(execute(key,decision,actor))
        elif decision and app.state.decisions.get(key) != (actor,decision):
            raise HTTPException(409,"已有任务执行中，请等待完成后刷新")

    @app.get("/api/runtime")
    async def runtime_info():
        store=app.state.store
        router=app.state.workflow.invoke
        return {"environment":store.runtime.environment,"demo_login":store.runtime.seed_demo,
                "mode":getattr(router,"mode","fixture"),"cloud_allowed":bool(getattr(router,"allow_cloud",False))}

    @app.get("/api/upload-limits")
    async def upload_limits(user:User=Depends(current_user)):
        return limits(app.state.store.cfg)

    def remaining() -> int:
        from bidmaster.budget import Ledger
        return CAP-Ledger(ROOT/"env/bidmaster-cost.sqlite").total() if invoke is None else CAP

    @app.post("/api/preflight")
    async def preview(file: UploadFile,pages:str="",material:bool=False,user:User=Depends(current_user)):
        config = limits(app.state.store.cfg)
        kind = "material" if material else "project"
        doc = await receive(file,config[kind+"_mb"],cache_root=app.state.store.data_root/"parse-cache"/user.username)
        history = historical(doc)
        limit = config[kind+"_pages"]
        info = dict(total=len(doc.pages),history=history,limit=limit,remaining=remaining())
        if not pages and len(doc.pages)>limit:
            return {**info,"needs_range":True}
        try:
            selected = select_pages(doc,pages,limit)
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from None
        return {**info,**estimate(selected)}

    @app.post("/api/projects",status_code=202)
    async def upload(file: UploadFile,pages:str="",material: UploadFile | None=None,sensitivity: str="internal",mode: str="economy",user: User=Depends(roles("engineer","admin"))):
        config = limits(app.state.store.cfg)
        # 两份PDF在工作线程提取文本，模型推理仍受独立并发限制。
        if material:
            doc, enterprise_doc = await asyncio.gather(
                receive(file,config["project_mb"],cache_root=app.state.store.data_root/"parse-cache"/user.username),receive(material,config["material_mb"],cache_root=app.state.store.data_root/"parse-cache"/user.username))
            try:
                enterprise_doc=select_pages(enterprise_doc,"",config["material_pages"])
            except ValueError as exc:
                raise HTTPException(422,str(exc)) from None
        else:
            doc = await receive(file,config["project_mb"],cache_root=app.state.store.data_root/"parse-cache"/user.username)
            enterprise_doc=None
        if historical(doc):
            raise HTTPException(422,"识别为投标响应文件，请在资料库按历史资料上传")
        try:
            doc = select_pages(doc,pages,config["project_pages"])
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from None
        if mode=="economy" and sensitivity=="public" and estimate(doc)["reserve"]>remaining():
            raise HTTPException(422,"解析批次预估超出剩余预算，请缩小页码范围")
        if mode not in {"local","economy"}:
            raise HTTPException(422,"请选择有效的模型运行模式")
        if sensitivity not in {"public","internal","confidential"}:
            raise HTTPException(422,"请选择有效的资料外发级别")
        job = await app.state.workflow.create(doc,user.username)
        source_pdf="uploads/project-"+job.id+".pdf"
        original_path=app.state.store.data_root/source_pdf
        original_path.parent.mkdir(parents=True,exist_ok=True)
        await file.seek(0)
        with original_path.open("wb") as output:
            while data := await file.read(1024**2):
                await asyncio.to_thread(output.write,data)
        async with app.state.store.session.begin() as db:
            stored=await db.get(Job,job.id,with_for_update=True)
            stored.payload={**stored.payload,"source_pdf":source_pdf,"model_policy":{"sensitivity":sensitivity,"mode":mode}}
        if enterprise_doc:
            history=historical(enterprise_doc)
            material_key="ADD-"+uuid4().hex
            relative="uploads/"+material_key+".pdf"
            destination=app.state.store.data_root/relative
            destination.parent.mkdir(parents=True,exist_ok=True)
            await material.seek(0)
            with destination.open("wb") as output:
                while data := await material.read(1024**2):
                    await asyncio.to_thread(output.write,data)
            item=Material(key=material_key,tenant=user.tenant,scope=job.id,
                title=enterprise_doc.filename,category=recommend_category(enterprise_doc.filename,"\f".join(p.text for p in enterprise_doc.pages),history=history),
                content="\f".join(p.text for p in enterprise_doc.pages),path=relative,
                verified=False,indexed=False,
                facts={"uploaded_by":user.username,"trust":"参考" if history else "待核验",
                       "review_pending":True,"source":"project_upload"})
            async with app.state.store.session.begin() as db:
                db.add(item)
        start(job.id)
        return summary(job)

    @app.get("/api/projects")
    async def projects(user: User=Depends(current_user)):
        async with app.state.store.session() as db:
            q=select(Job).where(Job.tenant==user.tenant, Job.payload["source"].astext==source)
            if user.role!="admin":
                q=q.where((Job.owner==user.username)|(Job.reviewer==user.username))
            return sorted([{**summary(j),"active":j.id in app.state.tasks,"metrics":[dict(level=m["level"],status=m["status"]) for m in j.payload.get("matches",[])]} for j in await db.scalars(q)],key=lambda d:d["created"],reverse=True)

    @app.get("/api/projects/{id}")
    async def detail(job: Job=Depends(authorized)):
        return {**summary(job),"payload":job.payload,"active":job.id in app.state.tasks}

    @app.get("/api/projects/{id}/file")
    async def project_file(job: Job=Depends(authorized)):
        from fastapi.responses import FileResponse
        relative=job.payload.get("source_pdf")
        if not relative:
            raise HTTPException(404,"该历史项目未保存原始PDF，仍可查看提取原文")
        file=(app.state.store.data_root/relative).resolve()
        if not file.is_relative_to(app.state.store.data_root.resolve()) or not file.is_file():
            raise HTTPException(404,"原始PDF不可用")
        return FileResponse(file,media_type="application/pdf",filename=job.payload["document"]["filename"])

    @app.get("/api/projects/{id}/versions")
    async def versions(job: Job=Depends(authorized)):
        async with app.state.store.session() as db:
            return [dict(version=v.version,stage=v.stage,payload=v.payload) for v in
                    await db.scalars(select(Snapshot).where(Snapshot.job_id==job.id).order_by(Snapshot.version.desc()))]

    @app.post("/api/projects/{id}/resume",status_code=202)
    async def resume(job: Job=Depends(authorized)):
        if job.stage.startswith("WAITING") or job.stage in ("CANCELLED","COMPLETED"):
            raise HTTPException(409,"当前任务无需重试")
        start(job.id)
        return summary(job)

    @app.post("/api/projects/{id}/review",status_code=202)
    async def review(body: Review,job: Job=Depends(authorized),user: User=Depends(current_user)):
        action = body.action
        if body.edits is not None and (action!="edit" or any(
            k==body.target or k not in job.payload.get("chapters",{}) or not v.strip() or len(v)>12000
            for k,v in body.edits.items()
        )):
            raise HTTPException(422,"附加修订章节或正文无效")
        if action=="edit" and (not body.body or not body.body.strip()):
            raise HTTPException(422,"正文不能为空")
        if action in parse_review.ACTIONS:
            try:
                parse_review.validate_action(job,body.model_dump(exclude_none=True),user.username)
            except PermissionError:
                raise HTTPException(403,"仅允许指定角色复核") from None
            except ValueError as exc:
                raise HTTPException(422,str(exc)[:140]) from None
        elif action!="rematch" and not (action=="edit" and user.role=="engineer") and user.username!=job.reviewer:
            raise HTTPException(403,"需要指定审核人操作")
        decision = body.model_dump(exclude_none=True)
        if not body.reason.strip():
            raise HTTPException(422,"请填写原因")
        if any(h.get("actor")==user.username and all(h.get(k)==v for k,v in decision.items())
               for h in job.payload["history"]):
            return summary(job)
        if body.version!=job.version:
            raise HTTPException(409,"版本冲突，请刷新")
        allowed = {"WAITING_PARSE_REVIEW":parse_review.ACTIONS,"WAITING_RISK_REVIEW":{"rematch","accept","cancel","set_weights"},"WAITING_FINAL_REVIEW":{"return","approve","edit","reopen_parse"}}
        if action not in allowed.get(job.stage,set()):
            raise HTTPException(409,"当前阶段不可执行")
        if action=="approve" and job.payload.get("document",{}).get("partial"):
            raise HTTPException(409,"局部分析不能批准整份文件")
        if action=="approve" and job.payload.get("issues"):
            raise HTTPException(409,"请先解决审查问题")
        if action in ("return","edit") and body.target not in job.payload["chapters"]:
            raise HTTPException(422,"请选择章节")
        if action=="rematch" and body.target not in {r["requirement_id"] for r in job.payload["requirements"]}:
            raise HTTPException(422,"请选择条款")
        if action=="approve":
            from bidmaster.rules import ensure_formal_ready
            try:
                ensure_formal_ready(job.payload)
            except ValueError as exc:
                raise HTTPException(409,str(exc)) from None
        start(job.id,decision,user.username)
        return summary(job)

    @app.get("/api/projects/{id}/events")
    async def events(after: int=0,job: Job=Depends(authorized)):
        async def stream():
            cursor=after
            while True:
                active=job.id in app.state.tasks
                async with app.state.store.session() as db:
                    rows = list(await db.scalars(select(Event).where(Event.job_id==job.id,
                                                Event.seq>cursor).order_by(Event.seq)))
                for row in rows:
                    cursor=row.seq
                    data=json.dumps(dict(seq=cursor,**row.data),ensure_ascii=False)
                    yield f"id: {cursor}\ndata: {data}\n\n"
                if not active:
                    return
                await asyncio.sleep(.3)
        return StreamingResponse(stream(),media_type="text/event-stream",headers={"Cache-Control":"no-cache"})

    @app.get("/api/projects/{id}/export")
    async def download(version: int,kinds: str="all",formal: bool=False,job: Job=Depends(authorized)):
        from bidmaster.export import export
        from fastapi import Response
        from urllib.parse import quote
        try:
            name,raw = await asyncio.to_thread(export,job,version,kinds,formal)
        except ValueError as exc:
            raise HTTPException(409,str(exc)) from None
        return Response(raw,media_type="application/octet-stream",
                        headers={"Content-Disposition":"attachment; filename*=UTF-8''"+quote(name),
                                 "Cache-Control":"no-store"})

    from bidmaster.store import Material, ROOT
    from bidmaster.retrieval import chunks
    from uuid import uuid4

    async def scope_check(scope,user):
        if scope!="company":
            await authorized(scope,user)

    def material_info(m):
        return dict(key=m.key,title=m.title,scope=m.scope,category=m.category,content=m.content,
                    trust=m.facts.get("trust","高" if m.category in {"certificates","cases"} else "中" if m.verified else "待核验"),facts=m.facts,verified=m.verified,indexed=app.state.retrieval.collection_name in m.facts.get("index_collections",[]),
                    chunks=[dict(page=p,offset=o,text=t) for p,o,t in chunks(m.content,m.category)])

    @app.get("/api/materials")
    async def materials(scope:str="company",user:User=Depends(current_user)):
        await scope_check(scope,user)
        async with app.state.store.session() as db:
            query=select(Material).where(Material.tenant==user.tenant,Material.scope.in_(["company",scope]),Material.facts["test_artifact"].as_boolean().is_not(True))
            records=list(await db.scalars(query))
            return await asyncio.to_thread(lambda:[material_info(m) for m in records])

    @app.post("/api/materials",status_code=201)
    async def supplement(file: UploadFile,pages:str="",reference:bool=False,scope:str="company",user:User=Depends(current_user)):
        await scope_check(scope,user)
        if scope=="company" and user.role!="admin":
            raise HTTPException(403,"仅管理员可管理公共库")
        config=limits(app.state.store.cfg)
        key="ADD-"+uuid4().hex
        path="uploads/"+key+".pdf"
        destination=app.state.store.data_root/path
        destination.parent.mkdir(exist_ok=True,parents=True)
        doc=await receive(file,config["material_mb"],destination,cache_root=app.state.store.data_root/"parse-cache"/user.username)
        history=reference or historical(doc)
        try:
            doc=select_pages(doc,pages,config["material_pages"])
        except ValueError as exc:
            destination.unlink(missing_ok=True)
            raise HTTPException(422,str(exc)) from None
        texts={page.number:page.text for page in doc.pages}
        m=Material(key=key,tenant=user.tenant,scope=scope,title=doc.filename,
                   category=recommend_category(doc.filename,"\f".join(p.text for p in doc.pages),history=history),
                   verified=False,indexed=False,facts={"uploaded_by":user.username,"pages":pages,
                   "trust":"参考" if history else "待核验"},path=path,
                   content="\f".join(texts.get(i,"") for i in range(1,doc.total_pages+1)))
        if history:
            records=await app.state.store.materials(user.tenant,scope)
            m.facts={**m.facts,"conflicts":conflicts(m.content,records),"review_pending":True}
        async with app.state.store.session.begin() as db:
            db.add(m)
        return material_info(m)

    @app.get("/api/materials/{key}/file")
    async def original(key:str,scope:str="company",user:User=Depends(current_user)):
        from fastapi.responses import FileResponse
        await scope_check(scope,user)
        async with app.state.store.session() as db:
            m=await db.get(Material,(user.tenant,key,scope))
            if not m:
                raise HTTPException(404,"未找到资料")
            path=(app.state.store.data_root/m.path).resolve()
            if not path.is_relative_to(app.state.store.data_root.resolve()) or not path.is_file():
                raise HTTPException(404,"源文件不可用")
            return FileResponse(path,media_type="application/pdf")

    @app.post("/api/materials/{key}/reference-review")
    async def reference_review(key:str,scope:str="company",user:User=Depends(roles("reviewer"))):
        await scope_check(scope,user)
        async with app.state.store.session.begin() as db:
            record=await db.get(Material,(user.tenant,key,scope),with_for_update=True)
            if not record or record.category!="history":
                raise HTTPException(404,"未找到历史资料")
            if record.facts.get("review_pending"):
                record.facts={**record.facts,"review_pending":False,"reviewer":user.username,
                              "reviewed_at":now(),"decision":"保留参考，企业事实以核验证明为准"}
        return {"reference_only":True}

    @app.post("/api/materials/{key}/classify")
    async def classify_material(key:str,scope:str="company",user:User=Depends(current_user)):
        await scope_check(scope,user)
        if user.role!=("admin" if scope=="company" else "reviewer"):
            raise HTTPException(403,"请由资料核验人操作")
        async with app.state.store.session() as db:
            item=await db.get(Material,(user.tenant,key,scope))
            if not item:
                raise HTTPException(404,"未找到资料")
            if item.category=="history" or item.verified:
                raise HTTPException(409,"历史参考或已核验资料不自动改分类")
            prompt="仅根据资料推荐分类，不认定资质真假或企业能力。"+json.dumps(
                {"filename":item.title,"text":item.content[:4000]},ensure_ascii=False)
        from bidmaster.model_router import current_policy
        token=current_policy.set({"sensitivity":"internal","mode":"local"})
        try:
            suggestion=await app.state.workflow.invoke(prompt,Classification)
        except Exception:
            raise HTTPException(422,"本地分类暂不可用，请人工选择分类") from None
        finally:
            current_policy.reset(token)
        async with app.state.store.session.begin() as db:
            item=await db.get(Material,(user.tenant,key,scope),with_for_update=True)
            if item.verified:
                raise HTTPException(409,"资料已完成核验，请刷新")
            item.category=suggestion.category
            item.facts={**item.facts,"classification_source":"ollama",
                        "classification_reason":suggestion.reason}
        return suggestion

    @app.post("/api/materials/{key}/confirm")
    async def confirm(key:str,scope:str="company",category:str|None=None,user:User=Depends(current_user)):
        await scope_check(scope,user)
        if user.role!=("admin" if scope=="company" else "reviewer"):
            raise HTTPException(403,"请由指定审核人确认")
        async with app.state.store.session.begin() as db:
            m=await db.get(Material,(user.tenant,key,scope),with_for_update=True)
            if not m:
                raise HTTPException(404,"未找到资料")
            if m.category=="history":
                raise HTTPException(409,"历史自述仅供参考，冲突时需审核人核对独立证明")
            if category:
                if category not in CATEGORIES or category=="history":
                    raise HTTPException(422,"请选择有效的证明分类，历史资料不可提升为证明")
                m.category=category
            m.verified=True
            m.facts={**m.facts,"trust":"已核验材料","verified_by":user.username,"verified_at":now()}
        return {"count":await app.state.retrieval.index(user.tenant,scope)}

    @app.post("/api/reindex")
    async def reindex(user:User=Depends(roles("admin"))):
        return {"count":await app.state.retrieval.index(user.tenant,force=True)}

    @app.get("/api/ask")
    async def ask(question: str,scope: str="company",user: User=Depends(current_user)):
        from bidmaster.qa import answer
        from bidmaster.agents.match import cite
        await scope_check(scope,user)
        if not 1<=len(question.strip())<=500:
            raise HTTPException(422,"问题长度应为1至500字")
        async def stream_answer():
            from bidmaster.model_router import current_policy
            token=current_policy.set({"sensitivity":"internal"})
            yield "data: "+json.dumps(dict(stage="RETRIEVING"))+"\n\n"
            try:
                hits=await app.state.retrieval.search(user.tenant,scope,question)
                docs=await app.state.store.materials(user.tenant,scope)
                keys={h.key for h in hits}
                for d in docs:
                    if d.key in keys:
                        continue
                    if (d.key in question or (d.category=="cases" and d.facts["sector"] in question)
                        or (d.category=="certificates" and d.facts["name"].replace(" ","") in question.replace(" ",""))):
                        hits.append(cite(d))
                yield "data: "+json.dumps(dict(stage="VERIFYING",count=len(hits)))+"\n\n"
                result=await answer(question,hits,app.state.workflow.invoke)
                yield "data: "+json.dumps(dict(stage="DONE",**result),ensure_ascii=False)+"\n\n"
            except Exception as exc:
                yield "data: "+json.dumps(dict(stage="FAILED",error=type(exc).__name__))+"\n\n"
            finally:
                current_policy.reset(token)
        return StreamingResponse(stream_answer(),media_type="text/event-stream")

    return app
