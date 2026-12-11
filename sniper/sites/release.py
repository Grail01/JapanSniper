"""Reminders for sites that block automated checking (bot challenges / CAPTCHA). Polls nothing.

With `day`: fires once a month before new dates are released on that day at `time` (JST).
Without `day`: fires once a day at `time` (JST) as a nudge to check the site by hand.
Either way it fires in the `lead_minutes` before `time`, links to the booking page, and stops
after the watch's `date_to` (the end of the trip).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sniper.core import Slot

JST = timezone(timedelta(hours=9))


def check(watch: dict, http, now: datetime | None = None) -> list[Slot]:
    now = (now or datetime.now(JST)).astimezone(JST)
    if watch.get("date_to") and now.date() > watch["date_to"]:
        return []
    hour, minute = map(int, watch["time"].split(":"))
    monthly = "day" in watch
    due = now.replace(day=watch["day"] if monthly else now.day, hour=hour, minute=minute, second=0, microsecond=0)
    lead = timedelta(minutes=watch.get("lead_minutes", 60))
    if not (due - lead <= now <= due):
        return []
    note = watch.get("note", "")
    if monthly:
        text, key = f"{watch['name']} releases new dates at {due:%H:%M} JST today. {note}", f"release|{due:%Y-%m}"
    else:
        text, key = (f"Daily nudge to check {watch['name']} by hand for cancellations. This site can't be "
                     f"watched automatically, so nothing has been seen. {note}", f"daily|{due:%Y-%m-%d}")
    return [Slot(key=key, text=text.strip(), url=watch["url"], reminder=True)]
