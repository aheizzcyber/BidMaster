# 数据归属
PostgreSQL 独立 bidmaster 命名空间。企业关联用户、资料与事实。项目以 project_id 绑定创建人和审核人，文档由 document_id 及哈希定位，工作流 workflow_id 同时作为 thread_id。条款通过 requirement_id 关联 evidence_id、原文页、理由及风险。按项目、版本及目标保存审核和报告，旧版本不可覆盖。事件按流内序号增量读取。审批锁定版本，校验角色、状态及幂等键。AsyncPostgresSaver 保存续跑位置，不替代业务表。Milvus 只建新集合，检索须过滤企业及授权范围。
