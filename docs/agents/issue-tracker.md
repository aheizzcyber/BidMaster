# 本地 Markdown 任务管理

每项功能使用 .scratch/<feature-slug>/spec.md 保存需求和验收标准。按依赖顺序将任务分别写入同目录下的 issues/01-<slug>.md 等文件。顶部写 Status 和 Blocked by，后者列出前置任务文件名。讨论追加到 Comments 小节。发布任务即写入本地文件，默认不创建远程 Issue。
