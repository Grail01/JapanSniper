"""Grand Sumo tickets (Ticket Oosumo, sumo.pia.jp). Server-rendered HTML, no login to view.

Per ticket type (eventCd/rlsCd, which change every tournament; see ticket01.jsp) two pages:
- ticketInformation.do: one cell per day; class "td_base_normal" = buyable, "td_base_normal_out" = sold out.
- resale block: official fixed-price resale (first come, first served), the main way returns reappear.
"""
from __future__ import annotations

import re
from datetime import date

from sniper.core import Slot

BASE = "https://sumo.pia.jp"
DAY_HEADER = re.compile(r"(\d{4})/\s*<strong>(\d{1,2})/(\d{1,2})\(")
BUYABLE = re.compile(r'<td class="td_base_normal" id="(\d+_\d+)">.*?<label id="zone_name_\1">([^<]+)</label>', re.S)
RESALE_MARKER = "RESALE BLOCK DO NOT REMOVE"
NO_RESALE = "リセール申込がありません"
TAGS = re.compile(r"<!--.*?-->|<[^>]+>", re.S)
MONTH_DAY = re.compile(r"(?:\d{4}/)?(?<!\d)(\d{1,2})/(\d{1,2})(?![\d/])")  # 1/22 or 2027/1/22


def parse_sales(html: str, label: str, url: str) -> list[Slot]:
    heads = list(DAY_HEADER.finditer(html))
    if not heads:
        raise RuntimeError(f"{label}: no day headers on ticket page (markup changed?)")
    slots = []
    for i, h in enumerate(heads):
        day = date(int(h[1]), int(h[2]), int(h[3]))
        section = html[h.end(): heads[i + 1].start() if i + 1 < len(heads) else len(html)]
        for cell, zone in BUYABLE.findall(section):
            zone = zone.strip()
            slots.append(Slot(key=f"sale|{label}|{day}|{zone}", text=f"Sumo {day:%a %d %b}: {zone} on sale",
                              url=url, day=day))
    return slots


def parse_resale(html: str, label: str, url: str, year: int) -> list[Slot]:
    if RESALE_MARKER not in html:
        raise RuntimeError(f"{label}: resale block marker missing (markup changed?): {html[:120]!r}")
    if NO_RESALE in html:
        return []
    days = {date(year, int(m), int(d)) for m, d in MONTH_DAY.findall(TAGS.sub(" ", html))
            if 1 <= int(m) <= 12 and 1 <= int(d) <= 31}
    if not days:  # listing present but no date we can read: report it unfiltered
        return [Slot(key=f"resale|{label}|?", text=f"Sumo resale: {label} listed (date unknown)", url=url)]
    return [Slot(key=f"resale|{label}|{d}", text=f"Sumo resale: {label} for {d:%a %d %b} (first come, first served)",
                 url=url, day=d) for d in sorted(days)]


def check(watch: dict, http) -> list[Slot]:
    year = (watch.get("date_from") or date.today()).year
    slots = []
    for event, rls, label in watch["tickets"]:
        url = f"{BASE}/ticketInformation.do?eventCd={event}&rlsCd={rls}"
        page = http.get(url, timeout=30)
        page.raise_for_status()
        page.encoding = page.encoding or "utf-8"
        slots += parse_sales(page.text, label, url)
        for attempt in range(2):  # the resale fragment very occasionally comes back without its content
            block = http.get(f"{BASE}/resale/purchase/block.do", timeout=30, params={
                "rb_eventCd": event, "rb_rlsCd": rls, "pageType": "rls", "saleStatus": 19,
                "eventCd": event, "rlsCd": rls})
            block.raise_for_status()
            if RESALE_MARKER in block.text:
                break
        slots += parse_resale(block.text, label, url, year)
    return slots
