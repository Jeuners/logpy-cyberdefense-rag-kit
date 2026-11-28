#!/usr/bin/env python3
"""Tiny local HTTP search service over the index.

Endpoints:
  GET  /health            -> {"status":"ok","entries":N}
  POST /search            -> JSON body {"query","k","full"}  (Content-Type: application/json)
  POST /search_text       -> plain-text body = query
Binds to 127.0.0.1 by default. Output is hardened unless RAG_HARDEN=0.
k is clamped to 1..50. Host must be localhost/127.0.0.1 (or the bind address).
"""
import json
import math
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import common
import harden

INDEX = os.environ.get("INDEX_DIR", "index")
BIND = os.environ.get("RAG_BIND", "127.0.0.1")
try:
    PORT = int(os.environ.get("RAG_PORT", "8799"))
except ValueError:
    sys.exit(f"RAG_PORT must be an integer, got {os.environ.get('RAG_PORT')!r}")
HARDEN = os.environ.get("RAG_HARDEN", "1") != "0"
MAX_BODY = 1_000_000
K_DEFAULT = 5
K_MIN, K_MAX = 1, 50
try:
    REQUEST_TIMEOUT = int(os.environ.get("RAG_REQUEST_TIMEOUT", "10"))
except ValueError:
    REQUEST_TIMEOUT = 10

print("loading index ...", flush=True)
VECS_N, METAS, INFO = common.load_index(INDEX)
USE_PREFIX = common.nomic_prefix_enabled(INFO)
print(f"loaded {VECS_N.shape}", flush=True)


def do_search(query, k=K_DEFAULT, full=False):
    k = max(K_MIN, min(K_MAX, k))
    out = []
    qvec = common.embed_one(query, query=True, use_prefix=USE_PREFIX)
    for h in common.topk(qvec, VECS_N, METAS, k):
        q, a = h["q"], h["a"]
        if HARDEN:
            cap = None if full else harden.SHORT_CHARS
            q = harden.harden(q, max_chars=cap)
            a = harden.harden(a, max_chars=cap)
        elif not full:
            q, a = q[:harden.SHORT_CHARS], a[:harden.SHORT_CHARS]
        out.append({"score": h["score"], "q": q, "a": a})
    return out


def _allowed_hosts():
    hosts = {"127.0.0.1", "localhost", "::1", "[::1]"}
    if BIND not in ("0.0.0.0", "::", ""):  # nosec B104
        hosts.add(BIND)
    out = set()
    for h in hosts:
        hl = h.lower()
        out.add(hl)
        out.add(f"{hl}:{PORT}")
    return out


ALLOWED_HOSTS = _allowed_hosts()


def parse_k(raw):
    """Return (k, ok). ok is False when the value cannot be parsed."""
    if isinstance(raw, bool) or raw is None:
        return None, False
    try:
        if isinstance(raw, float):
            if math.isnan(raw) or math.isinf(raw):
                return None, False
            if raw != int(raw):
                return None, False
            k = int(raw)
        else:
            k = int(raw)
    except (TypeError, ValueError, OverflowError):
        return None, False
    return max(K_MIN, min(K_MAX, k)), True


class Handler(BaseHTTPRequestHandler):
    timeout = REQUEST_TIMEOUT
    protocol_version = "HTTP/1.0"

    def _send(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        try:
            self.send_response(code)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        except (BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
            pass

    def _path(self):
        return (self.path or "/").split("?", 1)[0]

    def _check_host(self):
        host = (self.headers.get("Host") or "").strip().lower()
        if not host:
            # HTTP/1.0 clients may omit Host. Browsers always send one,
            # which is what a DNS-rebinding attack would do.
            return True
        if host in ALLOWED_HOSTS:
            return True
        self._send(403, {"error": "forbidden host"})
        return False

    def _content_length(self):
        raw = self.headers.get("Content-Length")
        if raw is None or raw.strip() == "":
            return 0
        raw = raw.strip()
        if not raw.isdigit():
            return None
        return int(raw)

    def _content_type(self):
        return (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()

    def do_GET(self):
        if not self._check_host():
            return
        if self._path() == "/health":
            self._send(200, {"status": "ok", "entries": len(METAS)})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._check_host():
            return
        path = self._path()
        n = self._content_length()
        if n is None:
            self._send(400, {"error": "invalid content-length"})
            return
        if n > 1_000_000:
            self._send(413, {"error": "body too large"})
            return
        try:
            body = self.rfile.read(n).decode("utf-8", "replace")
        except (TimeoutError, ConnectionError, OSError):
            self._send(408, {"error": "request timeout"})
            return

        if path == "/search_text":
            q = body.strip()
            if not q:
                self._send(400, {"error": "empty query"})
                return
            self._run_search(q)
            return

        if path != "/search":
            self._send(404, {"error": "not found"})
            return

        if self._content_type() != "application/json":
            self._send(415, {"error": "content-type must be application/json"})
            return
        try:
            d = json.loads(body) if body else {}
        except json.JSONDecodeError:
            self._send(400, {"error": "invalid json"})
            return
        if not isinstance(d, dict):
            self._send(400, {"error": "invalid json"})
            return
        q = d.get("query", "")
        if not isinstance(q, str):
            self._send(400, {"error": "invalid query"})
            return
        q = q.strip()
        if not q:
            self._send(400, {"error": "empty query"})
            return
        if "k" in d:
            k, ok = parse_k(d["k"])
            if not ok:
                self._send(400, {"error": "invalid k"})
                return
        else:
            k = K_DEFAULT
        self._run_search(q, k, bool(d.get("full")))

    def _run_search(self, q, k=K_DEFAULT, full=False):
        try:
            self._send(200, {"results": do_search(q, k, full)})
        except Exception:  # noqa: BLE001 — last-resort; details stay in the server log
            traceback.print_exc()
            self._send(503, {"error": "search failed"})

    def log_message(self, *a):
        pass


class Server(ThreadingHTTPServer):
    allow_reuse_address = True
    request_queue_size = 32
    timeout = REQUEST_TIMEOUT

    def handle_error(self, request, client_address):
        typ = sys.exc_info()[0]
        if typ in (TimeoutError, ConnectionResetError, BrokenPipeError, OSError):
            return
        super().handle_error(request, client_address)


if __name__ == "__main__":
    if BIND in ("0.0.0.0", "::"):  # nosec B104
        print(
            f"warning: RAG_BIND={BIND} exposes the service on all interfaces; "
            "prefer 127.0.0.1 unless you have a firewall in front",
            file=sys.stderr,
            flush=True,
        )
    print(f"serving on http://{BIND}:{PORT}  (harden={HARDEN})", flush=True)
    Server((BIND, PORT), Handler).serve_forever()
