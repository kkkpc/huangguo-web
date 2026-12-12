# 私人部署记录（kkkpc）

上游：DRDRDRRDDRDR/huangguo-web @ c00e83d。本仓库在此基础上的修改（2026-12-12）：

## 前端修改（仓库根目录）
- `app.js` / `api.html` / `play.html`：写死的作者 Worker 地址改为同源（`WORKER=''`、`WK=""`、`/hls.js`），不再消耗作者额度。
- `play.html`：新增倍速按钮（0.75/1/1.25/1.5/2/3x 循环，localStorage 记住）；自动连播下一集（播完自动跳下一集，`连播开/关`按钮切换，默认开，localStorage 记住）。

## Cloudflare 版
- 单 Worker `huangguo-web` 同源托管前端 + `worker/index.js` 的 `/api/*`、`/media`、`/raw`、`/hls.js`。
- 地址：https://huangguo-web.pcexpcn.workers.dev
- 部署脚本：`deploy/cloudflare/deploy_cf.py`（构建单文件 bundle 后经 Cloudflare API 上传；直连优先播放）。
- 计划 2026-12-16 加访问密钥防护（与台湾版同 key）。

## 台湾机版（GCP tw-relay-1）
- Docker 容器 `huangguo-web`（node:22-alpine，监听 18080），`deploy/taiwan/` 为 Node 适配层：
  - `server.mjs`：静态托管 + 转发 API 路由到原 Worker handle()；全站访问密钥 cookie 鉴权（`HG_TOKEN` 环境变量，`?key=` 登录、30 天 cookie、未授权 401）。
  - `build.py`：由上游源码生成 `worker.mjs` + `public/`，台湾版额外补丁：代理优先播放（分片经 `/raw`、直连兜底、iOS 原生 HLS 错误回退）+ 倍速按钮。
  - `docker-compose.yml`：env_file `.env` 注入 `HG_TOKEN`（密钥不入库）。
- GCP 防火墙规则 `allow-huangguo-18080`（tcp:18080，目标标记 relay）。

## 密钥
访问密钥、Cloudflare token、SSH 私钥均不入库，只存部署机本地。
