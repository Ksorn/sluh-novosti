"""Upozorenje kad izvor prestane raditi.

Čita data/izvori-stanje.json (piše ga build.py) i na GitHubu:
- otvori zapis (issue) "Izvor ne radi: ..." kad izvor ne radi DAYS dana zaredom,
- zatvori ga sam kad izvor opet proradi.
GitHub o novom zapisu šalje e-mail svima koji prate repozitorij (Watch).
Pokreće ga GitHub Actions (update.yml), uz GITHUB_TOKEN i GITHUB_REPOSITORY.
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

DAYS = 3
LABEL = "izvor-ne-radi"
HEALTH = Path(__file__).resolve().parent / "data" / "izvori-stanje.json"
API = "https://api.github.com/repos/" + os.environ.get("GITHUB_REPOSITORY", "")
TOKEN = os.environ.get("GITHUB_TOKEN", "")


def gh(method: str, path: str, body=None):
    req = urllib.request.Request(API + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"null")


def marker(sid: str) -> str:
    return f"<!-- izvor:{sid} -->"


def main() -> int:
    if not TOKEN or not os.environ.get("GITHUB_REPOSITORY"):
        print("Nema GITHUB_TOKEN / GITHUB_REPOSITORY - preskačem.")
        return 0
    health = json.loads(HEALTH.read_text(encoding="utf-8")) if HEALTH.exists() else {}
    now = datetime.now(timezone.utc)
    try:
        gh("POST", "/labels", {"name": LABEL, "color": "d93f0b", "description": "Izvor vijesti ne radi"})
    except Exception:
        pass  # oznaka već postoji
    open_issues = gh("GET", f"/issues?state=open&labels={LABEL}&per_page=100") or []
    by_source = {}  # id izvora -> otvoreni zapis (id je skriven u tekstu zapisa)
    for iss in open_issues:
        m = re.search(r"<!-- izvor:(\S+) -->", iss.get("body") or "")
        if m:
            by_source[m.group(1)] = iss

    # izvor opet radi -> zatvori zapis
    for sid, iss in by_source.items():
        if sid not in health:
            gh("POST", f"/issues/{iss['number']}/comments", {"body": "Izvor opet radi, zapis se zatvara sam."})
            gh("PATCH", f"/issues/{iss['number']}", {"state": "closed", "state_reason": "completed"})
            print(f"Zatvoren #{iss['number']} ({sid}) - izvor opet radi.")

    # izvor ne radi DAYS dana -> otvori zapis
    for sid, h in sorted(health.items()):
        since = datetime.fromisoformat(h["fail_since"])
        if sid in by_source or now - since < timedelta(days=DAYS):
            continue
        body = (f"{marker(sid)}\n"
                f"Izvor **{h['name']}** ({h['site']}) ne radi od {since:%d. %m. %Y.} (više od {DAYS} dana), "
                f"pa s njega ne stižu nove vijesti.\n\n"
                f"**Greška:** `{h['error']}`\n\n"
                "Što napraviti:\n"
                "- Otvorite stranicu izvora. Ako je samo privremeno nedostupna, ne treba ništa - zapis se zatvori sam kad izvor proradi.\n"
                "- Ako je stranica premještena ili ugašena, javite to Claudeu: izvor se može popraviti (nova adresa) "
                "ili isključiti u `sources.json` (`\"enabled\": false`).\n")
        iss = gh("POST", "/issues", {"title": f"Izvor ne radi: {h['name']}", "body": body, "labels": [LABEL]})
        print(f"Otvoren #{iss['number']} ({sid}).")
    print(f"Izvora koji ne rade: {len(health)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
