#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""فحص دليل ملف تعريف المتصفح: مسار غير قابل للكتابة لا يوقف المسار إن وُجد بديل."""
from __future__ import annotations

import os
import stat
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import browser_fetch as bf  # noqa: E402
import check_feeds as cf  # noqa: E402


def t(name, ok, detail=""):
    print(("  ✔ " if ok else "  ✘ ") + name + (f" — {detail}" if detail else ""))
    return ok


def main() -> int:
    fail = 0
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        blocked = root / "blocked"
        blocked.mkdir()
        blocked.chmod(0o500)
        writable = root / "writable"
        writable.mkdir()
        old = {k: os.environ.get(k) for k in ("BROWSER_FETCH_PROFILE", "XDG_CACHE_HOME", "RUNNER_TEMP", "HOME")}
        try:
            os.environ["BROWSER_FETCH_PROFILE"] = str(blocked)
            os.environ["XDG_CACHE_HOME"] = str(writable)
            os.environ.pop("RUNNER_TEMP", None)
            got = bf._profile_dir(True)
            fail += not t(" يتجاوز الدليل غير القابل للكتابة إلى XDG_CACHE_HOME",
                          got == writable / "browser-fetch-headful" and got.is_dir(), str(got))
            # probe file must not remain
            fail += not t("لا يترك ملف فحص الكتابة",
                          not (got / ".write-probe").exists())

            # only blocked explicit + blocked XDG + blocked default-like via HOME
            os.environ["BROWSER_FETCH_PROFILE"] = str(blocked)
            os.environ["XDG_CACHE_HOME"] = str(blocked)
            os.environ["RUNNER_TEMP"] = str(blocked)
            os.environ["HOME"] = str(blocked)
            got2 = bf._profile_dir(False)
            fail += not t("يسقط إلى المجلد المؤقت إن امتنعت المسارات الأعلى",
                          got2.is_dir() and os.access(got2, os.W_OK), str(got2))
        finally:
            blocked.chmod(0o700)
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

        # compliance: official 403/CF forbids browser; jina 401 alone does not
        a48 = [{"via": "primary", "error": "حجب مصدر — blocked page: Just a moment (HTTP 403)"}]
        fail += not t("المصدر 48 (تحدي Cloudflare 403) يُمنع من مسار المتصفح",
                      cf._forbids_browser_after_official_block(a48))
        a2 = [{"via": "primary", "error": "حجب مصدر — رفض الخادم الطلب (HTTP 401)"}]
        fail += not t("مسار رسمي 401 يُمنع من مسار المتصفح",
                      cf._forbids_browser_after_official_block(a2))
        a1 = [
            {"via": "primary", "error": "placeholder items only (1 undated, self-linked)"},
            {"via": "official-page:jina.ai/ukmto-incidents", "error": "حجب مصدر — رفض الخادم الطلب (HTTP 401)"},
        ]
        fail += not t("401 على مسار jina وحده لا يمنع المتصفح بعد فشل المحتوى",
                      not cf._forbids_browser_after_official_block(a1))
    print("  النتيجة:", "فشل" if fail else "نجح")
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
