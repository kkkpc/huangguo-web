#!/usr/bin/env python3
"""Generate taiwan/ deploy bundle from ~/workspace/huangguo-web (c00e83d).
- worker.mjs: original worker/index.js minus addEventListener line, export handle
- public/: static files with author Worker origin replaced by same-origin
"""
import pathlib, shutil

SRC = pathlib.Path.home() / "workspace/huangguo-web"
DST = pathlib.Path(__file__).resolve().parent
AUTHOR = "https://huangguo-parser.13681235735.workers.dev"

worker = (SRC / "worker/index.js").read_text(encoding="utf-8")
lines = [l for l in worker.splitlines() if "addEventListener('fetch'" not in l]
assert len(lines) < len(worker.splitlines()), "addEventListener line not found"
(DST / "worker.mjs").write_text("\n".join(lines) + "\n\nexport { handle };\n", encoding="utf-8")

pub = DST / "public"
pub.mkdir(exist_ok=True)
for name in ["index.html", "play.html", "ranks.html", "topics.html", "chigua.html",
             "api.html", "style.css", "play.css", "app.js"]:
    text = (SRC / name).read_text(encoding="utf-8")
    text = text.replace(f"const WORKER = '{AUTHOR}';", "const WORKER = '';")
    text = text.replace(f'const WK = "{AUTHOR}";', 'const WK = "";')
    text = text.replace(f'src="{AUTHOR}/hls.js"', 'src="/hls.js"')
    if name == "play.html":
        # Taiwan exit gets near-full segments (230s/38) unlike CF preview,
        # and the user's browser may not reach the source CDN directly:
        # play via Taiwan /raw proxy first, direct URL as fallback.
        text = text.replace(
            "playStream(d.url, d.proxy || null, false);",
            "playStream(d.proxy || d.url, d.url, false);",
        )
        # Native HLS (iOS Safari) had no error fallback at all.
        text = text.replace(
            "      video.src=direct;setPlayerStatus('原生 HLS 播放');",
            "      video.onerror=function(){if(!triedFallback&&fallback&&fallback!==direct){setPlayerStatus('播放失败，切换线路重试…');playStream(fallback,null,true);}};\n"
            "      video.src=direct;setPlayerStatus('原生 HLS 播放');",
        )
        assert "playStream(d.proxy || d.url, d.url, false);" in text
    if name == "play.html":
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
    assert AUTHOR not in text, f"author origin still in {name}"
    (pub / name).write_text(text, encoding="utf-8")
print("built worker.mjs + public/ (author origin removed)")
