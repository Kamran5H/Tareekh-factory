"""Phone recording helpers.
  python phone_pack.py script tk011   -> Phone\\tk011_script.html  (open on the phone, read from it)
  python phone_pack.py import tk011   -> converts Phone recordings\\tk011\\... into recordings\\tk011\\NN.wav
Phone folder layout (copy the phone's voice files into these):
  Phone recordings\\tk011\\long    (16 files, in the order you recorded)
  Phone recordings\\tk011\\short1  (6 files)   short2   short3
Files are matched by NAME order (01, 02 ... or Recording (1), Recording (2) ...); if names are not numbered, by date."""
import html
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import channel
import paths

EPIS, RECS, PH = ROOT / "episodes", ROOT / "recordings", paths.PHONE
AUDIO = {".m4a", ".mp3", ".wav", ".aac", ".ogg", ".opus", ".amr", ".3gp", ".mp4", ".wma", ".flac", ".webm"}


def load(ep):
    return json.loads((EPIS / f"{ep}.json").read_text(encoding="utf-8"))


def parts(d):
    out = [("long", "Long video", d["scenes"])]
    for k, s in enumerate(d.get("shorts", []), 1):
        out.append((f"short{k}", f"Short {k}: {s.get('title', '')}", s["scenes"]))
    return out


PAGE = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__EP__ phone recorder</title><style>
body{background:#14110d;color:#f3e6c8;font:16px sans-serif;margin:0;padding:10px 10px 90px}
h1{color:#e8c15a;font-size:18px;margin:6px 0}.tabs{display:flex;gap:6px;position:sticky;top:0;background:#14110d;padding:6px 0;z-index:5;flex-wrap:wrap}
.tabs button{flex:1;min-width:70px;padding:10px 4px;border-radius:8px;border:1px solid #3b3124;background:#2c241a;color:#f3e6c8;font-size:15px}
.tabs button.on{border-color:#e8c15a;background:#3a2f1f}.sc{background:#211b14;border:2px solid #3b3124;border-radius:12px;padding:12px;margin:12px 0}
.sc.rec{border-color:#d9482f}.sc.ok{border-color:#3d7a41}.n{font-weight:bold;color:#6fbf73}.feel{font-size:14px;color:#a8997a;direction:rtl;margin:4px 0}
.ur{direction:rtl;text-align:right;font:26px/2.3 'Noto Nastaliq Urdu','Jameel Noori Nastaleeq','Noto Naskh Arabic',serif;margin:6px 0}
.bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.bar label{text-align:center}.bar button,.bar label{padding:14px 18px;border-radius:10px;border:0;font-size:18px;font-weight:bold}
.r{background:#d9482f;color:#fff;flex:2}.r.stop{background:#fff;color:#d9482f}.p,.d{background:#2c241a;color:#f3e6c8;border:1px solid #3b3124!important;flex:1}
.b{font-size:13px;padding:3px 8px;border-radius:6px;margin-left:6px}.red{background:#d9482f;color:#fff}.grn{background:#3d7a41;color:#fff}.gry{background:#3b3124;color:#a8997a}.p:disabled{opacity:.35}.sc.ok{background:#1c2a1d}.alt{font-size:13px;color:#a8997a;margin-top:8px}.alt label{padding:6px 10px!important;font-size:13px!important;background:#2c241a;border:1px solid #3b3124;border-radius:8px;color:#f3e6c8}
.msg{background:#2c241a;padding:10px;border-radius:8px;font-size:14px;margin:8px 0}.foot{position:fixed;left:0;right:0;bottom:0;background:#211b14;padding:10px;border-top:1px solid #3b3124;display:flex;gap:8px}
.foot button{flex:1;padding:14px;border-radius:10px;border:0;background:#e8c15a;color:#14110d;font-size:16px;font-weight:bold}</style></head><body>
<h1>__TITLE__</h1><div class="msg">Tap <b>Record</b>, read the box, tap <b>Stop</b>. Each take is saved to your Downloads automatically (name like __EP___long_01). Quiet room, phone 15 cm away. Not happy? Tap Record again.</div>
<div class="msg" id="mic"></div><div class="tabs" id="tabs"></div><div id="list"></div>
<div class="foot"><button onclick="saveAll()">Save all takes again</button></div>
<script>
const EP="__EP__",PARTS=__DATA__;let micBad=!(window.isSecureContext&&navigator.mediaDevices&&navigator.mediaDevices.getUserMedia&&window.MediaRecorder),why=micBad?(location.protocol=="https:"?"mic not available":"opened as a file, not a web link"):'',cur=0,stream=null,mr=null,chunks=[],recKey=null,takes={},db=null;
const $=i=>document.getElementById(i);
function idb(){return new Promise(r=>{try{const q=indexedDB.open("rec_"+EP,1);q.onupgradeneeded=()=>q.result.createObjectStore("t");q.onsuccess=()=>{db=q.result;r()};q.onerror=()=>r()}catch(e){r()}})}
function put(k,b){try{db.transaction("t","readwrite").objectStore("t").put(b,k)}catch(e){}}
function loadAll(){return new Promise(r=>{if(!db)return r();const q=db.transaction("t").objectStore("t").openCursor();q.onsuccess=()=>{const c=q.result;if(c){takes[c.key]=c.value;c.continue()}else r()};q.onerror=()=>r()})}
function ext(b){const t=(b.type||"").toLowerCase();return t.includes("webm")?"webm":t.includes("mp4")||t.includes("m4a")||t.includes("aac")?"m4a":t.includes("ogg")?"ogg":t.includes("wav")?"wav":t.includes("mpeg")?"mp3":"m4a"}
function fname(pid,n,b){return EP+"_"+pid+"_"+String(n).padStart(2,"0")+"."+ext(b)}
function dl(pid,n,b){const a=document.createElement("a");a.href=URL.createObjectURL(b);a.download=fname(pid,n,b);document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove()},4000)}
function saveAll(){const ks=Object.keys(takes);let i=0;(function nx(){if(i>=ks.length)return;const[k,n]=ks[i++].split("|");dl(k,+n,takes[ks[i-1]]);setTimeout(nx,900)})()}
function draw(){
 $("mic").innerHTML=micBad?'<b>Microphone is blocked on this page</b> ('+why+').<br>Open this page from its <b>web link (https://...)</b> in Chrome instead of from the downloaded file. <button class="p" style="padding:6px 10px;font-size:14px" onclick="testMic()">Test microphone</button>':'Microphone ready: tap RECORD (allow the mic once), read, tap STOP, then Next.';
 $("tabs").innerHTML=PARTS.map((p,i)=>{const done=p.scenes.filter((_,j)=>takes[p.id+"|"+(j+1)]).length;return `<button class="${i==cur?'on':''}" onclick="cur=${i};draw()">${p.short}<br><small>${done}/${p.scenes.length} done</small></button>`}).join("");
 const p=PARTS[cur];$("list").innerHTML=p.scenes.map((s,j)=>{const n=j+1,k=p.id+"|"+n,has=takes[k],rec=recKey==k,pl=playKey==k;
 const st=rec?'<span class="b red">● RECORDING...</span>':has?'<span class="b grn">✓ RECORDED</span>':'<span class="b gry">NOT RECORDED YET</span>';
 return `<div class="sc ${rec?'rec':has?'ok':''}" id="c${n}"><div class="n">${p.name} - Box ${n} of ${p.scenes.length} ${st}</div>${s.feel?`<div class="feel">${s.feel}</div>`:''}<div class="ur">${s.ur}</div>
 <div class="bar">${micBad?`<label class="r">${has?'● Record again':'● RECORD'}<input type="file" accept="audio/*" capture hidden onchange="pick('${p.id}',${n},this)"></label>`:`<button class="r ${rec?'stop':''}" onclick="tog('${p.id}',${n})">${rec?'■ STOP recording':has?'● Record again':'● RECORD'}</button>`}
 <button class="p" ${has&&!rec?'':'disabled'} onclick="play('${k}')">${pl?'■ STOP playing':'▶ PLAY'}</button>${n<p.scenes.length?`<button class="p" onclick="goto(${n+1})">Next ▶</button>`:''}</div>
 ${micBad?'':`<div class="alt">Button not working? <label>use phone recorder app<input type="file" accept="audio/*" capture hidden onchange="pick('${p.id}',${n},this)"></label></div>`}</div>`}).join("")}
async function tog(pid,n){const k=pid+"|"+n;
 if(recKey==k){mr.stop();return}
 if(recKey)return;if(aud){aud.pause();aud=null;playKey=null}
 try{if(!stream)stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:false,noiseSuppression:true,channelCount:1}})}catch(e){micBad=true;why="microphone blocked: "+(e&&e.name||"error");draw();return}
 chunks=[];const types=["audio/mp4","audio/webm;codecs=opus","audio/webm"];const t=types.find(x=>window.MediaRecorder&&MediaRecorder.isTypeSupported(x));
 mr=new MediaRecorder(stream,t?{mimeType:t}:{});recKey=k;
 mr.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
 mr.onstop=()=>{const b=new Blob(chunks,{type:mr.mimeType||t||"audio/webm"});takes[k]=b;put(k,b);dl(pid,n,b);recKey=null;draw();const nx=$("c"+(n+1));if(nx)nx.scrollIntoView({behavior:"smooth",block:"start"})};
 mr.start();try{navigator.wakeLock&&navigator.wakeLock.request("screen")}catch(e){}draw();$("c"+n).scrollIntoView({block:"start"})}
function goto(n){const e=$('c'+n);if(e)e.scrollIntoView({behavior:'smooth',block:'start'})}
async function testMic(){try{if(!stream)stream=await navigator.mediaDevices.getUserMedia({audio:true});micBad=false;why='';$('mic').innerHTML='<b>Microphone allowed. Ready.</b> Tap RECORD on a box.';draw()}catch(e){micBad=true;why='microphone error: '+(e&&e.name||e)+(e&&e.message?' - '+e.message:'');draw()}}
let playKey=null,aud=null;function play(k){if(aud){aud.pause();aud=null;const was=playKey;playKey=null;draw();if(was==k)return}aud=new Audio(URL.createObjectURL(takes[k]));playKey=k;aud.onended=()=>{playKey=null;aud=null;draw()};aud.play().catch(()=>{playKey=null;draw()});draw()}
function pick(pid,n,el){const f=el.files[0];if(!f)return;const k=pid+"|"+n;takes[k]=f;put(k,f);dl(pid,n,f);draw()}
idb().then(loadAll).then(draw);
</script></body></html>"""


def script(ep):
    d = load(ep)
    data = [{"id": pid, "short": ("Long" if pid == "long" else pid.replace("short", "Short ")), "name": name.split(":")[0],
             "scenes": [{"ur": html.escape(s.get("narration_say") or s.get("narration_ur", "")), "feel": html.escape(s.get("feel", ""))} for s in scenes]}
            for pid, name, scenes in parts(d)]
    page = PAGE.replace("__EP__", ep).replace("__TITLE__", html.escape(d.get("title", ep))).replace("__DATA__", json.dumps(data, ensure_ascii=False))
    PH.mkdir(exist_ok=True)
    out = PH / f"{ep}_script.html"
    out.write_text(page, encoding="utf-8")
    web = ROOT / "phone"; web.mkdir(exist_ok=True)           # served by GitHub Pages: https://<user>.github.io/Tareekh-factory/phone/<ep>.html
    (web / f"{ep}.html").write_text(page, encoding="utf-8")
    pages = sorted(f.stem for f in web.glob(channel.GLOB + ".html"))
    (web / "index.html").write_text('<!DOCTYPE html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + html.escape(channel.NAME) + ' - phone recorder</title><body style="background:#14110d;color:#f3e6c8;font:20px sans-serif;padding:20px"><h2>' + html.escape(channel.NAME) + ' - phone recorder</h2>' + "".join(f'<p><a style="color:#e8c15a" href="{e}.html">Record {e}</a></p>' for e in pages), encoding="utf-8")
    print("Phone recorder page:", out, "and", web / f"{ep}.html")


def natural(p):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.stem)]


def pick_newest(files):
    """Box number = the last number in the file name; a re-take is saved by the phone as '... (1)', '... (2)' -> keep the newest copy of each box."""
    best = {}
    for f in files:
        m = re.search(r"(\d+)\s*(?:\((\d+)\))?$", f.stem)
        if not m: return sorted(files, key=lambda f: f.stat().st_mtime)
        k, c = int(m.group(1)), int(m.group(2) or 0)
        key = (c, f.stat().st_mtime)
        if k not in best or key > best[k][0]: best[k] = (key, f)
    return [best[k][1] for k in sorted(best)]


def import_ep(ep):
    import v2
    d = load(ep); n_done = 0; problems = []
    for pid, name, scenes in parts(d):
        folder = PH / ep / pid
        files = [f for f in folder.glob("*") if f.suffix.lower() in AUDIO] if folder.exists() else []
        flat = {}                                   # tkNNN_<part>_NN.ext ; a re-take is saved by the phone as "... (1)", "... (2)" -> the highest copy is the newest
        for f in (PH / ep).glob("*"):
            m = re.search(rf"_{pid}_(\d+)\s*(?:\((\d+)\))?$", f.stem)
            if f.is_file() and f.suffix.lower() in AUDIO and m:
                k, c = int(m.group(1)), int(m.group(2) or 0)
                if k not in flat or (c, f.stat().st_mtime) > flat[k][0]: flat[k] = ((c, f.stat().st_mtime), f)
        flat = {k: v[1] for k, v in flat.items()}
        if flat: files = [flat[k] for k in sorted(flat)]
        if not files:
            continue
        files = pick_newest(files)
        if len(files) != len(scenes):
            problems.append(f"{name}: found {len(files)} files, need {len(scenes)} - skipped")
            continue
        outd = RECS / ep if pid == "long" else RECS / ep / pid
        outd.mkdir(parents=True, exist_ok=True)
        for i, f in enumerate(files, 1):
            tmp = outd / f"{i:02d}.part.wav"
            r = subprocess.run([v2.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(f), "-vn", "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", "-f", "wav", str(tmp)],
                               capture_output=True)
            if r.returncode != 0 or not tmp.exists():
                problems.append(f"{name} file {i} ({f.name}) could not be converted"); continue
            tmp.replace(outd / f"{i:02d}.wav"); n_done += 1
        print(f"  {name}: {len(files)} files imported")
    print(f"Imported {n_done} recordings into recordings\\{ep}")
    for p in problems: print("  PROBLEM:", p)
    if not n_done: print("Nothing imported. Put the phone files in: Phone recordings\\%s\\long (and short1, short2, short3)" % ep)


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("script", "import") or not channel.is_ep(sys.argv[2]):
        sys.exit(__doc__)
    (script if sys.argv[1] == "script" else import_ep)(sys.argv[2])
