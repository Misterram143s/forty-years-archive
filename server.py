#!/usr/bin/env python3
"""FORTY YEARS archive agent - answers questions about the film series from its own notes.

Runs on a Fly.io Sprite, stdlib only. Retrieval over the production notes; every answer
quotes the notes it used and says where in them it came from.
"""
import json, os, re, html, glob
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
CORPUS = []

def load():
    CORPUS.clear()
    for path in sorted(glob.glob(os.path.join(ROOT, "*.md"))):
        name = os.path.basename(path)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        section = "intro"
        for block in re.split(r"\n(?=#{1,3} )", text):
            m = re.match(r"#{1,3} (.+)", block)
            if m:
                section = m.group(1).strip()
            for line in block.splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split("|") if line.startswith("|") else [line]
                for part in parts:
                    for sent in re.split(r"(?<=[.!?])\s+", part):
                        sent = sent.strip(" -*|")
                        if len(sent) > 12:
                            CORPUS.append({"file": name, "section": section, "text": sent})

STOP = set("the a an of and or to in on for is are was were what which who how why when does do did with that this it its as at by from be been has have had".split())

def tokens(s):
    out = []
    for w in re.findall(r"[a-z0-9']+", s.lower()):
        if w in STOP or len(w) < 3:
            continue
        out.append(w)
        if len(w) > 4 and w.endswith("s"):
            out.append(w[:-1])
    return out

def search(q, k=3):
    qt = tokens(q)
    if not qt:
        return []
    scored = []
    for item in CORPUS:
        it = tokens(item["text"])
        if not it:
            continue
        hit = sum(1 for w in set(qt) if w in it)
        dur = bool(("long" in qt or "length" in qt or "duration" in qt) and re.search(r"\d+\s*(seconds?|minutes?|s\b)", item["text"]))
        if not hit and not dur:
            continue
        score = hit / (1 + 0.03 * len(it)) + 0.25 * sum(1 for w in qt if w in tokens(item["section"]))
        if dur:
            score += 0.9
        scored.append((score, item))
    scored.sort(key=lambda x: -x[0])
    return [s[1] for s in scored[:k]]

def answer(q):
    hits = search(q)
    if not hits:
        return {"answer": "The notes do not cover that. They hold the shot lists, the camera rules and the narration for Episodes 2 and 3 of FORTY YEARS, and nothing else.", "sources": []}
    seen, picked = set(), []
    for h in hits:
        t = h["text"]
        if t in seen:
            continue
        seen.add(t)
        picked.append(h)
    body = " ".join(h["text"] for h in picked[:2])
    return {"answer": body, "sources": [{"file": h["file"], "section": h["section"]} for h in picked[:2]]}

PAGE = """<!doctype html><meta charset=utf-8><title>FORTY YEARS - the archive</title>
<style>
:root{color-scheme:dark}
body{margin:0;background:#0b0c0e;color:#e8e6e1;font:16px/1.55 ui-sans-serif,system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:760px;margin:0 auto;padding:56px 22px 80px}
h1{font:600 28px/1.2 ui-serif,Georgia,serif;margin:0 0 6px;letter-spacing:.01em}
p.sub{color:#8d8b86;margin:0 0 34px;font-size:14px}
form{display:flex;gap:10px;margin-bottom:26px}
input{flex:1;background:#14161a;border:1px solid #24272d;color:#e8e6e1;padding:13px 15px;border-radius:8px;font-size:15px}
input:focus{outline:none;border-color:#4a4f58}
button{background:#e8e6e1;color:#0b0c0e;border:0;padding:13px 20px;border-radius:8px;font-weight:600;cursor:pointer}
button:hover{background:#fff}
#out{white-space:pre-wrap}
.card{border-left:2px solid #2a2d33;padding:2px 0 2px 16px;margin:22px 0}
.ans{font-size:17px;color:#f2f0ec}
.src{color:#7d7b76;font-size:13px;margin-top:10px}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:30px}
.chip{background:#14161a;border:1px solid #24272d;color:#a9a7a2;padding:7px 12px;border-radius:999px;font-size:13px;cursor:pointer}
.chip:hover{color:#e8e6e1;border-color:#3a3f47}
footer{color:#5f5d59;font-size:12px;margin-top:60px;border-top:1px solid #1a1c20;padding-top:18px}
</style>
<main>
<h1>The archive answers</h1>
<p class=sub>FORTY YEARS, Episodes 2 and 3. Ask about a shot, a camera move, a rule or a line of narration.</p>
<form onsubmit="ask(event)">
<input id=q placeholder="what does the camera do in the second shot of episode three" autocomplete=off>
<button>Ask</button>
</form>
<div class=chips>
<span class=chip onclick="fill(this)">Why does the auditor move in steps?</span>
<span class=chip onclick="fill(this)">What happens to the clipboard at the end?</span>
<span class=chip onclick="fill(this)">How long is episode three?</span>
<span class=chip onclick="fill(this)">Is there any zoom in the series?</span>
</div>
<div id=out></div>
<footer>Answers are drawn only from the production notes for the series. Nothing here is generated.</footer>
</main>
<script>
function fill(el){document.getElementById('q').value=el.textContent;ask();}
async function ask(e){ if(e) e.preventDefault();
 const q=document.getElementById('q').value.trim(); if(!q) return;
 const out=document.getElementById('out'); out.innerHTML='<div class=card><div class=ans>Searching the notes...</div></div>';
 const r=await fetch('/ask?q='+encodeURIComponent(q)); const d=await r.json();
 let s='<div class=card><div class=ans>'+esc(d.answer)+'</div>';
 if(d.sources&&d.sources.length){ s+='<div class=src>from '+d.sources.map(x=>esc(x.file)+' &middot; '+esc(x.section)).join(' | ')+'</div>'; }
 s+='</div>'; out.innerHTML=s;
}
function esc(t){return t.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
</script>"""

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def _send(self, code, body, ctype="application/json"):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        from urllib.parse import urlparse, parse_qs
        u = urlparse(self.path)
        if u.path == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if u.path == "/health":
            return self._send(200, json.dumps({"ok": True, "sentences": len(CORPUS)}))
        if u.path == "/ask":
            q = parse_qs(u.query).get("q", [""])[0]
            return self._send(200, json.dumps(answer(q)))
        return self._send(404, json.dumps({"error": "not found"}))

if __name__ == "__main__":
    load()
    port = int(os.environ.get("PORT", "8080"))
    print("serving on", port, "with", len(CORPUS), "sentences", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
