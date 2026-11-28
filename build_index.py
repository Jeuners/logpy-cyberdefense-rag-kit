#!/usr/bin/env python3
"""Build a local embedding index from a JSONL Q&A dataset.

Input: one JSON object per line, {"q": "...", "a": "..."}.
Output: <out>/vectors.npy + <out>/meta.jsonl. Nothing is executed from the data.
"""
import argparse, json, os, pathlib
import numpy as np
import common


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="JSONL file with {q,a} per line")
    ap.add_argument("--out", default=os.environ.get("INDEX_DIR", "index"))
    ap.add_argument("--batch", type=int, default=50)
    a = ap.parse_args()

    rows = [json.loads(l) for l in open(a.input, encoding="utf-8") if l.strip()]
    texts = [f"Q: {r.get('q', '')}\nA: {r.get('a', '')}".strip() for r in rows]
    print(f"{len(rows)} rows, embedding with {common.EMBED_MODEL} via {common.OLLAMA_URL} ...", flush=True)

    vecs = []
    for i in range(0, len(texts), a.batch):
        vecs.extend(common.embed(texts[i:i + a.batch]))
        print(f"  {min(i + a.batch, len(texts))}/{len(texts)}", flush=True)

    arr = np.array(vecs, dtype=np.float32)
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    np.save(out / "vectors.npy", arr)
    with (out / "meta.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({"q": r.get("q", ""), "a": r.get("a", "")}, ensure_ascii=False) + "\n")
    print(f"wrote {out}/vectors.npy {arr.shape} + meta.jsonl")


if __name__ == "__main__":
    main()
