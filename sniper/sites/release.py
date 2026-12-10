"""Release-time reminder for sites that block automated checking (bot challenges / CAPTCHA).

Fires once per month in the `lead_minutes` before `day`/`time` (JST), linking to the booking page,
so you are on the page when new dates drop. Polls nothing.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sniper.core import Slot

JST = timezone(timedelta(hours=9))


def check(watch: dict, http, now: datetime | None = None) -> list[Slot]:
    now = (now or datetime.now(JST)).astimezone(JST)
    hour, minute = map(int, watch["time"].split(":"))
    release = now.replace(day=watch["day"], hour=hour, minute=minute, second=0, microsecond=0)
    lead = timedelta(minutes=watch.get("lead_minutes", 60))
    if not (release - lead <= now <= release):
        return []
    return [Slot(
        key=f"release|{release:%Y-%m}",
        text=f"{watch['name']} releases new dates at {release:%H:%M} JST today. {watch.get('note', '')}".strip(),
        url=watch["url"],
    )]
