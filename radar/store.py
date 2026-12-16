"""The board's data file (docs/data/jobs.json) and its RSS feed. Git history is the audit log."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "docs" / "data" / "jobs.json"
FEED = ROOT / "docs" / "feed.xml"
KEEP_CLOSED_DAYS = 21
NEW_IF_POSTED_WITHIN = timedelta(days=3)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load() -> dict:
    if DATA.exists():
        return json.loads(DATA.read_text())
    return {"generated_at": None, "scanned": {}, "sources": [], "jobs": []}


def _older_than(iso: str | None, age: timedelta) -> bool:
    try:
        ts = datetime.fromisoformat((iso or "").replace("Z", "+00:00"))
    except ValueError:
        return False  # no date from the source: trust first_seen
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - ts > age


def merge(db: dict, company: dict, matches: list[dict], ok: bool) -> list[dict]:
    """Fold one company's current matches into the db. Returns postings never seen before.

    The first successful scan of a company is a baseline: its existing roles are recorded
    but not announced as new, so adding 100 companies doesn't fire 100 alerts.
    """
    t = now()
    key = f"{company['ats']}:{company['slug']}"
    baseline = key not in db["scanned"]
    if ok and baseline:
        db["scanned"][key] = t
    by_uid = {j["uid"]: j for j in db["jobs"]}
    fresh, live = [], set()
    for m in matches:
        uid = f"{key}:{m['id']}"
        live.add(uid)
        j = by_uid.get(uid)
        if j:
            j.update({k: m[k] for k in ("title", "url", "location", "workplace", "region", "level")})
            j.update(last_seen=t, active=True)
            j.pop("closed_at", None)
            continue
        # A job we have never seen but which the careers page says is weeks old only just started
        # matching (e.g. profile.json was edited). List it, but don't announce it as new.
        old = _older_than(m.get("posted_at"), NEW_IF_POSTED_WITHIN)
        j = {
            "uid": uid, "company": company["name"], "ats": company["ats"],
            **{k: m[k] for k in ("title", "url", "location", "workplace", "region", "level", "posted_at")},
            "first_seen": t, "last_seen": t, "active": True, "baseline": baseline or old,
        }
        db["jobs"].append(j)
        by_uid[uid] = j
        if not j["baseline"]:
            fresh.append(j)
    if ok:  # only a successful fetch can tell us a posting was taken down
        for j in db["jobs"]:
            if j["uid"].startswith(key + ":") and j["active"] and j["uid"] not in live:
                j.update(active=False, closed_at=t)
    return fresh


def _fingerprint(db: dict) -> str:
    """What a visitor would notice. Timestamps and posting counts are left out."""
    jobs = sorted((j["uid"], j["active"], j["title"], j["location"], j["workplace"], j["level"])
                  for j in db.get("jobs", []))
    src = sorted((s["name"], s["ok"]) for s in db.get("sources", []))
    return json.dumps([jobs, src, sorted(db.get("scanned", {}))])


def save(db: dict, force: bool = False) -> bool:
    """Write the board if anything visible changed. Returns True when it wrote."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=KEEP_CLOSED_DAYS)).isoformat()
    db["jobs"] = [j for j in db["jobs"] if j["active"] or j.get("closed_at", "9") > cutoff]
    db["jobs"].sort(key=lambda j: (j["active"], j["first_seen"]), reverse=True)
    if not force and DATA.exists() and _fingerprint(json.loads(DATA.read_text())) == _fingerprint(db):
        return False
    db["generated_at"] = now()
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(db, indent=1, ensure_ascii=False) + "\n")
    write_feed(db)
    return True


def write_feed(db: dict) -> None:
    items = []
    for j in [j for j in db["jobs"] if j["active"] and not j["baseline"]][:100]:
        pub = datetime.fromisoformat(j["first_seen"]).strftime("%a, %d %b %Y %H:%M:%S +0000")
        items.append(
            f"<item><title>{escape(j['company'] + ' — ' + j['title'])}</title>"
            f"<link>{escape(j['url'])}</link><guid isPermaLink=\"false\">{escape(j['uid'])}</guid>"
            f"<pubDate>{pub}</pubDate><description>{escape(j['location'])}</description></item>")
    FEED.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
        "<title>Design Radar — Senior Product Designer roles, Bangalore &amp; Remote</title>"
        "<link>https://github.com</link><description>New roles straight from company careers pages"
        f"</description>{''.join(items)}</channel></rss>\n")
