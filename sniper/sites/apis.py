"""Sites with public read-only JSON availability APIs: Nissan Heritage (Coubic), SHIBUYA SKY
(Linktivity ars-neo), teamLab Borderless (ticket.teamlab.art)."""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone

from sniper.core import Slot

JST = timezone(timedelta(hours=9))


def _months_ahead(n: int) -> list[date]:
    first = date.today().replace(day=1)
    out = []
    for _ in range(n):
        out.append(first)
        first = (first + timedelta(days=32)).replace(day=1)
    return out


# --- Nissan Heritage Collection tour -------------------------------------------------------
NISSAN = "https://coubic.com"


def nissan(watch: dict, http) -> list[Slot]:
    need = int(watch.get("party_size", 1))
    slots = []
    for first in _months_ahead(3):  # API rejects windows longer than ~7 weeks: query per month
        last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        r = http.get(f"{NISSAN}/api/v2/merchants/nissan-heritage-tour/booking_events", timeout=30, params={
            "renderer": "fullcalendar",
            "start": f"{first}T00:00:00+09:00", "end": f"{last}T23:59:59+09:00"})
        r.raise_for_status()
        for ev in r.json():
            if (ev.get("vacancy") or 0) < need:
                continue
            start = datetime.strptime(ev["start"], "%Y-%m-%d %H:%M")
            slots.append(Slot(key=f"{ev['start']}|{ev.get('title', '')}",
                              text=f"Nissan Heritage {start:%a %d %b %H:%M} {ev.get('title', '')} "
                                   f"({ev['vacancy']} left)",
                              url=NISSAN + ev["url"], day=start.date()))
    return slots


# --- SHIBUYA SKY -----------------------------------------------------------------------------
SKY_API = "https://api.ars-neo.triplabo.com/v1/products/EN"
SKY_PRODUCT = "prod_agqchhbawn64ljait24jy4xvm4"  # SHIBUYA SKY Admission Ticket (WEB), English
SKY_HEADERS = {"grpc-metadata-agent": "shibuyasky-ticket"}


def shibuya_sky(watch: dict, http) -> list[Slot]:
    product = watch.get("product_id", SKY_PRODUCT)
    need = int(watch.get("party_size", 1))
    p = http.get(f"{SKY_API}/{product}", headers=SKY_HEADERS, timeout=30)
    p.raise_for_status()
    content = p.json()["product"]["product_content"]  # ids change when the product is renewed
    start = max(date.today(), watch.get("date_from") or date.today())
    end = watch.get("date_to") or start + timedelta(days=30)
    r = http.get(f"{SKY_API}/{product}/calendar", headers=SKY_HEADERS, timeout=30, params={
        "product_content_id": content["id"], "activity_id": content["activity"]["id"],
        "target_date_from.year": start.year, "target_date_from.month": start.month, "target_date_from.day": start.day,
        "target_date_to.year": end.year, "target_date_to.month": end.month, "target_date_to.day": end.day,
        "display_currency": "JPY"})
    r.raise_for_status()
    url = f"https://shibuyasky-ticket.triplabo.jp/en/product/{product}"
    slots = []
    for d in r.json()["activity_calendar"]["daily_availabilities"]:
        day = date.fromisoformat(d["date"])
        for t in d.get("time_availabilities", []):
            if any(pa.get("status") == "AVAILABILITY_STATUS_OK" and (pa.get("allotment_quantity") or 0) >= need
                   for pa in t.get("plan_availabilities", [])):
                slots.append(Slot(key=f"{d['date']}|{t['time']}", text=f"SHIBUYA SKY {day:%a %d %b} {t['time']}",
                                  url=url, day=day))
    return slots


# --- teamLab Borderless (Azabudai) ---------------------------------------------------------
BORDERLESS = "https://borderless-azabudai.ticket.teamlab.art"
BORDERLESS_ENTRANCE = "886E0TDSCQ778NS3L6F5P6Q4D71SEVIMS6F62GCH41AVC94TH5HNLAW4LKLGM24I"


def teamlab_borderless(watch: dict, http) -> list[Slot]:
    cfg = http.get(f"{BORDERLESS}/api/v1/configurations", timeout=30)
    cfg.raise_for_status()
    period = {c["key"]: c["value"] for c in cfg.json()}["Calendar_Period"]  # last month on sale, "2027-02"
    y, m = map(int, period.split("-"))
    last = (date(y, m, 1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    r = http.get(f"{BORDERLESS}/api/v1/products/stocks-statuses", timeout=30, params={
        "from": date.today().isoformat(), "to": last.isoformat(),
        "product_uuid": watch.get("product_uuid", BORDERLESS_ENTRANCE)})
    r.raise_for_status()
    uuid, need = watch.get("product_uuid", BORDERLESS_ENTRANCE), int(watch.get("party_size", 1))
    lo, hi = watch.get("date_from"), watch.get("date_to")
    days = [date.fromisoformat(rec["date"][:10]) for rec in r.json()["records"]
            if rec.get("stock_status") not in ("closed", "sold_out") and not rec.get("is_sold_out_display_product")]
    days = [d for d in days if (not lo or d >= lo) and (not hi or d <= hi)][:14]  # drill-down call budget
    slots = []
    for day in days:  # per-day search gives stock per entry time
        s = http.get(f"{BORDERLESS}/api/v1/products/search", timeout=30,
                     params={"from": day.isoformat(), "to": day.isoformat(), "lang": "en"})
        s.raise_for_status()
        for product in s.json().get(day.isoformat(), []):
            if product.get("uuid") != uuid:
                continue
            for span in product.get("time_spans", []):
                if (span.get("stock_count") or 0) >= need:
                    slots.append(Slot(key=f"{day}|{span['start_str']}",
                                      text=f"teamLab Borderless {day:%a %d %b} {span['start_str']} "
                                           f"({span['stock_count']} left)",
                                      url=f"{BORDERLESS}/#/?lang=en", day=day))
    return slots


# --- Kirby Café TOKYO ------------------------------------------------------------------------
KIRBY = "https://kirbycafe-reserve.com"
KIRBY_TOKYO = "86a8f669-89ca-4628-b36c-d5065924c80e"  # shopId the booking app looks up for "Tokyo"


def kirby_cafe(watch: dict, http) -> list[Slot]:
    """Public per-party-size calendar JSON: null = not offered/not released, 0 = full, >=1 = free tables.
    Next month's bookings open on the 10th at 18:00 JST; booking needs an account made in advance."""
    shop, size = watch.get("shop_id", KIRBY_TOKYO), int(watch.get("party_size", 1))
    lo = watch.get("date_from") or date.today()
    hi = watch.get("date_to") or lo + timedelta(days=60)
    now = datetime.now(JST)
    months, m = [], lo.replace(day=1)
    while m <= hi:
        months.append(m)
        m = (m + timedelta(days=32)).replace(day=1)
    slots = []
    for m in months:
        r = http.get(f"{KIRBY}/calendar/data/{shop}/{m:%Y-%m}/{size}.json", timeout=30)
        if r.status_code in (403, 404, 503) and "json" not in r.headers.get("Content-Type", ""):
            continue  # month not published yet
        r.raise_for_status()
        for d, times in r.json()["calendar"].items():
            day = date.fromisoformat(d)
            for t, free in times.items():
                start = datetime.fromisoformat(f"{d}T{t}").replace(tzinfo=JST)
                if isinstance(free, int) and free >= 1 and start > now:
                    slots.append(Slot(key=f"{d}|{t}", text=f"Kirby Café Tokyo {day:%a %d %b} {t} (table for {size})",
                                      url=f"{KIRBY}/user/calendar", day=day))
    return slots


# --- Any public file/page: alert when its content changes ------------------------------------
def page_change(watch: dict, http) -> list[Slot]:
    """The version is a hash of the content (ETag/Last-Modified differ between the site's servers)."""
    r = http.get(watch["url"], timeout=60)
    r.raise_for_status()
    version = hashlib.sha256(r.content).hexdigest()[:16]
    return [Slot(key=version, text=f"{watch['name']} changed. {watch.get('note', '')}".strip(), url=watch["url"])]
