"""Design Radar CLI.

    python -m radar scan            fetch every careers feed, update the board, send alerts
    python -m radar watch [secs]    scan forever (default every 180 s) — for a laptop or VPS
    python -m radar check           test every company feed and report which ones answer
    python -m radar discover NAME…  find which careers system a company uses
    python -m radar test-alert      send a sample alert to every configured channel
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import ats, match, notify, store

COMPANIES = Path(__file__).resolve().parent.parent / "config" / "companies.json"


def companies() -> list[dict]:
    on_ci = bool(os.getenv("GITHUB_ACTIONS"))
    return [c for c in json.loads(COMPANIES.read_text())["companies"]
            if c.get("enabled", True) and not (on_ci and c.get("ci") is False)]


def _scan_one(c: dict) -> tuple[dict, list[dict], int, str]:
    try:
        raw = ats.fetch(c)
    except Exception as e:
        return c, [], 0, str(e)[:200]
    hits = [m for m in (match.evaluate(r) for r in raw) if m]
    return c, hits, len(raw), ""


def scan(quiet: bool = False) -> list[dict]:
    db = store.load()
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(_scan_one, companies()))
    fresh, sources = [], []
    for c, hits, n, err in results:
        fresh += store.merge(db, c, hits, ok=not err)
        sources.append({"name": c["name"], "ats": c["ats"], "ok": not err,
                        "error": err, "postings": n, "matches": len(hits)})
    db["sources"] = sorted(sources, key=lambda s: (s["ok"], s["name"].lower()))
    db["last_scan_seconds"] = round(time.time() - t0, 1)
    alert_errors = notify.send(fresh)
    db["alert_errors"] = alert_errors
    wrote = store.save(db)
    if not quiet:
        ok = sum(s["ok"] for s in sources)
        active = sum(j["active"] for j in db["jobs"])
        print(f"{ok}/{len(sources)} feeds ok · {active} open matches · {len(fresh)} new · "
              f"{db['last_scan_seconds']}s" + ("" if wrote else " · board unchanged"))
        for j in fresh:
            print(f"  NEW  {j['company']}: {j['title']} [{j['location']}]")
        for e in alert_errors:
            print(f"  alert failed: {e}", file=sys.stderr)
    return fresh


def check() -> None:
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(_scan_one, companies()))
    bad = 0
    for c, hits, n, err in sorted(results, key=lambda r: (not r[3], r[0]["name"].lower())):
        status = f"FAIL {err}" if err else f"ok   {n:4d} postings, {len(hits)} matches"
        bad += bool(err)
        print(f"{c['name'][:28]:28s} {c['ats']:15s} {status}")
    print(f"\n{len(results) - bad}/{len(results)} feeds answered")


def _slugs(name: str) -> list[str]:
    base = re.sub(r"[^a-z0-9 ]", "", name.lower()).split()
    cands = ["".join(base), "-".join(base), base[0] if base else ""]
    cands += [s + suf for s in cands[:1] for suf in ("india", "hq", "jobs", "careers", "inc", "tech")]
    return [s for s in dict.fromkeys(cands) if s]


def discover(names: list[str]) -> None:
    probes = ["greenhouse", "lever", "ashby", "smartrecruiters", "workable"]
    for name in names:
        found = []
        for slug in _slugs(name):
            for kind in probes:
                try:
                    n = len(ats.FETCHERS[kind]({"slug": slug}))
                    found.append((kind, slug, n))
                except Exception:
                    pass
        if found:
            for kind, slug, n in found:
                print(f'{name}: {{"name": "{name}", "ats": "{kind}", "slug": "{slug}"}}   # {n} postings')
        else:
            print(f"{name}: not found on greenhouse/lever/ashby/smartrecruiters/workable "
                  "(may use Workday or a custom site)")


def test_alert() -> None:
    channels = notify.configured()
    if not channels:
        sys.exit("No alert channel is configured. For Telegram, set the TELEGRAM_BOT_TOKEN and "
                 "TELEGRAM_CHAT_ID secrets (Settings → Secrets and variables → Actions).")
    sample = {"company": "Design Radar", "title": "Test alert: if you can read this, alerts work",
              "location": "Bengaluru", "region": "bangalore", "workplace": "hybrid",
              "url": "https://snjtkadyan.github.io/design-radar/"}
    errors = notify.send([sample])
    for e in errors:
        print(f"FAILED  {e}", file=sys.stderr)
    for c in channels:
        if not any(e.startswith(c) for e in errors):
            print(f"sent    {c}")
    if errors:
        sys.exit(1)


def main(argv: list[str]) -> None:
    cmd = argv[0] if argv else "scan"
    if cmd == "scan":
        scan()
    elif cmd == "watch":
        every = int(argv[1]) if len(argv) > 1 else 180
        while True:
            try:
                scan()
            except Exception as e:
                print(f"scan failed: {e}", file=sys.stderr)
            time.sleep(every)
    elif cmd == "check":
        check()
    elif cmd == "discover":
        discover(argv[1:])
    elif cmd == "test-alert":
        test_alert()
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
