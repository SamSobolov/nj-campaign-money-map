"""Turn parsed R-3 reports (data/county.json) into the site's data model (data/site_data.json).

Spending buckets are assigned from ELEC's purpose text until the team's own key codes arrive;
BUCKET_RULES below is the mapping to review.
"""
import csv, json, os, re

from parse_r3 import BIZ, POLITICAL, UNION, contributor_type
from scrape_elec import person_key

KEY = {
    "M": "Mail",
    "P": "Print & Signs",
    "D": "Digital",
    "T": "TV & Radio",
    "S": "Staff & Consultants",
    "X": "Transfers & Contributions",
    "O": "Overhead, Events & Fees",
    "U": "Other / Unspecified",
}
# first match wins; applied to ELEC's category (text before " - ") and then to the full purpose
BUCKET_RULES = [
    ("X", r"CONTRIBUTION|DONATION|CHARIT|IN MEMORIAM|CONDOLENCE|SPONSOR|LOAN PAYMENT"),
    ("M", r"DIRECT MAIL|PRINTING-MAILING|POSTCARD|^POSTAGE|MAILER"),
    ("T", r"CABLE TV|\bRADIO\b|\bTV\b|TELEVISION|MEDIA- ?PRODUCTION"),
    ("D", r"MEDIA - INTERNET|WEBSITE|WEB |ONLINE|TEXT|ROBO|TELEMARKETING|E[- ]?MAIL|FACEBOOK|SOCIAL MEDIA|DIGITAL|DOMAIN|"
          r"SOFTWARE|VIDEO CONFERENCE|CONFERENCE CALL|GOOGLE|IT CONSULTING|X CORP"),
    ("P", r"PRINTING|HANDOUTS|FLYERS|PALM ?CARD|LAWN SIGN|BILLBOARD|MEDIA- ?MIXED|NEWSPAPER|LETTERS|BUSINESS CARDS|BANNER|"
          r"NAME TAGS|\bSIGNS?\b|PENS\b|MAGNETS"),
    ("S", r"CONSULT|SALARY|PAYROLL|STIPEND|PROFESSIONAL SERVICES|COMPLIANCE|LEGAL|ACCOUNTING|RESEARCH|POLLING|FIELD|GOTV|"
          r"WAGES|COMMITTEE SERVICES|^SERVICES$|MEDIA SERVICES"),
    ("O", r"OFFICE|RENT|UTILIT|FOOD|BEVERAGE|EVENT|FUNDRAIS|HALL|BANK|CHARGE|FEE|INSURANCE|TAX|TRAVEL|PHONE|SUPPLIES|"
          r"CREDIT CARD|CLEAN|ALARM|WATER|PARKING|PETTY CASH|MEETING|SUMMIT|RE-?ORG|PARADE|CANDY|ENTERTAINMENT|TICKET|DUES|"
          r"SUBSCRIPTION|PO BOX|MEMBERSHIP|REIMBURSEMENT|CONVENTION|PHOTO|GOVERN|WINRED|ANEDOT|NOTARY|SNOW|STAMPS|CHECK|"
          r"DEPOSIT|PRETZEL|TENT|BUSSES|SUNSHINE|FLOWERS|REGISTRATION|BARTENDER|GLOVES|PLAQUE|ROOM|CHANGE FOR|ELECTION NIGHT|GALA"),
]


def bucket(purpose, schedule):
    if schedule == 10:
        return "X"
    p = re.sub(r"\s+", " ", purpose.upper()).strip()
    for text in (p.split(" - ")[0], p):
        for code, rx in BUCKET_RULES:
            if re.search(rx, text):
                return code
    return "U"


def title(s):
    small = {"OF", "AND", "THE", "FOR"}
    return " ".join(w.capitalize() if w not in small else w.lower() for w in s.split())


QEND = {1: "2026-03-31", 2: "2026-06-30", 3: "2026-09-30", 4: "2026-12-31"}


QDAY = {1: "03-31", 2: "06-30", 3: "09-30", 4: "12-31"}
# People left off the map although ELEC still lists an account: they lost their most recent run for the
# Legislature, or moved to another office. ELEC doesn't record either, so this is kept by hand from the
# state's official results (checked 2026-12-31). Delete a line to bring someone back.
LEFT_OFF = {
    (35, "D", "Nellie Pou"): "elected to Congress",
    (2, "R", "Claire Swift"): "lost 2025 general",
    (13, "D", "Jason M Corley Sr"): "lost 2025 general",
    (16, "R", "Catherine Payne"): "lost 2025 general",
    (23, "D", "Guy Citron"): "lost 2025 general",
    (23, "D", "Tyler Powell"): "lost 2025 general",
    (25, "R", "Christian E Barranco"): "lost 2025 general",
    (38, "R", "Barry C Wilkes"): "lost 2025 general",
    (16, "R", "Michael Pappas"): "lost 2023 Senate general",
    (3, "R", "Edward R Durr Jr"): "lost 2023 Senate general",
    (26, "R", "Thomas Mastrangelo"): "lost 2023 Senate primary",
    (16, "R", "Jeffrey E Grant"): "lost 2021 Senate primary",
    (28, "D", "Quadir Selby"): "lost 2021 Senate general",
}
DISPLAY_NAMES = {"POU, NELLI": "Nellie Pou"}     # misspelled in ELEC's index; her committee uses Nellie
# joint committees whose filed name doesn't contain each member's surname as ELEC lists it
JOINT_MEMBERS = {"OWEN SAUICKE & CLIFTON": ["HENRY, OWEN", "SAUICKIE, ALEXANDER", "CLIFTON, ROBERT"]}


def person(name):
    """'AMATO, CARMEN F JR' -> 'Carmen F Amato Jr'"""
    last, _, rest = (x.strip() for x in name.partition(","))
    m = re.match(r"(.*?)\s+(JR|SR|II|III|IV)$", rest)
    first, suffix = m.groups() if m else (rest, "")
    cap = lambda s: re.sub(r"[A-Za-z]+", lambda w: w.group(0).capitalize(), s)
    last = re.sub(r"^Mc([a-z])", lambda k: "Mc" + k.group(1).upper(), cap(last))
    return " ".join(x for x in (cap(first), last, suffix.capitalize() if suffix in ("JR", "SR") else suffix) if x)


PAID_PERSON = re.compile(r"PAYROLL|SALAR|WAGE|STIPEND|REIMB|CANVASS|CAMPAIGN WORK|CONSULT|INTERN\b")


def hide_home_addresses(contributions, expenditures):
    """Blank the address of anyone who looks like a person but isn't written "LAST, FIRST" (staff, reimbursed
    candidates, sole proprietors). First names come from the donors themselves. Errs toward hiding: a missing
    business address costs little, a published home address doesn't."""
    first = {c["name"].split(",")[1].split()[0].upper() for c in contributions
             if c["type"] == "Individual" and c["name"].split(",")[1:] and c["name"].split(",")[1].split()}
    first = {n for n in first if len(n) > 2}

    def personal(name, purpose=""):
        up = re.sub(r"[^A-Z ,'-]", "", name.upper())
        words = up.replace(",", " ").split()
        if not 2 <= len(words) <= 5 or BIZ.search(up) or UNION.search(up) or POLITICAL.search(up):
            return False
        return any(w in first for w in words[:2]) or bool(PAID_PERSON.search(purpose.upper()))

    n = 0
    for r in contributions:
        if r["address"] and r["type"] != "Individual" and personal(r["name"]):
            r["address"] = ""; n += 1
    for r in expenditures:
        if r["address"] and personal(r["vendor"], r["purpose"]):
            r["address"] = ""; n += 1
    print("addresses hidden for names that look like people:", n)


def add_rows(entity_id, reports, contributions, expenditures):
    for r in reports:
        for c in r["contributions"]:
            contributions.append({"entityId": entity_id, "name": c["name"], "type": "In-kind" if c["inKind"] and c["type"] == "Business" else c["type"],
                                  "amount": c["amount"], "date": c["date"], "employer": c["employer"], "occupation": c["occupation"],
                                  "address": "" if c["type"] == "Individual" else c["address"], "inKind": c["inKind"], "q": r["quarter"]})
        for x in r["expenses"]:
            expenditures.append({"entityId": entity_id, "vendor": x["vendor"],
                                 "address": "" if contributor_type(x["vendor"], "", "") == "Individual" else x["address"],
                                 "amount": x["amount"], "date": x["date"], "purpose": x["purpose"],
                                 "code": bucket(x["purpose"], x["schedule"]), "schedule": x["schedule"], "q": r["quarter"]})


def figures(accounts):
    """Header figures for one or more ELEC accounts, each a date-ordered list of reports."""
    rs = sorted((r for a in accounts for r in a), key=lambda r: (r["year"], r["quarter"]))
    label = lambda r: f"Q{r['quarter']} {r['year']}"
    return {"cashOnHand": round(sum(a[-1]["closing"] for a in accounts), 2),
            "asOf": f"{rs[-1]['year']}-{QDAY[rs[-1]['quarter']]}" if rs else "",
            "unitemized": round(sum(r["unitemized"] for r in rs), 2), "reports": len(rs),
            "first": label(rs[0]) if rs else "", "last": label(rs[-1]) if rs else ""}


def carryover(people, reports, prior, contributions, expenditures):
    """2026 quarterlies that current candidates still file under their last campaign's account. Kept as separate
    entries: that money can move into the 2027 account, so adding the two together could count it twice."""
    path = f"data/elec_index_carryover_{prior}.json"
    if not os.path.exists(path):
        return []
    index = [e for e in json.load(open(path))["entities"]
             if any(r["year"] > prior and (r["opening"] or r["receipts"] or r["closing"]) for r in reports.get(e["entityId"], []))]
    rs = lambda e: sorted((r for r in reports[e["entityId"]] if r["year"] > prior), key=lambda r: (r["year"], r["quarter"]))
    out, own = [], {}
    for e in index:
        if "JOINT" not in e["office"]:
            own.setdefault(person_key(e), []).append(e)
    joints = [e for e in index if "JOINT" in e["office"]]
    entry = {}
    for p in people:
        k = person_key({"name": p["elecName"], "party": p["party"], "location": str(p["ld"])})
        mine = own.get(k, [])
        shared = [j for j in joints if int(re.match(r"\s*(\d+)", j["location"]).group(1)) == p["ld"] and j["party"][0] == p["party"]
                  and re.search(rf"\b{re.escape(p['elecName'].split(',')[0])}\b", j["name"].upper())]
        if k in entry or not (mine or shared):
            continue
        accounts = [rs(e) for e in mine]
        ent = {"id": p["id"] + f"-{prior}", "type": "Candidate", "prior": prior, "party": p["party"], "ld": p["ld"], "county": "",
               "name": title(accounts[-1][-1]["committee"]) if accounts else "", "candidate": p["candidate"], "office": p["office"], **figures(accounts)}
        entry[k] = ent; out.append(ent)
        for a in accounts:
            add_rows(ent["id"], a, contributions, expenditures)
        for j in shared:
            j.setdefault("members", []).append(ent["id"])
    for j in joints:
        if j.get("members"):
            a = rs(j)
            names = re.split(r"\s+(?:&|AND)\s+", re.sub(r"\s+", " ", j["name"]).upper())
            assert len(names) == 2, f"check how many members {j['name']} has"
            out.append({"id": f"LD-{j['entityId']}", "type": "Joint", "prior": prior, "party": j["party"][0], "ld": int(re.match(r"\s*(\d+)", j["location"]).group(1)),
                        "county": "", "name": title(re.sub(r"\s+", " ", j["name"])), "members": j["members"], "of": len(names), **figures([a])})
            add_rows(f"LD-{j['entityId']}", a, contributions, expenditures)
    return out


def legislative(contributions, expenditures):
    """Candidate and joint committee accounts for the Legislative Districts layer."""
    if not os.path.exists("data/legislative.json"):
        return [], None
    parsed = json.load(open("data/legislative.json"))
    index = json.load(open(f"data/elec_index_legislative_{parsed['year']}.json"))["entities"]
    reports = {}
    for r in parsed["reports"]:
        reports.setdefault(r["entityId"], []).append(r)
    ents = []
    for e in index:
        rs = sorted(reports.get(e["entityId"], []), key=lambda r: (r["year"], r["quarter"]))
        joint = "JOINT" in e["office"]
        if e["party"] not in ("DEMOCRAT", "REPUBLICAN") or (joint and not rs):
            continue
        ent = {"id": f"LD-{e['entityId']}", "type": "Joint" if joint else "Candidate", "party": e["party"][0],
               "ld": int(re.match(r"\s*(\d+)", e["location"]).group(1)), "county": "",
               "name": title(re.sub(r"\s+", " ", e["name"])) if joint else (title(rs[-1]["committee"]) if rs else ""),
               "cashOnHand": rs[-1]["closing"] if rs else 0,
               "asOf": f"{rs[-1]['year']}-{QDAY[rs[-1]['quarter']]}" if rs else "",
               "unitemized": round(sum(r["unitemized"] for r in rs), 2), "reports": len(rs),
               "first": f"Q{rs[0]['quarter']} {rs[0]['year']}" if rs else "",
               "last": f"Q{rs[-1]['quarter']} {rs[-1]['year']}" if rs else "", "elecName": e["name"], "listed": len(e["reports"]), "opened": bool(set(e["allForms"]) & {"D-1", "A-1"})}
        if not joint:
            ent["candidate"], ent["office"] = DISPLAY_NAMES.get(e["name"]) or person(e["name"]), title(e["office"])
        ents.append(ent)
        add_rows(ent["id"], rs, contributions, expenditures)
    for j in (e for e in ents if e["type"] == "Joint"):
        same = [c for c in ents if c["type"] == "Candidate" and (c["ld"], c["party"]) == (j["ld"], j["party"])]
        want = JOINT_MEMBERS.get(j["elecName"])
        up = j["elecName"].upper()
        members = [c for c in same if (c["elecName"] in want if want else re.search(rf"\b{re.escape(c['elecName'].split(',')[0])}\b", up))]
        j["members"] = [c["id"] for c in members]
        print(f"  LD {j['ld']} {j['party']} {j['name']}: {', '.join(c['candidate'] for c in members) or 'NO MEMBERS FOUND'}")
    # Keep candidates who have filed, or who share a joint committee that is still filing. A closed
    # committee proves nothing: LD 32's 2024 one named two people who never opened 2027 accounts.
    latest = max((e["asOf"] for e in ents), default="")
    shared = {m for j in ents if j["type"] == "Joint" and j["asOf"] == latest for m in j["members"]}
    kept = [e for e in ents if e["reports"] or e["id"] in shared]
    # named in the panel: opened a 2027 account (D-1 or A-1) but no quarterly yet; ELEC placeholders with no filings are left out
    shown = {(e["ld"], e["party"], e["candidate"]) for e in kept if e["type"] == "Candidate"}
    none = sorted({(e["ld"], e["party"], e["candidate"]) for e in ents
                   if e["type"] == "Candidate" and e not in kept and not e["listed"] and e["opened"]} - shown)
    for e in ents:
        if e["listed"] != e["reports"]:
            print(f"  INCOMPLETE {e['elecName']}: {e['reports']} of {e['listed']} reports loaded")
    people = [e for e in ents if e["type"] == "Candidate" and (e in kept or e["opened"])]
    people.sort(key=lambda e: -e["reports"])         # one entry per person, from their active 2027 record
    prior = carryover(people, reports, parsed["year"] - 2, contributions, expenditures)
    for e in kept:
        e.pop("elecName"); e.pop("listed"); e.pop("opened")
    kept += prior
    who = lambda e: (e["ld"], e["party"], e["candidate"])
    unused = set(LEFT_OFF) - {who(e) for e in kept if e["type"] == "Candidate"} - set(none)
    assert not unused, f"LEFT_OFF names not found: {unused}"
    gone = {e["id"] for e in kept if e["type"] == "Candidate" and who(e) in LEFT_OFF}
    for j in (e for e in kept if e["type"] == "Joint" and gone & set(e["members"])):
        j.setdefault("of", len(j["members"]))     # everyone still shown keeps the same share
        j["members"] = [m for m in j["members"] if m not in gone]
        if not j["members"]:
            gone.add(j["id"])
    kept = [e for e in kept if e["id"] not in gone]
    none = [n for n in none if n not in LEFT_OFF]
    for rows in (contributions, expenditures):
        rows[:] = [r for r in rows if r["entityId"] not in gone]
    rs = [(r["year"], r["quarter"]) for r in parsed["reports"]]
    return kept, {"year": parsed["year"], "through": "Q{1} {0}".format(*max(rs)) if rs else "",
                  "notFiled": [{"ld": a, "party": b, "candidate": c} for a, b, c in none]}


def main():
    reports = json.load(open("data/county.json"))["reports"]
    entities, committees, contributions, expenditures = {}, {}, [], []
    for r in reports:
        ck = f'{r["county"]}|{r["party"]}'
        com = committees.setdefault(ck, {"county": r["county"], "party": r["party"], "name": title(r["committee"]),
                                         "filings": [], "unitemized": 0.0})
        com["filings"].append({"quarter": r["quarter"], "elecId": r["file"].replace(".pdf", ""), "filed": r["filed"],
                               "amendment": r["amendment"], "opening": r["opening"], "receipts": r["receipts"],
                               "expenditures": r["expenditures"], "closing": r["closing"],
                               "unitemized": r["unitemized"]})
        com["unitemized"] += r["unitemized"]
        if r["quarter"] >= max(f["quarter"] for f in com["filings"]):
            com["cashOnHand"], com["asOf"] = r["closing"], QEND[r["quarter"]]
        bal = {a["number"]: a for a in r["accounts"]}

        def ent_for(account_str):
            m = re.search(r"\*{4}\w{4}", account_str or "")
            num = m.group(0) if m else (r["accounts"][0]["number"] if r["accounts"] else "main")
            eid = f'CO-{r["county"]}-{r["party"]}-{num}'
            e = entities.get(eid)
            if not e:
                label = bal[num]["name"] if num in bal else re.sub(r"\s*\*{4}\w{4}", "", account_str or "Main account")
                e = entities[eid] = {"id": eid, "name": com["name"], "account": f"{title(label)} {num}".strip(),
                                     "type": "County Committee", "party": r["party"], "ld": "", "county": r["county"],
                                     "cashOnHand": 0, "asOf": "", "_q": 0}
            return e

        for a in r["accounts"]:
            e = ent_for("x " + a["number"])
            if r["quarter"] >= e["_q"]:
                e["cashOnHand"], e["asOf"], e["_q"] = a["closing"], QEND[r["quarter"]], r["quarter"]
        for c in r["contributions"]:
            e = ent_for(c["account"])
            contributions.append({"entityId": e["id"], "name": c["name"], "type": "In-kind" if c["inKind"] and c["type"] == "Business" else c["type"],
                                  "amount": c["amount"], "date": c["date"], "employer": c["employer"],
                                  "occupation": c["occupation"], "address": "" if c["type"] == "Individual" else c["address"], "inKind": c["inKind"],
                                  "q": r["quarter"]})
        for x in r["expenses"]:
            e = ent_for(x["account"])
            expenditures.append({"entityId": e["id"], "vendor": x["vendor"],
                                 "address": "" if contributor_type(x["vendor"], "", "") == "Individual" else x["address"],
                                 "amount": x["amount"], "date": x["date"], "purpose": x["purpose"],
                                 "code": bucket(x["purpose"], x["schedule"]), "schedule": x["schedule"],
                                 "q": r["quarter"]})
    for e in entities.values():
        e.pop("_q")
    county_c, county_e = len(contributions), len(expenditures)
    leg_entities, leg = legislative(contributions, expenditures)
    hide_home_addresses(contributions, expenditures)
    qs = sorted({r["quarter"] for r in reports})
    period = f"2026 Q{qs[0]}" + (f"–Q{qs[-1]}" if len(qs) > 1 else "")
    out = {"source": f"ELEC Form R-3 quarterly reports, {period}", "period": period, "key": KEY,
           "committees": committees, "entities": list(entities.values()) + leg_entities, "legislative": leg,
           "contributions": contributions, "expenditures": expenditures}
    json.dump(out, open("data/site_data.json", "w"), separators=(",", ":"))
    # mapping review file
    seen = {}
    for x in expenditures:
        p = re.sub(r"\s+", " ", x["purpose"].upper()).strip() or "(blank)"
        s = seen.setdefault(p, [x["code"], 0.0, 0])
        s[1] += x["amount"]; s[2] += 1
    with open("data/bucket_mapping.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["purpose_as_filed", "bucket", "total", "count"])
        for p, (code, tot, n) in sorted(seen.items(), key=lambda kv: -kv[1][1]):
            w.writerow([p, KEY[code], f"{tot:.2f}", n])
    by = {}
    for x in expenditures:
        by[x["code"]] = by.get(x["code"], 0) + x["amount"]
    print("county:", len(entities), "accounts,", county_c, "contributions,", county_e, "expenditures")
    print("legislative:", len(leg_entities), "accounts,", len(contributions) - county_c, "contributions,", len(expenditures) - county_e, "expenditures")
    for k, v in sorted(by.items(), key=lambda kv: -kv[1]):
        print(f"  {KEY[k]:<28}${v:>14,.2f}")


if __name__ == "__main__":
    main()
