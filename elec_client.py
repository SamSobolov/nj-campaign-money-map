"""Small client for ELEC's public search site (njelecefilesearch.com).

Uses the same JSON calls the site's own search pages make. No browser is needed.
It does not touch elec.nj.gov, which sits behind bot protection.
Requests are spaced out and identify this project; if the site starts refusing them, stop and
ask ELEC rather than working around it. See SCRAPER_LOG.md for what has been tested.
"""
import json, os, ssl, time, urllib.error, urllib.parse, urllib.request

BASE = "https://www.njelecefilesearch.com"
USER_AGENT = "nj-campaign-money-map/1.0 (public filings research)"
DELAY = 1.0      # seconds between requests
PAGE = 50        # the largest page size the site itself offers
COLUMNS = ["ENTITYNAME", "LOCATION", "OFFICE", "PARTY", "ELECTIONTYPE", "ELECTIONYEAR"]


class Blocked(RuntimeError):
    """The site refused the request; do not retry around it."""


def _context():
    # python.org builds on macOS ship without CA certificates; fall back to the system bundle
    ctx = ssl.create_default_context()
    if not ctx.get_ca_certs() and os.path.exists("/etc/ssl/cert.pem"):
        ctx.load_verify_locations("/etc/ssl/cert.pem")
    return ctx


CTX = _context()


def _open(url, data=None, tries=3):
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT,
                                                          "X-Requested-With": "XMLHttpRequest"})
    for i in range(tries):
        time.sleep(DELAY * (1 if i == 0 else 5 * i))
        try:
            with urllib.request.urlopen(req, timeout=90, context=CTX) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429):
                raise Blocked(f"HTTP {e.code} from {urllib.parse.urlsplit(url).netloc}") from None
            if e.code < 500 or i == tries - 1:
                raise RuntimeError(f"HTTP {e.code} from {urllib.parse.urlsplit(url).path}") from None
        except (urllib.error.URLError, TimeoutError):
            if i == tries - 1:
                raise


def _json(path, data=None):
    raw = _open(BASE + path, data)
    try:
        return json.loads(raw)
    except ValueError:
        raise Blocked(f"expected JSON from {path}, got something else (site changed or is challenging us)") from None


def search_entities(office, year, pac=True, **filters):
    """Every committee/candidate with this office code and election year."""
    out, start = [], 0
    while True:
        d = {"draw": 1, "start": start, "length": PAGE, "order[0][column]": 0, "order[0][dir]": "asc",
             "search[value]": "", "search[regex]": "false"}
        for i, c in enumerate(COLUMNS):
            d.update({f"columns[{i}][data]": c, f"columns[{i}][name]": c, f"columns[{i}][searchable]": "true",
                      f"columns[{i}][orderable]": "true", f"columns[{i}][search][value]": "",
                      f"columns[{i}][search][regex]": "false"})
        d.update({"PACOnly" if pac else "NONPACOnly": "true", "OfficeCodes": office, "ElectionYears": str(year),
                  "SortColumn": "EntityName", "SortBy": "asc"})
        d.update(filters)
        r = _json("/api/VWEntity/Entities20", d)
        out += r["data"]
        start += PAGE
        if not r["data"] or start >= r["recordsTotal"]:
            break
    if len({e["ENTITY_S"] for e in out}) != r["recordsTotal"]:
        raise RuntimeError(f"paging mismatch: {len(out)} rows for {r['recordsTotal']} records")
    return out


def filings(entity_id):
    """Every document on file for one entity, including amendments and 72/24-hour notices."""
    return _json(f"/api/VWEntity/GetEntityFilingData?ENTITY_S={int(entity_id)}&EntityOnly=true")


def download(doc_id, dest):
    """Save one report PDF. The site returns a short-lived signed link, which is never logged."""
    link = _json(f"/SearchCandidateReports/?handler=DownloadReport&DocId={int(doc_id)}").get("FileNameWithSAS")
    host = urllib.parse.urlsplit(link or "").hostname or ""
    if not host.endswith(".blob.core.windows.net"):
        raise RuntimeError(f"no usable download link for document {doc_id}")
    blob = _open(link)
    if not blob.startswith(b"%PDF"):
        raise RuntimeError(f"document {doc_id} is not a PDF")
    tmp = f"{dest}.part"
    with open(tmp, "wb") as f:
        f.write(blob)
    os.replace(tmp, dest)
    return len(blob)
