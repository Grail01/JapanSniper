"""Run every enabled watch, diff against the previous run, and push new openings to ntfy."""
from __future__ import annotations

import json
import os
import sys
import time
import tomllib
import traceback
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import requests

FAILURE_ALERT_AFTER = 3  # consecutive failed runs before a watch is reported as broken
PUSH_GAP_SECONDS = 6  # phones (notably ntfy on iOS) drop pushes that arrive within a second or two

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


@dataclass(frozen=True)
class Slot:
    """One bookable opening. `key` must be stable across runs so it can be diffed.

    `reminder` marks a nudge to check a site by hand (no vacancy was seen), so it is not titled as one.
    """

    key: str
    text: str
    url: str
    day: date | None = None
    reminder: bool = False


def new_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9,ja;q=0.8"})
    return s


def in_window(slot: Slot, watch: dict) -> bool:
    if slot.day is None:
        return True
    lo, hi = watch.get("date_from"), watch.get("date_to")
    if lo and slot.day < lo:
        return False
    if hi and slot.day > hi:
        return False
    return True


_last_push = 0.0


def notify(topic: str, title: str, body: str, url: str | None = None, priority: str = "high") -> None:
    global _last_push
    time.sleep(max(0.0, _last_push + PUSH_GAP_SECONDS - time.monotonic()))
    _last_push = time.monotonic()
    headers = {"Title": title.encode("utf-8"), "Priority": priority, "Tags": "japan"}
    if url:
        headers["Click"] = url
    requests.post(f"https://ntfy.sh/{topic}", data=body.encode("utf-8"), headers=headers, timeout=20).raise_for_status()


def run(config_path: Path, state_path: Path, topic: str | None) -> int:
    from sniper.sites import CHECKERS

    config = tomllib.loads(config_path.read_text(encoding="utf-8"))
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    send = (lambda *a, **k: notify(topic, *a, **k)) if topic else _print_notification
    rows = []  # per-watch outcome for the GitHub run summary

    for watch in config.get("watch", []):
        watch = {**config.get("defaults", {}), **watch}
        if not watch.get("enabled", True):
            continue
        name = watch["name"]
        prev = state.get(name, {"open": [], "failures": 0})
        try:
            slots = [s for s in CHECKERS[watch["site"]](watch, new_session()) if in_window(s, watch)]
        except Exception as exc:  # one broken site must not stop the others
            prev["failures"] = prev.get("failures", 0) + 1
            state[name] = prev
            print(f"[{name}] FAILED ({prev['failures']}x): {exc}", file=sys.stderr)
            traceback.print_exc()
            rows.append(f"| {name} | FAILED ({prev['failures']}x): {type(exc).__name__}: {str(exc)[:150]} | | |")
            if os.environ.get("GITHUB_ACTIONS"):  # annotation shows on the public run page
                print(f"::warning title={name} failed::{type(exc).__name__}: {str(exc)[:300]}")
            if prev["failures"] == FAILURE_ALERT_AFTER:
                send(f"Checker broken: {name}", f"{type(exc).__name__}: {exc}"[:500], priority="default")
            continue

        was_open = set(prev.get("open", []))
        fresh = [s for s in slots if s.key not in was_open]
        print(f"[{name}] {len(slots)} open, {len(fresh)} new")
        for s in fresh:  # keep the detail in the run log too, in case the push is missed or dismissed
            print(f"    new: {s.text}  {s.url}")
        rows.append(f"| {name} | ok | {len(slots)} | {len(fresh)} |")
        if name not in state and len(fresh) > 3:  # first run: summarise instead of listing everything
            send(f"Now watching {name}", f"{len(fresh)} slot(s) already open, e.g.\n{fresh[0].text}",
                 url=fresh[0].url, priority="default")
        elif fresh and fresh[0].reminder:
            send(f"Reminder (not a vacancy): {name}", fresh[0].text, url=fresh[0].url, priority="default")
        elif fresh:
            lines = "\n".join(s.text for s in fresh[:15])
            more = f"\n…and {len(fresh) - 15} more" if len(fresh) > 15 else ""
            send(f"{name}: {len(fresh)} slot(s) open", lines + more, url=fresh[0].url)
        if prev.get("failures", 0) >= FAILURE_ALERT_AFTER:
            send(f"Checker recovered: {name}", "Working again.", priority="low")
        state[name] = {"open": sorted(s.key for s in slots), "failures": 0}

    state_path.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as f:
            f.write("| Watch | Status | Open | New |\n|---|---|---|---|\n" + "\n".join(rows) + "\n")
    return 0


def _print_notification(title: str, body: str, url: str | None = None, priority: str = "high") -> None:
    print(f"--- NOTIFY [{priority}] {title}\n{body}\n{url or ''}")


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    config = Path(os.environ.get("SNIPER_CONFIG", root / "watches.toml"))
    state = Path(os.environ.get("SNIPER_STATE", root / "state.json"))
    return run(config, state, os.environ.get("NTFY_TOPIC") or None)
