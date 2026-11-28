#!/usr/bin/env python3
"""Build a local embedding index from a JSONL Q&A dataset.

Input: one JSON object per line, {"q": "...", "a": "..."}.
Output: <out>/vectors.npy + <out>/meta.jsonl + <out>/info.json.
Nothing is executed from the data.
"""
import argparse
import json
import os
import pathlib
import sys
from datetime import UTC, datetime

import numpy as np

import common


def load_rows(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError as e:
                sys.exit(f"{path}:{lineno}: invalid JSON: {e}")
            if not isinstance(r, dict):
                sys.exit(f"{path}:{lineno}: expected a JSON object with string 'q' and 'a'")
            q, a = r.get("q"), r.get("a")
            if not isinstance(q, str) or not isinstance(a, str):
                sys.exit(f"{path}:{lineno}: 'q' and 'a' must be strings")
            if not q.strip() and not a.strip():
                sys.exit(f"{path}:{lineno}: 'q' and 'a' are empty")
            rows.append({"q": q, "a": a})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="JSONL file with {q,a} per line")
    ap.add_argument("--out", default=os.environ.get("INDEX_DIR", "index"))
    ap.add_argument("--batch", type=int, default=50)
    a = ap.parse_args()

    rows = load_rows(a.input)
    if not rows:
        sys.exit(f"{a.input}: no rows to index")
    use_prefix = common.nomic_prefix_enabled(building=True)
    texts = [f"Q: {r['q']}\nA: {r['a']}".strip() for r in rows]
    print(
        f"{len(rows)} rows, embedding with {common.EMBED_MODEL} via {common.OLLAMA_URL}"
        f"{' (nomic search_document prefix)' if use_prefix else ''} ...",
        flush=True,
    )

    vecs = []
    for i in range(0, len(texts), a.batch):
        batch = texts[i:i + a.batch]
        part = common.embed(batch, query=False, use_prefix=use_prefix)
        if len(part) != len(batch):
            sys.exit(f"Ollama returned {len(part)} embeddings for {len(batch)} inputs")
        vecs.extend(part)
        print(f"  {min(i + a.batch, len(texts))}/{len(texts)}", flush=True)

    if len(vecs) != len(rows):
        sys.exit(f"Ollama returned {len(vecs)} embeddings for {len(rows)} inputs")

    arr = np.array(vecs, dtype=np.float32)
    if arr.ndim != 2 or arr.shape[0] != len(rows):
        sys.exit(f"unexpected embedding array shape {arr.shape}")
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / "vectors.npy", arr)
    with (out / "meta.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({"q": r["q"], "a": r["a"]}, ensure_ascii=False) + "\n")
    info = {
        "embed_model": common.EMBED_MODEL,
        "dim": int(arr.shape[1]),
        "rows": int(arr.shape[0]),
        "nomic_prefix": bool(use_prefix),
        "created": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (out / "info.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}/vectors.npy {arr.shape} + meta.jsonl + info.json")


if __name__ == "__main__":
    main()
