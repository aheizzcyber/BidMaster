# 本机部署

在项目根目录用 PowerShell 执行。使用 Python 3.13、uv、Docker Desktop、Node 与 npm，浏览器回归需要 Edge。仅使用本项目的 multi-agent-edu 实例。服务仅绑定回环地址，演示快捷登录不具备公网身份保障。

~~~powershell
uv sync --locked
docker compose --env-file env/.env.local -f env/docker-compose.yml -p multi-agent-edu ps
~~~

若本项目实例未运行，使用同一命令将 ps 换为 up -d。禁止清空数据卷。确认 models/embedding/bge-m3 和 models/reranker/bge-reranker-large 权重与配置齐备。首次缺少权重时联网执行 uv run --locked python scripts_models.py，已部署机器无需重复。

~~~powershell
$env:HF_HUB_OFFLINE=1
$env:OMP_NUM_THREADS=3
uv run --locked python -m bidmaster
~~~

后端在 127.0.0.1 端口 8000 启动，/docs 提供接口说明。单进程使用 SelectorEventLoop。初始化创建 bidmaster schema 和缺失表，补入演示账号、企业记录及未索引材料。已有索引丢失时由管理员重新索引。另开终端执行以下命令，依赖齐备可跳过 npm ci。

~~~powershell
Set-Location frontend
npm ci
npm run dev
~~~

访问 http://127.0.0.1:5173/ 。Vite 代理 /api。停止时分别按 Ctrl+C，保留检查点。换演示场景时重新上传建立新项目，项目级材料按项目 ID 隔离。

## 配置与费用

env/.env.local 仅本机保存。DB_HOST 必须指向本机，DB_PORT 为 5434。DB_NAME、DB_USER、DB_PASSWORD 对应项目库，MILVUS_PORT 为 19532。JWT_SECRET_KEY 用于签名。DEEPSEEK_API_KEY、DEEPSEEK_BASE_URL、DEEPSEEK_MODEL_CHAT 必须存在。为匹配授权预算，本次运行固定使用官方 deepseek-flash 非思考模式，覆盖旧模型别名，不修改配置文件。只允许官方 HTTPS 地址及其 /v1 路径。

上传招标文件、问答和恢复生成可能发起付费请求，只使用虚拟数据。env/bidmaster-cost.sqlite 记录本次共享预算，禁止删除或重置。按[官方价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)高峰未命中档位估算。请求前按输入 UTF-8 字节数加 1024 余量和最大输出预留，成功后按用量收敛，无回执维持预留。仅覆盖本项目进程，账单以服务商为准。价格变化需先复核。401 时停止并更新本地密钥，再重启进程。不要公开令牌、请求头或密钥。

## V1.1 上传与恢复

在 env/.env.local 或进程环境中按需设置 BID_PROJECT_MB、BID_MATERIAL_MB（默认均为 100 MiB）、BID_PROJECT_PAGES（300）、BID_MATERIAL_PAGES（1500）。重启后通过 /api/upload-limits 核对。页码示例为 1-3,5。预检估算只覆盖解析阶段。

沿用 env/bidmaster-cost.sqlite，累计上限 8 元，禁止为重试重置账本。/api/health 检查业务数据库及检查点连接。解析暂停时优先对照原页修订并重新校验，只有批次重试需要重新请求模型。详见 [验收记录](upload-v11-result.md)。

