#!/usr/bin/env python3
"""الجلب المجمّد: يُعاد استعمال الجلب الذي كُتبت منه الإجابات في تشغيل النشر بدل جلب جديد.

العلة (06/12/2026): تشغيل النشر يُعيد الجلب في S020 فتتغير الأرقام (47 ناجحة و2 متعذّرة و1622 عنصرًا
ثم 46 و3 و1613 ثم 47 و2 و1621) والإجابات المكتوبة تحمل أرقام الجلب السابق، فتسقط G033 أو B004.

التصميم: لا بوابة تُضعف ولا حدّ يُرفع. هذه الأداة تثبّت المدخل لا الحكم:
  write-manifest  يكتب fetch-manifest-D.json ببصمات ملفات الجلب الثلاثة (يُستدعى بعد جلب حقيقي).
  verify          يتحقق من البصمات والتاريخ والحداثة (الحدّ الأقصى 36 ساعة) ويفشل مغلقًا.
  bind            يتحقق أن أرقام الإفصاح في W010 تطابق الجلب المجمّد (قبل الدفع).
check_feeds.py --frozen DIR (أو FEEDS_FROZEN_DIR) يقرأ سجل المسارات الكامل ثم يمرّ بالمنطق نفسه
(العدّ بالمصادر، نسبة الفشل 0.20، الحالة)، فتبقى G033 والإعلانات وسقوفها تقيّم الجلب المجمّد كما هو.
رموز الخروج: 0 سليم · 2 فشل مغلق.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path

SCHEMA = 1
MAX_AGE_H = 36
NAMES = ("feeds-{d}.json", "feeds-{d}.md", "feeds-{d}.status.json")


class FrozenFetchError(Exception):
    pass


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _parse_utc(text: str) -> dt.datetime:
    return dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))


def manifest_path(directory: Path, date: str) -> Path:
    return Path(directory) / f"fetch-manifest-{date}.json"


def write_manifest(directory: Path, date: str) -> dict:
    directory = Path(directory)
    files = {}
    for pattern in NAMES:
        name = pattern.format(d=date)
        p = directory / name
        if not p.is_file():
            raise FrozenFetchError(f"ملف الجلب مفقود: {name}")
        files[name] = {"sha256": _sha(p), "bytes": p.stat().st_size}
    status = json.loads((directory / NAMES[2].format(d=date)).read_text(encoding="utf-8"))
    manifest = {
        "schema": SCHEMA,
        "date": date,
        "written_utc": status.get("written_utc"),
        "checked": status.get("checked"),
        "ok": status.get("ok"),
        "failed": status.get("failed"),
        "fail_ratio": status.get("fail_ratio"),
        "items": status.get("items"),
        "files": files,
    }
    manifest_path(directory, date).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return manifest


def verify(directory: Path, date: str, now: dt.datetime | None = None,
           max_age_h: float = MAX_AGE_H) -> dict:
    directory = Path(directory)
    mp = manifest_path(directory, date)
    if not mp.is_file():
        raise FrozenFetchError(f"لا مانيفست للجلب المجمّد: {mp.name}")
    try:
        manifest = json.loads(mp.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise FrozenFetchError(f"مانيفست غير مقروء: {type(error).__name__}") from error
    if manifest.get("schema") != SCHEMA:
        raise FrozenFetchError(f"إصدار مانيفست غير مدعوم: {manifest.get('schema')!r}")
    if manifest.get("date") != date:
        raise FrozenFetchError(f"تاريخ الجلب المجمّد {manifest.get('date')!r} لا يطابق {date}")
    for pattern in NAMES:
        name = pattern.format(d=date)
        p = directory / name
        want = (manifest.get("files") or {}).get(name)
        if not want or not p.is_file():
            raise FrozenFetchError(f"ملف مجمّد مفقود: {name}")
        if _sha(p) != want.get("sha256"):
            raise FrozenFetchError(f"بصمة ملف الجلب لا تطابق المانيفست (تلاعب أو تلف): {name}")
    status = json.loads((directory / NAMES[2].format(d=date)).read_text(encoding="utf-8"))
    if status.get("date") != date:
        raise FrozenFetchError(f"status.json لتاريخ {status.get('date')!r} لا {date}")
    if status.get("written_utc") != manifest.get("written_utc"):
        raise FrozenFetchError("وقت الكتابة في status.json لا يطابق المانيفست")
    try:
        written = _parse_utc(status["written_utc"])
    except (KeyError, ValueError) as error:
        raise FrozenFetchError("لا وقت كتابة مقروء في status.json") from error
    now = now or dt.datetime.now(dt.timezone.utc)
    age_h = (now - written).total_seconds() / 3600
    if age_h > max_age_h:
        raise FrozenFetchError(f"الجلب المجمّد أقدم من {max_age_h:g} ساعة (عمره {age_h:.1f}) — يلزم جلب جديد")
    # Allow limited future skew (timezone or clock offset on the writer).
    # -12h covers Bahrain +3 and common runner offsets without opening the window wide.
    if age_h < -12:
        raise FrozenFetchError(f"وقت الجلب المجمّد في المستقبل ({age_h:.1f} ساعة)")
    manifest["_age_h"] = round(age_h, 2)
    return manifest


def load_frozen(directory: Path, date: str, expected_nums, now=None, max_age_h: float = MAX_AGE_H):
    manifest = verify(directory, date, now=now, max_age_h=max_age_h)
    res = json.loads((Path(directory) / NAMES[0].format(d=date)).read_text(encoding="utf-8"))
    if not isinstance(res, list) or not res:
        raise FrozenFetchError("سجل المسارات المجمّد فارغ أو ليس قائمة")
    got = {r.get("num") for r in res}
    want = set(expected_nums)
    if got != want:
        raise FrozenFetchError(
            f"سجل المصادر تغيّر منذ الجلب المجمّد: ناقص {sorted(want - got)} · زائد {sorted(got - want)}")
    meta = {"sha256_json": manifest["files"][NAMES[0].format(d=date)]["sha256"],
            "written_utc": manifest["written_utc"], "age_h": manifest["_age_h"]}
    return res, meta


def bind(directory: Path, date: str, w010: Path) -> list[str]:
    """أخطاء المطابقة بين إفصاح W010 والجلب المجمّد (قائمة فارغة = متطابق)."""
    manifest = verify(directory, date, max_age_h=10 ** 6)
    text = Path(w010).read_text(encoding="utf-8")
    m = re.search(r"<<<FILE [^\s>]+>>>\n(.*)\n<<<END>>>", text, re.S)
    body = m.group(1) if m else text
    errors = []
    checks = {
        "عدد العناصر": f"بلغ مجموع العناصر المقروءة {manifest['items']} عنصرًا",
        "عدد الناجحة": f"الفحص: {manifest['ok']} ناجحة",
        "عدد المتعذّرة": f"{manifest['failed']} متعذّر",
    }
    for label, needle in checks.items():
        if needle not in body:
            errors.append(f"{label}: السطر المتوقع غير موجود في W010: «{needle}»")
    return errors


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("write-manifest", "verify", "bind"):
        p = sub.add_parser(name)
        p.add_argument("--dir", required=True)
        p.add_argument("--date", required=True)
        if name == "verify":
            p.add_argument("--max-age-h", type=float, default=float(os.environ.get("FEEDS_FROZEN_MAX_AGE_H") or MAX_AGE_H))
        if name == "bind":
            p.add_argument("--w010", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "write-manifest":
            m = write_manifest(Path(a.dir), a.date)
            print(f"  ✔ كُتب مانيفست الجلب: {m['checked']} مفحوصة · {m['ok']} ناجحة · {m['failed']} متعذّرة · {m['items']} عنصرًا")
        elif a.cmd == "verify":
            m = verify(Path(a.dir), a.date, max_age_h=a.max_age_h)
            print(f"  ✔ الجلب المجمّد سليم: عمره {m['_age_h']} ساعة · {m['checked']} مفحوصة · {m['ok']} ناجحة · {m['failed']} متعذّرة")
        else:
            errs = bind(Path(a.dir), a.date, Path(a.w010))
            for e in errs:
                print("  ✘", e)
            if errs:
                return 2
            print("  ✔ إفصاح W010 يطابق الجلب المجمّد")
    except FrozenFetchError as error:
        print(f"  ✘ {error}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
