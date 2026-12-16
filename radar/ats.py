"""Fetchers for the public job feeds behind company careers pages.

Every fetcher returns a list of raw postings normalised to:
    {id, title, url, location, workplace, posted_at}
where workplace is one of "remote" | "hybrid" | "onsite" | "" (unknown)
and posted_at is an ISO-8601 string or "" when the source doesn't say.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

UA = "Mozilla/5.0 (compatible; jobradar/1.0; +https://github.com)"
TIMEOUT = 25


class FetchError(Exception):
    pass


def _http(url: str, payload: dict | None = None, retries: int = 2) -> object:
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"User-Agent": UA, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=data, headers=headers)
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                raise FetchError(f"HTTP {e.code} (board not found)") from e
            last = e
        except Exception as e:  # network blips, timeouts, bad JSON
            last = e
        time.sleep(1.5 * (attempt + 1))
    raise FetchError(str(last))


def _iso_ms(ms) -> str:
    try:
        return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).isoformat(timespec="seconds")
    except Exception:
        return ""


def _wp(value: str) -> str:
    v = (value or "").lower().replace("-", "").replace("_", "").replace(" ", "")
    if "remote" in v:
        return "remote"
    if "hybrid" in v:
        return "hybrid"
    if v in ("onsite", "inoffice", "office", "inperson"):
        return "onsite"
    return ""


# --- Greenhouse -------------------------------------------------------------
def greenhouse(c: dict) -> list[dict]:
    d = _http(f"https://boards-api.greenhouse.io/v1/boards/{c['slug']}/jobs")
    out = []
    for j in d.get("jobs", []):
        locs = [j.get("location", {}).get("name", "")]
        locs += [o.get("location") or o.get("name", "") for o in j.get("offices", []) if o]
        out.append({
            "id": str(j["id"]),
            "title": j.get("title", ""),
            "url": j.get("absolute_url", ""),
            "location": " | ".join(dict.fromkeys(x for x in locs if x)),
            "workplace": "",
            "posted_at": j.get("first_published") or j.get("updated_at") or "",
        })
    return out


# --- Lever ------------------------------------------------------------------
def lever(c: dict) -> list[dict]:
    d = _http(f"https://api.lever.co/v0/postings/{c['slug']}?mode=json")
    out = []
    for j in d if isinstance(d, list) else []:
        cat = j.get("categories", {}) or {}
        locs = [cat.get("location", "")] + list(cat.get("allLocations", []) or [])
        out.append({
            "id": j["id"],
            "title": j.get("text", ""),
            "url": j.get("hostedUrl", ""),
            "location": " | ".join(dict.fromkeys(x for x in locs if x)),
            "workplace": _wp(j.get("workplaceType", "")),
            "posted_at": _iso_ms(j.get("createdAt")),
        })
    return out


# --- Ashby ------------------------------------------------------------------
def ashby(c: dict) -> list[dict]:
    d = _http(f"https://api.ashbyhq.com/posting-api/job-board/{c['slug']}")
    out = []
    for j in d.get("jobs", []):
        if j.get("isListed") is False:
            continue
        locs = [j.get("location", "")]
        locs += [s.get("location", "") for s in j.get("secondaryLocations", []) or []]
        addr = ((j.get("address") or {}).get("postalAddress") or {})
        locs += [addr.get("addressLocality", ""), addr.get("addressCountry", "")]
        wp = _wp(j.get("workplaceType", "")) or ("remote" if j.get("isRemote") else "")
        out.append({
            "id": j["id"],
            "title": j.get("title", ""),
            "url": j.get("jobUrl", ""),
            "location": " | ".join(dict.fromkeys(x for x in locs if x)),
            "workplace": wp,
            "posted_at": j.get("publishedAt", ""),
        })
    return out


# --- SmartRecruiters --------------------------------------------------------
def smartrecruiters(c: dict, q: str = "designer") -> list[dict]:
    out, offset = [], 0
    while True:
        d = _http(f"https://api.smartrecruiters.com/v1/companies/{c['slug']}/postings"
                  f"?limit=100&offset={offset}&q={q}")
        for j in d.get("content", []):
            loc = j.get("location", {}) or {}
            wp = "remote" if loc.get("remote") else ("hybrid" if loc.get("hybrid") else "")
            out.append({
                "id": j["id"],
                "title": j.get("name", ""),
                "url": f"https://jobs.smartrecruiters.com/{c['slug']}/{j['id']}",
                "location": loc.get("fullLocation") or ", ".join(
                    x for x in (loc.get("city"), loc.get("region"), loc.get("country")) if x),
                "workplace": wp,
                "posted_at": j.get("releasedDate", ""),
            })
        offset += 100
        if offset >= d.get("totalFound", 0) or offset >= 1000:
            return out


# --- Workable ---------------------------------------------------------------
_workable_lock = threading.Lock()  # Workable throttles bursts, so one request at a time


def workable(c: dict) -> list[dict]:
    with _workable_lock:
        d = _http(f"https://apply.workable.com/api/v1/widget/accounts/{c['slug']}")
        time.sleep(1)
    out = []
    for j in d.get("jobs", []):
        locs = [", ".join(x for x in (l.get("city"), l.get("region"), l.get("country")) if x)
                for l in j.get("locations", []) or []]
        locs.append(", ".join(x for x in (j.get("city"), j.get("state"), j.get("country")) if x))
        out.append({
            "id": j.get("shortcode", j.get("id", "")),
            "title": j.get("title", ""),
            "url": j.get("url") or j.get("shortlink", ""),
            "location": " | ".join(dict.fromkeys(x for x in locs if x)),
            "workplace": "remote" if j.get("telecommuting") else "",
            "posted_at": j.get("published_on", ""),
        })
    return out


# --- Workday ----------------------------------------------------------------
def workday(c: dict, q: str = "designer") -> list[dict]:
    """c needs host (e.g. adobe.wd5.myworkdayjobs.com), slug (tenant) and site."""
    base = f"https://{c['host']}/wday/cxs/{c['slug']}/{c['site']}"
    out, offset = [], 0
    while True:
        d = _http(f"{base}/jobs", {"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": q})
        posts = d.get("jobPostings", []) or []
        for j in posts:
            path = j.get("externalPath", "")
            loc = j.get("locationsText", "")
            wp = ""
            # "3 Locations" tells us nothing: ask the detail endpoint (only for designer hits).
            if loc.endswith("Locations") or not loc:
                try:
                    info = _http(f"{base}{path}", retries=1).get("jobPostingInfo", {})
                    loc = " | ".join([info.get("location", "")] + list(info.get("additionalLocations", []) or []))
                    wp = _wp(info.get("remoteType", ""))
                except FetchError:
                    pass
            out.append({
                "id": path.rsplit("_", 1)[-1] or path,
                "title": j.get("title", ""),
                "url": f"https://{c['host']}/en-US/{c['site']}{path}",
                "location": loc,
                "workplace": wp,
                "posted_at": "",  # Workday only says "Posted Today"; first_seen covers it
            })
        offset += 20
        if not posts or offset >= min(d.get("total", 0) or 0, 200):
            return out


FETCHERS = {
    "greenhouse": greenhouse,
    "lever": lever,
    "ashby": ashby,
    "smartrecruiters": smartrecruiters,
    "workable": workable,
    "workday": workday,
}


def fetch(company: dict) -> list[dict]:
    fn = FETCHERS.get(company["ats"])
    if not fn:
        raise FetchError(f"unknown ats {company['ats']!r}")
    return fn(company)
