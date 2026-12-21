# HTTP 合同（设计）
/api 下 POST login 换 JWT，POST projects 接受 multipart PDF，成功 202 返回 project_id、workflow_id、stage。GET projects/{id} 查阶段、版本、矩阵与草稿；GET projects/{id}/events 按序号恢复 SSE，包含阶段、节点、数量、错误和结束。POST projects/{id}/review 携 action、version、reason 和目标，返回最新状态。GET projects/{id}/export 指定格式与版本。401 未登录，403 越权，409 版本冲突，422 文件或输入错误。模型单次最多 120 秒，瞬时错误最多重试两次。断线后先取快照，重复审批不得产生新版本。

## 实现补充

GET /api/me、/api/admin/users、/api/projects、/api/projects/{id}/versions。事件查询参数 after 为已收事件序号。POST /api/projects/{id}/resume 恢复技术中断。审核动作 rematch、accept、cancel、edit、return、approve，修改正文传 body，条款或章节传 target。导出指定 version、kinds、formal，类型为 proposal、matrix、risk、decision、log 或 all。

GET 或 POST /api/materials 使用 scope 指定 company 或项目 ID，GET /api/materials/{key}/file 下载，POST /api/materials/{key}/confirm 核实入库，POST /api/reindex 由管理员重建企业索引。GET /api/ask 传 question、scope。后端禁用访问日志，代理也应避免记录问答内容。
