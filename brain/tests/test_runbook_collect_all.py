#!/usr/bin/env python3
"""وضع جمع كل الإخفاقات (collect-all): يستمر بعد الفشل، يحجب المعتمد عليه، يخرج بغير صفر، والنشر ممتنع.

يعمل في جذر مؤقت بمانيفست صغير؛ لا يلمس المشروع الحقيقي."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ENGINE = HERE / "tools" / "runbook.py"
VERDICT = HERE / "tools" / "publish_verdict.py"
DATE = "2099-01-02"


def _step(sid, phase, script, writes=None, reads=None):
    s = {"id": sid, "title": f"خطوة {sid}", "kind": "script", "phase": phase,
         "command": ["bash", "-c", script], "assert": [],
         "links": {"rules": [], "files": ["tools/runbook.py"], "tests": []}, "on_fail": "stop"}
    if writes:
        s["writes"] = writes
    if reads:
        s["reads"] = reads
    return s


def make_root(tmp: Path) -> Path:
    root = tmp / "brain"
    for d in ("tools", "runbook", "docs", "out"):
        (root / d).mkdir(parents=True)
    shutil.copy2(ENGINE, root / "tools" / "runbook.py")
    steps = [
        _step("G001", "gates", "echo a > out/a.txt; exit 1", writes=["out/a.txt"]),
        _step("G002", "gates", "touch out/g2.ok"),
        _step("G003", "gates", "touch out/c.txt", writes=["out/c.txt"], reads=["out/a.txt"]),
        _step("G004", "gates", "test -f out/c.txt && touch out/g4.ok"),
        _step("G005", "gates", "exit 3"),
        _step("G006", "gates", "touch out/g6.ok"),
        _step("D001", "deliver", "touch out/PUBLISHED"),
    ]
    manifest = {"version": 1, "ledger_dir": "logs/runbook", "gate_phases": ["gates"],
                "exempt": ["runbook/*", "docs/*", "tools/runbook.py", "out/*"],
                "exempt_reasons": {"runbook/*": "م", "docs/*": "ك", "tools/runbook.py": "م", "out/*": "اختبار"},
                "steps": steps, "sections": []}
    (root / "runbook" / "runbook.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n",
                                                  encoding="utf-8")
    return root


def run_engine(root: Path, collect: bool, summary: Path | None = None):
    env = {k: v for k, v in os.environ.items() if k not in {"BRAIN_DIR", "SITE_DIR", "RUNBOOK_COLLECT_ALL",
                                                             "GITHUB_STEP_SUMMARY"}}
    if collect:
        env["RUNBOOK_COLLECT_ALL"] = "1"
    if summary:
        env["GITHUB_STEP_SUMMARY"] = str(summary)
    return subprocess.run([sys.executable, str(root / "tools" / "runbook.py"), "run", "--date", DATE,
                           "--root", str(root)], cwd=root, capture_output=True, text=True, env=env, timeout=120)


def ledger(root: Path) -> dict:
    last = {}
    for line in (root / "logs" / "runbook" / f"{DATE}.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            e = json.loads(line)
            if "step" in e:
                last[e["step"]] = e
    return last


def test_default_mode_still_stops_at_first_failure(tmp_path):
    root = make_root(tmp_path)
    r = run_engine(root, collect=False)
    assert r.returncode == 2, r.stdout + r.stderr
    assert "توقف عند G001" in r.stdout
    assert not (root / "out" / "g2.ok").exists()
    assert not (root / "logs" / "runbook" / DATE / "collect-all.json").exists()


def test_collect_all_continues_blocks_and_exits_nonzero(tmp_path):
    root = make_root(tmp_path)
    gs = tmp_path / "step-summary.md"
    r = run_engine(root, collect=True, summary=gs)
    out = r.stdout + r.stderr
    assert r.returncode == 2, out
    # يستمر بعد الفشل: الخطوات المستقلة نُفِّذت
    assert (root / "out" / "g2.ok").exists() and (root / "out" / "g6.ok").exists(), out
    # الحجب: G003 تقرأ مخرج G001، وG004 تذكر مخرج G003 (متعدٍّ)؛ لم تُنفَّذا
    assert not (root / "out" / "c.txt").exists() and not (root / "out" / "g4.ok").exists()
    # التسليم لا يُنفَّذ بعد أي فشل
    assert not (root / "out" / "PUBLISHED").exists()
    led = ledger(root)
    assert led["G001"]["status"] == "failed" and led["G005"]["status"] == "failed"
    assert led["G003"] == {**led["G003"], "status": "blocked", "by": "G001"}
    assert led["G004"]["status"] == "blocked" and led["G004"]["by"] == "G003"
    assert led["D001"]["status"] == "blocked"
    summ = json.loads((root / "logs" / "runbook" / DATE / "collect-all.json").read_text(encoding="utf-8"))
    assert (summ["failed"], summ["blocked"], summ["exit_code"]) == (2, 3, 2)
    by_status = {row["step"]: row["status"] for row in summ["rows"]}
    assert by_status == {"G001": "FAIL", "G002": "PASS", "G003": "BLOCKED", "G004": "BLOCKED",
                         "G005": "FAIL", "G006": "PASS", "D001": "BLOCKED"}
    # المحجوب لا يُعدّ فشلًا جديدًا
    assert sum(1 for row in summ["rows"] if row["status"] == "FAIL") == 2
    # سطر التوقف المتوافق مع حلقة agent_write_llm، وخلاصة GitHub
    assert "توقف عند G001" in r.stdout
    assert "G005" in gs.read_text(encoding="utf-8") and "BLOCKED" in gs.read_text(encoding="utf-8")


def test_publish_path_refused_when_any_step_failed(tmp_path):
    root = make_root(tmp_path)
    run_engine(root, collect=True)
    g = subprocess.run([sys.executable, str(root / "tools" / "runbook.py"), "gate-json", "--date", DATE,
                        "--root", str(root)], cwd=root, capture_output=True, text=True, timeout=60)
    assert g.returncode == 0, g.stdout + g.stderr
    gate = json.loads((root / "logs" / f"gate-{DATE}" / "gate.json").read_text(encoding="utf-8"))
    assert gate["status"] == "block" and gate["exit_code"] == 2
    statuses = {s["id"]: s["status"] for s in gate["steps"]}
    assert statuses["G001"] == "block" and statuses["G003"] == "block" and statuses["G004"] == "block"
    v = subprocess.run([sys.executable, str(VERDICT), "--date", DATE, "--brain", str(root)],
                       capture_output=True, text=True, timeout=60)
    assert v.returncode not in (0, 3), v.stdout + v.stderr  # النشر يُسمح فقط عند 0 أو 3


def test_rerun_does_not_redo_passed_steps_but_stays_blocked(tmp_path):
    root = make_root(tmp_path)
    run_engine(root, collect=True)
    r2 = run_engine(root, collect=True)
    assert r2.returncode == 2
    assert not (root / "out" / "PUBLISHED").exists()
