#!/usr/bin/env python3
"""فحص ما قبل التشغيل (Preflight) — يُشغَّل قبل أي بناء أو تسليم.

الغرض: كشف الأعطال الصامتة التي لا تُنتج خطأً ظاهرًا لكنها تُفقد التقرير مكوّنًا كاملًا،
مثل: عنوان قسم لا يطابق أي كتلة عرض، أو اسم كتلة غير مدعوم في المولّد، أو حقل ناقص في
ملف الواجهة، أو خط يومي لم يُكمل خطواته.

آلية الربط الفعلية (المُفحوصة): ملف الواجهة يحمل `blocks` = {جزء من عنوان القسم → اسم الكتلة}،
والمولّد يرسم الكتلة عبر blocks.render_block(name) الذي يدعم أسماء محددة.

الاستخدام: python3 tools/preflight_check.py [REPORT_DATE]
رمز الخروج: 0 = كل الفحوص الحرجة نجحت · 1 = يوجد فشل حرج يمنع التسليم.
"""
# ── مسارات النظام: محمولة (تُقرأ من BRAIN_DIR / SITE_DIR، والافتراضي جذر الشجرة) ──
import os as _os
from pathlib import Path as _Path
_ROOT = _Path(__file__).resolve().parents[1]
BRAIN = _Path(_os.environ.get("BRAIN_DIR") or _ROOT)

def _tree(_env, _base, *_names):
    """جذر الشجرة المجاورة: من متغيّر البيئة أو من مجلد شقيق."""
    _v = _os.environ.get(_env)
    if _v:
        return _Path(_v)
    for _n in _names:
        _c = _base.parent / _n
        if _c.is_dir():
            return _c
    return _base.parent / _names[0]
SITE = _tree("SITE_DIR", _ROOT, "seawatch", "site")
import json, re, subprocess, sys
from pathlib import Path

B = Path(f'{BRAIN}')
GEN = Path(f'{SITE}/generator')
DATE = sys.argv[1] if len(sys.argv) > 1 else subprocess.run(['date', '-u', '+%F'], capture_output=True, text=True).stdout.strip()

fails, warns, oks = [], [], []
def check(cond, ok_msg, fail_msg):
    (oks if cond else fails).append(ok_msg if cond else fail_msg)
def warn(cond, ok_msg, warn_msg):
    (oks if cond else warns).append(ok_msg if cond else warn_msg)

# أسماء الكتل المدعومة فعليًا في المولّد (تُقرأ من موزّع render_block)
supported = set()
POLICY_F = B / 'appendices' / 'report-sections-policy.json'


def _policy():
    try:
        return json.loads(POLICY_F.read_text(encoding='utf-8'))
    except FileNotFoundError as e:
        # غياب ملف سياسة الأقسام = لا سياسة ⇒ تمنع البوابة (البند ثانيًا-4)
        raise RuntimeError(f"ملف سياسة الأقسام مفقود: {POLICY_F}") from e
    except (json.JSONDecodeError, OSError) as e:
        raise RuntimeError(f"ملف سياسة الأقسام غير مقروء: {type(e).__name__}") from e


_pol = _policy()
_HID = set(_pol.get('hidden_sections') or [])
_REQ = list(_pol.get('required_in_md') or _pol.get('required_sections') or [])
_ALLOWED_NO_BLOCK = _pol.get('allowed_no_block_sections') or {}
if not isinstance(_ALLOWED_NO_BLOCK, dict) or any(
        not isinstance(k, str) or not isinstance(v, str) or not v.strip()
        for k, v in _ALLOWED_NO_BLOCK.items()):
    raise RuntimeError("قائمة الأقسام بلا كتلة العرض المسموحة غير صالحة أو بلا أسباب")

bp = GEN / 'blocks.py'
if bp.exists():
    src = bp.read_text(encoding='utf-8')
    m = re.search(r'def render_block\(.*?\n(.*?)\n\ndef ', src, re.S)
    if m:
        supported = set(re.findall(r'name == "([^"]+)"', m.group(1)))
check(bool(supported), f"كتل العرض المدعومة: {len(supported)}", "تعذّر قراءة كتل العرض المدعومة من المولّد")

# ملف واجهة اليوم
meta_today = B / 'web' / 'meta' / f'{DATE}.json'
report = B / 'reports' / f'{DATE}-sectioned.md'
meta = None
if meta_today.exists():
    try:
        meta = json.loads(meta_today.read_text(encoding='utf-8'))
        check(True, "ملف الواجهة صالح (JSON)", "")
    except Exception as e:
        check(False, "", f"ملف الواجهة غير صالح: {e}")
else:
    warn(False, "", f"ملف الواجهة غير موجود بعد ({meta_today.name}) — طبيعي قبل الكتابة")

# 1) ربط الأقسام بالكتل: أسماء مدعومة · مفاتيح حيّة · أقسام بلا كتلة
if meta and isinstance(meta.get('blocks'), dict) and report.exists():
    bmap = meta['blocks']
    titles = re.findall(r'^##\s+(.+?)\s*$', report.read_text(encoding='utf-8'), re.M)
    names = {n.strip() for v in bmap.values() for n in str(v).split('+')}
    bad_names = sorted(names - supported)
    check(not bad_names, f"كل أسماء الكتل مدعومة ({len(names)})", f"أسماء كتل غير مدعومة (لن تُرسم): {bad_names}")
    dead = [k for k in bmap
            if not any(k in t for t in titles)
            and not any(h in k for h in _HID)
            and not any(str(v).split('+')[0].strip() in set(_pol.get('hidden_blocks') or [])
                        for v in [bmap[k]])]
    check(not dead, f"كل مفاتيح الكتل تطابق عنوانًا ({len(bmap)})", f"مفاتيح كتل لا تطابق أي عنوان (ربط ميت): {dead}")
    no_block = [t for t in titles if not any(k in t for k in bmap)]
    unapproved_no_block = [t for t in no_block if t not in _ALLOWED_NO_BLOCK]
    if unapproved_no_block:
        warn(False, "", "أقسام بلا كتلة عرض غير مدرجة في سياسة الأقسام النصية: "
             f"{unapproved_no_block}")
    elif no_block:
        warn(True, f"أقسام نصية بلا كتلة عرض مسموحة ومعللة ({len(no_block)})", "")
    else:
        warn(True, f"كل الأقسام مرتبطة بكتلة ({len(titles)} قسمًا)", "")
    if _REQ:
        got = [r for r in _REQ if any(r in t for t in titles)]
        check(len(got) == len(_REQ), f"أقسام التقرير المطلوبة ({len(got)}/{len(_REQ)})",
              f"أقسام ناقصة: {' · '.join([r for r in _REQ if r not in got])}")
    else:
        check(len(titles) >= 12, f"عدد أقسام التقرير {len(titles)}", f"أقسام ناقصة: {len(titles)} فقط")

# 2) حقول ملف الواجهة: مخطط بالمثال مقابل ملف أمس
metas = sorted((B / 'web' / 'meta').glob('*.json'))
if meta_today.exists() and len(metas) > 1:
    prev = [m for m in metas if m.name != meta_today.name][-1]
    a = set(json.loads(meta_today.read_text(encoding='utf-8')).keys())
    b = set(json.loads(prev.read_text(encoding='utf-8')).keys())
    check(not (b - a), "حقول ملف الواجهة مكتملة", f"حقول ناقصة في ملف الواجهة: {sorted(b - a)}")

# 3) مدخلات الخط اليومي (قوائم دائمة في المستودع لا /tmp)
for wl in ('watchlist/ofac-targets.txt', 'watchlist/original-sources.txt'):
    check((B / wl).exists(), f"{wl} موجود", f"مدخل مفقود: {wl}")

# 4) أدوات الخط
for tool in ('tools/check_feeds.py', 'tools/ofac_screen.py', 'tools/archive_originals.py',
             'tools/daily_pipeline.sh', 'tools/build_source_reliability.py', 'tools/ensure_devserver.sh',
             'validators/check_language.py', 'validators/validate_report.py'):
    check((B / tool).exists(), f"{tool} موجود", f"أداة مفقودة: {tool}")

# 5) المولّد بنسخة واحدة + السجلات المرجعية
for f in ('build_report.py', 'blocks.py', 'map_gulf.py', 'verify.py', 'build_site.py', 'sync_from_brain.py'):
    check((GEN / f).exists(), f"المولّد: {f}", f"ملف مولّد مفقود: {f}")
check((B / 'appendices' / 'source-reliability-40.md').exists(),
      "سجل موثوقية المصادر الأربعين موجود", "سجل موثوقية المصادر مفقود")
check((B / 'sources' / 'site.json').exists() or (GEN.parent / 'sources' / 'site.json').exists(),
      "sources/site.json موجود", "sources/site.json مفقود")
site = GEN.parent / 'sources' / 'site.json'
if site.exists():
    try:
        bu = json.loads(site.read_text(encoding='utf-8')).get('base_url', '')
        check(isinstance(bu, str) and bu.startswith('https://'), f"base_url مضبوط: {bu}", "base_url مفقود أو غير صالح")
    except Exception as e:
        fails.append(f"تعذّر قراءة sources/site.json: {e}")

def _known_block(feeds):
    """قيود المصادر الموثقة في appendices/feed-limitations.json.

    سياسة النظام تمنع تجاوز حماية المواقع. يُصنَّف التعذّر قيدًا معروفًا فقط إن
    كان المصدر مُدرجًا في السجل ومطابقًا لدليل الخطأ المسجَّل؛ وإلا فهو فشل حقيقي.
    """
    try:
        register = json.loads((B / 'appendices' / 'feed-limitations.json')
                              .read_text(encoding='utf-8'))
    except Exception:
        return "لا شيء"
    out = []
    for f in (feeds or {}).get("failed_feeds", []) or []:
        reason = f"{f.get('error', '')} {f.get('block_reason', '')}".lower()
        for item in register.get("limits", []):
            if f.get("num") == item.get("num") and any(
                    k.lower() in reason for k in item.get("match", [])):
                out.append(f.get("name") or f.get("num"))
                break
    return out or "لا شيء"


# 6) علامة الخط اليومي: إن وُجد تقرير اليوم وجب أن يكون الخط قد نجح
def _runbook_mark_evidence():
    """دليل مكافئ للعلامة صادر عن G038 ثم G039 في سجل الكتيب.

    لا يُقبل السجل بالاسم وحده: يجب أن تكون الخطوتان ناجحتين، وأن يعلن G038
    ملف العلامة كمخرج ذي بصمة، وأن يثبت سجلاهما الكتابة والتحقق بعد البوابة.
    """
    ledger_p = B / 'logs' / 'runbook' / DATE / f'{DATE}.jsonl'
    if not ledger_p.is_file():
        return ""
    last = {}
    try:
        for line in ledger_p.read_text(encoding='utf-8').splitlines():
            if line.strip():
                entry = json.loads(line)
                if entry.get('step'):
                    last[entry['step']] = entry
    except (OSError, json.JSONDecodeError, TypeError):
        return ""
    writer, schema = last.get('G038') or {}, last.get('G039') or {}
    if writer.get('status') not in ('done', 'done_warn') or writer.get('rc') != 0:
        return ""
    if schema.get('status') not in ('done', 'done_warn') or schema.get('rc') != 0:
        return ""
    mark_rel = f'logs/pipeline-{DATE}.json'
    mark_hash = (writer.get('outputs') or {}).get(mark_rel)
    if not re.fullmatch(r'[0-9a-f]{64}', str(mark_hash or '')):
        return ""
    gate_p = B / 'logs' / f'gate-{DATE}' / 'gate.json'
    if not gate_p.is_file():
        return ""
    try:
        gate = json.loads(gate_p.read_text(encoding='utf-8'))
        if gate.get('status') not in ('ok', 'warn') or not isinstance(gate.get('exit_code'), int):
            return ""
    except (OSError, json.JSONDecodeError, TypeError):
        return ""
    def _log(entry):
        rel = entry.get('log')
        if not rel:
            return ''
        p = Path(rel)
        if not p.is_absolute():
            p = B / p
        try:
            return p.read_text(encoding='utf-8')
        except OSError:
            return ''
    writer_log, schema_log = _log(writer), _log(schema)
    if 'العلامة (final)' not in writer_log or 'مخطط العلامة' not in schema_log:
        return ""
    return (f"علامة التشغيل موثقة من الكتيب (G038 كتب {mark_rel} ثم G039 تحقّق منها)"
            " — البوابة النهائية ناجحة أو ناجحة مع تحذير")


mark = B / 'logs' / f'pipeline-{DATE}.json'
if report.exists():
    if mark.exists():
        try:
            st = json.loads(mark.read_text(encoding='utf-8'))
            overall = st.get('overall')
            known = _known_block(st.get('feeds'))
            failed = [f.get("name") or f.get("num")
                      for f in ((st.get('feeds') or {}).get('failed_feeds') or [])]
            # مرجع واحد للأعطال المعروفة: tools/known_faults.py (البند هـ/و من مراجعة 23 أكتوبر)
            try:
                import sys as _sys
                _sys.path.insert(0, str(B / "tools"))
                from known_faults import classify_component as _cls
                _reasons = [(f.get("block_reason") or f.get("reason") or "") for f in
                            ((st.get("feeds") or {}).get("failed_feeds") or [])]
                _r = _cls("feeds", (st.get("feeds") or {}).get("status") or "degraded",
                          " ".join(_reasons), _reasons, today=DATE) if _reasons else {"allowed": True}
                only_known = bool(_r.get("allowed"))
            except ImportError:  # المرجع الواحد غير متاح: لا نتجاهل، نمنع (فشل مغلق)
                only_known = False
            others_ok = all((st.get(k) or {}).get('status') == 'ok'
                            for k in ('ofac', 'originals'))
            if overall == 'ok':
                check(True, f"الخط اليومي نجح ({overall})", "")
            elif overall == 'degraded' and only_known and others_ok:
                warn(True, "",
                     f"الخط اليومي degraded بقيود حماية معروفة فقط ({', '.join(map(str, failed))}) "
                     "— سياسة النظام تمنع تجاوز الحماية، وتُذكر القيود في حدّ البحث")
            else:
                fails.append(f"الخط اليومي لم ينجح ({overall}): "
                             f"مصادر متعذرة {failed} · قيود معروفة {known} · "
                             f"OFAC {(st.get('ofac') or {}).get('status')} · "
                             f"الأصول {(st.get('originals') or {}).get('status')}")
        except Exception as e:
            fails.append(f"علامة الخط غير صالحة: {e}")
    else:
        equivalent = _runbook_mark_evidence()
        check(bool(equivalent), equivalent,
              f"لا علامة نجاح للخط اليومي ({mark.name}) ولا دليل مكافئ مكتمل من الكتيب "
              "— لم يُنفَّذ الخط أو فشل قبل الكتابة")
else:
    warn(False, "", f"لا تقرير لهذا اليوم بعد ({report.name}) — طبيعي قبل الكتابة")

# 7) خادم المعاينة (تحذير لا فشل: مسار التسليم المعتمد هو الموقع الدائم)
code = subprocess.run(['curl', '-s', '-o', '/dev/null', '-w', '%{http_code}', '--max-time', '6',
                       'http://127.0.0.1:3000/'], capture_output=True, text=True).stdout.strip()
warn(code == '200', "خادم المعاينة يعمل (3000)",
     "خادم المعاينة متوقف (3000) — شغّل tools/ensure_devserver.sh")

# 6ب) مساعد اعتماد الدفع: مسار قديم بعد تحديث الإضافة = فشل دفع صامت = لا نقطة استعادة = نشر نسخة قديمة
try:
    helper = subprocess.run(['git', '-C', str(GEN.parent), 'config', '--get', 'credential.helper'],
                            capture_output=True, text=True).stdout.strip()
except (subprocess.SubprocessError, OSError) as e:
    # لا ابتلاع: تعذّر قراءة مساعد الاعتماد يعني أننا لا نعرف كيف يُعتمد الدفع ⇒ مانع
    helper = ''
    fails.append(f"تعذّر قراءة مساعد اعتماد الدفع: {type(e).__name__}")
if helper:
    mh = re.search(r'"([^"]+\.mjs)"', helper)
    check(bool(mh) and Path(mh.group(1)).exists(),
          "مساعد اعتماد الدفع سليم",
          f"مسار مساعد اعتماد الدفع قديم أو مفقود: {(mh.group(1) if mh else helper[:70])}")
else:
    warn(False, "", "لا مساعد اعتماد مضبوط لدفع نقطة الاستعادة")

# 6ج) سلسلة الذاكرة التراكمية: الدفتر الجامع + خريطة الرموز + حلّ كل رموز التقرير
master = B / 'cumulative-2026' / 'event-ledger-master.json'
cmap = B / 'appendices' / 'event-code-map.json'
check(master.exists(), "الدفتر الجامع موجود", f"الدفتر الجامع مفقود: {master.name} — شغّل tools/merge_ledger_daily.py")
check(cmap.exists(), "خريطة رموز الأحداث موجودة", "خريطة رموز الأحداث مفقودة — شغّل tools/merge_ledger_daily.py")
if master.exists() and report.exists():
    try:
        md = json.loads(master.read_text(encoding='utf-8'))
        pe = md.get('period_end', '')
        # الشرط: كل واقعة في ملفات اليوم مدمجة — أي period_end يغطي أحدث تاريخ واقعة مسجّلة
        ev_dates = []
        for df in (B / 'cumulative-2026' / 'daily').glob('*.json'):
            try:
                for ev in json.loads(df.read_text(encoding='utf-8')):
                    # يوم بلا وقائع: الصف يعلن الغياب صراحةً (no_incident) ولا يُحتسب واقعة،
                    # وإلا ظهر مانع كاذب في يوم لا واقعة فيه. أي واقعة حقيقية تبقى محتسبة.
                    if ev.get('no_incident'):
                        continue
                    if ev.get('date'):
                        ev_dates.append(ev['date'])
            except (json.JSONDecodeError, OSError, TypeError, AttributeError) as e:
                # ملف يوم غير مقروء = الدفتر لا يُثبت تغطيته ⇒ مانع (لا تخطٍّ صامت)
                fails.append(f"ملف يوم غير مقروء ({df.name}): {type(e).__name__}")
        newest = max(ev_dates) if ev_dates else DATE
        check(pe >= newest, f"الدفتر الجامع يغطي أحدث واقعة مسجّلة ({pe})",
              f"الدفتر الجامع لا يغطي أحدث واقعة في ملفات اليوم ({pe} < {newest}) — دمج ملف اليوم لم يُنفَّذ")
    except (json.JSONDecodeError, OSError, TypeError, KeyError, AttributeError) as e:
        # الدفتر الجامع غير مقروء = لا يُثبت تغطيته ⇒ مانع، والسبب مكتوب لا مُبتلَع.
        fails.append(f"تعذّر قراءة الدفتر الجامع ({type(e).__name__}): {e}")
if cmap.exists() and report.exists():
    try:
        known = set(json.loads(cmap.read_text(encoding='utf-8')).get('codes', {})) | \
                set(json.loads(cmap.read_text(encoding='utf-8')).get('aliases', {}))
        codes = sorted(set(re.findall(r'MN-\d{4}-\d{2}-\d{2}-\d{2}', report.read_text(encoding='utf-8'))))
        unknown = [c for c in codes if c not in known]
        check(not unknown, f"كل رموز التقرير مُحلّة ({len(codes)})",
              f"رموز غير مُحلّة في خريطة الرموز: {unknown}")
    except Exception as e:
        fails.append(f"تعذّر فحص حلّ الرموز: {e}")

# 7) خادم المعاينة (تحذير لا فشل: مسار التسليم المعتمد هو الموقع الدائم)

# 7) نظافة الخدمات: خدمة معاينة واحدة، وبلا خوادم قديمة معلّقة
import subprocess as _sp

def _listening(port):
    r = _sp.run(['bash', '-lc', f"ss -ltn 2>/dev/null | grep -c ':{port} '"], capture_output=True, text=True)
    try:
        return int((r.stdout or '0').strip().splitlines()[-1]) > 0
    except Exception:
        return False

_old_ports = [p for p in (8080, 8090) if _listening(p)]
check(not _old_ports, "لا خوادم معاينة قديمة معلّقة (8080/8090)",
      f"خوادم قديمة لا يزالت تعمل على: {_old_ports} — أوقفها لتجنّب مهام خدمية عالقة في لوحة المهام")
# تعليق القسم: «تحذير لا فشل: مسار التسليم المعتمد هو الموقع الدائم».
# قياس 30/11: check() جعل المنفذ 3000 فشلاً في GitHub Actions (لا خادم معاينة)،
# فظهر «ممنوع التسليم» بينما الكتيب يمرّر الرمز 1 كتحذير (warn_rc).
warn(_listening(3000), "خادم المعاينة يعمل على المنفذ المعتمد (3000)",
     "خادم المعاينة غير مستمع على 3000 — شغّل tools/ensure_devserver.sh 3000")
_chr = int((_sp.run(['bash', '-lc', "pgrep -c chromium 2>/dev/null || echo 0"], capture_output=True, text=True).stdout.strip().splitlines() or ['0'])[0].strip() or 0)
if _chr > 25:
    warns.append(f"عدد عمليات المتصفح مرتفع ({_chr}) — أغلق جلسات المتصفح غير المستخدمة")
else:
    oks.append(f"عدد عمليات المتصفح معقول ({_chr})")
oks.append("تنبيه تشغيلي: مهام الخدمات (services) لا تنتهي بحكم تصميمها، وليست مهام عالقة")

# 7ب) النسخة الاحتياطية على GitHub (المصدر الوحيد — لا نسخة مكرّرة داخل مستودع الموقع)
_bk_cands = [_os.environ.get("BACKUP_REPO_DIR"), Path(SITE).parent / "mda-marine-system", B.parent if (B.parent / "brain").is_dir() and B.name == "brain" else None]
_bk = next((Path(c) for c in _bk_cands if c and Path(c).is_dir()), Path(SITE).parent / "mda-marine-system")
if _bk.exists() and report.exists():
    _t = _bk / 'brain' / 'reports' / report.name
    check(_t.exists() and _t.stat().st_size == report.stat().st_size,
          "النسخة الاحتياطية على GitHub تضم تقرير اليوم بحجم مطابق",
          "النسخة الاحتياطية لا تضم تقرير اليوم — شغّل tools/github_backup.sh")
elif not _bk.exists():
    warns.append("مستودع النسخة الاحتياطية غير موجود محليًا — شغّل tools/github_backup.sh")
else:
    warns.append("لا تقرير لليوم لفحص النسخة الاحتياطية")
# 6د) رقم الإصدار: الصيغة «و ب YY/MM/NN» والتسلسل اليومي
import subprocess as _sp
_r = _sp.run(['python3', str(B / 'tools' / 'next_version.py'), '--precheck'], capture_output=True, text=True)
_line = ((_r.stdout or _r.stderr).strip().splitlines() or ['بلا مخرجات'])[-1].strip()
check(_r.returncode == 0, f"رقم الإصدار متسلسل وصحيح (قبل الكتابة) — {_line}", f"رقم الإصدار غير متسلسل: {_line}")

print(f"===== فحص ما قبل التشغيل — {DATE} =====")
for m in oks:   print(f"  ✔ {m}")
for m in warns: print(f"  ! {m}")
for m in fails: print(f"  ✘ {m}")
print(f"----- النتيجة: نجح {len(oks)} · تحذير {len(warns)} · فشل {len(fails)} -----")
print("الحكم: " + ("ممنوع التسليم — أصلح الفشل أولًا" if fails else "جاهز للتشغيل"))
sys.exit(1 if fails else 0)
