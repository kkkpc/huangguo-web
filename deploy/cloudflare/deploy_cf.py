#!/usr/bin/env python3
"""Deploy huangguo-web (static frontend + worker API) as one Cloudflare Worker.

Builds a single module: original worker/index.js (addEventListener stripped)
+ embedded static assets served same-origin + export default fetch.
Uploads via Cloudflare API using the custom.cloudflare surrogate credential.
"""
import json
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

REPO = Path.home() / "workspace/huangguo-web"
OUT = Path.home() / "workspace/huangguo-web-deploy/bundle.js"
ACCOUNT = "a3e2ed723f95e136f42500339c935406"
SCRIPT = "huangguo-web"
BASE = "https://api.cloudflare.com/client/v4"
AUTHOR_ORIGIN = "https://huangguo-parser.13681235735.workers.dev"

ASSET_FILES = {
    "/index.html": ("index.html", "text/html;charset=utf-8"),
    "/play.html": ("play.html", "text/html;charset=utf-8"),
    "/ranks.html": ("ranks.html", "text/html;charset=utf-8"),
    "/topics.html": ("topics.html", "text/html;charset=utf-8"),
    "/chigua.html": ("chigua.html", "text/html;charset=utf-8"),
    "/api.html": ("api.html", "text/html;charset=utf-8"),
    "/style.css": ("style.css", "text/css;charset=utf-8"),
    "/play.css": ("play.css", "text/css;charset=utf-8"),
    "/app.js": ("app.js", "application/javascript;charset=utf-8"),
}


def build_bundle() -> str:
    worker = (REPO / "worker/index.js").read_text(encoding="utf-8")
    worker = worker.replace(
        "addEventListener('fetch', (event) => event.respondWith(handle(event.request)));",
        "",
    )
    assets = {}
    for route, (fname, ctype) in ASSET_FILES.items():
        text = (REPO / fname).read_text(encoding="utf-8")
        # Point the frontend at this same-origin worker instead of the author's.
        text = text.replace(f"const WORKER = '{AUTHOR_ORIGIN}';", "const WORKER = '';")
        text = text.replace(f'const WK = "{AUTHOR_ORIGIN}";', 'const WK = "";')
        text = text.replace(f'src="{AUTHOR_ORIGIN}/hls.js"', 'src="/hls.js"')
        if fname == "play.html":
            # Playback speed button (upstream has none): cycle rates, persist choice.
            text = text.replace(
                '<button id="btn-mute" title="静音">🔊</button>',
                '<button id="btn-rate" title="倍速" style="width:46px;border-radius:17px;font-size:12px">1x</button>\n'
                '        <button id="btn-mute" title="静音">🔊</button>',
            )
            text = text.replace(
                "  btnMute.onclick=()=>{ video.muted=!video.muted; btnMute.textContent=video.muted?'🔇':'🔊'; };",
                "  btnMute.onclick=()=>{ video.muted=!video.muted; btnMute.textContent=video.muted?'🔇':'🔊'; };\n"
                "  const btnRate=$('#btn-rate'); const RATES=[0.75,1,1.25,1.5,2,3];\n"
                "  let rate=Number(localStorage.getItem('hg-rate'))||1; if(!RATES.includes(rate))rate=1;\n"
                "  const applyRate=()=>{ video.playbackRate=rate; if(btnRate)btnRate.textContent=rate+'x'; };\n"
                "  if(btnRate)btnRate.onclick=()=>{ rate=RATES[(RATES.indexOf(rate)+1)%RATES.length]; localStorage.setItem('hg-rate',String(rate)); applyRate(); };\n"
                "  video.addEventListener('loadedmetadata',applyRate); applyRate();",
            )
            assert 'id="btn-rate"' in text and "playbackRate" in text
            # Auto-play next episode on ended (toggleable, default on).
            text = text.replace(
                '<button id="btn-next" disabled>下一集</button>',
                '<button id="btn-next" disabled>下一集</button>\n        <button id="btn-auto" title="自动连播下一集">连播开</button>',
            )
            text = text.replace(
                "    $('#btn-prev').onclick=()=>step(-1);\n    $('#btn-next').onclick=()=>step(1);",
                "    $('#btn-prev').onclick=()=>step(-1);\n    $('#btn-next').onclick=()=>step(1);\n"
                "    const btnAuto=$('#btn-auto'); let autoNext=localStorage.getItem('hg-auto')!=='0';\n"
                "    const paintAuto=()=>{ if(btnAuto)btnAuto.textContent=autoNext?'连播开':'连播关'; };\n"
                "    if(btnAuto)btnAuto.onclick=()=>{ autoNext=!autoNext; localStorage.setItem('hg-auto',autoNext?'1':'0'); paintAuto(); };\n"
                "    paintAuto();\n"
                "    $('#video').addEventListener('ended',()=>{ if(autoNext)step(1); });",
            )
            # Keep titles in sync when episode changes without reload.
            text = text.replace(
                "  DATA.ep=String(ep);\n  markActive(DATA.ep);",
                "  DATA.ep=String(ep);\n  markActive(DATA.ep);\n"
                "  if(DATA.list){document.title=DATA.list.vod_name+' · 第'+DATA.ep+'集 · 黄果解析';$('#player-title').textContent=DATA.list.vod_name+' · 第'+DATA.ep+'集';}",
            )
            assert 'btn-auto' in text and "'ended'" in text
            # Guard: ep beyond released count -> explain + fall back to last episode.
            text = text.replace(
                "async function loadEpisode(ep,push){\n  DATA.ep=String(ep);",
                "async function loadEpisode(ep,push){\n  if(DATA.episodes.length&&!DATA.episodes.some(e=>String(e.ep)===String(ep))){const last=DATA.episodes[DATA.episodes.length-1];DATA.notice='第'+ep+'集还没更新，已更新至'+DATA.episodes.length+'集，先播最后一集';ep=last.ep;const u=new URL(location.href);u.searchParams.set('ep',String(ep));history.replaceState(null,'',u);}\n  DATA.ep=String(ep);",
            )
            text = text.replace("  setWarn('');", "  setWarn(DATA.notice||'');DATA.notice='';")
            assert '还没更新' in text and 'DATA.notice' in text
            # Keyboard: arrows seek +-10s (upstream hijacked them for episode switch); Shift+arrows switch episode, space play/pause.
            text = text.replace(
                "      if(e.key==='ArrowLeft')step(-1);\n      if(e.key==='ArrowRight')step(1);",
                "      const v=$('#video');\n      if(e.key==='ArrowLeft'){e.preventDefault();if(e.shiftKey)step(-1);else if(v)v.currentTime=Math.max(0,v.currentTime-10);}\n      if(e.key==='ArrowRight'){e.preventDefault();if(e.shiftKey)step(1);else if(v&&isFinite(v.duration))v.currentTime=Math.min(v.duration,v.currentTime+10);}\n      if(e.key===' '){e.preventDefault();if(v)v.paused?v.play().catch(()=>{}):v.pause();}",
            )
            assert 'currentTime+10' in text
            # Episode selector in player control bar (switch without scrolling / in fullscreen).
            text = text.replace(
                '<button id="btn-rate"',
                '<select id="ep-select" title="选集" style="flex:none;height:34px;max-width:92px;border:0;border-radius:17px;background:rgba(255,255,255,.16);color:#fff;font-size:12px;padding:0 6px;cursor:pointer"></select>\n        <button id="btn-rate"',
            )
            text = text.replace(
                "    $('#episodes').querySelectorAll('button').forEach(b=>b.onclick=()=>loadEpisode(b.dataset.ep,true));",
                "    $('#episodes').querySelectorAll('button').forEach(b=>b.onclick=()=>loadEpisode(b.dataset.ep,true));\n    const epSel=$('#ep-select');if(epSel){epSel.innerHTML=DATA.episodes.map(e=>'<option value=\"'+esc(e.ep)+'\"'+(String(e.ep)===String(ep)?' selected':'')+'>'+esc(e.title||('第'+e.ep+'集'))+'</option>').join('');epSel.onchange=()=>loadEpisode(epSel.value,true);}",
            )
            text = text.replace(
                "  document.querySelectorAll('.episodes button').forEach(b=>b.classList.toggle('active',b.dataset.ep===String(ep)));",
                "  document.querySelectorAll('.episodes button').forEach(b=>b.classList.toggle('active',b.dataset.ep===String(ep)));\n  const epSel=$('#ep-select');if(epSel)epSel.value=String(ep);",
            )
            assert 'ep-select' in text
            # Stall watchdog: direct line hangs (no fatal error) -> switch to proxy after 10s.
            text = text.replace(
                "  hlsPlayer.on(window.Hls.Events.ERROR,function(_e,data){",
                "  if(!triedFallback&&fallback&&fallback!==direct){const wd=setTimeout(()=>{if(video.readyState<2){setPlayerStatus('直连无响应，改用代理重试…');destroyPlayer();playStream(fallback,null,true);}},10000);video.addEventListener('canplay',()=>clearTimeout(wd),{once:true});}\n  hlsPlayer.on(window.Hls.Events.ERROR,function(_e,data){",
            )
            assert '直连无响应' in text
        assert AUTHOR_ORIGIN not in text, f"author origin still in {fname}"
        assets[route] = [ctype, text]
    assets["/"] = assets["/index.html"]
    tail = (
        "\nconst __ASSETS = " + json.dumps(assets, ensure_ascii=False) + ";\n"
        "export default {\n"
        "  async fetch(request) {\n"
        "    const url = new URL(request.url);\n"
        "    const asset = __ASSETS[url.pathname];\n"
        "    if (asset && request.method === 'GET') {\n"
        "      return new Response(asset[1], { headers: {\n"
        "        'content-type': asset[0],\n"
        "        'cache-control': 'public, max-age=300',\n"
        "      } });\n"
        "    }\n"
        "    return handle(request);\n"
        "  }\n"
        "};\n"
    )
    bundle = worker + tail
    OUT.write_text(bundle, encoding="utf-8")
    return bundle


def call(method, path, data=None, content_type=None):
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if content_type:
        req.add_header("Content-Type", content_type)
    add_surrogate_to_request(req, "custom.cloudflare", allowed_hosts=["api.cloudflare.com"])
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, read_json_response(resp)
    except urllib.error.HTTPError as e:
        try:
            return e.code, read_json_response(e)
        except Exception:
            return e.code, {"success": False, "errors": [{"message": str(e)}]}


def upload(bundle: str):
    boundary = "----muse" + uuid.uuid4().hex
    metadata = json.dumps({
        "main_module": "index.js",
        "compatibility_date": "2026-10-01",
    })
    parts = []
    parts.append(
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="metadata"\r\n'
        "Content-Type: application/json\r\n\r\n" + metadata + "\r\n"
    )
    parts.append(
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="index.js"; filename="index.js"\r\n'
        "Content-Type: application/javascript+module\r\n\r\n" + bundle + "\r\n"
    )
    body = ("".join(parts) + f"--{boundary}--\r\n").encode("utf-8")
    return call(
        "PUT",
        f"/accounts/{ACCOUNT}/workers/scripts/{SCRIPT}",
        data=body,
        content_type=f"multipart/form-data; boundary={boundary}",
    )


def main():
    bundle = build_bundle()
    print(f"bundle bytes: {len(bundle.encode('utf-8'))} -> {OUT}")
    status, out = upload(bundle)
    print("upload", status, "success", out.get("success"), "errors", out.get("errors"))
    res = out.get("result") or {}
    print("script id", res.get("id"), "etag", res.get("etag"))
    if not out.get("success"):
        return 1
    # Enable workers.dev route for this script.
    for method in ("PUT", "POST"):
        status, out = call(
            method,
            f"/accounts/{ACCOUNT}/workers/scripts/{SCRIPT}/subdomain",
            data=json.dumps({"enabled": True}).encode(),
            content_type="application/json",
        )
        print("subdomain enable", method, status, "success", out.get("success"),
              "result", out.get("result"), "errors", out.get("errors"))
        if out.get("success"):
            break
    # Read back account subdomain (may 403 with this token) and script list.
    status, out = call("GET", f"/accounts/{ACCOUNT}/workers/subdomain")
    print("account subdomain", status, out.get("success"), out.get("result"), out.get("errors"))
    status, out = call("GET", f"/accounts/{ACCOUNT}/workers/scripts")
    scripts = out.get("result") or []
    print("scripts", status, [s.get("id") for s in scripts])
    return 0


if __name__ == "__main__":
    sys.exit(main())
