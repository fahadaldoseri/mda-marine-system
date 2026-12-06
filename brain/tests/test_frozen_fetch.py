#!/usr/bin/env python3
"""اختبار الجلب المجمّد (tools/frozen_fetch.py و check_feeds.py --frozen).

يثبت: (1) مانيفست سليم يمرّ، (2) التلاعب بالبصمة والتاريخ القديم والتاريخ الخاطئ وتغيّر سجل المصادر يفشل مغلقًا،
(3) check_feeds --frozen يُنتج الأعداد نفسها دون شبكة ويبقى رمز الخروج حكمًا (1 لمتعذّرتين، 2 فوق نسبة 0.20)،
(4) إعادة كتابة feeds-D.json بايتًا ببايت مطابقة للمصدر، (5) bind يكشف انحراف أرقام W010.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "tools"))
DATE = "2026-12-06"
FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("  ✘", msg)
    else:
        print("  ✔", msg)


def make_brain(top: Path) -> Path:
    root = top / "brain"
    (root / "sections").mkdir(parents=True)
    (root / "feeds").mkdir()
    (root / "runbook").mkdir()
    shutil.copy(HERE / "runbook" / "runbook.json", root / "runbook" / "runbook.json")
    shutil.copy(HERE / "sections" / "10-sources.md", root / "sections" / "10-sources.md")
    return root


def registry_nums(root: Path):
    os.environ["BRAIN_DIR"] = str(root)
    import importlib
    import check_feeds
    importlib.reload(check_feeds)
    return [f for f in check_feeds.feeds() if f["num"] not in check_feeds.MANUAL_REFERENCE]


def write_fetch(src: Path, feeds, failed_nums, written: dt.datetime):
    src.mkdir(parents=True, exist_ok=True)
    today = written.strftime("%Y-%m-%d")
    res = []
    for f in feeds:
        bad = f["num"] in failed_nums
        items = [] if bad else [{"title": f"عنصر {f['num']}", "link": f"https://example.org/{f['num']}", "date": today}]
        res.append({**f, "ok": not bad, "error": "timed out" if bad else "", "items": items,
                    "items_count": len(items), "content_chars": 0 if bad else 100, "via": None if bad else "primary",
                    "fetched_url": None if bad else f["url"], "attempts": [], "latest_age_days": None if bad else 0,
                    "block_reason": None, "browser_note": None, "snapshot_note": None,
                    "tls_verification": "verified"})
    (src / f"feeds-{DATE}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    (src / f"feeds-{DATE}.md").write_text("# fixture\n", encoding="utf-8")
    ok_n = sum(1 for r in res if r["ok"])
    status = {"date": DATE, "checked": len(res), "ok": ok_n, "failed": len(res) - ok_n, "fail_ratio": 0,
              "items": sum(r["items_count"] for r in res), "written_utc": written.strftime("%Y-%m-%dT%H:%M:%SZ")}
    (src / f"feeds-{DATE}.status.json").write_text(json.dumps(status), encoding="utf-8")
    import frozen_fetch
    return frozen_fetch.write_manifest(src, DATE)


def run_frozen(root: Path, src: Path):
    env = {**os.environ, "BRAIN_DIR": str(root)}
    env.pop("FEEDS_FROZEN_DIR", None)
    p = subprocess.run([sys.executable, str(HERE / "tools" / "check_feeds.py"), "--date", DATE, "--frozen", str(src)],
                       capture_output=True, text=True, env=env, timeout=120)
    st = root / "feeds" / f"feeds-{DATE}.status.json"
    return p, (json.loads(st.read_text(encoding="utf-8")) if st.is_file() else None)


def main() -> int:
    import frozen_fetch
    top = Path(tempfile.mkdtemp(prefix="frozen-fetch-"))
    try:
        root = make_brain(top)
        feeds = registry_nums(root)
        nums = [f["num"] for f in feeds]
        now = dt.datetime.now(dt.timezone.utc)
        src = top / "src"
        m = write_fetch(src, feeds, {nums[0], nums[1]}, now - dt.timedelta(hours=2))

        print("1) مانيفست سليم")
        v = frozen_fetch.verify(src, DATE)
        check(v["failed"] == 2 and v["checked"] == len(nums), "verify يعيد الأعداد المحفوظة")

        print("2) إغلاق فاشل عند أي تغيّر")
        def refuses(label, fn):
            try:
                fn()
                check(False, label)
            except frozen_fetch.FrozenFetchError:
                check(True, label)
        refuses("تاريخ مختلف يُرفض", lambda: frozen_fetch.verify(src, "2026-12-07"))
        refuses("جلب أقدم من 36 ساعة يُرفض",
                lambda: frozen_fetch.verify(src, DATE, now=now + dt.timedelta(hours=40)))
        refuses("سجل مصادر مختلف يُرفض", lambda: frozen_fetch.load_frozen(src, DATE, nums + [9999]))
        tampered = top / "tampered"
        shutil.copytree(src, tampered)
        jp = tampered / f"feeds-{DATE}.json"
        jp.write_text(jp.read_text(encoding="utf-8").replace('"ok": false', '"ok": true', 1), encoding="utf-8")
        refuses("تلاعب بملف JSON (بصمة) يُرفض", lambda: frozen_fetch.verify(tampered, DATE))
        nomanifest = top / "nomf"
        shutil.copytree(src, nomanifest)
        frozen_fetch.manifest_path(nomanifest, DATE).unlink()
        refuses("غياب المانيفست يُرفض", lambda: frozen_fetch.verify(nomanifest, DATE))

        print("3) check_feeds --frozen: العدّ والحكم نفسهما بلا شبكة")
        before = (src / f"feeds-{DATE}.json").read_bytes()
        p, st = run_frozen(root, src)
        check(st is not None and st["failed"] == 2 and st["ok"] == st["checked"] - 2, "العدّ بالمصادر: متعذّرتان كما في المصدر المجمّد")
        check(st is not None and abs(st["fail_ratio"] - 2 / st["checked"]) < 0.001 and st["fail_ratio_limit"] == 0.20,
              "النسبة محسوبة والحدّ 0.20 لم يتغيّر")
        check(st is not None and st.get("frozen_from", {}).get("sha256_json") == m["files"][f"feeds-{DATE}.json"]["sha256"],
              "الحالة تذكر مصدر التجميد (frozen_from)")
        check(p.returncode == 1, f"رمز الخروج 1 (تدهور) لا 0: {p.returncode}")
        check((root / "feeds" / f"feeds-{DATE}.json").read_bytes() == before, "إعادة الكتابة مطابقة بايتًا للمصدر")

        print("4) فوق الحدّ يفشل: البوابة لا تُخفى")
        src2 = top / "src2"
        write_fetch(src2, feeds, set(nums[: max(len(nums) // 4, 12)]), now - dt.timedelta(hours=1))
        p2, st2 = run_frozen(root, src2)
        check(st2 is not None and st2["fail_ratio"] > 0.20 and p2.returncode == 2, f"نسبة فوق 0.20 تعطي 2: {p2.returncode}")

        print("5) مصدر مرفوض لا يعود للشبكة")
        p3, _ = run_frozen(root, tampered)
        check(p3.returncode == 2 and "مرفوض" in p3.stdout, "جلب مجمّد تالف يعطي 2 برسالة فشل مغلق")

        print("6) bind يكشف انحراف W010")
        w = top / "W010.answer.txt"
        body = (f"بلغ مجموع العناصر المقروءة {m['items']} عنصرًا\nالفحص: {m['ok']} ناجحة\n{m['failed']} متعذّر\n")
        w.write_text(f"<<<FILE fallback-answers/{DATE}/W010.answer.txt>>>\n{body}<<<END>>>\n", encoding="utf-8")
        check(frozen_fetch.bind(src, DATE, w) == [], "إفصاح مطابق يمرّ")
        w.write_text(w.read_text(encoding="utf-8").replace(f"{m['items']} عنصرًا", f"{m['items'] - 1} عنصرًا"), encoding="utf-8")
        check(len(frozen_fetch.bind(src, DATE, w)) == 1, "رقم عناصر منحرف بواحد يُكشف")
    finally:
        shutil.rmtree(top, ignore_errors=True)
    print("النتيجة:", "نجاح" if not FAILS else f"{len(FAILS)} إخفاق")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
