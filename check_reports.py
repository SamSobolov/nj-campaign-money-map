"""Reconcile parsed reports against the totals printed in each PDF.

Usage: python3 check_reports.py data/legislative.json reports/legislative
Works for both R-3 and R-1. Prints every mismatch; nothing is adjusted.
"""
import json, os, re, sys
from collections import Counter
from multiprocessing import Pool
import pdfplumber

from parse_r3 import MANUAL

LINES = {1: [r"2\. Monetary Contributions \(In Excess"], 2: [r"4\. In-kind contributions, more than \$200 \(Schedule 2"],
         8: [r"1\. Operating Disbursement"], 9: [r"1a\. Other Expenditures"],
         10: [r"2a\. NJ Gub", r"2b\. NJ Leg", r"2c\. All other"],
         11: [r"3a\. NJ Gub", r"3b\. NJ Leg", r"3c\. All other", r"3d\. Indep"]}


def check(args):
    r, folder = args
    with pdfplumber.open(os.path.join(folder, r["file"])) as pdf:
        text = "\n".join((p.extract_text() or "") for p in pdf.pages[:3])
    got = Counter()
    for c in r["contributions"]:
        got[2 if c["inKind"] else 1] += c["amount"]
    for e in r["expenses"]:
        got[e["schedule"]] += e["amount"]
    got[1] -= r.get("itemizedSmall", 0)
    bad = []
    for sched, labels in LINES.items():
        filed = 0
        for lab in labels:
            m = re.search(lab + r"[^\n]*?(\(?\$[\d,]+\.\d{2}\)?) (\(?\$[\d,]+\.\d{2}\)?)", text)
            if m:
                filed += float(re.sub(r"[($,)]", "", m.group(1))) * (-1 if m.group(1).startswith("(") else 1)
        if r["file"] in MANUAL:
            filed = MANUAL[r["file"]][str(sched)]
        if abs(got[sched] - filed) > 0.5:
            bad.append(f"S{sched} parsed {got[sched]:,.2f} filed {filed:,.2f}")
    if r.get("noSummaryText"):
        bad = ["summary page is a picture; add it to data/manual_totals.json"]
    if abs(r["opening"] + r["receipts"] - r["expenditures"] - r["closing"]) > 0.5:
        bad.append("opening + receipts - expenditures != closing (as filed)")
    if r["accounts"] and abs(sum(a["closing"] for a in r["accounts"]) - r["closing"]) > 0.5:
        bad.append(f"accounts sum {sum(a['closing'] for a in r['accounts']):,.2f} closing {r['closing']:,.2f}")
    return r["file"], r["committee"], f"{r['year']} Q{r['quarter']}", bad


if __name__ == "__main__":
    reports = json.load(open(sys.argv[1]))["reports"]
    with Pool(4) as pool:
        out = pool.map(check, [(r, sys.argv[2]) for r in reports], chunksize=4)
    for f, name, q, bad in out:
        if bad:
            print(q, f, name, "|", "; ".join(bad))
    print(f"reconciled exactly: {sum(not b for *_, b in out)} of {len(out)}")
