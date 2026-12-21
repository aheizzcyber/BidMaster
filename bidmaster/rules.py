from enum import StrEnum


class Match(StrEnum):
    YES = "完全满足"
    NO = "不满足"
    UNKNOWN = "证据不足"
    PART = "部分满足"
    CONFLICT = "证据冲突"


def count_cases(verified_case_ids: list[str], minimum: int, complete: bool) -> Match:
    """输入为已通过日期、金额和领域核验的项目 ID，不是文档 ID。"""
    if len(set(verified_case_ids)) >= minimum:
        return Match.YES
    return Match.NO if complete else Match.UNKNOWN


def compare(actual: object, op: str, required: object) -> Match:
    import operator
    ops = {">": operator.gt, ">=": operator.ge, "<": operator.lt,
           "<=": operator.le, "=": operator.eq, "in": lambda a, r: a in r,
           "exists": lambda a, r: bool(a) == r}
    if actual is None or required is None:
        return Match.UNKNOWN
    try:
        return Match.YES if ops[op](actual, required) else Match.NO
    except (KeyError, TypeError):
        return Match.UNKNOWN


def combine(results: list[Match], mode: str) -> Match:
    # 硬性组合条件与可拆分的描述性要求分别处理。
    if mode not in ("AND", "OR", "GROUP"):
        raise ValueError("未知组合模式")
    if Match.CONFLICT in results:
        return Match.CONFLICT
    if mode == "AND" and Match.NO in results:
        return Match.NO
    if mode == "OR" and Match.YES in results:
        return Match.YES
    if not results or Match.UNKNOWN in results:
        return Match.UNKNOWN
    return results[0] if len(set(results)) == 1 else Match.PART


def risk(status: Match, *, mandatory: bool = False, disqualifying: bool = False,
         key_metric: bool = False) -> str:
    if status == Match.NO and disqualifying:
        return "CRITICAL"
    if status == Match.YES:
        return "LOW"
    if mandatory or disqualifying or key_metric or status == Match.CONFLICT:
        return "HIGH"
    return "MEDIUM"


def advise(levels: list[str]) -> str:
    if not levels or set(levels) - {"CRITICAL", "HIGH", "MEDIUM", "LOW"}:
        raise ValueError("风险清单为空或包含未知等级")
    if "CRITICAL" in levels:
        return "不建议投标"
    return "有条件投标" if "HIGH" in levels else "建议投标"


def ensure_formal_ready(payload:dict) -> None:
    """关键风险和缺失依据不能通过接受风险转成正式成果。"""
    if any(m["level"] in {"CRITICAL","HIGH"} for m in payload.get("matches",[])):
        raise ValueError("关键风险未解决，仅允许内部分析")
    if payload.get("document",{}).get("partial"):
        raise ValueError("局部分析不能批准整份文件")
    if payload.get("issues") or payload.get("pending_risks"):
        raise ValueError("仍有未解决的审查问题")
