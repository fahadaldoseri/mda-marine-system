"""اختبار: نوع الحادث المُعلن في الصف يُحتسب، والصف المسحوب لا يُحتسب (قرار G054، 12/12/2026)."""
import sys
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import ledger_totals as L  # noqa: E402


class DeclaredIncidentKind(unittest.TestCase):
    def test_declared_attack_type_counts_when_title_uses_plural(self):
        event = {
            "description": "هجمات على الناقلات تمتد من مضيق هرمز إلى مراسي الإمارات",
            "incident_kind": "هجوم",
            "target": "سفينة",
        }
        self.assertTrue(L.qualifying(event))

    def test_withdrawn_row_never_counts(self):
        event = {
            "description": "هجوم على ناقلة في مضيق هرمز",
            "incident_kind": "هجوم",
            "target": "سفينة",
            "withdrawn": True,
        }
        self.assertFalse(L.qualifying(event))

    def test_merge_keeps_incident_kind_and_withdrawn(self):
        import merge_ledger_daily as M
        src = (ROOT / "tools" / "merge_ledger_daily.py").read_text(encoding="utf-8")
        self.assertIn("'incident_kind'", src)
        self.assertIn("'withdrawn'", src)


if __name__ == "__main__":
    unittest.main()
