"""Imperial Household Agency visits (sankan.kunaicho.go.jp): server-rendered month tables.

A bookable slot is an <a class="c-table__time" href="/register/user?visit_frame_id=FFYYMMDDHHMM">
followed by the remaining-seat count; full slots are plain <span>s. Note: Kyoto sites run a
per-day lottery when a day is oversubscribed, so "open" means you can apply, not a guarantee.
"""
from __future__ import annotations

import re
from datetime import date

from sniper.core import Slot

BASE = "https://sankan.kunaicho.go.jp"
FACILITIES = {
    "tokyo-palace": (1001, "Tokyo Imperial Palace tour"),
    "sento": (3201, "Sento Imperial Palace"),
    "katsura": (4201, "Katsura Imperial Villa"),
    "shugakuin": (5201, "Shugakuin Imperial Villa"),
}
MONTH_LINK = re.compile(r'href="/register/frame/(\d+)\?ym=(\d{6})"')
OPEN_SLOT = re.compile(
    r'<a[^>]*visit_frame_id=(\d{12})[^>]*>\s*(\d{1,2}:\d{2})\s*</a>\s*'
    r'<span[^>]*c-table__seats[^>]*>\s*[（(](\d+)(?:人)?[）)]'  # ja: （18人）, en: (18)
)


def parse_month(html: str, label: str, min_seats: int) -> list[Slot]:
    slots = []
    for frame_id, time, seats in OPEN_SLOT.findall(html):
        if int(seats) < min_seats:
            continue
        yy, mm, dd = int(frame_id[2:4]), int(frame_id[4:6]), int(frame_id[6:8])
        day = date(2000 + yy, mm, dd)
        slots.append(Slot(
            key=f"{frame_id}",
            text=f"{label} {day:%a %d %b} {time} ({seats} seats)",
            url=f"{BASE}/register/user?visit_frame_id={frame_id}",
            day=day,
        ))
    return slots


def check(watch: dict, http) -> list[Slot]:
    fid, label = FACILITIES[watch["facility"]]
    min_seats = int(watch.get("party_size", 1))
    month_page = http.get(f"{BASE}/register/month/{fid}?locale=en", timeout=30)
    month_page.raise_for_status()
    months = sorted({ym for f, ym in MONTH_LINK.findall(month_page.text) if int(f) == fid})
    if not months:
        raise RuntimeError("no open months found on month page (markup changed?)")
    lo, hi = watch.get("date_from"), watch.get("date_to")
    slots = []
    for ym in months:
        first = date(int(ym[:4]), int(ym[4:]), 1)
        if (hi and first > hi) or (lo and (first.year, first.month) < (lo.year, lo.month)):
            continue  # skip months outside the window to keep requests low
        r = http.get(f"{BASE}/register/frame/{fid}?ym={ym}", timeout=30)
        r.raise_for_status()
        if "c-table__date" not in r.text:
            raise RuntimeError(f"calendar table missing for {ym} (markup changed?)")
        slots += parse_month(r.text, label, min_seats)
    return slots
