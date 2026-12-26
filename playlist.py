import json
import subprocess
import sys
from pathlib import Path

base = Path(__file__).parent
pages = []
for task in ["single", "dual"]:
    subprocess.run(
        [sys.executable, str(base / "replay.py"), str(base / (task + ".zip"))],
        check=True,
    )
    page = (base / (task + ".html")).read_text(encoding="utf8")
    pages.append(
        page.replace(
            "t=0;ended=0", 't=0;ended=0;parent.postMessage("next","*")'
        ).replace("margin-top:20px", "margin-top:8px")
    )
out = (
    """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Fast-RUA · Session recordings</title>
<style>body{margin:0;background:#0c1118;color:white;font:15px system-ui}nav{display:flex;align-items:center;justify-content:center;gap:10px;height:56px;background:#141d29}button{cursor:pointer;background:#263649;color:white;border:0;border-radius:7px;padding:9px 13px}button.active{background:#80e5cf;color:#101720}iframe{display:block;border:0;width:100%;height:calc(100dvh - 56px)}@media(max-width:600px){nav{font-size:12px;gap:3px}button{padding:7px}}</style>
<nav><button onclick="show(0)">01 · Pick & place</button><button onclick="show(1)">02 · Cap removal</button><label><input type=checkbox id=both checked> Play both</label></nav>
<iframe title="Recorded simulation"></iframe>
<script>
const pages="""
    + json.dumps(pages).replace("</", "<\\/")
    + """
const frame=document.querySelector('iframe')
let current=0
function show(i){current=i;frame.srcdoc=pages[i];document.querySelectorAll('button').forEach((b,j)=>b.classList.toggle('active',j===i))}
window.onmessage=e=>{if(e.source===frame.contentWindow&&e.data==='next'&&document.querySelector('#both').checked)show(1-current)}
show(0)
</script>"""
)
(base / "sessions.html").write_text(out, encoding="utf8")
