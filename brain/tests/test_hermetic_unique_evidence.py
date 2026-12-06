#!/usr/bin/env python3
"""دليل العزل بلا --name يأخذ اسمًا فريدًا لكل تشغيل فلا يمحو تشغيلٌ دليلَ سابقه (علة G000C 06/12)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "tools" / "hermetic_run.sh"
EVIDENCE_DIR = ROOT / "evidence" / "hermetic"


def _run(marker: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(RUNNER), "--timeout", "10", "--", sys.executable, "-c", f"print({marker!r})"],
                          cwd=ROOT, text=True, capture_output=True, timeout=60, check=False)


def _evidence_path(stderr: str) -> Path:
    lines = [l for l in stderr.splitlines() if l.startswith("hermetic evidence: ")]
    assert lines, stderr
    return Path(lines[-1].split(": ", 1)[1].strip())


def test_unnamed_runs_get_unique_evidence_and_are_not_overwritten() -> None:
    first = _run("first-unique")
    assert first.returncode == 0, first.stderr
    p1 = _evidence_path(first.stderr)
    e1 = p1.read_text(encoding="utf-8")
    second = _run("second-unique")
    assert second.returncode == 0, second.stderr
    p2 = _evidence_path(second.stderr)
    assert p1 != p2
    assert p1.parent == p2.parent == EVIDENCE_DIR
    assert p1.name.startswith(Path(sys.executable).name + "-") and p2.name.startswith(Path(sys.executable).name + "-")
    assert p1.read_text(encoding="utf-8") == e1, "دليل التشغيل الأول كُتب فوقه"
    d1, d2 = json.loads(e1), json.loads(p2.read_text(encoding="utf-8"))
    assert d1["arguments"] != d2["arguments"]
    assert Path(d1["trace"]) != Path(d2["trace"])
    assert Path(d1["evidence_files"]["raw_stdout"]).exists() and Path(d2["evidence_files"]["raw_stdout"]).exists()
    # نسخة «آخر تشغيل» بالاسم القديم تطابق التشغيل الثاني
    latest = EVIDENCE_DIR / f"{Path(sys.executable).name}.json"
    assert json.loads(latest.read_text(encoding="utf-8"))["arguments"] == d2["arguments"]
