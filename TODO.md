# TODO

> 最后更新: 2026-11-19 | 当前阶段: Phase 0 收尾 | 完整计划见 [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md)

本文档只维护“现在可以执行的任务”。已完成事项和验证结果见 `CHANGELOG.md`，长期规划保留在开发计划中。

## 当前阻塞

- [ ] 本机未安装 Docker：P0-06 的 `docker compose config`、`docker compose up --build`，以及 P0-05 的 Nginx `/api` 反向代理都无法验证。
- [ ] 缺少可用的 Gemini/OpenAI Key：P0-08 的“有 Key 问答”验收无法执行。
- [ ] `.git` 目录当前只读：仓库仍无任何 commit，无法建立基线提交和功能分支。

## P0 收尾

- [ ] P0-08：准备可公开提交的样本文档（一份两页 PDF、一份 DOCX），验证上传、解析、页码 metadata、离线检索与错误路径。
- [ ] P0-07：在完整运行时依赖环境中生成 Python 依赖锁文件；当前 `.venv` 只装了验证所需子集，直接 `pip freeze` 会得到误导性结果。
- [ ] P0-05/P0-06：在具备 Docker 的环境验证启动链、健康检查依赖、数据卷与 `/api` 代理，然后回填状态。
- [ ] 建立首次 Git 提交与 `codex/` 功能分支，把当前工作纳入版本控制。

## 环境注意事项

- 本机 uvicorn 默认的 ProactorEventLoop 无法 accept 连接（`WinError 10014`），`backend/.env` 已设置 `UVICORN_LOOP=asyncio:SelectorEventLoop`。换机器或部署到 Linux/容器时改回 `auto`。
- 本机访问 `registry.npmjs.org` 极慢，`npm ci` 需加 `--registry=https://registry.npmmirror.com`，否则会在安装阶段长时间挂起。
- `backend/.env` 与 `frontend/.env.development.local` 均被 gitignore，新环境需从对应 `.env.example` 复制。

## Phase 1 入口条件

- P0-05、P0-06 补齐 Docker 验证。
- P0-08 主链路验证通过，健康检查、pytest 与前端 build 保持绿色。
- 先处理 P1-01/P1-02（解析器注册表与页码），再处理文档注册表和会话持久化。
