import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

import requests

from sniper import core
from sniper.core import Slot
from sniper.sites import imperial, release

ROW = ('<td><a class="c-table__time" href="/register/user?visit_frame_id={id}">{t}</a>\n'
       '  <span class="c-table__seats">{seats}</span></td>')


class ImperialParse(unittest.TestCase):
    def test_open_slots_in_both_locales_and_party_size(self):
        html = "".join([
            ROW.format(id="422702020900", t="09:00", seats="（18人）"),
            ROW.format(id="422702021000", t="10:00", seats="(1)"),
            '<td class="c-table__closed"><span class="c-table__time">11:00</span>'
            '<span class="c-table__seats">（0人）</span></td>',
        ])
        slots = imperial.parse_month(html, "Katsura", min_seats=2)
        self.assertEqual([s.key for s in slots], ["422702020900"])
        self.assertEqual(slots[0].day, date(2027, 2, 2))


class ReleaseWindow(unittest.TestCase):
    def test_fires_only_in_lead_window(self):
        w = {"name": "X", "day": 10, "time": "10:00", "lead_minutes": 60, "url": "u"}
        at = lambda h, m: release.check(w, None, datetime(2027, 1, 10, h, m, tzinfo=release.JST))
        self.assertEqual(at(8, 59), [])
        self.assertEqual(len(at(9, 30)), 1)
        self.assertEqual(at(10, 1), [])

    def test_daily_reminder_fires_each_day_until_trip_ends(self):
        w = {"name": "X", "time": "18:00", "url": "u", "date_to": date(2027, 1, 23)}
        at = lambda d, h: release.check(w, None, datetime(2027, 1, d, h, 30, tzinfo=release.JST))
        self.assertEqual(at(5, 17)[0].key, "daily|2027-01-05")
        self.assertEqual(at(6, 17)[0].key, "daily|2027-01-06")
        self.assertEqual(at(6, 18), [])
        self.assertEqual(at(24, 17), [])


class RunDiff(unittest.TestCase):
    def run_once(self, tmp, slots):
        cfg = tmp / "w.toml"
        cfg.write_text('[[watch]]\nname = "A"\nsite = "fake"\ndate_from = 2027-01-01\n', encoding="utf-8")
        sent = []
        checker = (lambda w, h: slots) if not isinstance(slots, Exception) else mock.Mock(side_effect=slots)
        with mock.patch.dict("sniper.sites.CHECKERS", {"fake": checker}), \
                mock.patch.object(core, "_print_notification", lambda *a, **k: sent.append(a[0])):
            core.run(cfg, tmp / "state.json", topic=None)
        return sent

    def test_alerts_only_new_slots_and_reports_broken_checker_once(self):
        s = lambda k, d=date(2027, 1, 5): Slot(k, k, "u", d)
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            self.assertEqual(self.run_once(tmp, [s("a")]), ["A: 1 slot(s) open"])
            self.assertEqual(self.run_once(tmp, [s("a")]), [])
            self.assertEqual(self.run_once(tmp, [s("a"), s("b"), s("old", date(2026, 1, 1))]), ["A: 1 slot(s) open"])
            fails = [self.run_once(tmp, RuntimeError("boom")) for _ in range(4)]
            self.assertEqual(fails, [[], [], ["Checker broken: A"], []])
            self.assertEqual(json.loads((tmp / "state.json").read_text())["A"]["open"], ["a", "b"])
            self.assertEqual(self.run_once(tmp, [s("a"), s("b")]), ["Checker recovered: A"])

    def test_alert_saves_the_pages_seen(self):
        page = requests.Response()
        page.status_code, page.url, page._content = 200, "https://x/t.do", "<p>空席</p>".encode()
        page.headers["Content-Type"] = "text/html; charset=utf-8"

        def checker(watch, http):
            for hook in http.hooks["response"]:
                hook(page)
            return [Slot("a", "Sumo seat", "u", date(2027, 1, 5))]

        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            self.run_once(tmp, [Slot("daily|x", "nudge", "u", reminder=True)])
            self.assertFalse((tmp / "evidence").exists())  # reminders saw nothing, so save nothing
            with mock.patch.dict("sniper.sites.CHECKERS", {"fake": checker}):
                core.run(tmp / "w.toml", tmp / "state.json", topic=None)
            [folder] = (tmp / "evidence").iterdir()
            self.assertEqual((folder / "01.html").read_bytes(), page.content)
            self.assertIn("Sumo seat", (folder / "alert.txt").read_text(encoding="utf-8"))
            self.assertIn("https://x/t.do", (folder / "alert.txt").read_text(encoding="utf-8"))

    def test_reminder_is_not_titled_as_a_vacancy(self):
        with tempfile.TemporaryDirectory() as d:
            sent = self.run_once(Path(d), [Slot("daily|x", "check by hand", "u", reminder=True)])
            self.assertEqual(sent, ["Reminder (not a vacancy): A"])


if __name__ == "__main__":
    unittest.main()
