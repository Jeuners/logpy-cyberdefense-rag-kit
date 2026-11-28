# data/security_qa.jsonl — open security Q&A dataset

**2,514 question/answer pairs** built *only* from redistributable open sources, so this
dataset ships with the kit and you can share it. Every row carries a `source` field.

## Sources & licenses

- **CISA Known Exploited Vulnerabilities (KEV) catalog** — a work of the U.S. Government,
  **public domain**. 1,808 entries, one Q&A per catalogued CVE (what it is, why it's
  actively exploited, the required action).
  <https://www.cisa.gov/known-exploited-vulnerabilities-catalog>
- **MITRE ATT&CK (Enterprise)** — © The MITRE Corporation, **free to use and redistribute
  with attribution** under the ATT&CK Terms of Use. 706 technique Q&A.
  <https://attack.mitre.org/> · Terms: <https://attack.mitre.org/resources/legal-and-branding/terms-of-use/>

Deliberately **excluded** to keep this dataset permissively licensed: OWASP (CC-BY-SA,
share-alike would be contagious), ISO 27001 / PCI DSS and other copyrighted standards,
and vendor documentation (e.g. AWS manuals).

## Rebuild / refresh (re-pull the latest sources)

```bash
mkdir -p data/raw
curl -sL -o data/raw/kev.json    https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json
curl -sL -o data/raw/attack.json https://raw.githubusercontent.com/mitre-attack/attack-stix-data/master/enterprise-attack/enterprise-attack.json
python3 -I build_open_dataset.py
```

## Attribution notice

> This product uses the MITRE ATT&CK® knowledge base. ATT&CK® is a registered trademark
> of The MITRE Corporation. CISA KEV data is a public-domain work of the U.S. Government.
