import base64
import json
import sys
import zipfile
from pathlib import Path

src = Path(sys.argv[1])
with zipfile.ZipFile(src) as z:
    data = json.loads(z.read("session.json"))
    data["images"] = {
        k: base64.b64encode(z.read(k)).decode()
        for k in z.namelist()
        if k.endswith(".jpg")
    }
print(
    len(data["frames"]), len(data["images"]), len(data["events"]), data["frames"][-1][2]
)
html = Path(__file__).with_name("index.html").read_text(encoding="utf8")
head = html.split("<header>")[0].replace("Live lab", "Session replay")
append = html[html.index("function add(") : html.index("async function historyPoll")]
append = append.replace(
    "let title=e.kind.toUpperCase()",
    """let title=(e.time-start).toFixed(2)+'s · '+e.kind.toUpperCase()""",
)
out = (
    head
    + """<header><small>Fast-RUA 27B-RL &nbsp; / &nbsp; Recorded session · 1× default · Loop</small><strong id="status"></strong></header>
<h1 id="title"></h1>
<main><div><section><img id="view"><nav><button id="play">Play</button><span id="clock"></span><select id="speed"><option>0.25</option><option>0.5</option><option selected>1</option><option>2</option></select> ×
<input id="seek" type="range" min="0" step=".01" style="width:100%;accent-color:#74e6cc"></nav></section>
<nav id="decisions"></nav><small>RM65 + SG100 · recorded on workstation · local playback</small></div>
<aside><strong id="turn"></strong><pre id="command"></pre><pre id="world"></pre></aside></main>
<section id="trace"><nav><strong>Output tokens & actions</strong><label><input type=checkbox checked id=follow> Follow</label><button id="save">Save event log</button></nav><div id="log"></div></section>
<style>main{grid-template-columns:1.45fr 1fr}#log{height:260px;font-size:13px;padding:0 10px 10px}#trace nav{padding:10px}#world{font-size:12px}#trace button{padding:5px}body{margin-top:20px}h1{font-size:30px}#decisions{padding:10px 0}select{background:#1e2c3c;color:white;padding:8px}img{object-fit:contain}</style>
<script>
const data="""
    + json.dumps(data).replace("</", "<\\/")
    + """;
const el=id=>document.getElementById(id)
let stream,decoded,pieces,count=0
"""
    + append
    + """
const {start,frames,events,images}=data
let t=0,playing=true,last=performance.now(),ended=0,idx=0,key='',duration=frames.at(-1)[0]-start
el('seek').max=duration
el('title').textContent=frames.at(-1)[2].task; el('view').style.background='#141d29'
function draw(){
 const now=start+t
 const [,k,s]=frames.findLast(f=>f[0]<=now)||frames[0]
 if(k!==key){el('view').src='data:image/jpeg;base64,'+images[k];key=k}
 if(idx&&events[idx-1].time>now){idx=0;stream=null;el('log').replaceChildren()}
 while(idx<events.length&&events[idx].time<=now+.001)appendEvent(events[idx++])
 el('seek').value=t
 el('clock').textContent=t.toFixed(2)+' / '+duration.toFixed(2)+' s'
 el('status').textContent=s.result+' · '+s.status
 el('turn').textContent='Decision '+s.turn+' · '+(s.turn?s.latency:'—')+' ms'
 el('command').textContent=(stream&&decoded)?decoded.textContent:(s.command||'Waiting for first action')
 el('world').textContent=Object.entries(s.world).map(([k,v])=>k+'   '+v).join('\\n')
 el('play').textContent=playing?'Pause':t>=duration?'Replay':'Play'
}
for(const e of events.filter(e=>e.kind==='decision'))add(el('decisions'),'button','Step '+e.turn).onclick=()=>{t=e.time-start;draw()}
el('play').onclick=()=>{if(t>=duration)t=0;playing=!playing;draw()}
el('seek').oninput=e=>{t=+e.target.value;draw()}
el('save').onclick=()=>{let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([events.map(e=>JSON.stringify(e)).join('\\n')]));a.download='actions.jsonl';a.click()}
function tick(n){if(playing){t=Math.min(duration,t+(n-last)*el('speed').value/1000);if(t>=duration){if(!ended)ended=n;if(n-ended>2600){t=0;ended=0}}else ended=0;draw()}last=n;requestAnimationFrame(tick)}
document.querySelector('aside').insertBefore(el('trace'),el('world'));draw();requestAnimationFrame(tick)
</script>"""
)
src.with_suffix(".html").write_text(out, encoding="utf8")
