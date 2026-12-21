"""企业自述仅提供背景，不进入已核验证据集合。"""
from pydantic import BaseModel, Field
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import JSONB
from bidmaster.store import Base

class CompanyProfile(BaseModel):
    simulation: bool = False
    name: str = Field(min_length=1,max_length=200)
    short_name: str = Field(default="",max_length=100)
    industry: str = Field(default="",max_length=200)
    introduction: str = Field(default="",max_length=4000)
    businesses: str = Field(default="",max_length=4000)
    products: str = Field(default="",max_length=4000)
    regions: str = Field(default="",max_length=1000)
    style: str = Field(default="客观、专业、证据充分",max_length=300)
    language: str = Field(default="中文",max_length=100)

class CompanySetting(Base):
    __tablename__ = "company_settings"
    tenant: Mapped[str] = mapped_column(primary_key=True)
    profile: Mapped[dict] = mapped_column(JSONB)

async def read_profile(store, tenant: str) -> CompanyProfile:
    async with store.session() as db:
        row=await db.get(CompanySetting,tenant)
        if row:
            return CompanyProfile(**row.profile).model_copy(update={"simulation":store.runtime.seed_demo})
    return CompanyProfile(simulation=store.runtime.seed_demo,name="星澜智能科技有限公司" if store.runtime.seed_demo and store.tenant=="xinglan" else "待配置企业")

async def write_profile(store,tenant: str,profile: CompanyProfile) -> None:
    from sqlalchemy.dialects.postgresql import insert
    async with store.session.begin() as db:
        stmt=insert(CompanySetting).values(tenant=tenant,profile=profile.model_dump())
        await db.execute(stmt.on_conflict_do_update(index_elements=["tenant"],set_={"profile":profile.model_dump()}))
