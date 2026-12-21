from bidmaster.materials import recommend_category
def test_history_never_promoted():
    assert recommend_category("响应.pdf","认证证书",history=True)=="history"
def test_classification_is_only_a_suggestion():
    assert recommend_category("质量管理体系认证证书.pdf","内容")=="certificates"
    assert recommend_category("资料.pdf","未知内容")=="supplement"
