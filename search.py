#!/usr/bin/env python3
"""Search the index by cosine similarity.  Usage: search.py "your question" [-k 5] [--full]"""
import argparse, os
import common


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="*")
    ap.add_argument("--index", default=os.environ.get("INDEX_DIR", "index"))
    ap.add_argument("-k", type=int, default=5)
    ap.add_argument("--full", action="store_true", help="also print the answer text")
    a = ap.parse_args()

    q = " ".join(a.query) or "how do I detect lateral movement in a network?"
    vecs_n, metas = common.load_index(a.index)
    for h in common.topk(common.embed_one(q), vecs_n, metas, a.k):
        print(f"[{h['score']:.3f}] {h['q']}")
        if a.full:
            print("   " + h["a"][:500].replace("\n", " "))


if __name__ == "__main__":
    main()
