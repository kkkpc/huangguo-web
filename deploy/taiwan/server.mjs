// Node adapter for huangguo-web: static files + original Worker handle() same-origin.
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Readable } from 'node:stream';
import { handle } from './worker.mjs';

const ROOT = fileURLToPath(new URL('./public/', import.meta.url));
const PORT = Number(process.env.PORT || 18080);
const TOKEN = process.env.HG_TOKEN || '';

function tokenOk(v) {
  if (!TOKEN || !v || v.length !== TOKEN.length) return false;
  let diff = 0;
  for (let i = 0; i < TOKEN.length; i++) diff |= v.charCodeAt(i) ^ TOKEN.charCodeAt(i);
  return diff === 0;
}
function cookieToken(req) {
  const m = /(?:^|;\s*)hg_auth=([^;]*)/.exec(req.headers.cookie || '');
  return m ? decodeURIComponent(m[1]) : '';
}
const LOGIN_PAGE = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
  + '<meta name="viewport" content="width=device-width,initial-scale=1"><title>需要访问密钥</title></head>'
  + '<body style="font-family:system-ui;background:#111;color:#eee;display:grid;place-items:center;min-height:100vh;margin:0">'
  + '<form method="get" style="display:grid;gap:12px;width:min(320px,86vw)">'
  + '<h2 style="margin:0">黄果 · 私人站点</h2><label>访问密钥</label>'
  + '<input name="key" type="password" autocomplete="current-password" required '
  + 'style="padding:12px;border-radius:8px;border:1px solid #444;background:#1c1c1c;color:#eee">'
  + '<button style="padding:12px;border:0;border-radius:8px;background:#f5c518;color:#111;font-weight:700">进入</button>'
  + '</form></body></html>';
const MIME = {
  '.html': 'text/html;charset=utf-8',
  '.css': 'text/css;charset=utf-8',
  '.js': 'text/javascript;charset=utf-8',
  '.json': 'application/json;charset=utf-8',
  '.png': 'image/png', '.jpg': 'image/jpeg', '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon', '.txt': 'text/plain;charset=utf-8',
};

function isWorkerRoute(p) {
  return p === '/api' || p.startsWith('/api/') || p === '/media' || p === '/raw' || p === '/hls.js';
}

const server = createServer(async (req, res) => {
  try {
    const url = new URL(req.url || '/', `http://${req.headers.host || 'localhost'}`);
    if (TOKEN) {
      const key = url.searchParams.get('key') || '';
      if (tokenOk(key)) {
        url.searchParams.delete('key');
        res.writeHead(302, {
          location: url.pathname + (url.search || ''),
          'set-cookie': `hg_auth=${encodeURIComponent(TOKEN)}; Path=/; Max-Age=${30 * 24 * 3600}; HttpOnly; SameSite=Lax`,
          'cache-control': 'no-store',
        });
        return res.end();
      }
      if (!tokenOk(cookieToken(req))) {
        const isApi = isWorkerRoute(url.pathname);
        res.writeHead(401, {
          'content-type': isApi ? 'application/json;charset=utf-8' : 'text/html;charset=utf-8',
          'cache-control': 'no-store',
        });
        return res.end(isApi ? JSON.stringify({ error: 'unauthorized' }) : LOGIN_PAGE);
      }
    }
    if (isWorkerRoute(url.pathname)) {
      const init = { method: req.method, headers: req.headers };
      if (req.method !== 'GET' && req.method !== 'HEAD') {
        const chunks = [];
        for await (const c of req) chunks.push(c);
        init.body = Buffer.concat(chunks);
      }
      const out = await handle(new Request(url, init));
      const headers = {};
      out.headers.forEach((v, k) => {
        if (!['content-encoding', 'content-length', 'transfer-encoding'].includes(k)) headers[k] = v;
      });
      res.writeHead(out.status, headers);
      if (req.method === 'HEAD' || !out.body) return res.end();
      Readable.fromWeb(out.body).pipe(res);
      return;
    }
    let p = decodeURIComponent(url.pathname);
    if (p === '/') p = '/index.html';
    const file = normalize(join(ROOT, p));
    if (!file.startsWith(ROOT)) { res.writeHead(403); return res.end('forbidden'); }
    try {
      const data = await readFile(file);
      res.writeHead(200, {
        'content-type': MIME[extname(file)] || 'application/octet-stream',
        'cache-control': 'no-cache',
      });
      res.end(req.method === 'HEAD' ? undefined : data);
    } catch {
      res.writeHead(404, { 'content-type': 'text/plain;charset=utf-8' });
      res.end('not found');
    }
  } catch (e) {
    console.error('request error:', e && e.stack || e);
    if (!res.headersSent) res.writeHead(502, { 'content-type': 'application/json;charset=utf-8' });
    res.end(JSON.stringify({ error: String((e && e.message) || e) }));
  }
});
server.listen(PORT, '0.0.0.0', () => console.log(`huangguo-web listening on 0.0.0.0:${PORT}`));
