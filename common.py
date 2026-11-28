"""Shared helpers: config, Ollama embeddings, index load, cosine top-k."""
import json, os, pathlib, urllib.request
import numpy as np


def load_env(path=".env"):
    p = pathlib.Path(path)
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


load_env()
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "nomic-embed-text")


def embed(texts, timeout=120):
    """Embed a list of strings via Ollama. Returns list[list[float]]."""
    body = json.dumps({"model": EMBED_MODEL, "input": texts}).encode()
    req = urllib.request.Request(OLLAMA_URL.rstrip("/") + "/api/embed", data=body,
                                 headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["embeddings"]


def embed_one(text):
    return np.array(embed([text])[0], dtype=np.float32)


def load_index(index_dir):
    d = pathlib.Path(index_dir)
    vecs = np.load(d / "vectors.npy")
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    vecs_n = vecs / np.clip(norms, 1e-9, None)
    metas = [json.loads(l) for l in (d / "meta.jsonl").open(encoding="utf-8")]
    return vecs_n, metas


def topk(qvec, vecs_n, metas, k=5):
    q = qvec / max(np.linalg.norm(qvec), 1e-9)
    sims = vecs_n @ q
    idx = np.argsort(-sims)[:k]
    return [{"score": float(sims[i]), **metas[i]} for i in idx]
