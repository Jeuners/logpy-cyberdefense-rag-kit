#!/usr/bin/env python3
"""Search the index by cosine similarity.  Usage: search.py "your question" [-k 5] [--full]"""
import argparse
import os
import sys

import common
import harden


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="*")
    ap.add_argument("--index", default=os.environ.get("INDEX_DIR", "index"))
    ap.add_argument("-k", type=int, default=5)
    ap.add_argument("--full", action="store_true",
                    help="also print the hardened question and answer text")
    ap.add_argument("--raw", action="store_true",
                    help="with --full, print the unhardened answer (not recommended)")
    a = ap.parse_args()

    k = max(1, min(50, a.k))
    q = " ".join(a.query) or "how do I detect lateral movement in a network?"
    try:
        vecs_n, metas, info = common.load_index(a.index)
    except (OSError, ValueError) as e:
        sys.exit(f"failed to load index: {e}")
    use_prefix = common.nomic_prefix_enabled(info)
    hits = common.topk(
        common.embed_one(q, query=True, use_prefix=use_prefix), vecs_n, metas, k,
    )
    for h in hits:
        title = harden.strip_injection(h["q"]).replace("\n", " ")
        if len(title) > 200:
            title = title[:200].rsplit(" ", 1)[0] + " …"
        print(f"[{h['score']:.3f}] {title}")
        if a.full:
            if a.raw:
                print("   " + h["a"][:500].replace("\n", " "))
            else:
                print(harden.harden(h["q"], max_chars=None))
                print(harden.harden(h["a"], max_chars=None))


if __name__ == "__main__":
    main()
