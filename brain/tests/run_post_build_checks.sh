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

SURFACE_DATE="${D:-$(date -u +%F)}"
cd "$B" || exit 1

echo "ما بعد البناء) فحوص تقرأ الصفحة المبنية"
# بوابة تماثل النسخة الإنجليزية (تقرأ الصفحة الإنجليزية المبنية): نُقلت من run_checks.sh بنصّها
ENMD="$SITE/sources/i18n/en/${SURFACE_DATE}-sectioned.en.md"
# الإصلاح الذاتي (21 نوفمبر): نسخة إنجليزية معزولة لا تُبنى ولا تُنشر، فلا يُقاس تماثلها.
if python3 "$B/tools/auto_heal.py" isolated --date "$SURFACE_DATE" --surface en >/dev/null 2>&1; then
  ok "EN-parity-${SURFACE_DATE} — النسخة الإنجليزية معزولة لهذا اليوم (logs/auto-heal)"
elif [ -f "$ENMD" ]; then
  if python3 "$B/validators/check_en_parity.py" --date "$SURFACE_DATE" >/dev/null 2>&1; then
    ok "EN-parity-${SURFACE_DATE}"
  else
    bad "EN-parity-${SURFACE_DATE} — الترجمة تفقد بنية أو رقمًا"
  fi
fi


t "سطح إضافات: العناوين المنقولة في صفحتها وحدها" python3 validators/check_additions_surface.py --date "$SURFACE_DATE"
t "الفحص المسبق المبكر S015: موجب وسالبا G000 وG049" python3 tests/test_early_preflight.py
t "وسمان منفصلان ومرساة دليل عميقة" python3 "$B/tests/test_reliability_and_evidence_anchor.py"
t "موجب يمرّ وسالبان يُمنعان" python3 "$B/tests/test_en_parity_structure_scope.py"
t "السجل الحاكم للمفردات: صلاحية · إنفاذ · سبب ومصدر · منع التعديل اليدوي · تغطية الأسطح" python3 tests/test_vocab_registry.py
t "أمانة المحتوى: أعمدة الجداول وأعداد المصادر من الدفتر" python3 validators/check_content_fidelity.py --date "$SURFACE_DATE"

echo "----- الحصيلة (ما بعد البناء) -----"
printf '  نجح: %s · فشل: %s\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ] || exit 1
exit 0
