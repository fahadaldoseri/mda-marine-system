#!/usr/bin/env python3
"""كتابة JSON مولَّد مع الحفاظ على طابع `generated_utc` إذا لم يتغير المحتوى.

سبب الوجود: كان كل تشغيل يكتب طابع الوقت الحالي في الملفات المولَّدة، فيبدو الملف
متغيرًا دائمًا رغم ثبات محتواه، فيعيد المحرك تنفيذ الخطوات التابعة بلا نهاية.
"""

from __future__ import annotations

import json
from pathlib import Path

STAMP_KEY = "generated_utc"


def _body(obj: dict) -> str:
    """المحتوى بلا طابع الوقت، مُسلسلًا بطريقة ثابتة للمقارنة."""
    rest = {k: v for k, v in obj.items() if k != STAMP_KEY}
    return json.dumps(rest, ensure_ascii=False, sort_keys=True)


def write_json_stable(path: Path, payload: dict) -> bool:
    """يكتب الملف. يُبقي الطابع القديم إن تطابق المحتوى. يعيد True إذا كُتب الملف."""
    path = Path(path)
    try:
        previous = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = None
    if isinstance(previous, dict) and STAMP_KEY in previous and _body(previous) == _body(payload):
        payload = dict(payload)
        payload[STAMP_KEY] = previous[STAMP_KEY]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return True
