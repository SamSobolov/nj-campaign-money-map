"""Parse the scraped R-1 reports for one election cycle into data/legislative.json.

Usage: python3 parse_legislative.py 2027
Who each report belongs to comes from the scraper's index, not from the PDF. Reports already
parsed are reused, so a quarterly refresh only reads new documents (--fresh re-reads everything).
"""
import json, os, sys
from datetime import datetime
from multiprocessing import Pool

from parse_r3 import contributor_type, parse_report

FOLDER, OUT = "reports/legislative", "data/legislative.json"
CARRYOVER = "data/elec_index_carryover_{}.json"      # older accounts still filing (scrape_elec.py carryover)


def work(f):
    try:
        return f, parse_report(f"{FOLDER}/{f}"), None
    except Exception as e:
        return f, None, repr(e)


def main(year, fresh):
    index = json.load(open(f"data/elec_index_legislative_{year}.json"))["entities"]
    if os.path.exists(CARRYOVER.format(year - 2)):
        index += json.load(open(CARRYOVER.format(year - 2)))["entities"]
    owner = {f"{d['docId']}.pdf": (e, d) for e in index for d in e["reports"]}
    done = {}
    if os.path.exists(OUT) and not fresh:
        done = {r["file"]: r for r in json.load(open(OUT))["reports"] if r["file"] in owner}
    todo = [f for f in sorted(owner) if f not in done]
    absent = [f for f in todo if not os.path.exists(f"{FOLDER}/{f}")]
    with Pool(4) as pool:
        for f, r, err in pool.imap_unordered(work, [f for f in todo if f not in absent], chunksize=2):
            if err or not r:
                print("FAILED", f, owner[f][0]["name"], err or "not a quarterly report"); continue
            e, d = owner[f]
            # R-1 periods count reports since the election, so there only the PDF says which quarter it is
            if d["form"].startswith("RQ-") and (r["year"], r["quarter"]) != (int(d["form"][-4:]), d["period"]):
                print("PERIOD MISMATCH", f, e["name"], d["form"], d["period"], "PDF says", r["year"], r["quarter"], "- using ELEC's")
                r["year"], r["quarter"] = int(d["form"][-4:]), d["period"]
            r["entityId"] = e["entityId"]
            for c in r["contributions"]:
                c["type"] = contributor_type(c["name"], c["employer"], c["occupation"])
            done[f] = r
    reports = sorted(done.values(), key=lambda r: (r["entityId"], r["year"], r["quarter"]))
    json.dump({"generated": datetime.now().isoformat(timespec="seconds"), "year": year, "reports": reports}, open(OUT, "w"))
    print(f"{len(reports)} of {len(owner)} reports parsed; {len(absent)} not downloaded")


if __name__ == "__main__":
    main(int(sys.argv[1]), "--fresh" in sys.argv)
