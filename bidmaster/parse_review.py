"""提交修订与审核放行共用同一套校验，原始版本保留在快照中。"""
from datetime import date
from bidmaster.agents import parse
from bidmaster.documents import Document
from bidmaster.uploads import batches

ACTIONS = {"correct_parse","confirm_parse","retry_batch","revalidate","continue_parse"}


def validate_action(job, decision:dict, actor:str) -> None:
    action=decision["action"]
    if job.stage!="WAITING_PARSE_REVIEW" or decision["version"]!=job.version:
        raise ValueError("复核状态或版本已变化")
    if actor!=job.reviewer and not (action in {"retry_batch","revalidate"} and actor in {job.owner,"admin"}) and not (
            action=="correct_parse" and actor==job.owner=="engineer"):
        raise PermissionError("需要指定审核人操作")
    if action=="retry_batch" or decision.get("correction") is not None:
        index=decision.get("batch")
        if not isinstance(index,int) or not 0<=index<len(job.payload["batches"]):
            raise ValueError("请选择有效批次")
    if action=="correct_parse" and not decision.get("correction") and not decision.get("deadline"):
        raise ValueError("请填写修正内容")
    if decision.get("deadline"):
        if action not in {"correct_parse","confirm_parse"}:
            raise ValueError("此操作不可修改截止日期")
        date.fromisoformat(decision["deadline"])
    if decision.get("correction") is not None and action not in {"correct_parse","confirm_parse"}:
        raise ValueError("此操作不可修改条款")
    if action!="retry_batch":
        resolve(job.payload,job.id,decision)


def resolve(data:dict, key:str, decision:dict) -> dict:
    doc=Document(**data["document"])
    results=[parse.Batch(**raw) for raw in data["batches"]]
    if decision.get("correction") is not None:
        index=decision["batch"]
        revised=parse.Batch.model_validate(decision["correction"])
        if decision.get("action")=="retry_batch" and revised.items:
            # 模型重试可移除无法回查的输出，原始版本留在快照；
            # 已通过原文校验的条款必须保留，不以数量相同替代内容校验。
            previous=parse.validate_batches(doc,key,results,False)["requirements"]
            group_pages={p.number for p in list(batches(doc))[index]}
            for original in previous:
                if original.page in group_pages and not any(
                    item.page==original.page and item.quote==original.quote for item in revised.items):
                    revised.items.append(parse.Extracted.model_validate(original.model_dump()))
        elif len(revised.items)<len(results[index].items):
            raise ValueError("修订不能删除原始条款")
        if results[index].failed and not revised.items:
            raise ValueError("失败批次需重新提取或补录")
        revised.failed=False
        results[index]=revised
    result=parse.validate_batches(doc,key,results,False)
    problems=result["problems"]
    project=result["project"]
    times=parse.timestamps(doc)
    dates={t["date"] for t in times if t["submission"]}
    deadline=decision.get("deadline") or data.get("proposed_deadline")
    if deadline:
        if dates and deadline not in dates:
            raise ValueError("请从原文中选择提交截止日期")
        project["截止日期"]=date.fromisoformat(deadline).isoformat()
    else:
        try:
            project["截止日期"]=parse.deadline_for(project,[p.text for p in doc.pages])
            if data.get("source")=="deepseek" and not dates:
                raise ValueError("缺少可定位的提交截止时间")
            if len({(t["date"],t["clock"]) for t in times if t["submission"]})>1:
                raise ValueError("提交时间冲突")
        except ValueError as exc:
            problems.append(dict(reason=str(exc),field="deadline"))
    groups=list(batches(doc))
    for problem in problems:
        if "page" in problem and "batch" not in problem:
            problem["batch"]=next(i for i,g in enumerate(groups) if any(p.number==problem["page"] for p in g))
    pending_risks=[]
    if decision.get("action")=="continue_parse":
        for problem in problems:
            if problem.get("reason") not in {"否决依据范围不明确","缺少否决依据","条款性质待人工确认"}:
                raise ValueError("存在关键解析问题，请先修正后继续")
            index=problem["batch"]
            raw=results[index].items[problem["item"]]
            page=next((p for p in doc.pages if p.number==raw.page),None)
            if not page or raw.quote not in page.text:
                raise ValueError("未定位原文的条款不能继续")
            pending_risks.append({**problem,"level":"MEDIUM","quote":raw.quote,"page":raw.page,
                                  "status":"待人工确认"})
            if not any(r.page==raw.page and r.quote==raw.quote for r in result["requirements"]):
                result["requirements"].append(parse.Requirement(
                    **raw.model_dump(),requirement_id=f"REVIEW-{index+1}-{problem['item']+1}",
                    document_id=key,filename=doc.filename,disqualifying=False,
                    consequence="否决性质未确认，保留风险"))
    if decision.get("action")=="confirm_parse" and problems:
        raise ValueError("仍有未核实的条款或截止日期")
    from bidmaster.scoring import suggest_weights
    return dict(diagnostics=result.get("diagnostics",[]),weight_suggestions=suggest_weights(doc.model_dump()),pending_risks=pending_risks,batches=[r.model_dump() for r in results],project=project,
                requirements=[r.model_dump() for r in result["requirements"]],
                problems=problems,times=times,proposed_deadline=deadline,
                batch_pages=[[p.number for p in group] for group in groups])
