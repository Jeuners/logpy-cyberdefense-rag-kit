#!/usr/bin/env python3
"""Build a license-clean security Q&A dataset from open sources.

Sources (all redistributable):
  - CISA Known Exploited Vulnerabilities catalog  -> U.S. government work, public domain
  - MITRE ATT&CK (Enterprise)                     -> free to use with attribution (ATT&CK Terms of Use)

Downloads are expected under data/raw/ (see the fetch commands in DATASET.md).
Output: data/security_qa.jsonl  with {"q","a","source"} per line.

Run:  python3 -I build_open_dataset.py
"""
import json, re, pathlib

RAW = pathlib.Path("data/raw")
OUT = pathlib.Path("data/security_qa.jsonl")

_CITE = re.compile(r"\(Citation:[^)]*\)")
_MDLINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def clean(text: str, cap: int = 750) -> str:
    t = _MDLINK.sub(r"\1", text or "")
    t = _CITE.sub("", t)
    t = _TAG.sub("", t)
    t = _WS.sub(" ", t).strip()
    if len(t) > cap:
        t = t[:cap].rsplit(". ", 1)[0].rstrip(".") + "."
    return t


def kev_rows():
    data = json.loads((RAW / "kev.json").read_text())
    for v in data.get("vulnerabilities", []):
        cve = v.get("cveID", "")
        name = v.get("vulnerabilityName", "")
        ransom = " It has also been used in ransomware campaigns." if v.get("knownRansomwareCampaignUse") == "Known" else ""
        a = (f"{cve} affects {v.get('vendorProject','')} {v.get('product','')}. "
             f"{v.get('shortDescription','').strip()} "
             f"CISA added it to the Known Exploited Vulnerabilities (KEV) catalog on {v.get('dateAdded','')}.{ransom} "
             f"Recommended action: {v.get('requiredAction','').strip()}")
        yield {
            "q": f"What is {cve} ({name}), and why is it on CISA's Known Exploited Vulnerabilities catalog?",
            "a": _WS.sub(" ", a).strip(),
            "source": "CISA Known Exploited Vulnerabilities Catalog (U.S. CISA, public domain)",
        }


def attack_rows():
    data = json.loads((RAW / "attack.json").read_text())
    for o in data.get("objects", []):
        if o.get("type") != "attack-pattern" or o.get("revoked") or o.get("x_mitre_deprecated"):
            continue
        ext = next((r for r in o.get("external_references", []) if r.get("source_name") == "mitre-attack"), None)
        if not ext:
            continue
        tid = ext.get("external_id", "")
        name = o.get("name", "")
        tactics = ", ".join(p["phase_name"].replace("-", " ")
                            for p in o.get("kill_chain_phases", []) if p.get("kill_chain_name") == "mitre-attack")
        src = f"MITRE ATT&CK {tid} (© The MITRE Corporation; used under the ATT&CK Terms of Use, attribution required)"
        desc = clean(o.get("description", ""))
        if desc:
            tac = f" ATT&CK tactic(s): {tactics}." if tactics else ""
            yield {"q": f'What is the MITRE ATT&CK technique {tid} "{name}"?',
                   "a": f"{desc}{tac}", "source": src}
        det = clean(o.get("x_mitre_detection", ""))
        if det and len(det) > 40:
            yield {"q": f"How can defenders detect MITRE ATT&CK {tid} ({name})?",
                   "a": det, "source": src}


def main():
    rows = list(kev_rows()) + list(attack_rows())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    kev = sum(1 for r in rows if r["source"].startswith("CISA"))
    att = len(rows) - kev
    print(f"wrote {OUT}: {len(rows)} Q&A  (CISA KEV: {kev}, MITRE ATT&CK: {att})")


if __name__ == "__main__":
    main()
