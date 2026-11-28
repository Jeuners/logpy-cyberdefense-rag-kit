#!/usr/bin/env python3
"""Tiny local HTTP search service over the index.

Endpoints:
  GET  /health            -> {"status":"ok","entries":N}
  POST /search            -> JSON body {"query","k","full"}
  POST /search_text       -> plain-text body = query
Binds to 127.0.0.1 by default. Output is hardened unless RAG_HARDEN=0.
"""
import json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import common, harden

INDEX = os.environ.get("INDEX_DIR", "index")
BIND = os.environ.get("RAG_BIND", "127.0.0.1")
PORT = int(os.environ.get("RAG_PORT", "8799"))
HARDEN = os.environ.get("RAG_HARDEN", "1") != "0"

print("loading index ...", flush=True)
VECS_N, METAS = common.load_index(INDEX)
print(f"loaded {VECS_N.shape}", flush=True)


def do_search(query, k=5, full=False):
    out = []
    for h in common.topk(common.embed_one(query), VECS_N, METAS, k):
        a = h["a"]
        if HARDEN:
            a = harden.harden(a)
        elif not full:
            a = a[:harden.SHORT_CHARS]
        out.append({"score": h["score"], "q": h["q"], "a": a})
    return out


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/health"):
            self._send(200, {"status": "ok", "entries": len(METAS)})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        n = int(self.headers.get("content-length", 0))
        body = self.rfile.read(n).decode("utf-8", "replace")
        if self.path.startswith("/search_text"):
            self._send(200, {"results": do_search(body.strip())})
        elif self.path.startswith("/search"):
            try:
                d = json.loads(body)
            except Exception:
                d = {"query": body}
            self._send(200, {"results": do_search(d.get("query", ""), int(d.get("k", 5)), bool(d.get("full")))})
        else:
            self._send(404, {"error": "not found"})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"serving on http://{BIND}:{PORT}  (harden={HARDEN})", flush=True)
    ThreadingHTTPServer((BIND, PORT), Handler).serve_forever()
