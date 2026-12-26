"""Trip (A → B) logic for ha-entur-skyss.

Pure Python, no Home Assistant imports: builds the journey planner query and
turns the raw response into sensor attributes. Kept separate so it can be
tested against the live API without a running Home Assistant.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime

TRIP_QUERY = """
query ($from: String!, $to: String!, $num: Int!, $window: Int!, $when: DateTime) {
  trip(
    from: { place: $from }
    to: { place: $to }
    dateTime: $when
    numTripPatterns: $num
    searchWindow: $window
  ) {
    tripPatterns {
      expectedStartTime
      expectedEndTime
      legs {
        mode
        distance
        expectedStartTime
        expectedEndTime
        aimedStartTime
        realtime
        line { publicCode name transportMode authority { name } }
        fromPlace { name }
        toPlace { name }
        serviceJourney { id }
        fromEstimatedCall { cancellation destinationDisplay { frontText } }
        situations { summary { value language } description { value language } }
      }
    }
  }
}
"""

# Search this far ahead so evenings still find tomorrow's first trip
SEARCH_WINDOW_MINUTES = 720
# Ask for more patterns than we show: duplicates are removed afterwards
QUERY_PATTERNS = 10

# When several legs are shared equally often, the rarer mode is the critical one
MODE_RANK = {"water": 5, "air": 4, "rail": 3, "coach": 2, "bus": 1}


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _minutes(delta) -> int:
    return int(delta.total_seconds() // 60)


def _pick_text(texts: list[dict] | None) -> str:
    """Norwegian text if there is one, otherwise the first; whitespace collapsed."""
    texts = texts or []
    nb = [t for t in texts if t.get("language") in ("no", "nb", "nob")]
    value = (nb or texts or [{}])[0].get("value") or ""
    return " ".join(value.split())


def _situations(leg: dict) -> list[str]:
    result = []
    for sit in leg.get("situations") or []:
        text = _pick_text(sit.get("summary"))
        # Some operators (Norled) only send a label like "Ruteinfo: " as the
        # summary and put the message itself in the description
        if not text or text.endswith(":"):
            description = _pick_text(sit.get("description"))
            text = f"{text} {description}".strip() if description else ""
        if text and text not in result:
            result.append(text)
    return result


def _transit_legs(pattern: dict) -> list[dict]:
    return [leg for leg in pattern["legs"] if leg["mode"] != "foot"]


def _leg_attr(leg: dict) -> dict:
    line = leg.get("line") or {}
    call = leg.get("fromEstimatedCall") or {}
    delay = _minutes(_ts(leg["expectedStartTime"]) - _ts(leg["aimedStartTime"]))
    return {
        "mode": leg["mode"],
        "line": line.get("publicCode") or "",
        "line_name": line.get("name") or "",
        "operator": (line.get("authority") or {}).get("name") or "",
        "destination": (call.get("destinationDisplay") or {}).get("frontText") or "",
        "from": leg["fromPlace"]["name"],
        "to": leg["toPlace"]["name"],
        "departure_time": leg["expectedStartTime"],
        "arrival_time": leg["expectedEndTime"],
        "delay": delay,
        "realtime": bool(leg.get("realtime")),
        "cancelled": bool(call.get("cancellation")),
        "situations": _situations(leg),
    }


def _transfers(transit: list[dict], all_legs: list[dict]) -> list[dict]:
    """Margin at each change: time between legs minus the walking in between."""
    result = []
    for prev, nxt in zip(transit, transit[1:]):
        gap = _minutes(_ts(nxt["expectedStartTime"]) - _ts(prev["expectedEndTime"]))
        i, j = all_legs.index(prev), all_legs.index(nxt)
        walk = sum(
            _minutes(_ts(leg["expectedEndTime"]) - _ts(leg["expectedStartTime"]))
            for leg in all_legs[i + 1 : j]
        )
        result.append(
            {"at": nxt["fromPlace"]["name"], "wait": gap, "walk": walk, "margin": gap - walk}
        )
    return result


def _dedupe(patterns: list[dict], tight_minutes: int) -> list[dict]:
    """Same arrival time: keep the one that leaves last (less waiting), plus the
    latest one without a tight change if the first is risky."""
    by_arrival: dict[str, list[dict]] = {}
    for p in patterns:
        by_arrival.setdefault(p["end"], []).append(p)
    keep = []
    for group in by_arrival.values():
        group.sort(key=lambda p: p["start"], reverse=True)
        keep.append(group[0])
        if group[0]["tight"]:
            safe = next((p for p in group[1:] if not p["tight"]), None)
            if safe:
                keep.append(safe)
    return sorted(keep, key=lambda p: (p["start"], p["end"]))


def first_start(data: dict) -> str | None:
    """Earliest start among patterns with at least one vehicle leg."""
    raw = (((data or {}).get("data") or {}).get("trip") or {}).get("tripPatterns") or []
    starts = [p["expectedStartTime"] for p in raw if _transit_legs(p)]
    return min(starts, key=_ts) if starts else None


def needs_later_check(result: dict, now: datetime) -> str | None:
    """If the trip list ends today, return the start of its last trip: the caller
    then searches from just after it to learn whether that was the day's last."""
    trips = result["trips"]
    if not trips:
        return None
    today = now.date()
    if any(_ts(p["start"]).date() > today for p in trips):
        return None
    return trips[-1]["start"]


def parse_trips(
    data: dict,
    now: datetime,
    tight_minutes: int = 5,
    long_wait_minutes: int = 30,
    ticket_minutes: int = 0,
    max_trips: int = 5,
    later_checked: bool = False,
    later_start: str | None = None,
) -> dict:
    """Turn a journey planner `trip` response into sensor state + attributes.

    later_checked/later_start: result of an extra search after the last trip in
    the list (see needs_later_check); later_start None means nothing was found.
    """
    raw = (((data or {}).get("data") or {}).get("trip") or {}).get("tripPatterns") or []
    raw = [p for p in raw if _transit_legs(p)]

    # How many patterns each vehicle journey appears in → the shared bottleneck
    shared = Counter(
        leg["serviceJourney"]["id"]
        for p in raw
        for leg in _transit_legs(p)
        if leg.get("serviceJourney")
    )

    patterns = []
    for p in raw:
        transit = _transit_legs(p)
        crit = max(
            range(len(transit)),
            key=lambda i: (
                shared[(transit[i].get("serviceJourney") or {}).get("id")],
                MODE_RANK.get(transit[i]["mode"], 0),
                i,  # later leg wins a full tie: missing it hurts more
            ),
        )
        transfers = _transfers(transit, p["legs"])
        margins = [t["margin"] for t in transfers]
        longest = max(transfers, key=lambda t: t["margin"], default=None)
        legs = [_leg_attr(leg) for leg in transit]
        # A ticket must be valid when boarding the last vehicle
        ticket_needed = _minutes(
            _ts(transit[-1]["expectedStartTime"]) - _ts(transit[0]["expectedStartTime"])
        )
        patterns.append(
            {
                "start": p["expectedStartTime"],
                "end": p["expectedEndTime"],
                "duration": _minutes(_ts(p["expectedEndTime"]) - _ts(p["expectedStartTime"])),
                "changes": len(transit) - 1,
                "legs": legs,
                "transfers": transfers,
                "min_margin": min(margins) if margins else None,
                "tight": any(m < tight_minutes for m in margins),
                "longest_wait": (
                    {"at": longest["at"], "minutes": longest["margin"]} if longest else None
                ),
                "long_wait": any(m >= long_wait_minutes for m in margins),
                "ticket_needed": ticket_needed,
                "ticket_too_short": bool(ticket_minutes) and ticket_needed > ticket_minutes,
                "critical_leg": crit,
                "cancelled": any(leg["cancelled"] for leg in legs),
                "situations": sorted({s for leg in legs for s in leg["situations"]}),
            }
        )

    patterns = [p for p in _dedupe(patterns, tight_minutes) if _ts(p["start"]) >= now][:max_trips]

    today = now.date()
    todays = [p for p in patterns if _ts(p["start"]).date() == today]
    if any(_ts(p["start"]).date() > today for p in patterns):
        day_ends_in_list = True
    elif later_checked:
        day_ends_in_list = later_start is None or _ts(later_start).date() > today
    else:
        day_ends_in_list = False  # unknown: never claim "last" without proof
    for p in patterns:
        p["last_today"] = day_ends_in_list and bool(todays) and p is todays[-1]

    first = patterns[0] if patterns else None
    return {
        "state": _minutes(_ts(first["start"]) - now) if first else None,
        "trips": patterns,
        "next_trip_today": bool(first) and _ts(first["start"]).date() == today,
    }
