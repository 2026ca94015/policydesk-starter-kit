"""Minimal FastAPI interface (Design Document v2.0 §8.2 — ungraded beyond usability for a five-minute demonstration).

  GET  /            the chat page
  GET  /health      {"status": "ok", ...}         — used by faculty scripts
  POST /api/ask     {"question": "..."} -> response (docs/RESPONSE_CONTRACT.md)

Faculty run the holdout questions through /api/ask, so keep it working.
"""
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

PAGE = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PolicyDesk</title><style>
body{font-family:system-ui,Segoe UI,Arial,sans-serif;max-width:760px;margin:40px auto;padding:0 16px;color:#222}
h1{color:#1F4E5F;margin-bottom:4px}p.sub{color:#666;margin-top:0}
form{display:flex;gap:8px}input{flex:1;padding:10px;font-size:16px;border:1px solid #bbb;border-radius:6px}
button{padding:10px 18px;font-size:16px;background:#1F4E5F;color:#fff;border:0;border-radius:6px;cursor:pointer}
.card{border:1px solid #DCE8EC;border-radius:8px;padding:14px 16px;margin-top:18px}
.badge{display:inline-block;font-size:12px;padding:2px 8px;border-radius:10px;background:#EFF4F6;color:#1F4E5F;margin-right:8px}
.cite{font-size:13px;color:#555;border-left:3px solid #DCE8EC;padding-left:10px;margin-top:8px}.meta{font-size:12px;color:#888;margin-top:10px}
</style></head><body><h1>PolicyDesk</h1><p class="sub">Meridian Group policy assistant</p>
<form id="f"><input id="q" placeholder="Ask about a policy, e.g. How many casual leaves do I get?" autofocus><button>Ask</button></form>
<div id="out"></div><script>
const esc=s=>(s||'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
document.getElementById('f').onsubmit=async e=>{e.preventDefault();const q=document.getElementById('q').value.trim();if(!q)return;
const out=document.getElementById('out');out.insertAdjacentHTML('afterbegin','<div class="card" id="w">Thinking…</div>');
try{const r=await fetch('/api/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q})});
const d=await r.json();document.getElementById('w').remove();
if(d.error){out.insertAdjacentHTML('afterbegin',`<div class="card">Error: ${esc(d.error)}</div>`);return;}
const cites=(d.citations||[]).map(c=>`<div class="cite"><b>${esc(c.document)}</b> — ${esc(c.section)}<br>${esc((c.passage||'').slice(0,300))}</div>`).join('');
out.insertAdjacentHTML('afterbegin',`<div class="card"><div><span class="badge">${esc(d.status)}</span><b>${esc(q)}</b></div><p>${esc(d.answer)}</p>${cites}<div class="meta">${d.query_id} · ₹${(d.cost_rs||0).toFixed(4)} · ${d.latency_ms} ms</div></div>`);
}catch(err){document.getElementById('w').textContent='Error: '+err;}};
</script></body></html>"""


class Ask(BaseModel):
    question: str


def make_app(desk):
    app = FastAPI(title="PolicyDesk")

    @app.get("/", response_class=HTMLResponse)
    def page():
        return PAGE

    @app.get("/health")
    def health():
        m = desk.index.meta
        return {"status": "ok", "documents": m.get("documents"), "chunks": m.get("chunks"), "embedder": m.get("embedder"),
                "vector_store": m.get("vector_store"), "llm": desk.cfg["llm"]["backend"], "model": desk.cfg["llm"]["model"]}

    @app.post("/api/ask")
    def ask(body: Ask):
        q = body.question.strip()
        if not q:
            return JSONResponse({"error": "question is required"}, status_code=400)
        try:
            return desk.answer(q).to_dict()
        except Exception as e:  # report, do not crash the server
            return JSONResponse({"error": f"{type(e).__name__}: {e}"}, status_code=500)

    return app


def serve(desk, host, port):
    import uvicorn
    print(f"PolicyDesk is running at http://{host}:{port}   (press Ctrl+C to stop)")
    # One worker: the cost log and query ids are written by a single process.
    uvicorn.run(make_app(desk), host=host, port=port, workers=1, log_level="warning")
