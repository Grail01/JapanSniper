"""Nintendo Museum (museum-tickets.nintendo.com).

The calendar page embeds the sale-period list (drawing = type 2, first-come = type 3); the JSON
calendar API gives per-day status. Returned/leftover tickets show up as days flipping back to
sale_status 1 during first-come periods.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date

from sniper.core import Slot

BASE = "https://museum-tickets.nintendo.com"
CAL_URL = f"{BASE}/en/calendar"
PERIODS = re.compile(r':enabled-ticket-sale-period-list="([^"]*)"')
DRAWING, FIRST_COME = 2, 3
API_HEADERS = {"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"}


def _overlaps(start: date, end: date, watch: dict) -> bool:
    lo, hi = watch.get("date_from"), watch.get("date_to")
    return not ((hi and start > hi) or (lo and end < lo))


def check(watch: dict, http) -> list[Slot]:
    page = http.get(CAL_URL, timeout=30)
    page.raise_for_status()
    m = PERIODS.search(page.text)
    if not m:
        raise RuntimeError("sale-period list not found on calendar page (markup changed?)")
    periods = json.loads(html.unescape(m.group(1)))

    slots, today = [], date.today()
    for p in periods:
        start = date.fromisoformat(p["admissionStartDate"])
        end = date.fromisoformat(p["admissionEndDate"])
        if not p.get("isValid", True) or not _overlaps(start, end, watch):
            continue
        if p["salePeriodType"] == DRAWING and watch.get("notify_drawings", True):
            slots.append(Slot(
                key=f"drawing|{p['ticketSalePeriodId']}",
                text=f"Nintendo Museum drawing open for {start:%b %Y} visits "
                     f"(closes {p['applicationEndAt'][:10]})",
                url=CAL_URL,
            ))
        elif p["salePeriodType"] == FIRST_COME:
            r = http.get(f"{BASE}/api/calendar", params={"target_year": start.year, "target_month": start.month},
                         headers=API_HEADERS, timeout=30)
            r.raise_for_status()
            for d, info in r.json()["data"]["calendar"].items():
                day = date.fromisoformat(d)
                if (day > today and info.get("apply_type") == FIRST_COME and info.get("sale_status") == 1
                        and info.get("open_status") == 1 and not info.get("is_temporary_closure")):
                    slots.append(Slot(key=f"day|{d}", text=f"Nintendo Museum {day:%a %d %b}: tickets available",
                                      url=CAL_URL, day=day))
    return slots
