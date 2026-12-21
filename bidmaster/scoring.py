"""内部匹配度与正式评分分离，未知事实不得当作已满足。"""
from collections import Counter
from typing import Literal
from pydantic import BaseModel

DEFAULT={"企业资质":20,"技术能力":30,"历史项目经验":20,"人员与团队":10,"实施与交付能力":10,"售后与服务能力":10}

class ScoreItem(BaseModel):
    id:str
    dimension:Literal["企业资质","技术能力","历史项目经验","人员与团队","实施与交付能力","售后与服务能力"]
    status:Literal["完全满足","部分满足","证据不足","不满足","证据冲突","待人工确认"]
    evidence:bool=False
    veto:bool=False

def calculate(items:list[ScoreItem],weights:dict[str,float]|None=None) -> dict:
    if len({i.id for i in items})!=len(items):
        raise ValueError("重复要求不能重复计分")
    weights=weights or DEFAULT
    dimensions=Counter(i.dimension for i in items)
    if any(d not in weights or weights[d]<=0 for d in dimensions):
        raise ValueError("权重必须覆盖所有适用维度且大于零")
    total=sum(weights[d] for d in dimensions)
    confirmed=upper=0.0
    for item in items:
        portion=weights[item.dimension]/total/dimensions[item.dimension]*100
        value={"完全满足":1,"部分满足":0.5}.get(item.status,0) if item.evidence else 0
        confirmed+=portion*value
        pending=item.status in {"证据不足","证据冲突","待人工确认"} or not item.evidence
        upper+=portion*(1 if pending else value)
    if any(i.veto and i.status=="不满足" and i.evidence for i in items):
        advice="不建议投标"
    elif any(i.veto and (not i.evidence or i.status in {"证据不足","证据冲突","待人工确认"}) for i in items):
        advice="暂缓决策"
    elif items and all(i.status=="完全满足" and i.evidence for i in items):
        advice="建议投标"
    else:
        advice="有条件投标" if items else "暂缓决策"
    return dict(confirmed=round(confirmed,2),upper=round(upper,2),
        coverage=100*sum(i.evidence for i in items)/len(items) if items else 0,
        advice=advice,weights={d:weights[d]/total for d in dimensions},
        disclaimer="内部能力匹配，不代表正式评分或中标概率")


def summarize(requirements:list[dict],matches:list[dict],weights:dict[str,float]|None=None) -> dict:
    """默认维度按公开关键词映射，保留逐项明细供业务复核。"""
    import re
    by_id={m["requirement_id"]:m for m in matches}
    items=[]
    mappings=[
        ("人员与团队",r"人员|团队|项目经理|会计师|工程师"),
        ("历史项目经验",r"业绩|案例|历史项目|类似项目"),
        ("售后与服务能力",r"售后|服务响应|服务保障|热线"),
        ("实施与交付能力",r"交付|实施|工期|进度|验收"),
        ("企业资质",r"资质|认证|证书|营业执照|信用|财务"),
    ]
    details=[]
    for req in requirements:
        finding=by_id.get(req["requirement_id"])
        if not finding or req["category"]=="项目基本信息":
            continue
        text=req["title"]+" "+req["quote"]
        dimension=next((d for d,pattern in mappings if re.search(pattern,text)),"技术能力")
        item=ScoreItem(id=req["requirement_id"],dimension=dimension,
            status=finding["status"],evidence=bool(finding["evidence"]),veto=req["disqualifying"])
        items.append(item)
        details.append(item.model_dump())
    return {**calculate(items,weights),"basis":"经审核的招标权重，仅计算可证实的能力匹配" if weights else "默认内部参考权重，维度由规则初分，未采用正式招标评分","items":details}


class WeightSource(BaseModel):
    dimension: str
    weight: float
    page: int
    quote: str

def validate_weights(sources:list[WeightSource],document:dict) -> dict[str,float]:
    import re,math
    pages={p["number"]:p["text"] for p in document["pages"]}
    weights={}
    for item in sources:
        if item.dimension not in DEFAULT or item.dimension in weights:
            raise ValueError("评分维度无效或重复")
        if not math.isfinite(item.weight) or item.weight<=0:
            raise ValueError("权重必须为正数")
        if not item.quote.strip() or item.quote not in pages.get(item.page,""):
            raise ValueError("权重依据无法定位原文")
        numbers=[float(x) for x in re.findall(r"([0-9]+(?:\.[0-9]+)?)\s*(?:分|%)",item.quote)]
        if item.weight not in numbers:
            raise ValueError("权重数值必须出现在评分原文中")
        weights[item.dimension]=item.weight
    return weights


def suggest_weights(document:dict) -> list[dict]:
    """仅提取邻接明确分值的维度名称，跨行或复合评分留给人工。"""
    import re
    patterns={
        "企业资质":r"企业资质|资质评分",
        "技术能力":r"技术能力|技术部分|技术评分",
        "历史项目经验":r"历史项目经验|类似业绩|业绩评分",
        "人员与团队":r"人员与团队|人员配置|团队评分",
        "实施与交付能力":r"实施与交付能力|实施方案",
        "售后与服务能力":r"售后与服务能力|售后服务",
    }
    suggestions=[]
    for page in document["pages"]:
        for dimension,label in patterns.items():
            for m in re.finditer(r"(?:"+label+r")[^0-9\n]{0,12}([0-9]+(?:\.[0-9]+)?)\s*(?:分|%)",page["text"]):
                if float(m[1])>0:
                    suggestions.append(dict(dimension=dimension,weight=float(m[1]),page=page["number"],quote=m.group()))
    return suggestions
