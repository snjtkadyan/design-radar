"""Decide whether a posting is a Senior Product Designer role in Bangalore or remote-from-India."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

PROFILE = Path(__file__).resolve().parent.parent / "config" / "profile.json"

LEVELS = [  # first hit wins, so the most specific come first
    ("principal", r"\bprincipal\b"),
    ("staff", r"\bstaff\b"),
    ("manager", r"\b(manager|mgr)\b"),
    ("lead", r"\blead\b"),
    ("senior", r"\b(senior|sr\.?|iii|iv|3|4|level\s*3|l3|l4)\b"),
    ("mid", r"\b(ii|2|level\s*2|l2)\b"),
]
INDIA = re.compile(r"\bindia\b", re.I)
OTHER_INDIAN_CITIES = re.compile(
    r"\b(mumbai|pune|hyderabad|chennai|delhi|new delhi|gurgaon|gurugram|noida|kolkata|ahmedabad|"
    r"jaipur|kochi|coimbatore|chandigarh|indore|mysore|mysuru|thiruvananthapuram|trivandrum)\b", re.I)
REMOTE = re.compile(r"\b(remote|work from home|wfh|distributed|anywhere|home[- ]based)\b", re.I)
HYBRID = re.compile(r"\bhybrid\b", re.I)
ONSITE = re.compile(r"\b(on-?site|in[- ]office|office[- ]based|wfo)\b", re.I)


@lru_cache(maxsize=1)
def profile() -> dict:
    p = json.loads(PROFILE.read_text())
    rx = lambda key: [re.compile(x, re.I) for x in p.get(key, [])]
    return {
        **p,
        "_role": rx("role_patterns"),
        "_excl": rx("exclude_patterns"),
        "_blr": rx("bangalore_patterns"),
        "_ok": rx("remote_ok_regions"),
        "_block": rx("remote_blocked_regions"),
    }


def _any(patterns, text: str) -> bool:
    return any(p.search(text) for p in patterns)


def level_of(title: str) -> str:
    t = title.lower()
    for name, rx in LEVELS:
        if re.search(rx, t):
            return name
    return "unspecified"


def is_role(title: str) -> bool:
    p = profile()
    return _any(p["_role"], title) and not _any(p["_excl"], title)


def classify_location(location: str, workplace: str, title: str = "") -> tuple[str, str] | None:
    """Return (region, workplace) or None if the posting is out of scope.

    region:    "bangalore" | "remote" | "india"
    workplace: "remote" | "hybrid" | "onsite" | ""   (refined from the text when the feed is silent)
    """
    p = profile()
    text = f"{location} {title}"
    wp = workplace
    if not wp:
        if HYBRID.search(text):
            wp = "hybrid"
        elif REMOTE.search(text):
            wp = "remote"
        elif ONSITE.search(text):
            wp = "onsite"

    if _any(p["_blr"], location):
        # A role listed in Bangalore *and* "remote" is effectively remote-from-India.
        return ("bangalore", wp)

    if wp == "remote" or REMOTE.search(location):
        loc = REMOTE.sub(" ", location)
        if _any(p["_ok"], location) or INDIA.search(loc) or OTHER_INDIAN_CITIES.search(loc):
            return ("remote", "remote")
        if _any(p["_block"], loc):
            return None
        if re.search(r"[a-z]{3,}", loc, re.I):  # names some other place we don't know about
            return None
        return ("remote", "remote")  # bare "Remote"

    if p.get("include_india_unspecified") and INDIA.search(location) \
            and not OTHER_INDIAN_CITIES.search(location):
        return ("india", wp)  # "India" with no city: often Bangalore, worth a look
    return None


def evaluate(posting: dict) -> dict | None:
    """Annotate a raw posting with region / workplace / level, or return None if it isn't a fit."""
    title = posting.get("title", "")
    if not is_role(title):
        return None
    loc = classify_location(posting.get("location", ""), posting.get("workplace", ""), title)
    if not loc:
        return None
    level = level_of(title)
    if level not in profile()["levels_wanted"]:
        return None
    region, wp = loc
    return {**posting, "region": region, "workplace": wp, "level": level}
