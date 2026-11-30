#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""السجل ينمو ولا يُقفل على 62 (قرار المالك 2026-11-30) — والبوابتان لا ترتخيان.

الحالات على نسخة مؤقتة من الشجرة، بحالة فحص مصطنعة تغطي كل مسار معلن. الأرضية F تُقرأ من
المانيفست (62 اليوم)، والسجل يُقصّ إليها أولًا (سجلًا وصفوف تغذية) كي يبقى الاختبار صحيحًا بعد كل دفعة:
  0) السجل الحالي كما هو (≥ F)                           ⇒ G025 والتغطية اليومية تمرّان
  1) F (62)                                              ⇒ تمرّان
  2) F−1 (61): حُذف سجل المصدر الأخير وأُنقص المانيفست    ⇒ منع (تحت الأرضية)
  3) F+1 (63): سجل + مانيفست + صف تغذية + حالة فحص        ⇒ تمرّان
  4) F+1 غير معلن: صف تغذية وحالة فحص بلا سجل             ⇒ منع (مسار لمصدر غير مسجّل)
  5) F+1 مسجّل بلا مسار ولا قيد يدوي                       ⇒ منع (مصدر معتمد بلا مسار)
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATE = "2026-11-30"
FAILS = 0
FLOOR = int(json.loads((ROOT / "appendices" / "sources-manifest.json").read_text(encoding="utf-8"))
            ["approved_source_floor"])
NEW = FLOOR + 1
NEW_ROW = f"| {NEW} | مصدر تجريبي رسمي | https://example.org/official/rss.xml |"


def t(name: str, ok: bool, detail: str = "") -> None:
    global FAILS
    print(f"  {'✔' if ok else '✘'} {name}" + ("" if ok else f" — {detail[-600:]}"))
    FAILS += 0 if ok else 1


def tree(td: Path) -> Path:
    b = td / "brain"
    for d in ("tools", "validators", "appendices", "sections", "runbook"):
        shutil.copytree(ROOT / d, b / d, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "cumulative-2026" / "daily", b / "cumulative-2026" / "daily")
    (b / "feeds").mkdir()
    return b


def write_status(b: Path) -> None:
    sys.path[:0] = [str(b / "tools")]
    for mod in ("check_feeds", "source_channels"):
        sys.modules.pop(mod, None)
    import check_feeds  # noqa: WPS433
    import source_channels  # noqa: WPS433
    manual = sorted(int(x) for x in source_channels.MANUAL_REFERENCE)
    nums = sorted({int(f["num"]) for f in check_feeds.feeds()} - set(manual))
    del sys.path[0]
    rows = [{"num": n, "name": f"م{n}", "url": f"https://e/{n}", "ok": True, "items_count": 3, "via": "primary"}
            for n in nums]
    (b / "feeds" / f"feeds-{DATE}.status.json").write_text(json.dumps({
        "date": DATE, "status": "ok", "checked": len(nums), "ok": len(nums), "failed": 0,
        "manual_reference": manual, "checked_feeds": rows, "failed_feeds": []}, ensure_ascii=False), encoding="utf-8")


def rss_bounds(lines: list[str]) -> tuple[int, int]:
    i = next(k for k, ln in enumerate(lines) if ln.startswith("## تغذيات RSS"))
    end = next((k for k in range(i + 1, len(lines)) if lines[k].startswith("## ")), len(lines))
    return i, end


def trim(b: Path, keep: int) -> None:
    """يقصّ السجل والمانيفست وصفوف التغذية إلى المصادر 1..keep (إن كان السجل أكبر)."""
    js = b / "appendices" / "source-reliability-40.json"
    recs = [r for r in json.loads(js.read_text(encoding="utf-8")) if r[0] <= keep]
    js.write_text(json.dumps(recs, ensure_ascii=False, indent=1), encoding="utf-8")
    man = b / "appendices" / "sources-manifest.json"
    m = json.loads(man.read_text(encoding="utf-8"))
    m["approved_source_count"] = len(recs)
    man.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
    src = b / "sections" / "10-sources.md"
    lines = src.read_text(encoding="utf-8").split("\n")
    i, end = rss_bounds(lines)
    lines = [ln for k, ln in enumerate(lines)
             if not (i < k < end and (mm := re.match(r"^\|\s*(\d+)\s*\|", ln)) and int(mm.group(1)) > keep)]
    src.write_text("\n".join(lines), encoding="utf-8")


def registry(b: Path, *, add63: bool = False, drop_last: bool = False) -> None:
    js = b / "appendices" / "source-reliability-40.json"
    recs = json.loads(js.read_text(encoding="utf-8"))
    if add63:
        recs.append([NEW, "مصدر تجريبي رسمي", "https://example.org/official", "رسمي", "A", 2, "اختبار نمو السجل"])
    if drop_last:
        recs = [r for r in recs if r[0] != max(x[0] for x in recs)]
    js.write_text(json.dumps(recs, ensure_ascii=False, indent=1), encoding="utf-8")
    man = b / "appendices" / "sources-manifest.json"
    m = json.loads(man.read_text(encoding="utf-8"))
    m["approved_source_count"] = len(recs)
    man.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")


def feed_row(b: Path) -> None:
    src = b / "sections" / "10-sources.md"
    lines = src.read_text(encoding="utf-8").split("\n")
    i, end = rss_bounds(lines)
    j = max(k for k in range(i, end) if re.match(r"^\|\s*\d+\s*\|", lines[k]))
    lines.insert(j + 1, NEW_ROW)
    src.write_text("\n".join(lines), encoding="utf-8")


def gates(b: Path) -> tuple[int, str, int, str]:
    g = subprocess.run([sys.executable, str(b / "validators" / "check_source_route_coverage.py"),
                        "--brain", str(b), "--date", DATE], capture_output=True, text=True)
    d = subprocess.run([sys.executable, str(b / "validators" / "check_source_daily_coverage.py"),
                        "--brain", str(b), "--date", DATE, "--days", "30"], capture_output=True, text=True)
    return g.returncode, g.stdout + g.stderr, d.returncode, d.stdout + d.stderr


def case(name: str, *, add63=False, drop_last=False, row=False, expect_pass: bool, needle: str = "",
         as_is: bool = False) -> None:
    with tempfile.TemporaryDirectory() as td:
        b = tree(Path(td))
        if not as_is:
            trim(b, FLOOR)
        if add63 or drop_last:
            registry(b, add63=add63, drop_last=drop_last)
        if row:
            feed_row(b)
        write_status(b)
        grc, gout, drc, dout = gates(b)
        if expect_pass:
            t(f"{name}: G025 يمرّ", grc == 0, gout)
            t(f"{name}: التغطية اليومية تمرّ", drc == 0, dout)
        else:
            t(f"{name}: منع", grc != 0 or drc != 0, gout + dout)
            if needle:
                t(f"{name}: سبب المنع «{needle}»", needle in gout + dout, gout + dout)


case("السجل الحالي كما هو", as_is=True, expect_pass=True)
case(f"{FLOOR} (الأرضية)", expect_pass=True)
case(f"{FLOOR - 1} بحذف مصدر", drop_last=True, expect_pass=False, needle="أقل من الأرضية")
case(f"{NEW} معلن كاملًا", add63=True, row=True, expect_pass=True)
case(f"{NEW} غير مسجّل", row=True, expect_pass=False, needle="غير مسجّل")
case(f"{NEW} مسجّل بلا مسار", add63=True, expect_pass=False, needle="بلا مسار معلن")
print(f"  النتيجة: {'نجح' if FAILS == 0 else f'فشل {FAILS}'}")
raise SystemExit(0 if FAILS == 0 else 2)
