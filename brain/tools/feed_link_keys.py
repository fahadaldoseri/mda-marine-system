#!/usr/bin/env python3
"""مفاتيح الربط بين عناصر التغذيات — قراءة فقط، بلا شبكة ولا نموذج (تدقيق المصادر 2026-11-30).

يقرأ feeds/feeds-<DATE>.json ويستخرج من نص كل عنصر (العنوان والرابط) مفاتيح ربط حرفية فقط:
  · رقم تحذير/تنبيه UKMTO بصيغة NNN-YY (مثل 225-26)، بشرط ذكر UKMTO أو تحذير/تنبيه في النص نفسه
  · رقم مذكرة JMIC (JMIC ADVISORY NOTE [UPDATE] 118)
  · رقم IMO من 7 أرقام بعد «IMO»
  · اسم السفينة: بعد بادئة صريحة (MV · M/V · MT · M/T) أو كلمة سفينة/ناقلة مع اسم بأحرف كبيرة أو بين «»
  · القطاع Z1–Z5 من كلمات القطاعات وأسماء المناطق في appendices/zone-registry.json (مطابقة حرفية)
  · التاريخ ISO لكل عنصر من تاريخ التغذية نفسه (لا يُخمَّن تاريخ لعنصر بلا تاريخ)
ثم يجمع العناصر التي تشترك في مفتاح رسمي (UKMTO/JMIC/IMO) أو اسم سفينة في مجموعة واحدة، ويُعلّم
المجموعة «عابرة للمصادر» إذا جاءت من أكثر من مصدر.

حدود الأداة: لا تكتب في الدفتر ولا تغيّر أي عدّ أو عتبة أو بوابة. مخرجها ملف قراءة لخطوة بناء دفتر
اليوم (W030) كي تُحمل الأرقام الرسمية إلى `source_excerpt` (فيشتق S072 حقل official_ref) وتُملأ
`imo_number` و`vessel_name` و`sector_id` حين يذكرها المصدر نصًّا، وتُجمع مصادر الواقعة الواحدة.

  python3 tools/feed_link_keys.py --date 2026-11-30 --write     # feeds/feed-link-keys-<DATE>.json
  python3 tools/feed_link_keys.py --date 2026-11-30 --out x.json
الحالات: 0 كُتب/حُسب · 1 ملف التغذيات مفقود أو غير مقروء (تنبيه، لا يُكتب مخرج).
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

B = Path(__file__).resolve().parent.parent
_DIGITS = str.maketrans(
    ''.join(chr(0x0660 + i) for i in range(10))
    + ''.join(chr(0x06F0 + i) for i in range(10)),
    '01234567890123456789',
)
UKMTO_RE = re.compile(r'\b(\d{3})-(2[5-9])\b')
UKMTO_CTX = re.compile(r'UKMTO|WARNING|ADVISORY|تحذير|تنبيه', re.I)
JMIC_RE = re.compile(r'JMIC\s+ADVISORY\s+NOTE(?:\s+UPDATE)?\s*(?:No\.?\s*)?(\d{1,4})', re.I)
IMO_RE = re.compile(r'\bIMO\s*(?:No\.?|number|:)?\s*(\d{7})\b', re.I)
# اسم السفينة بعد بادئة صريحة: أحرف كبيرة (CAMEROON PROSPERITY) أو كلمات تبدأ بحرف كبير (Eternity C)
VESSEL_PREFIX_RE = re.compile(
    r'\b(?:M/V|M/T|MV|MT)\s+["“\']?([A-Z][A-Za-z0-9\-]+(?:\s+(?:[A-Z0-9][A-Za-z0-9\-]*))*)')
VESSEL_CAPS_RE = re.compile(
    r'\b(?:tanker|vessel|ship|carrier|bulker|containership)\s+["“\']?([A-Z][A-Z0-9\-]{2,}(?:\s+[A-Z0-9][A-Z0-9\-]*){0,3})\b')
VESSEL_AR_RE = re.compile(r'(?:السفينة|الناقلة|سفينة|ناقلة)\s+[«"“]([^»"”]{2,40})[»"”]')
_NOT_VESSEL = {'UKMTO', 'IRGC', 'US', 'USS', 'UK', 'IMO', 'JMIC', 'CENTCOM', 'NAVCENT', 'AIS', 'LNG', 'LPG', 'VLCC'}
_STOP_TAIL = {'Was', 'Is', 'Has', 'Had', 'Says', 'Said', 'In', 'At', 'Off', 'Near', 'After', 'Hit', 'Attacked',
              'Seized', 'Reports', 'Reported', 'And', 'The', 'Of', 'To', 'From', 'On', 'With', 'By'}


def _zone_terms(brain: Path):
    reg = json.loads((brain / 'appendices' / 'zone-registry.json').read_text(encoding='utf-8'))
    terms = set()
    for a in reg.get('areas', []):
        if a.get('sector'):
            for k in ('ar', 'en'):
                if a.get(k):
                    terms.add((a[k].lower(), a['sector']))
    for z in reg.get('zones', []):
        for kw in z.get('keywords', []):
            terms.add((kw.lower(), z['id']))
    return sorted(terms)


def _vessels(text: str) -> list[str]:
    out = set()
    for rx in (VESSEL_PREFIX_RE, VESSEL_CAPS_RE):
        for m in rx.finditer(text):
            words = m.group(1).split()
            while words and words[-1] in _STOP_TAIL:
                words.pop()
            words = words[:4]
            name = ' '.join(words).strip(' -')
            if len(name) >= 3 and name.upper() not in _NOT_VESSEL:
                out.add(name.upper())
    for m in VESSEL_AR_RE.finditer(text):
        out.add(m.group(1).strip())
    return sorted(out)


def keys_for(text: str, terms) -> dict:
    text = (text or '').translate(_DIGITS)
    low = text.lower()
    out = {'ukmto': [], 'jmic': [], 'imo': [], 'vessel': [], 'zones': []}
    if UKMTO_CTX.search(text):
        out['ukmto'] = sorted({f'{a}-{b}' for a, b in UKMTO_RE.findall(text)})
    out['jmic'] = sorted(set(JMIC_RE.findall(text)))
    out['imo'] = sorted(set(IMO_RE.findall(text)))
    out['vessel'] = _vessels(text)
    out['zones'] = sorted({z for t, z in terms if t and t in low})
    return out


def _iso_date(value: str) -> str:
    try:
        sys.path.insert(0, str(B / 'tools'))
        from check_feeds import _parse_date  # مصدر واحد لقراءة تواريخ التغذيات
    except ImportError:  # بلا محلل لا يُخمَّن تاريخ
        return ''
    stamp = _parse_date(value or '')
    return stamp.date().isoformat() if stamp else ''


def analyse(date: str, brain: Path = B) -> dict:
    feeds = json.loads((brain / 'feeds' / f'feeds-{date}.json').read_text(encoding='utf-8'))
    terms = _zone_terms(brain)
    per_source = collections.defaultdict(collections.Counter)
    groups = collections.defaultdict(list)
    zone_items = []
    seen = set()
    for row in feeds:
        if not row.get('ok'):
            continue
        for it in row.get('items') or []:
            title = (it.get('title') or '').strip()
            sig = (row['num'], title[:120])
            if not title or sig in seen:  # الصف المكرر للمصدر نفسه لا يُعدّ مرتين
                continue
            seen.add(sig)
            k = keys_for(f"{title} {it.get('link', '')}", terms)
            iso = _iso_date(it.get('date', ''))
            c = per_source[row['num']]
            c['items'] += 1
            c['dated'] += 1 if iso else 0
            own = (it.get('link') or '').rstrip('/')
            c['own_link'] += 1 if own and own != (row.get('fetched_url') or row.get('url') or '').rstrip('/') else 0
            for name in ('ukmto', 'jmic', 'imo', 'vessel', 'zones'):
                c[name] += 1 if k[name] else 0
            ref = {'num': row['num'], 'name': row.get('name', ''), 'title': title[:160],
                   'date': iso, 'link': it.get('link', ''), 'zones': k['zones']}
            for name in ('ukmto', 'jmic', 'imo', 'vessel'):
                for v in k[name]:
                    groups[f'{name.upper()}:{v}'].append(ref)
            if k['zones']:
                zone_items.append(ref)
    cross = sorted(g for g, v in groups.items() if len({x['num'] for x in v}) > 1)
    tot = collections.Counter()
    for c in per_source.values():
        tot.update(c)
    return {
        'date': date,
        'tool': 'tools/feed_link_keys.py',
        'rule': 'مفاتيح حرفية من نص المادة فقط؛ لا تثبت واقعة ولا تُغني عن مقتطف الأصل، ولا تغيّر عدًّا ولا عتبة.',
        'totals': dict(tot),
        'cross_source_groups': cross,
        'groups': dict(sorted(groups.items())),
        'zone_items': zone_items[:200],
        'zone_items_total': len(zone_items),
        'per_source': {str(n): dict(c) for n, c in sorted(per_source.items())},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description='مفاتيح الربط بين عناصر التغذيات (قراءة فقط)')
    ap.add_argument('--date', required=True)
    ap.add_argument('--out', default='')
    ap.add_argument('--write', action='store_true', help='اكتب feeds/feed-link-keys-<DATE>.json')
    ap.add_argument('--brain', default=str(B))
    a = ap.parse_args()
    brain = Path(a.brain).resolve()
    try:
        res = analyse(a.date, brain)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'   ◐ تعذّر استخراج مفاتيح الربط (لا مخرج): {type(exc).__name__}: {exc}')
        return 1
    out = a.out or (str(brain / 'feeds' / f'feed-link-keys-{a.date}.json') if a.write else '')
    if out:
        Path(out).write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        print(f'   كُتب: {out}')
    t = res['totals']
    print(f"   عناصر {t.get('items', 0)} · مؤرخة {t.get('dated', 0)} · برابط خاص {t.get('own_link', 0)} · "
          f"UKMTO {t.get('ukmto', 0)} · JMIC {t.get('jmic', 0)} · IMO {t.get('imo', 0)} · "
          f"سفينة {t.get('vessel', 0)} · بقطاع {t.get('zones', 0)}")
    print(f"   مجموعات بمفتاح: {len(res['groups'])} · عابرة للمصادر: {len(res['cross_source_groups'])} "
          f"{res['cross_source_groups'][:10]}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
