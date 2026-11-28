# logpy-cyberdefense-rag-kit

Turn any JSONL **Q&A dataset into a local semantic-search tool.** Embeddings run
on your own machine via [Ollama](https://ollama.com) (`nomic-embed-text`) — no data
leaves your computer. Includes a **prompt-injection hardening layer** for when an
LLM agent consumes the results.

This kit ships a **ready-to-use open security dataset** — 2,514 Q&A built *only* from
public-domain / attribution-licensed sources (**CISA KEV** + **MITRE ATT&CK**) — plus
the code (MIT). Clone it and it works. Bring a bigger corpus when you want more.
See [`DATASET.md`](DATASET.md) for sources and licenses.

## Quickstart

```bash
ollama pull nomic-embed-text            # one-time: the embedding model
pip install -r requirements.txt         # just numpy
cp config.example.env .env              # optional: paths + ollama endpoint

python build_index.py --input data/security_qa.jsonl --out index   # ships ready to use
python search.py "scheduled task persistence on windows" --full
python rag_server.py                    # http://127.0.0.1:8799
```

Query the service (`/search` requires `Content-Type: application/json`):

```bash
curl -s localhost:8799/health
curl -s localhost:8799/search -H 'Content-Type: application/json' \
  -d '{"query":"weak TLS ciphers","k":3}'
curl -s localhost:8799/search_text -d 'prompt injection in RAG'
```

`k` is clamped to **1..50**. The server only accepts `Host: 127.0.0.1`,
`localhost`, or the configured bind address (with or without the port). Binding
to `0.0.0.0` prints a warning; prefer `127.0.0.1`.

## Why it fits on your laptop (the trick)

You don't embed a giant corpus — you **distil** it. A 60+ GB security dataset is
mostly code, tarballs and raw dumps; the useful part is a few tens of thousands of
**curated question/answer pairs** (~400 MB of text). Only those get embedded, into a
~286 MB index. The result: instant local search, answers that come straight from the
curated text (no generation, **no hallucination**), and a tiny embedding model is all
you need — no big LLM, no cloud, nothing leaves your machine.

So: point `--input` at a **curated Q&A JSONL**, never at a raw corpus.

```
60+ GB raw dataset  →  ~53k curated {q,a} pairs (~400 MB)  →  ~286 MB local index
```

## Dataset format

One JSON object per line, both fields must be strings:

```json
{"q": "question text", "a": "answer text"}
```

`build_index.py` rejects invalid or non-object lines, embeds `Q: … / A: …` per
row, and writes `index/vectors.npy` (float32), `index/meta.jsonl`, and
`index/info.json` (embedding model, dimension, row count, whether nomic prefixes
were used). On load, vector and meta lengths must match. Indexes and data are
git-ignored by default.

For `nomic-embed-text`, new indexes prefix documents with `search_document: `
and queries with `search_query: ` (recommended by the model card). The flag is
stored in `info.json`, so old indexes built without prefixes stay consistent.
Override with `RAG_NOMIC_PREFIX=0` or `1`.

## Hardening (why it matters)

Retrieved text is **untrusted input**. A poisoned corpus can carry sentences that
hijack an LLM agent (indirect prompt injection). `harden.py` — on by default in the
server, and in `search.py --full` — strips instruction-like sentences and HTML
comments, caps length (including a hard cap *before* any regex), hardens both
`q` and `a`, and frames output as reference material with a **random per-response
marker**. Set `RAG_HARDEN=0` to disable (not recommended for agent use). Pass
`search.py --full --raw` only if you really want the unfiltered text.

**This filter is not a security boundary.** It is a best-effort denylist of
common injection phrasings and is trivially bypassed by rephrasing, other
languages, encodings, or typography. Treat it as defence-in-depth, never as a
guarantee that retrieved text is safe to feed an agent. Companion project:
[local-rag-injection-filter](https://github.com/Jeuners/local-rag-injection-filter).

## Configuration

All optional, via `.env` or environment. `.env` is loaded from the kit directory
first, then the current working directory. Matching quotes around values are
stripped.

| var | default | meaning |
|---|---|---|
| `OLLAMA_URL` | `http://127.0.0.1:11434` | Ollama endpoint (http/https only) |
| `EMBED_MODEL` | `nomic-embed-text` | embedding model |
| `INDEX_DIR` | `index` | where the index lives |
| `RAG_BIND` / `RAG_PORT` | `127.0.0.1` / `8799` | server bind |
| `RAG_SHORT_CHARS` | `450` | answer length cap |
| `RAG_HARDEN` | `1` | `0` returns raw answers |
| `RAG_REQUEST_TIMEOUT` | `10` | socket timeout in seconds |
| `RAG_HARDEN_MAX_INPUT` | `20000` | cap applied before harden regexes |
| `RAG_NOMIC_PREFIX` | `auto` | `auto` / `1` / `0` for nomic prefixes |

## Reproducing a cyber-defense index — and the license caveat

To build an index like the one this kit was extracted from, point `--input` at a
security Q&A dataset such as Hugging Face
[`Vyber07/cyber-security`](https://huggingface.co/datasets/Vyber07/cyber-security)
(tagged Apache-2.0, click-through gated).

**Read before redistributing anything you build:** that dataset *aggregates* many
third-party sources (MITRE, OWASP, but also ISO 27001, PCI DSS, SANS, PortSwigger,
HackTheBox/TryHackMe). Their own terms are **not** Apache-2.0 — an upstream license
tag does not clear embedded third-party copyright. Vendor documentation (e.g. AWS
manuals) is copyrighted and must **not** be redistributed. This kit therefore ships
the *tooling*, not the data: build your own index and verify your rights before
sharing it.

## License

MIT (this code). You are responsible for the licensing of any data you index.
