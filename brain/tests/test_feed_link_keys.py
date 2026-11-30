#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""اختبار مفاتيح الربط بين التغذيات (tools/feed_link_keys.py): استخراج حرفي، وتجميع عابر للمصادر، وقراءة فقط."""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import feed_link_keys as flk  # noqa: E402

FAILS = 0


def t(name: str, ok: bool, detail: str = "") -> None:
    global FAILS
    print(f"  {'✔' if ok else '✘'} {name}" + ("" if ok else f" — {detail}"))
    FAILS += 0 if ok else 1


terms = flk._zone_terms(ROOT)
k = flk.keys_for("UKMTO WARNING 226-26 - ATTACK 40NM east of Aden, Gulf of Aden", terms)
t("رقم UKMTO مع سياقه", k["ukmto"] == ["226-26"], str(k))
t("Gulf of Aden ⇒ Z4", "Z4" in k["zones"], str(k))
k = flk.keys_for("Result 226-26 of the match", terms)
t("رقم بلا سياق UKMTO لا يُعدّ مفتاحًا", k["ukmto"] == [], str(k))
k = flk.keys_for("تحذير UKMTO رقم ٢٢٧-٢٦ في البحر الأحمر", terms)
t("أرقام عربية تُطبَّع", k["ukmto"] == ["227-26"] and "Z2" in k["zones"], str(k))
k = flk.keys_for("JMIC ADVISORY NOTE UPDATE 118 - 29 NOV", terms)
t("رقم مذكرة JMIC", k["jmic"] == ["118"], str(k))
k = flk.keys_for("CAMEROON PROSPERITY (IMO 9315159) boarded", terms)
t("رقم IMO من 7 أرقام", k["imo"] == ["9315159"], str(k))
k = flk.keys_for("MV Eternity C Was Attacked in Red Sea", terms)
t("اسم سفينة بعد MV دون فعل ذيلي", k["vessel"] == ["ETERNITY C"] and "Z2" in k["zones"], str(k))
k = flk.keys_for("tanker ADVANTAGE SWEET seized in the Strait of Hormuz", terms)
t("اسم بأحرف كبيرة بعد tanker ⇒ Z1", k["vessel"] == ["ADVANTAGE SWEET"] and "Z1" in k["zones"], str(k))
k = flk.keys_for("استهداف الناقلة «سونيون» قبالة الحديدة", terms)
t("اسم سفينة عربي بين «»", k["vessel"] == ["سونيون"], str(k))
k = flk.keys_for("US Navy statement on IRGC drills", terms)
t("لا مفتاح بلا دليل", not any(k[x] for x in ("ukmto", "jmic", "imo", "vessel", "zones")), str(k))

with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    (td / "appendices").mkdir()
    (td / "feeds").mkdir()
    shutil.copy(ROOT / "appendices" / "zone-registry.json", td / "appendices" / "zone-registry.json")
    feeds = [
        {"num": 2, "name": "UKMTO", "ok": True, "url": "https://x/2", "items": [
            {"title": "UKMTO WARNING 228-26 - ATTACK Gulf of Oman", "link": "https://x/2/a",
             "date": "Mon, 30 Nov 2026 10:00:00 GMT"}]},
        {"num": 15, "name": "@UK_MTO", "ok": True, "url": "https://x/15", "items": [
            {"title": "UKMTO WARNING 228-26 Click here", "link": "https://x/15/b", "date": "2026-11-30T11:00:00Z"},
            {"title": "UKMTO WARNING 228-26 Click here", "link": "https://x/15/b", "date": "2026-11-30T11:00:00Z"}]},
        {"num": 7, "name": "fail", "ok": False, "url": "https://x/7", "items": [
            {"title": "UKMTO WARNING 228-26 stale", "link": "https://x/7/c", "date": ""}]},
    ]
    src = td / "feeds" / "feeds-2026-11-30.json"
    src.write_text(json.dumps(feeds), encoding="utf-8")
    before = src.read_bytes()
    res = flk.analyse("2026-11-30", td)
    t("مجموعة عابرة للمصادر بالرقم الرسمي", res["cross_source_groups"] == ["UKMTO:228-26"], str(res["cross_source_groups"]))
    t("الصف المكرر للمصدر نفسه لا يُعدّ مرتين", len(res["groups"]["UKMTO:228-26"]) == 2, str(res["groups"]))
    t("مصدر فاشل لا يدخل الربط", all(x["num"] != 7 for x in res["groups"]["UKMTO:228-26"]))
    t("التاريخ ISO من التغذية", res["groups"]["UKMTO:228-26"][0]["date"] == "2026-11-30", str(res["groups"]))
    out = td / "feeds" / "feed-link-keys-2026-11-30.json"
    rc = subprocess.run([sys.executable, str(ROOT / "tools" / "feed_link_keys.py"), "--brain", str(td),
                         "--date", "2026-11-30", "--write"], capture_output=True, text=True).returncode
    t("--write يكتب المخرج برمز 0", rc == 0 and out.is_file(), f"rc={rc}")
    t("قراءة فقط: ملف التغذيات لم يتغيّر", src.read_bytes() == before)
    rc = subprocess.run([sys.executable, str(ROOT / "tools" / "feed_link_keys.py"), "--brain", str(td),
                         "--date", "2026-11-29", "--write"], capture_output=True, text=True).returncode
    t("تغذيات مفقودة ⇒ رمز 1 (تنبيه) بلا مخرج", rc == 1 and not (td / "feeds" / "feed-link-keys-2026-11-29.json").exists(), f"rc={rc}")

print(f"  النتيجة: {'نجح' if FAILS == 0 else f'فشل {FAILS}'}")
raise SystemExit(0 if FAILS == 0 else 2)
