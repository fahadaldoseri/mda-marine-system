"""سبب فشل الخطوة يظهر في سجل التشغيل (موافقة فهد 2026-12-11).

قبل الإصلاح كان سجل GitHub يطبع «رمز الخروج N» وحده، فبقي سبب 197 توقفًا داخل artifact.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import runbook  # noqa: E402


def test_marked_failure_lines_are_shown():
    out = "سطر عادي\n  ✔ نجح أ\n  ✘ EN-parity-2026-11-30 — الترجمة تفقد بنية أو رقمًا\nنجح: 107 · فشل: 1\n"
    got = runbook.failure_excerpt(out)
    assert "  ✘ EN-parity-2026-11-30 — الترجمة تفقد بنية أو رقمًا" in got
    assert "نجح: 107 · فشل: 1" in got
    assert "سطر عادي" not in got and "  ✔ نجح أ" not in got


def test_unmarked_output_falls_back_to_tail_and_is_bounded():
    out = "\n".join(f"line {i}" for i in range(100))
    got = runbook.failure_excerpt(out, limit=20)
    assert got == [f"line {i}" for i in range(80, 100)]


def test_long_lines_are_cut_and_empty_output_prints_nothing():
    assert runbook.failure_excerpt("") == []
    assert runbook.failure_excerpt(None) == []
    got = runbook.failure_excerpt("✘ " + "x" * 1000, width=50)
    assert len(got) == 1 and len(got[0]) == 51 and got[0].endswith("…")


def test_excerpt_is_taken_from_redacted_output():
    # المخرج يُنقّح قبل الاقتطاف (runbook.py يستدعي redact ثم failure_excerpt على الناتج نفسه)
    src = open(runbook.__file__, encoding="utf-8").read()
    i_redact = src.index("output = redact(")
    i_excerpt = src.index("failure_excerpt(output)")
    assert i_redact < i_excerpt
