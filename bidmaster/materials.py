"""分类建议不等于事实核验，历史响应用途不能提升为企业证明。"""
import re
CATEGORIES={"profiles":"企业基本信息","certificates":"企业资质与认证","cases":"历史项目与业绩",
    "products":"产品与服务","solutions":"技术解决方案","personnel":"人员与团队",
    "financial":"财务与信用证明","services":"售后与履约能力","supplement":"其他证明材料","history":"历史投标响应文件"}

def recommend_category(filename: str,text: str,*,history:bool=False) -> str:
    if history:
        return "history"
    source=filename+" "+text[:1500]
    for category,pattern in [
        ("certificates",r"认证证书|资质证书|许可证|营业执照"),
        ("personnel",r"人员证书|项目团队|人员简历|执业资格"),
        ("financial",r"财务报告|审计报告|信用证明|纳税证明"),
        ("cases",r"验收报告|历史项目|项目案例|业绩证明"),
        ("products",r"产品白皮书|产品说明"),
        ("solutions",r"技术方案|解决方案"),
        ("services",r"售后|服务保障|履约能力"),
        ("profiles",r"企业简介|公司介绍")]:
        if re.search(pattern,source):
            return category
    return "supplement"


from typing import Literal
from pydantic import BaseModel,Field

class Classification(BaseModel):
    category: Literal["profiles","certificates","cases","products","solutions","personnel","financial","services","supplement"]
    reason: str = Field(max_length=500)
