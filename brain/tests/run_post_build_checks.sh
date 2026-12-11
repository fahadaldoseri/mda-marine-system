#!/usr/bin/env bash
# فحوص ما بعد البناء — تُشغَّل من G045 بعد B010 لا من G001.
# السبب: هذه الفحوص تقرأ صفحة الإصدار المبنية في dist/reports، وG001 يسبق B010 فيقرأ مخرجًا لم يُبنَ بعد.
# نُقلت هنا بنصّها وبحدودها دون تخفيف (ك-247: فحوص الأسطح تُنفَّذ في بوابات ما بعد البناء).
set -uo pipefail
B="${BRAIN_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
PASS=0; FAIL=0

ok()  { PASS=$((PASS+1)); printf '  ✔ %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  ✘ %s\n' "$1"; }

. "$B/tools/site_root.sh"
if ! site_root_resolve "$B"; then
  site_root_message
  exit 2
fi
export SITE_DIR="$SITE"

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
t() {  # t "الوصف" أمر...  — يمرّ إن كان رمز الخروج 0
  local name="$1"; shift
  if "$@" >"$TMP/t.out" 2>&1; then ok "$name"; else bad "$name"; sed 's/^/      /' "$TMP/t.out" | tail -6; fi
}

cd "$B" || exit 1
echo "ما بعد البناء) فحوص تقرأ الصفحة المبنية"
t "الفحص المسبق المبكر S015: موجب وسالبا G000 وG049" python3 tests/test_early_preflight.py
t "وسمان منفصلان ومرساة دليل عميقة" python3 "$B/tests/test_reliability_and_evidence_anchor.py"
t "موجب يمرّ وسالبان يُمنعان" python3 "$B/tests/test_en_parity_structure_scope.py"

echo "----- الحصيلة (ما بعد البناء) -----"
printf '  نجح: %s · فشل: %s\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ] || exit 1
exit 0
