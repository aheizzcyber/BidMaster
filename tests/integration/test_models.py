def test_missing_weights(tmp_path):
    import pytest
    from bidmaster.local_models import LocalModels
    with pytest.raises(FileNotFoundError, match="bge-m3"):
        LocalModels(tmp_path)


def test_real_models():
    from bidmaster.local_models import LocalModels
    models = LocalModels()
    dense, sparse = models.encode(["投标企业须具备有效质量管理体系认证"])
    assert dense.shape == (1,1024)
    assert sparse[0]
    scores = models.rerank("企业资质要求",["今天气温较高","企业应提供ISO质量管理体系认证证书"])
    assert scores[1] > scores[0]
