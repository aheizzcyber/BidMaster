# BidMaster｜EduAgent 参考项目源码分析

2026-12-18 · 两天个人多 Agent 实战 · 只读调研

## 结论与范围

优先打通「上传一份可复制文字的招标 PDF → 提取带页码的要求 → 从企业材料找证据 → 人工确认 → 输出响应矩阵」。两个 Agent 分别负责条款提取和证据核验，由一张流程图明确传递产物。缺证据时保留问题，禁止生成企业业绩、资质或合规承诺。把界面上能点开原文、人工修改后能追溯作为演示重点。

依据前期 EduAgent 环境及本机目录，选取 E:/itheima-Agent/EduAgent 的解压源码。下文相对路径和行号均指该目录，明确标注「当前」的内容指 D:/桌面文件夹/multi_Agent。扫描 backend 的 51 个 Python 文件、frontend/src 的 31 个 TS/Vue 文件及 scripts 的 32 个 Python/SQL 文件，对 Python 做静态语法及导入分析，重点追踪运行入口、图、节点、存储和页面。手测与种子脚本只用于定位依赖和验证范围，未逐行审阅教学练习、压缩包或第三方代码。未启动参考应用、运行初始化脚本、连接数据库、调用模型或读取私有环境文件。当前环境仅做包可用性检查。以下区分源码行为与设计建议。

## 1. 目录及真实入口

| 路径 | 职责与阅读顺序 |
|---|---|
| backend/main.py:27–104、api/router.py:10–15 | 完整入口。初始化日志、增量迁移、三个模型预热，管理两个 MCP 子应用生命周期。挂载 /api/v1 下的 auth、chat、qa、exam、resume、interview 和 /health。new_main.py:22–26 仅挂部分路由。 |
| backend/config.py、dependencies.py、db/migrations.py | 配置缓存、认证、异步会话及增量 DDL。 |
| backend/core/ | 模型工厂、日志、异常、重试、记忆、分类、向量库、精排与调度。 |
| backend/agents/{qa,exam,resume,interview}/ | 各自用 state.py 定义状态，prompts.py 管理提示，nodes.py 执行，graph.py 连边。 |
| backend/api/v1/、backend/mcp/ | REST/SSE 适配与工具服务。verify 类脚本不属于正式接口。 |
| frontend/src/ | router、stores、api、composables、components、views。页面与图通过 HTTP 事件和任务 ID 协作。 |
| scripts/、review/、samples/ | 建库、入库、迁移前置脚本、手测及教学材料。不要批量执行。 |

## 2. LangChain 与 LangGraph

LangChain 组织 HumanMessage、SystemMessage、AIMessage 和 Runnable。摘要、评分等节点通过 Pydantic 模型约束结果，例如 resume/nodes.py:352、exam/nodes.py:381。图使用 TypedDict 表示状态，QAState 的 messages 通过 add_messages 合并。节点返回局部更新。结构化输出只约束形状，不能证明内容真实。

| 图及证据 | 实际执行 | BidMaster 取舍 |
|---|---|---|
| qa/graph.py:84–133 | 分类后分别走通用回答、联网、精确检索、HyDE 或多查询。检索置信不足时可联网或模型直答，直答进入待补知识队列。 | 保留条件边。缺证据转人工，禁用无来源直答和默认联网。 |
| resume/graph.py:34–45、nodes.py:42–64,243 | 一次性图，无检查点。上传与下载节点实际跳过，本地 fitz 提取文本块，结构化后并行六维评价并保存。 | 借用 PDF 读取和并发方式。不能据节点名认定对象存储已接通。 |
| exam/graph.py:44–57 | Word 解析、题目元数据、三轨处理、汇总、通知、审核、应用决定、发布。 | 最适合改造为核验和复核链路。删除题目与评分规则。 |
| interview/graph.py:50–74 | 加载上下文、判断阶段，分流至评估回答或生成报告，最后保存记忆。 | 只借鉴阶段状态，暂不引入多轮模拟面试。 |

## 3. LLM Factory

backend/core/llm_factory.py:20–46,69–134 使用 init_chat_model 和 OpenAI 兼容接口。七类任务当前指向同一个模型别名，再由代码内映射决定实际模型。按别名、温度、流式开关缓存实例，未知任务抛 ValueError。结构化调用用 with_structured_output 和 function_calling。共享同步及异步 HTTP 客户端，连接超时 15 秒，默认超时 120 秒，关闭环境代理继承和 SDK 自动重试，另传供应商特定思考参数。

迁移时新增提取、核验两个逻辑任务，移除硬编码教育路由。把模型选择交给项目配置，启动前用脱敏样本验证工具调用与流式能力。代理环境需检查 trust_env。禁止共享不同企业凭据对应的缓存实例。每条输出至少包含条款 ID、原文、页码、证据 ID、结论和缺口。

## 4. 异步、异常与重试

- backend/agents/qa/nodes.py:283,412–447 把同步分类和检索移到线程池，多查询用 gather 汇聚。resume/nodes.py:98 同样隔离 PDF 解析。interview/nodes.py:240 并取上下文，exam/nodes.py:591 并行处理。限制并发，按条款 ID 合并，单条失败保留可重试状态。
- core/exceptions.py:6–52 区分模型、检索、解析、认证及调度异常。core/retry.py:20–85 每次最多 120 秒，最多三次，间隔 1、3 秒。仅等待与退避就可能约 364 秒。定义了可重试类型，但实际排除输入与认证异常后宽泛捕获 Exception，最后按教育场景降级。
- orchestrator.py:196–198 包裹整张图，可能重复落库；统一聊天直接消费图事件，不自动继承该策略。建议只重试无副作用的模型或检索调用，限制总时长，数据库按任务版本和条款 ID 去重。不能将降级结果标为核验通过。
- api/v1/resume.py:123、exam.py:191 用 create_task 启动后台执行。进程重启会丢任务。演示版用单进程并记录阶段，重启后允许从已保存输入重跑。

## 5. PostgreSQL 与 SQLAlchemy

backend/dependencies.py:16–36 使用异步引擎、async_sessionmaker、AsyncSession，连接池 10、额外 20，提交后保留对象状态。get_db 成功提交、异常回滚。Agent 也自行打开会话并提交，例如 interview/nodes.py:900–961。主体是 SQLAlchemy text 参数化 SQL，未见统一 ORM 实体层。并发节点不共享同一会话，模型等待期间不应占用事务。

scripts/_03_init_db.sql:12–205 定义 11 张表，覆盖用户、待补知识、考试与审核、简历、面试及问答会话。backend/db/migrations.py:19–47 追加列和索引，不能代替首次建表。QA 历史先查会话再查图状态，见 api/v1/qa.py:194–230。业务记录和图检查点各有用途。

建议只设计项目、文档版本、条款、证据关联及审核记录。每条引用绑定项目、文档版本、页码和片段 ID。状态流转采用待核验、待复核、已确认、需补证。审核保存操作者、时间、原结论、修订和理由。当前仅有 eduagent schema 初始化脚本，不能假设这些表已存在。

## 6. Milvus、BGE-M3 与重排

1. scripts/_02_build_knowledge_base.py:24–105,142–185,253–329 用 PyPDFLoader 或文本加载器，PDF 分块参数 512、重叠 100，页码从零基转为一基并写入来源名。另有 Markdown 标题、上下文增强和写库流程。投标条款跨页时保留章节、原页范围与原始片段，增强文本不得充当引文。
2. backend/core/knowledge_base.py:51–126 使用 BGEM3FlagModel，CUDA 可用时启用半精度，否则走 CPU，一次编码输出稠密和稀疏表示。scripts/_01_init_milvus.py:8–38 定义 1024 维稠密向量、HNSW/COSINE 和稀疏 IP 检索。
3. knowledge_base.py:275–377 两路使用相同过滤条件，Milvus WeightedRanker 权重 0.7/0.3。现有过滤维度是租户和可选课程。BidMaster 应由服务端强制添加企业、项目、材料类型和有效版本，防止把招标要求本身当成企业满足要求的证据。
4. core/reranker.py:69–118,132–164 默认召回 10 条，取正文前 512 字符配对，CrossEncoder 最长 512 token，按分数降序取 3 条，首条分数作为 confidence。该值不能当成合规概率。金额、日期、等级和否定词需单独核对，长条款要防截断。
5. **禁止直接运行参考初始化脚本**。scripts/_01_init_milvus.py:49–51 检测到同名集合就删除。新项目使用独立集合，仅在不存在时创建，已存在时核验维度与索引。现有服务连通不代表知识库已建立。

## 7. FastAPI 与 SSE

统一入口 POST /api/v1/chat/stream 见 backend/api/v1/unified_chat.py:294–395。预过滤可直接回复，否则模型路由后发 routing_decision。QA 分支在 405–458 通过 astream_events(version="v2") 读取图事件。节点开始转 progress，指定生成节点的模型片段转 token，完成时汇集 meta 和来源。异常发送 error，外层还有 done。前端不能把收到 done 等同于成功。

独立 QA 有 /api/v1/qa/chat、/chat/stream 和会话历史。简历和试卷提交返回 202。建议 BidMaster 上传后返回任务 ID，另设进度流和结果查询。事件携带任务 ID、阶段、序号和结果版本，断线后从数据库恢复状态。仅输出可公开的阶段与引用，禁止把提示词和完整企业材料送入日志或事件。

## 8. 多 Agent 调度

backend/core/orchestrator.py:24–95,130–214,225–290 定义请求、响应、执行模式和图缓存。handle 实际按 pipeline_mode 布尔值分流。单图构建初态并调用 ainvoke；流水线按预定义列表串行执行，给每步生成独立会话后缀，把 structured 结果写入下一步 context。当前仅注册简历到面试的 job_preparation，失败或简历加权分低于 60 即停止。CLARIFY 枚举并不等于 handle 有第三条执行分支。

**界面计划与实际执行分离。** unified_chat.py:340–380 的 multi_agent 只发送 pipeline_plan 和页面链接。其他专项任务发 guidance。QA 在 407–427 直接取缓存图，未经过 handle。不能用前端计划卡片证明多 Agent 已执行。

BidMaster 建议固定顺序，不花时间训练意图分类器。提取 Agent 产出逐条要求和定位，核验 Agent 只接收条款及授权材料片段，逐条返回有证据、冲突或缺证。调度器校验条款数量与结果 ID 一致，失败项单列；人工审核后才生成最终矩阵。用两个阶段各自的输入、输出 ID 及耗时证明真实协作。

## 9. Human-in-the-Loop

- exam/graph.py:49–57 先通知再进入 teacher_review。exam/nodes.py:836 通过 interrupt(display_data) 暂停。api/v1/exam.py:338–419 使用 aget_state 读取快照，确认接口 :450–476 用原 thread_id 和 Command(resume=decision) 恢复，接受 approve 或 modify，再应用决定并发布。exam/review_hitl.py 是独立测试示例。
- core/memory.py:14–31 按 Agent 类型复用进程内 MemorySaver。重启或换进程后无法凭业务表自动恢复。确认接口依赖当前用户，但线程查询 :371–378 仅按提交 ID 查，未见此处校验同租户和审核角色。不可直接照搬权限逻辑。
- 两天版把待审核矩阵写入 PostgreSQL，确认时校验企业、项目权限、状态和版本，重复提交不得重复发布。若演示 interrupt，限定单进程；重启时从已保存矩阵进入独立审核步骤。若要求原图跨重启恢复，再接持久化检查点并验证恢复。暂停前的副作用必须支持幂等。

## 10. Vue 3 与后端交互

frontend/package.json 使用 Vue 3、TypeScript、Vite、Pinia、Vue Router、Element Plus、Axios 和 markdown-it。vite.config.ts:16 指向本地开发后端。src/api/client.ts:7–19 统一 /api/v1 前缀、认证及错误拦截。流请求另用 fetch POST，无法自动继承 Axios 拦截器。

src/views/UnifiedChatView.vue:241–308 和 composables/useSSEChat.ts:35–61 使用 ReadableStream、TextDecoder 与跨包缓冲，按行消费事件，前者处理路由和计划卡片，后者面向 QA。views/teacher/ExamReviewView.vue:252–280 提交复核结果。MarkdownRenderer.vue:2–13 使用 v-html 且关闭原生 HTML。应限制外链与不可信文档渲染。

建议一个工作台，左侧原文页码，右侧条款、证据、缺口与确认按钮。统一流解析和鉴权，覆盖半包、空行、错误后结束、取消和重连。复用展示组件，替换教育路由和存储键。

## 11. Compose 与配置边界

参考 docker-compose.yml:9–90 提供 PostgreSQL 15、etcd、MinIO、Milvus 2.4.4 和 Attu。API、Vue 和模型需另行运行。MinIO 为 Milvus 提供存储，不意味着应用已实现附件上传。挂载的 scripts/init_db.sql 在所查目录中是目录，实际 DDL 为 scripts/_03_init_db.sql。原样启动新卷不能保证建表。

backend/config.py:8–10,72–80 从参考根目录 .env 加载并缓存设置。当前项目从 env/.env.local 取配置，目录不同；需统一路径和配置校验。当前保留独立 Compose 项目 multi-agent-edu，禁止复用旧库数据。参考 backend/main.py:41–62 对迁移、模型预热失败仅记录警告，进程可继续启动。验收时应分别检查数据库表、向量集合、模型编码和重排，不只看 HTTP 存活。

## 12. 模型路径

以下为源码默认相对路径推导，未读取私有环境覆盖值。参考以 backend 为基准，当前项目计划以根目录为基准。

| 模型 | 参考默认位置 | 加载行为 |
|---|---|---|
| BGE-M3 | backend/models/embedding/bge-m3 | knowledge_base.py:7,51–73 单例，传给 BGEM3FlagModel。 |
| 重排器 | backend/models/reranker/bge-reranker-large | reranker.py:46–58 检查文件，不满足时尝试 BAAI/bge-reranker-v2-m3，可能联网且换模型。 |
| 基础分类器 | backend/models/classifier/all-MiniLM-L6-v2 | query_classifier.py:49–67,368 显式传入基础路径的分支。 |
| 微调分类器 | backend/models/classifier/finetune | query_classifier.py:56–75 默认单例走微调目录，基础目录不能自动替代。 |

参考 backend 下未见 models 目录，当前 models 下无文件。无法确认其他缓存或外置路径。建议统一显式绝对路径并禁止静默下载。时间不足时改用本地关键词检索和人工证据选择，明确标为降级，不能宣称已验证向量检索。

## 复用清单

| 分类 | 组件及边界 |
|---|---|
| 可直接复用的公共组件 | core/logger.py 的日志格式化、core/exceptions.py 中通用异常分类、图状态的消息合并方式、前端流缓冲和 Markdown 展示逻辑。复用前调整包路径、日志脱敏与前端依赖。 |
| 需要修改的业务组件 | LLMFactory 路由、调度器、PDF 分块及定位、检索过滤、重排阈值、审核节点和权限、数据库表、前端计划卡片。 |
| 不适合两天版 | 题库、学生画像、简历六维打分、面试阶段、教育分类器训练、外网补答、自动投标、独立 MCP 服务和完整多租户管理后台。保留项目隔离与审核授权。 |

## 当前环境的依赖差距

| 优先级 | 本地检查结果 | 最小处理方案 |
|---|---|---|
| 启动阻断 | 当前 mcp 2.3.0 实测无法导入 mcp.server.fastmcp.FastMCP。参考 backend/mcp 下两个服务均使用该导入，main.py 顶层依赖它们。已装 fastmcp 不保证该路径可用。 | 两天版直接调用本地检索函数，不挂 MCP。若保留，独立验证 SDK 迁移、工具调用与 ASGI 生命周期。 |
| PDF 入库阻断 | 当前缺 pypdf，原 PyPDFLoader 路径需要它。已能定位 fitz，pypdfium2 不能替代 pypdf 导入。 | 优先用已有 PyMuPDF 逐页提取；扫描件和复杂表格需 OCR 或人工复核，本次未验证 OCR。 |
| 检索阻断 | 缺本地权重，未验证业务集合或授权企业材料。 | 先准备脱敏文档及可用模型，再验证引用可回查。 |
| 业务与前端缺口 | 当前未见 BidMaster 的业务迁移、前端清单和页面。可检测到 Node 与 npm。 | 独立建立最小 Vue 页面和业务表，不复制 node_modules。 |
| 可选依赖 | 未检测到 langgraph.checkpoint.postgres 或 redis 包。前者用于持久化图恢复，后者仅在选择 Redis 限流时需要。 | 基础演示无须引入这两项。 |
| 版本与外部能力 | 参考 requirements.txt 为 LangGraph 1.0.9、Torch 2.5.1，当前锁定 1.0.10、2.7.0。未验证供应商响应、结构化输出或授权。 | 保留当前锁文件，先测一个脱敏条款。不能把依赖可安装等同于整条链可运行。 |

## 两天内的主要风险与验收

| 风险 | 验收方式 |
|---|---|
| 跨项目泄露与检索误配 | 放入两项目同名资质，查询只能返回获授权项目的材料。日志去除 orchestrator.py:256 这类完整结果打印。 |
| 文档诱导模型或凭空承诺 | 把文档视作数据，禁用工具指令。本地样例包含一条无证据要求，必须显示缺证并阻止自动确认。 |
| 数值、否定词、跨页表格丢失 | 人工标注金额、期限、资格条件及原页；逐项核对引用。无文本页明确告警。 |
| 服务重启、重复确认或流中断 | 刷新后可查询任务，重复确认只产生一次有效决定；失败事件不显示为成功。 |
| 时间超支 | 第一天完成文本 PDF、条款定位、两个 Agent 的结构化交接和落库。第二天完成证据核验、进度流、人工复核与矩阵导出。模型缺失先走明确标识的降级路径。 |

建议最终演示至少覆盖三条要求，分别有证据、证据矛盾、完全缺证。每条能回到招标页，已匹配项还能回到企业材料页，复核前后差异可查。以上为设计和验收建议，本阶段未实现或运行这些业务流程。
