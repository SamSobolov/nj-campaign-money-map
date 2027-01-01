# ELEC scraper log

What works, what doesn't, and what carries over from county to legislative to local. Add a date to every new line.

## Status
| Scope | Find filers | List filings | Download | Parse | On the map |
|---|---|---|---|---|---|
| County parties | Works: 42 of 42 (2026-12-30) | Works | Works | Works (R-3) | Q1–Q3 2026 |
| Legislative | Works: 163 candidates and 14 joint committees for 2027 (2026-12-30) | Works: 722 quarterly reports | Works: 722 of 722 downloaded (2026-12-30) | Works (R-1, same parser): 720 parsed, 718 reconcile exactly | 2027 primary, through Q3 2026 |
| Local parties | Works: 402 Dem, 414 Rep for 2026 (2026-12-30) | Works on a sample | Not tested; same call | R-3 filers should parse as is (not tested); A-3 filers have no itemized form | No |
| Local candidates | Works: 381 mayoral records for 2026 (2026-12-30) | Not tested | Not tested | R-1, so the legislative parser should work (not tested) | No |

## Works
- **njelecefilesearch.com's own JSON calls.** Plain requests, no browser, no login. Three calls: search filers, list one filer's filings, get a download link.
- **Office codes** pick the scope: `N`/`O` county Dem/Rep, `H`/`I` municipal Dem/Rep, `1` Senate, `2` Assembly, `E` joint committees, `G` mayor, `9` municipal office. Party scopes use `PACOnly`, candidate scopes use `NONPACOnly`.
- **Downloads are the same files.** Document 3927261 was byte-identical to the copy saved by hand.
- **Check against known data.** All 79 hand-collected reports were in the index: 68 unchanged, 11 since amended.
- **Amendments.** Taking the highest amendment number per filer and period. 11 Q1–Q2 reports had been amended and 2 filed late (Hudson GOP), so re-run every quarter, not just for the new one.
- **Pace.** One request at a time, a second apart: 42 filers and 54 PDFs in one run, no refusals.
- **Reconciling to the cover page** catches filer quirks. 119 of 122 match to the cent.

## Doesn't work
- **elec.nj.gov.** Behind bot protection. Not used, and not to be worked around.
- **This Mac's Python has no certificate bundle.** The client falls back to `/etc/ssl/cert.pem`; verification stays on.
- **Search without the table's column fields** returns HTTP 400. The client sends them.

## Filer quirks found
- **Small gifts listed twice** (Burlington GOP Q3): itemized and also in the "$200 or less" lump sum. Overlap is removed.
- **Account numbers with letters** (Cape May GOP PayPal `****RUMC`): the parser used to skip them. Fixed.
- **Monmouth Dem**: Schedule 11 checks exceed the filed allocations by a few hundred dollars each quarter. Shown as filed.
- **Dates outside the quarter** in 22 reports (for example an October date in a Q3 report). Shown as filed, so date filters can put them in another quarter.

## Rules
- No published automation limits were found on the search site (it has no robots.txt), which is not the same as permission. For the larger local scope, consider asking ELEC about bulk data first.
- On a 401, 403, 429 or a non-JSON answer the client stops.
- Downloaded PDFs contain donors' home addresses. Keep them out of the public repo; the site data already drops addresses for individuals.

## Legislative notes (2026-12-30)
- **Quarterlies are listed as `RQ-<year>` but the PDF is Form R-1**, nearly the same layout as the county R-3. One parser reads both; the only addition was Schedule 9 (Other Expenses).
- **An account belongs to an election, not a year.** Senators' 2027 accounts mostly start in Q1 2024; two older accounts go back to 2020 and 2022. All filings under the 2027 account count.
- **29 joint committees match the office code, but only 14 are legislative.** The rest are municipal, so filter on location.
- **Joint members** come from surnames in the committee name. Exception list in `build_data.py` (LD 12, "Owen Sauicke & Clifton": Owen is a first name and Sauickie is misspelled).
- **LD 32 Dems have two joint committees**; the page now allows more than one.
- **Some PDF pages are pictures** with no text (Amato Q4 2024; Gopal Q3 and Q4 2024, including itemized pages). `ocr_page.swift` reads them with macOS text recognition; the printed totals confirm the result to the cent. Hand-read totals in `data/manual_totals.json` are the independent check.
- **Negative balances print in parentheses.** The parser used to drop the sign (Barranco Q2 2026, -$1,263.56). Fixed 2026-12-30; no county report was affected.
- **Trust ELEC's listing for the period, not the form.** Inganamort's three 2026 reports say 2025 on the PDF; the transactions are from 2026.
- **Two filings aren't loaded:** Marek Q4 2020 (a scanned old-style form; balance unchanged since) and Grant "Q1 2023" (really a 29-day pre-election report; balance unchanged).
- **People paid as vendors** are often written "FIRST LAST", not "LAST, FIRST". `hide_home_addresses` in `build_data.py` handles both.
- **Bucco Q1 2024** (3809596) reports $632.63 in-kind with no Schedule 2 detail. Shown as filed.
- **Schepisi Q2 2024** (3848374): Schedule 11 and the balance don't add up on the form. Shown as filed.
- **Balances that don't carry over** between quarters: Gopal Q3 2024 ($6,600), Pou and Turner (small). Shown as filed.
- **An ELEC 2027 record isn't proof of a candidacy** (2026-12-31). LD 32's Allen and Ramirez have empty 2027 records and appeared only through a joint committee that closed in April 2024. Members without their own reports now show only while the committee is still filing.
- **2025 accounts can keep filing in 2026** (added 2026-12-31). `python3 scrape_elec.py carryover 2025` finds them for people with a 2027 record: 266 accounts checked, 64 reports downloaded, 54 of them for 2026, 63 of 64 reconcile. They are listed as `R-1` with period 4 and up; only the PDF says which quarter it is.
- **Never add a 2025 account to the same person's 2027 account.** Balances move between them (Barlas and others emptied theirs in 2026), so they are separate entries and only current balances shade the map.
- **Rowan Q2 2026** (3944854): the form lists one bank account ($11,154.37) against an $81,704.37 balance. Shown as filed.
- **Not covered:** 2025 nominees with no 2027 record, including some sitting members.
- **ELEC doesn't record who lost or left office** (2026-12-31). `LEFT_OFF` in `build_data.py` lists 10 people kept off the map, each with the reason, from the state's official results. Review it after every election; some have opened 2027 accounts and may run again. Guy Citron, Quadir Selby and Thomas Mastrangelo were put back on 2027-01-01 because they have declared for 2027.
- `parse_legislative.py` reuses reports it has already parsed, so a quarterly refresh is quick.

## Next: local
1. Municipal parties file the R-3 (`R-3` forms) or the short A-3. Try the county parser on a sample of R-3 filers.
2. Mayor and municipal candidates should use the R-1.
3. This is a much larger pull (816 party committees alone). Ask ELEC about bulk data before running it.
