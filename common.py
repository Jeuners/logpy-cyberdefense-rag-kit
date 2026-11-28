"""Shared helpers: config, Ollama embeddings, index load, cosine top-k."""
import json
import os
import pathlib
import sys
import urllib.request
from urllib.parse import urlparse

import numpy as np


def load_env(path=".env"):
    """Load dotenv from the kit directory first, then CWD. Existing env wins.

    Strips matching quotes and unquoted inline comments (`#` after a space).
    """
    name = pathlib.Path(path)
    if name.is_absolute():
        candidates = [name]
    else:
        candidates = [
            pathlib.Path(__file__).resolve().parent / name,
            pathlib.Path.cwd() / name,
        ]
    seen = set()
    for p in candidates:
        try:
            p = p.resolve()
        except OSError:
            continue
        if p in seen or not p.is_file():
            continue
        seen.add(p)
        _apply_env_file(p)
        break


def _apply_env_file(p: pathlib.Path):
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        else:
            hash_pos = v.find(" #")
            if hash_pos >= 0:
                v = v[:hash_pos].rstrip()
        if k:
            os.environ.setdefault(k, v)


load_env()
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "nomic-embed-text")


def nomic_prefix_enabled(info=None, *, building=False):
    """Whether to prefix texts with nomic search_document:/search_query:.

    Auto: on for newly built nomic-embed-text indexes, off for old indexes
    that have no info.json (so query prefixes cannot diverge from documents).
    Override with RAG_NOMIC_PREFIX=0/1.
    """
    raw = os.environ.get("RAG_NOMIC_PREFIX", "auto").strip().lower()
    if raw in ("0", "false", "no", "off"):
        return False
    if raw in ("1", "true", "yes", "on"):
        return True
    if info is not None:
        if "nomic_prefix" in info:
            return bool(info["nomic_prefix"])
        return False
    if building:
        return EMBED_MODEL.startswith("nomic-embed-text")
    return False


def _check_ollama_url(url: str):
    u = urlparse(url)
    if u.scheme not in ("http", "https"):
        raise ValueError(f"OLLAMA_URL must be http(s), not {u.scheme!r}")


def embed(texts, timeout=120, *, query=False, use_prefix=False):
    """Embed a list of strings via Ollama. Returns list[list[float]]."""
    texts = list(texts)
    if use_prefix:
        p = "search_query: " if query else "search_document: "
        texts = [p + t for t in texts]
    url = OLLAMA_URL.rstrip("/") + "/api/embed"
    _check_ollama_url(url)
    body = json.dumps({"model": EMBED_MODEL, "input": texts}).encode()
    req = urllib.request.Request(
        url, data=body, headers={"content-type": "application/json"}, method="POST",
    )
    # Scheme is restricted to http/https above (bandit B310).
    with urllib.request.urlopen(req, timeout=timeout) as r:  # nosec B310
        embeddings = json.load(r)["embeddings"]
    if len(embeddings) != len(texts):
        raise ValueError(
            f"Ollama returned {len(embeddings)} embeddings for {len(texts)} inputs"
        )
    return embeddings


def embed_one(text, *, query=True, use_prefix=False):
    return np.array(embed([text], query=query, use_prefix=use_prefix)[0], dtype=np.float32)


def load_index(index_dir):
    d = pathlib.Path(index_dir)
    vecs = np.load(d / "vectors.npy")
    if vecs.ndim != 2:
        raise ValueError(
            f"{d / 'vectors.npy'} must be 2-D (n, dim), got shape {vecs.shape}"
        )
    metas = []
    meta_path = d / "meta.jsonl"
    with meta_path.open(encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"{meta_path}:{lineno}: invalid JSON: {e}") from e
            if (
                not isinstance(row, dict)
                or not isinstance(row.get("q"), str)
                or not isinstance(row.get("a"), str)
            ):
                raise ValueError(  # noqa: TRY004
                    f"{meta_path}:{lineno}: each line must be a JSON object "
                    "with string 'q' and 'a'"
                )
            metas.append({"q": row["q"], "a": row["a"]})
    if len(metas) != vecs.shape[0]:
        raise ValueError(
            f"index length mismatch: vectors.npy has {vecs.shape[0]} rows, "
            f"meta.jsonl has {len(metas)}"
        )
    info = {}
    info_path = d / "info.json"
    if info_path.is_file():
        info = json.loads(info_path.read_text(encoding="utf-8"))
        dim = info.get("dim")
        if dim is not None and int(dim) != vecs.shape[1]:
            raise ValueError(
                f"index dim mismatch: info.json dim={dim}, "
                f"vectors.npy dim={vecs.shape[1]}"
            )
        model = info.get("embed_model")
        if model and model != EMBED_MODEL:
            print(
                f"warning: index was built with embed_model={model!r}, "
                f"current EMBED_MODEL={EMBED_MODEL!r}",
                file=sys.stderr,
            )
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    vecs_n = vecs / np.clip(norms, 1e-9, None)
    return vecs_n, metas, info


def topk(qvec, vecs_n, metas, k=5):
    n = int(vecs_n.shape[0])
    if n == 0:
        return []
    try:
        k = int(k)
    except (TypeError, ValueError, OverflowError):
        k = 5
    k = max(1, min(50, k, n))
    q = qvec / max(np.linalg.norm(qvec), 1e-9)
    sims = vecs_n @ q
    idx = np.argsort(-sims)[:k]
    return [{"score": float(sims[i]), **metas[i]} for i in idx]
