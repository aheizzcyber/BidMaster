# BidMaster V1.1 上传与解析复测

依据 [原始检测报告](upload-e2e-test-2026-12-19.md)。历史失败项目保留，复测使用新项目。

| 样本 | 实测结果 | 边界 |
| --- | --- | --- |
| 1039 页历史响应文件 | 约 30.24 MiB，本地预检 HTTP 200，识别为历史资料，作为项目时提示选页 | 未送模型、未做全文匹配，不作为资质证明 |
| 50 页磋商文件 | 17 批，重新校验后 165 条通过原文定位校验，7 项待复核 | 停在 WAITING_PARSE_REVIEW，尚未验收该样本的匹配、生成和导出 |

[打开复核项目](http://127.0.0.1:5173/#/project/25062ba5664d4662886e5ff38a9f38a4)。第 12、15、36、46 页各 1 项，第 45 页 3 项。核对第 6 和 11 页的提交截止时间，避免误用开启时间。工程师可对照原文提出修订，指定审核人确认后才进入匹配。自动纠正页码仅限同批原文唯一命中，原始提取结果仍保留。

共享账本由 3.029064 元增至 3.236968 元，本次增量 0.207904 元。重新校验未增加费用。按 8 元上限计算剩余 4.763032 元。

## 回归方法

Windows 同进程连续加载模型曾出现原生访问冲突，单进程全量回归仍有风险。保留原有模型实现，分进程运行以下四组，共 73 + 2 + 1 + 1 项通过。初始化测试按 records.json 核对 36 条种子记录，允许库中同时存在用户资料。

```powershell
$env:HF_HUB_OFFLINE='1'
$env:OMP_NUM_THREADS='1'
$env:OPENBLAS_NUM_THREADS='1'
uv run --locked python -m pytest --ignore=tests/integration/test_models.py --ignore=tests/integration/test_retrieval.py
uv run --locked python -m pytest tests/integration/test_models.py
uv run --locked python -m pytest tests/integration/test_retrieval.py::test_hybrid
uv run --locked python -m pytest tests/integration/test_retrieval.py::test_scoped_material
```

真实项目浏览器只读复测通过，覆盖范围预检、截止时间展示和审核按钮权限。未代替审核人点击确认。
前端生产构建通过（存在大包提示），默认 Playwright 回归 5 项通过。
