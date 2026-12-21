"""正式环境基础账号初始化，已有账号和企业资料均保留。"""
import asyncio
import os
import secrets
import bcrypt
from bidmaster.store import Store,User,ROOT
from bidmaster.company import CompanySetting
from bidmaster.workflow import Job

async def bootstrap() -> None:
    store=Store()
    try:
        if store.runtime.environment!="production":
            raise RuntimeError("请显式设置BID_ENV=production后初始化正式账号")
        await store.initialize()
        created=0
        async with store.session.begin() as db:
            for role,name in [("admin","系统管理员"),("engineer","售前工程师"),("reviewer","技术审核人")]:
                if await db.get(User,(store.tenant,role)):
                    continue
                key="BID_INITIAL_"+role.upper()+"_PASSWORD"
                password=os.getenv(key) or store.cfg.get(key) or secrets.token_urlsafe(24)
                if not password or len(password.encode())>72:
                    raise ValueError("初始口令不能为空且需在bcrypt长度限制内")
                if not os.getenv(key) and not store.cfg.get(key):
                    # 新口令只写入本机受忽略的敏感配置文件，不输出到终端。
                    with (ROOT/"env/.env.local").open("a",encoding="utf8") as config:
                        config.write("\n"+key+"="+password+"\n")
                hashed=await asyncio.to_thread(bcrypt.hashpw,password.encode(),bcrypt.gensalt())
                db.add(User(tenant=store.tenant,username=role,name=name,role=role,password_hash=hashed.decode()))
                created+=1
        print("正式环境基础账号已就绪，新增数量",created,"。初始口令仅保存在本机敏感配置")
    finally:
        await store.close()

if __name__=="__main__":
    asyncio.run(bootstrap())
