# Phase 与任务进度

- A [BM-001](BM-001.md) DONE 文本 PDF → 逐页可追溯 Pydantic 结果 （依赖 无）
- A [BM-002](BM-002.md) DONE 案例与硬门槛 → 五态匹配和风险建议 （依赖 无）
- A [BM-003](BM-003.md) DONE 虚拟企业和三份招标书 → 可重复样例与独立答案 （依赖 BM-001）
- A [BM-004](BM-004.md) DONE 模型及额外依赖 → 真实本地编码与重排 （依赖 无）
- B [BM-005](BM-005.md) DONE 文本页 → DeepSeek 解析子图 （依赖 BM-001）
- B [BM-006](BM-006.md) DONE 企业资料 → SQLAlchemy 事实库和账号 （依赖 BM-003）
- B [BM-007](BM-007.md) DONE 查询 → Milvus 混合检索与精排来源 （依赖 BM-004、BM-006）
- B [BM-008](BM-008.md) DONE 条款和证据 → 匹配子图 （依赖 BM-002、BM-007）
- B [BM-009](BM-009.md) DONE 矩阵 → 六章与独立审查子图 （依赖 BM-002、BM-005）
- B [BM-010](BM-010.md) DONE 上传任务 → 主图及持久化人工恢复 （依赖 BM-005、BM-008、BM-009）
- C [BM-011](BM-011.md) DONE 模拟账号 → JWT 和角色权限 （依赖 BM-006）
- C [BM-012](BM-012.md) DONE 文件上传 → HTTP 状态与 SSE 审核 （依赖 BM-010、BM-011）
- C [BM-013](BM-013.md) DONE 已审版本 → 五类文件与 ZIP （依赖 BM-009、BM-011）
- C [BM-014](BM-014.md) DONE 资料上传 → 检索问答及补证 （依赖 BM-007、BM-011）
- D [BM-015](BM-015.md) DONE 登录上传 → Vue 工作台和实时矩阵 （依赖 BM-012）
- D [BM-016](BM-016.md) DONE 审核中心 → 补证、修订、审批与导出 （依赖 BM-013、BM-014、BM-015）
- D [BM-017](BM-017.md) DONE 企业资料 → 问答、统计和历史版本 （依赖 BM-016）
- E [BM-018](BM-018.md) DONE 三场景 → 浏览器及量化验收、审查与交付 （依赖 BM-017）

- F [BM-019 至 BM-022](V1.1.md) 真实文档适配与验收
- [BM-023](../开发记录/开发进度.md#bm-023) DONE 分块实际字符数与根目录文档归档

- [C+ 两天迭代](C-plus.md) DONE

- [BM-033](../开发记录/开发进度.md#bm-033) DONE 投标分析进度与折叠协作图
