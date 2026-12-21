import pytest


@pytest.mark.parametrize("ids,complete,status", [
    (["a","b","c","d"], False, "完全满足"),
    (["a","b","a"], True, "不满足"),
    (["a","b"], False, "证据不足"),
])
def test_count(ids, complete, status):
    from bidmaster.rules import count_cases
    assert count_cases(ids, 3, complete) == status


def test_rules():
    from datetime import date
    from bidmaster.rules import compare, combine, Match as M
    assert compare(800, ">=", 1000) == M.NO
    assert compare(date(2026,1,1), ">=", date(2026,1,1)) == M.YES
    assert compare(None, "exists", True) == M.UNKNOWN
    assert compare("Linux", "in", ["Linux"]) == M.YES
    assert combine([M.YES, M.NO], "OR") == M.YES
    assert combine([M.YES, M.NO], "AND") == M.NO
    assert combine([M.YES, M.NO], "GROUP") == M.PART
    assert combine([M.CONFLICT, M.YES], "AND") == M.CONFLICT
    assert combine([], "AND") == M.UNKNOWN


def test_risk_decision():
    from bidmaster.rules import risk, advise, Match as M
    critical = risk(M.NO, disqualifying=True)
    assert critical == "CRITICAL"
    assert risk(M.UNKNOWN, disqualifying=True) == "HIGH"
    assert risk(M.CONFLICT) == "HIGH"
    assert risk(M.PART) == "MEDIUM"
    assert risk(M.YES, mandatory=True) == "LOW"
    assert advise(["LOW", critical]) == "不建议投标"
    assert advise(["HIGH"]) == "有条件投标"
    assert advise(["LOW","MEDIUM"]) == "建议投标"
    with pytest.raises(ValueError):
        advise([])
