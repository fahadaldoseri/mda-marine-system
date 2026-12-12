#!/usr/bin/env python3
"""يثبت أن ملفات الخرائط المولَّدة لا تتغير توقيتها إلا إذا تغير محتواها.

السبب الجذري لحلقة عدم التقارب في تشغيل 11 ديسمبر: merge_ledger_daily.py يكتب
generated_utc = الآن في كل جولة، فيبدو event-code-map.json متغيرًا دائمًا، فيعيد
المحرك تنفيذ الخطوات التابعة. هذا الاختبار يطلب أن يبقى الطابع القديم عند تطابق
المحتوى، وأن يتغير عند تغير المحتوى فعلًا.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

BRAIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BRAIN / "tools"))

from stable_json import write_json_stable  # noqa: E402


class StableGeneratedUtcTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "map.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _payload(self, stamp: str, value: int = 630) -> dict:
        return {"generated_utc": stamp, "records_total": value, "codes": {"A": {"x": [1, 2]}}}

    def test_first_write_keeps_given_stamp(self) -> None:
        write_json_stable(self.path, self._payload("2026-12-12T10:00:00Z"))
        self.assertEqual(json.loads(self.path.read_text())["generated_utc"], "2026-12-12T10:00:00Z")

    def test_unchanged_content_keeps_old_stamp(self) -> None:
        write_json_stable(self.path, self._payload("2026-12-12T10:00:00Z"))
        write_json_stable(self.path, self._payload("2026-12-12T11:39:41Z"))
        self.assertEqual(json.loads(self.path.read_text())["generated_utc"], "2026-12-12T10:00:00Z")

    def test_changed_content_takes_new_stamp(self) -> None:
        write_json_stable(self.path, self._payload("2026-12-12T10:00:00Z", 630))
        write_json_stable(self.path, self._payload("2026-12-12T11:39:41Z", 631))
        data = json.loads(self.path.read_text())
        self.assertEqual(data["generated_utc"], "2026-12-12T11:39:41Z")
        self.assertEqual(data["records_total"], 631)

    def test_corrupt_previous_file_is_replaced(self) -> None:
        self.path.write_text("{not json", encoding="utf-8")
        write_json_stable(self.path, self._payload("2026-12-12T11:39:41Z"))
        self.assertEqual(json.loads(self.path.read_text())["generated_utc"], "2026-12-12T11:39:41Z")


if __name__ == "__main__":
    unittest.main()
