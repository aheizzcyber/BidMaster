import pytest
from bidmaster.scoring import ScoreItem,calculate

def test_weights_and_upper_bound():
    result=calculate([
        ScoreItem(id="a",dimension="技术能力",status="完全满足",evidence=True),
        ScoreItem(id="b",dimension="技术能力",status="证据不足"),
        ScoreItem(id="c",dimension="企业资质",status="不满足",evidence=True,veto=True),
    ])
    assert result["confirmed"]==30
    assert result["upper"]==60
    assert result["advice"]=="不建议投标"
    assert result["coverage"]==pytest.approx(200/3)

def test_missing_proof_not_explicit_failure():
    result=calculate([ScoreItem(id="a",dimension="技术能力",status="证据不足",veto=True)])
    assert result["advice"]=="暂缓决策"
    assert result["upper"]==100
    assert result["confirmed"]==0


def test_dynamic_weights_require_original_quote():
    from bidmaster.scoring import WeightSource,validate_weights
    document={"pages":[{"number":3,"text":"技术能力满分60分，企业资质满分40分。"}]}
    weights=validate_weights([WeightSource(dimension="技术能力",weight=60,page=3,quote="技术能力满分60分")],document)
    assert weights=={"技术能力":60}
    with pytest.raises(ValueError):
        validate_weights([WeightSource(dimension="技术能力",weight=80,page=3,quote="技术能力满分60分")],document)


def test_scoring_suggestions_keep_source():
    from bidmaster.scoring import suggest_weights
    results=suggest_weights({"pages":[{"number":5,"text":"技术部分（满分60分）；企业资质20分。"}]})
    assert len(results)==2
    assert {r["dimension"] for r in results}=={"技术能力","企业资质"}
    assert {r["weight"] for r in results}=={60,20}
    assert all(r["page"]==5 for r in results)
