# huangguo-web 台湾机部署

- 主机：GCP tw-relay-1 (35.194.171.46)，目录 `~/huangguo-web`（muse）
- 方式：Docker Compose，容器 `huangguo-web`，镜像 `node:22-alpine`（主机无 Node，避免 apt 装系统包；Docker 开机自启已 enabled，容器 `restart: unless-stopped`，内存上限 256m，实测约 20MiB）
- 端口：`0.0.0.0:18080`（避开 Xray 443、ds-harness 8080，两者未动）
- 内容：`server.mjs` 静态托管 `public/` + 同源转发 `/api/*`、`/media`、`/raw`、`/hls.js` 给 `worker.mjs`（原 `worker/index.js` 去 addEventListener、导出 handle，逻辑未改）；前端作者 Worker 地址已改同源（`WORKER=''`、`WK=''`、`/hls.js`）
- 更新：本机改仓库后跑 `python3 build.py` 重新生成，再把本目录（除 build.py）同步到台湾机 `~/huangguo-web`，`sudo docker compose up -d`（或 `sudo docker restart huangguo-web`）
- SSH 小坑：须显式 `-o IdentitiesOnly=yes -i ~/.ssh/id_ed25519`，否则 Permission denied (publickey)；出站走 egress CONNECT 代理（见 ~/TOOLS.md）
- 公网：GCP 防火墙现只放行 443+22，18080 公网不通（2026-12-12 实测）。要公网访问需在 GCP 控制台加 Ingress 规则放行 tcp:18080（建议 target tag 只绑 tw-relay-1、来源尽量收窄；纯 HTTP 无鉴权，公开等于公开代理）
