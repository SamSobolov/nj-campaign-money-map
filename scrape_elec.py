"""Find and download ELEC reports for one scope of the map.

Usage:
  python3 scrape_elec.py county 2026              # index filings and list what is missing locally
  python3 scrape_elec.py county 2026 --download   # also download the missing reports

Only the latest amendment of each committee's report per period is wanted. Files are named by ELEC
document number, the same as before, so anything already in the folder is never fetched again.
"""
import argparse, json, os, re
from fnmatch import fnmatch
from datetime import datetime

import elec_client as elec

# To add a scope: office codes come from the search page's dropdowns, forms from the filing lists.
SCOPES = {
    "county": {"offices": ["N", "O"], "pac": True, "forms": ["R-3"], "dir": "reports/county", "expect": 42},
    # election year is the primary/general the account was opened for; its filings can span several years
    "legislative": {"offices": ["1", "2", "E"], "pac": False, "forms": ["RQ-*"], "dir": "reports/legislative",
                    "location": "LEGISLATIVE DISTRICT"},
    # Older accounts of people who now have a 2027 one. After the 20-day post-election report (period 3)
    # an account that still holds money files quarterlies as R-1 periods 4, 5, 6...
    # Run as: python3 scrape_elec.py carryover 2025
    "carryover": {"offices": ["1", "2", "E"], "pac": False, "forms": ["R-1", "RQ-2026"], "dir": "reports/legislative",
                  "location": "LEGISLATIVE DISTRICT", "people": "data/elec_index_legislative_2027.json", "min_period": 4},
}
SPELLINGS = {"MYHRE": "MHYRE"}      # ELEC spells this surname both ways


def person_key(e):
    """Surname, first two letters of the first name, party, district: enough to match one person across years."""
    name, loc = e.get("name") or e["ENTITYNAME"], e.get("location") or e["LOCATION"]
    last, _, first = name.partition(",")
    last = re.sub(r"[^A-Z]", "", last.upper())
    return SPELLINGS.get(last, last), first.strip()[:2].upper(), (e.get("party") or e["PARTY"])[0], int(re.match(r"\s*(\d+)", loc).group(1))


def index(scope, year, filings=elec.filings):
    s, rows = SCOPES[scope], []
    entities = [e for o in s["offices"] for e in elec.search_entities(o, year, s["pac"])
                if s.get("location", "") in (e["LOCATION"] or "")]
    if s.get("people"):
        current = {person_key(e) for e in json.load(open(s["people"]))["entities"] if "JOINT" not in e["office"]}
        entities = [e for e in entities if "JOINT" in e["OFFICE"] or person_key(e) in current]
    if s.get("expect") and len(entities) != s["expect"]:
        print(f"WARNING: expected {s['expect']} committees, found {len(entities)}")
    for e in entities:
        docs = [d for d in filings(e["ENTITY_S"]) if d.get("DOCID") and d.get("PUBLIC_ACCESS") == 1]
        latest = {}
        for d in docs:
            if any(fnmatch(d["FormName"], f) for f in s["forms"]) and (d["FormName"] != "R-1" or d["PERIOD"] >= s.get("min_period", 0)):
                k = (d["FormName"], d["PERIOD"])
                if k not in latest or (d["AMEND_NO"], d["DOCID"]) > (latest[k]["AMEND_NO"], latest[k]["DOCID"]):
                    latest[k] = d
        rows.append({"entityId": str(e["ENTITY_S"]), "name": e["ENTITYNAME"], "location": e["LOCATION"],
                     "party": e["PARTY"], "office": e["OFFICE"], "electionType": e["ELECTIONTYPE"],
                     "allForms": sorted({d["FormName"] for d in docs}),
                     "reports": [{"form": d["FormName"], "period": d["PERIOD"], "amendment": d["AMEND_NO"],
                                  "received": d["DATE_RECEIVED"][:10], "docId": str(d["DOCID"])}
                                 for _, d in sorted(latest.items())]})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scope", choices=SCOPES)
    ap.add_argument("year", type=int)
    ap.add_argument("--download", action="store_true")
    a = ap.parse_args()
    folder = SCOPES[a.scope]["dir"]
    os.makedirs(folder, exist_ok=True)
    rows = index(a.scope, a.year)
    with open(f"data/elec_index_{a.scope}_{a.year}.json", "w") as f:
        json.dump({"generated": datetime.now().isoformat(timespec="seconds"), "entities": rows}, f, indent=1)

    want = [(r, d) for r in rows for d in r["reports"]]
    missing = [(r, d) for r, d in want if not os.path.exists(f"{folder}/{d['docId']}.pdf")]
    periods = sorted({(d["form"], d["period"]) for _, d in want})
    print(f"{len(rows)} committees, {len(want)} current reports, {len(want) - len(missing)} already here, {len(missing)} missing")
    for p in periods:
        none = [f"{r['location']} {r['party'][:3]}" for r in rows if p not in [(d["form"], d["period"]) for d in r["reports"]]]
        print(f"  {p[0]} period {p[1]}: {len(rows) - len(none)} filed" + (f"; none from: {', '.join(none)}" if len(none) < 10 else ""))
    failed = []
    for r, d in missing:
        label = f"{d['docId']} {r['location']} {r['party'][:3]} {d['form']} P{d['period']} am{d['amendment']} ({d['received']})"
        if not a.download:
            print("  missing", label); continue
        try:
            print("  saved  ", label, elec.download(d["docId"], f"{folder}/{d['docId']}.pdf"), "bytes")
        except elec.Blocked:
            raise
        except Exception as e:
            failed.append(label); print("  FAILED ", label, e)
    if failed:
        raise SystemExit(f"{len(failed)} downloads failed")


if __name__ == "__main__":
    main()
