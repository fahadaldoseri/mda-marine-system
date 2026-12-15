#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""يقرأ تغذيات RSS/Atom من sections/10-sources.md ويجلب مستجدات آخر 24/48/72 ساعة.

إصلاح 19 أكتوبر 2026 (بند 2 و3 من التدقيق المستقل): الأداة كانت تُرجع صفرًا دائمًا
فتظهر «ناجحة» في علامة الخط مهما كان عدد التغذيات الفاشلة. الآن:
  · رمز الخروج: 0 = مكتمل · 1 = متدهور (فشل محدود) · 2 = فاشل (تجاوز حد الفشل)
  · حدّ الفشل المقبول: 20% من التغذيات
  · تُكتب حالة تفصيلية: feeds/feeds-<التاريخ>.status.json
"""
# ── مسارات النظام: محمولة (تُقرأ من BRAIN_DIR / SITE_DIR، والافتراضي جذر الشجرة) ──
import os as _os
from pathlib import Path as _Path
import sys
_ROOT = _Path(__file__).resolve().parents[1]
BRAIN = _Path(_os.environ.get("BRAIN_DIR") or _ROOT)
if str(_Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(_Path(__file__).resolve().parent))
import argparse
import datetime as dt
import html
import json
import os as _os
import sys as _sys
import time
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from normalize_digits import to_latin  # الأرقام عند المصدر: المولَّد يُكتب لاتينيًا
import re
import ssl
import sys
import sys
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SRC = Path(f'{BRAIN}/sections/10-sources.md')
OUT = Path(f'{BRAIN}/feeds')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36'
HEADERS = {
    'User-Agent': UA,
    'Accept': 'application/rss+xml, application/atom+xml, application/xml, text/xml, text/html;q=0.9, */*;q=0.1',
    'Referer': 'https://www.google.com/',
}
# مصادر بلا تغذية آلية رسمية (موقعها JS ولا تغذية معلنة): تُقيَّد «يُفحص بالمتصفح»
# ولا تُحسب فشلًا — لا نبني مسارًا يتجاوز الحماية (سياسة المستخدم).
from source_channels import BROWSER_ONLY, BROWSER_ROUTES, MANUAL_REFERENCE  # ك-212: مصدر واحد لقنوات المصادر
FAIL_RATIO_LIMIT = 0.20
MIN_CONTENT_CHARS = 400
MIN_ITEMS = 1
UNVERIFIED_TLS_SOURCE_NUMS = {28}
UNVERIFIED_TLS_CONTEXT = ssl._create_unverified_context()

# The primary URL remains the URL in sections/10-sources.md.  These routes are
# source-owned feeds/pages (or the documented text proxy for the same URL), not
# substitute news sources.  Keep the via labels stable: they are written to the
# status file for auditability.
FALLBACK_ROUTES = {
    # عطل ك-65: وام (25) وواس (26) مواقع JS بلا تغذية RSS، فتُسجَّلان فشلًا كل يوم.
    # وام لها قناة رسمية معلنة على تلغرام (t.me/wamnews_en) — قناة مملوكة للجهة، لا تجاوز حماية.
    # 21 نوفمبر 2026: Lloyd's List (36) يرد 403 من Cloudflare على الموقع وكل تغذياته
    # (lloydslist.com والنطاق البديل maritimeintelligence.informa.com). قناته الرسمية
    # الوحيدة المقروءة بلا تجاوز حماية: تغذية بودكاست الجهة المسجّلة باسمها في دليل
    # Apple (id1388378983 ← feedUrl)، والمؤلف فيها «Lloyd's List» ورابطها lloydslist.com.
    # تغطية أسبوعية (حلقات تحليل) لا تعوّض عناوين الأخبار اليومية، ويُفصح عن ذلك في السجل.
    36: [
        {'url': 'https://feeds.soundcloud.com/users/soundcloud:users:435085245/sounds.rss',
         'via': 'official-podcast-rss:lloydslist', 'max_items': 20},
    ],
    25: [
        {'url': 'https://t.me/s/wamnews_en',
         'via': 'official-telegram:wamnews_en'},
    ],
    # ك-81: واس (26) موقع Next.js؛ بياناته الرسمية مُضمَّنة في الصفحة نفسها.
    26: [
        {'url': 'https://www.spa.gov.sa/ar', 'via': 'official:spa-next-data'},
        {'url': 'https://www.spa.gov.sa/', 'via': 'official:spa-home-next-data'},
    ],
    # قرار فهد 2026-11-30: أُوقفت مسارات الوسيط r.jina.ai للمصادر 14 و20 و41، لأن مواقعها ترد
    # بتحدي Cloudflare والوسيط يلتف عليه. تبقى الصفوف الرسمية المباشرة في sections/10-sources.md
    # ومسار المتصفح المباشر؛ وأي تعذّر بعد ذلك يُفصح عنه كما هو ولا يُرفع حدّ الفشل (0.20).
    # تدقيق التغذيات 2026-11-30: الرابط RSSFeeds.aspx?cms=… صفحة تعريف HTML بالتغذيات لا تغذية
    # (تعطي عناصر تنقّل مثل «BNA Services»). التغذية الحقيقية المعلنة في تلك الصفحة نفسها:
    # GenerateRssFeed.aspx?categoryId=153 (Local News) — قيست من الصندوق: HTTP 200 · text/xml ·
    # 100 عنصر مؤرخ (أحدثها 30 نوفمبر 2026). تُقدَّم على صفحة التعريف ولا تُحذف المسارات القديمة.
    17: [
        {'url': 'https://www.bna.bh/en/GenerateRssFeed.aspx?categoryId=153',
         'via': 'official:bna-en-rss-local'},
        {'url': 'https://www.bna.bh/en/RSSFeeds.aspx?cms=iQRpheuphYtJ6pyXUGiNqqtA5DItoRVa',
         'via': 'official:bna-en-rss'},
        {'url': 'https://web.archive.org/web/20260108135704/https://www.bna.bh/en/RSSFeeds.aspx?cms=iQRpheuphYtJ6pyXUGiNqqtA5DItoRVa',
         'via': 'archive:bna-en-rss'},
    ],
    28: [
        {'url': 'https://omannews.gov.om/rssinfo/',
         'via': 'fallback:omannews-rssinfo'},
        {'url': 'https://omannews.gov.om/',
         'via': 'fallback:omannews-home'},
        {'url': 'https://r.jina.ai/http://omannews.gov.om/',
         'via': 'fallback:jina.ai/omannews-home'},
    ],
    33: [
        {'url': 'https://r.jina.ai/http://www.maritime.dot.gov/rss.xml',
         'via': 'fallback:jina.ai/marad-rss'},
        {'url': 'https://r.jina.ai/http://www.maritime.dot.gov/msci',
         'via': 'fallback:jina.ai/msci'},
    ],
    # جولة 2026-10-29: أحد عشر مسارًا ثبت بالقياس الحي أنها تقرأ محتوى حقيقيًا،
    # فترقّت مصادرها من «مرجعية يدوية» إلى المسار الآلي. الوسيط r.jina.ai يُقرأ به
    # الصفحة الرسمية نفسها للجهة (لا مصدر بديل)، والجهة مملوكة للخبر.
    1: [
        {'url': 'https://r.jina.ai/https://www.ukmto.org/recent-incidents',
         'via': 'official-page:jina.ai/ukmto-incidents'},
    ],
    5: [
        {'url': 'https://r.jina.ai/https://www.imo.org/en/mediacentre/hottopics/pages/middle-east-highlighted-incidents.aspx',
         'via': 'official-page:jina.ai/imo-middle-east-incidents'},
    ],
    13: [
        {'url': 'https://shipnext.com/api/v2/fleet/public/9315159',
         'via': 'official-api:shipnext/vessel-9315159'},
    ],
    21: [
        {'url': 'https://r.jina.ai/https://akhbar-alkhaleej.com/',
         'via': 'official-page:jina.ai/akhbar-alkhaleej'},
    ],
    23: [
        {'url': 'https://r.jina.ai/https://www.gdnonline.com',
         'via': 'official-page:jina.ai/gdnonline'},
    ],
    27: [
        {'url': 'https://r.jina.ai/https://www.kuna.net.kw',
         'via': 'official-page:jina.ai/kuna'},
    ],
    29: [
        {'url': 'https://r.jina.ai/https://www.royalnavy.mod.uk/news',
         'via': 'official-page:jina.ai/royalnavy-news'},
    ],
    34: [
        {'url': 'https://r.jina.ai/https://www.mscio.eu/alerts/',
         'via': 'official-page:jina.ai/mscio-alerts'},
    ],
    40: [
        # ك-جديد (2026-10-30): صفحة /en/maritime-news هيكل JS (3432B) ووسيطها يعيد 385B بعنوان فقط،
        # فتفشل بـ«derived items without real content». القياس الحي أثبت أن مدوّنة MarineTraffic
        # الرسمية تعيد محتوى حقيقيًا (347950B · 18 عنصرًا حقيقيًا) ⇒ تُقدَّم كمسار أول.
        {'url': 'https://www.marinetraffic.com/blog/',
         'via': 'official:marinetraffic-blog'},
        {'url': 'https://r.jina.ai/https://www.marinetraffic.com/en/maritime-news',
         'via': 'official-page:jina.ai/marinetraffic-news'},
    ],
    44: [
        {'url': 'https://windward.ai/feed/', 'via': 'official:windward-rss'},
    ],
    12: [
        {'url': 'https://ofac.treasury.gov/recent-actions', 'via': 'official:ofac-recent-actions'},
    ],
    16: [
        {'url': 'https://www.bna.bh/GenerateRssFeed.aspx?categoryId=153', 'via': 'official:bna-ar-rss-local'},
    ],
    48: [
        {'url': 'https://www.understandingwar.org/wp-json/wp/v2/posts?per_page=10',
         'via': 'official-api:isw-wp-json'},
    ],
    # جولة 2026-11-20 (حل G033 الجذري): منذ انتقال التشغيل إلى السحابة (18 نوفمبر) تقطع المواقع
    # الإيرانية الاتصال (curl رمز 35)، وتغذية سنتكوم ContentType=1 تعود قناة فارغة بلا عنصر.
    # المسارات أدناه قنوات النشر الرسمية للجهة نفسها (لا وسيط ولا تجاوز حجب)، قيست حيًا من السحابة:
    #   30 ← DVIDS وحدة 72 «U.S. Central Command Public Affairs» (منصة وزارة الحرب الرسمية) · 44 عنصرًا.
    #   45 ← t.me/s/iribnews «کانال رسمی خبرگزاری صداوسیما» · 20 عنصرًا.
    #   46 ← t.me/s/isna94 قناة موثقة «کانال رسمی خبرگزاری ایسنا» (أعلنها isna.ir 2015) · 16 عنصرًا.
    #   47 ← t.me/s/mehrnews (مدرجة في الملف الرسمي لمهر على روبيكا وإيتا) · 20 عنصرًا.
    30: [
        {'url': 'https://www.dvidshub.net/rss/unit/72',
         'via': 'official:dvids-centcom-public-affairs'},
    ],
    45: [
        {'url': 'https://t.me/s/iribnews', 'via': 'official-channel:telegram/iribnews'},
    ],
    46: [
        {'url': 'https://t.me/s/isna94', 'via': 'official-channel:telegram/isna94'},
    ],
    47: [
        {'url': 'https://t.me/s/mehrnews', 'via': 'official-channel:telegram/mehrnews'},
    ],
    58: [
        # جولة 2026-11-06: yafm.net يعيد صفحة Account Suspended (8126B، عنصر مشتق واحد)،
        # ومسار المتصفح يعيد الصفحة نفسها (8031B، عنصر واحد). نسخة Wayback الرسمية
        # أعادت HTTP 200 · 31161B · 19 عنصرًا حقيقيًا عبر _payload_items.
        {'url': 'https://web.archive.org/web/20260101000000id_/https://yafm.net/',
         'via': 'archive:yafm-home-20260101'},
    ],
    # تدقيق التغذيات 2026-11-30: x.com يرد بتحدي Cloudflare «Just a moment» (HTTP 403) على
    # عناوين مشغّل GitHub منذ 26 نوفمبر (نجح 28/11 وفشل 26 و27 و29 و30)، ولا يُتجاوز التحدي.
    # قناتا نشر رسميتان للجهة نفسها (لا وسيط):
    #   19 ← DVIDS وحدة 164 «U.S. Naval Forces Central Command / U.S. 5th Fleet» · 41 عنصرًا مؤرخًا
    #        (DVIDS مقروءة من السحابة: المصدر 30 نجح عبرها في 30/11).
    #   18 ← صفحة أخبار وزارة الخارجية البحرينية الرسمية mofa.gov.bh/ar/news · 9 عناوين حقيقية
    #        (أولها يطابق أحدث منشور في @bahdiplomatic يوم 30/11). وصولها من المشغّل غير مثبت بعد.
    19: [
        {'url': 'https://www.dvidshub.net/rss/unit/164',
         'via': 'official:dvids-navcent-c5f'},
    ],
    18: [
        {'url': 'https://www.mofa.gov.bh/ar/news',
         'via': 'official:mofa-bh-news-ar'},
    ],
    51: [
        {'url': 'https://r.jina.ai/https://bairdmaritime.com/',
         'via': 'official-page:jina.ai/baird-maritime'},
    ],
}


def feeds():
    out, grab = [], False
    for ln in SRC.read_text(encoding='utf-8').splitlines():
        if ln.startswith('## تغذيات RSS'):
            grab = True
            continue
        if grab and ln.startswith('## '):
            break
        if grab:
            m = re.match(r'^\|\s*(\d+)\s*\|\s*(.+?)\s*\|\s*(\S+)\s*\|$', ln.strip())
            if m:
                out.append({'num': int(m.group(1)), 'name': m.group(2), 'url': m.group(3)})
    return out


def _clean(value):
    value = re.sub(r'<!\[CDATA\[(.*?)\]\]>', r'\1', value or '', flags=re.S)
    return html.unescape(re.sub(r'<[^>]+>', ' ', value)).strip()


def _visible_text(payload):
    text = payload.decode('utf-8', 'ignore') if isinstance(payload, bytes) else str(payload)
    text = re.sub(r'<(script|style)\b[^>]*>.*?</\1>', ' ', text, flags=re.I | re.S)
    text = re.sub(r'<[^>]+>', ' ', text)
    text = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', text)
    text = html.unescape(text)
    return re.sub(r'\s+', ' ', text).strip()


def parse(xml):
    """Parse RSS/Atom entries while tolerating namespaces and link styles."""
    items = []
    for m in re.finditer(r'<(item|entry)(?:\s[^>]*)?>(.*?)</\1\s*>', xml, re.S | re.I):
        body = m.group(2)
        title = re.search(r'<title\b[^>]*>(.*?)</title\s*>', body, re.S | re.I)
        link = (re.search(r'<link\b[^>]*href=["\']([^"\']+)', body, re.S | re.I)
                or re.search(r'<link\b[^>]*>(.*?)</link\s*>', body, re.S | re.I))
        date = re.search(r'<(pubDate|updated|published|dc:date)\b[^>]*>(.*?)</\1\s*>', body, re.S | re.I)
        items.append({
            'title': _clean(title.group(1)) if title else '',
            'link': _clean(link.group(1)) if link else '',
            'date': _clean(date.group(2)) if date else '',
        })
    return [item for item in items if item['title'] or item['link']]


def _next_data_items(raw):
    """يقرأ محتوى المواقع الحديثة من __NEXT_DATA__ المُضمَّن في الصفحة الرسمية.

    مسار رسمي: الصفحة نفسها تحمل بياناتها في HTML، فلا حاجة لتجاوز أي حماية.
    """
    match = re.search(
        r'<script[^>]*id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>', raw, re.S | re.I
    )
    if not match:
        return []
    try:
        data = json.loads(match.group(1))
    except Exception:
        return []
    found = []

    def walk(node, depth=0):
        if depth > 8 or len(found) >= 60:
            return
        if isinstance(node, dict):
            title = node.get('title') or node.get('headline') or node.get('name')
            if isinstance(title, str) and len(title.strip()) >= 8:
                link = (node.get('url') or node.get('link') or node.get('slug')
                        or node.get('uuid') or '')
                found.append({
                    'title': _clean(title),
                    'link': str(link),
                    'date': str(node.get('published_at') or node.get('publishedAt')
                                or node.get('date') or ''),
                })
            for value in node.values():
                walk(value, depth + 1)
        elif isinstance(node, list):
            for value in node:
                walk(value, depth + 1)

    walk(data)
    seen, items = set(), []
    for item in found:
        key = item['title']
        if key not in seen:
            seen.add(key)
            items.append(item)
    return items


def _derived_items(text, source_url):
    """Turn a valid proxy-rendered page into auditable, non-empty feed items."""
    items = []
    seen = set()
    patterns = [
        r'\[([^\]\n]{8,})\]\((https?://[^)\s]+)\)',
        r'<h[1-6][^>]*>(.*?)</h[1-6]\s*>',
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, text, re.I | re.S):
            title = _clean(match.group(1))
            link = match.group(2) if len(match.groups()) > 1 else source_url
            key = (title, link)
            if title and key not in seen:
                seen.add(key)
                items.append({'title': title, 'link': link, 'date': ''})
            if len(items) >= 50:
                return items
    if not items:
        title_match = re.search(r'(?im)^\s*Title:\s*(.+?)\s*$', text)
        title = _clean(title_match.group(1)) if title_match else ''
        if not title:
            title = next((line.strip() for line in text.splitlines() if line.strip()), '')
        if title:
            items.append({'title': title[:300], 'link': source_url, 'date': ''})
    return items


def _blocked_reason(text):
    sample = text[:2500].lower()
    markers = {
        'attention required': 'blocked page: Attention Required',
        'human verification': 'blocked page: Human Verification',
        'target url returned error': 'proxy reported target error',
        'access denied': 'blocked page: Access Denied',
        'just a moment': 'blocked page: Just a moment',
        'error 403': 'proxy reported HTTP 403',
        'human verification': 'human verification page',
        'are you a human': 'human verification page',
    }
    for marker, reason in markers.items():
        if marker in sample:
            return reason
    return ''


def _payload_items(payload, source_url):
    raw = payload.decode('utf-8', 'ignore') if isinstance(payload, bytes) else str(payload)
    text = _visible_text(raw)
    blocked = _blocked_reason(raw)
    if blocked:
        raise ValueError(blocked)
    # مسارات مخصّصة (حساب X · عرض تلغرام · وسيط نصّي): مستخرجها يقرأ المحتوى الحقيقي
    # من الحمولة الرسمية، ويُقدَّم على الاستخراج العام (عطل ك-2xx: ضجيج الصور والتنقّل).
    try:
        from content_extractors import items_for, is_real_item
    except ImportError:
        items_for = None
        is_real_item = None
    if items_for is not None:
        method, special = items_for(source_url, payload)
        if special:
            return special, len(text)
    # تدقيق التغذيات 2026-11-30: صفحة X بلا منشورات مستخرجة كانت تسقط إلى الاستخراج المشتق
    # فتُحسب «ناجحة» بعناصر مثل «This account doesn't exist» (المصدر 62 في 21 و28 نوفمبر).
    # صفحة حساب X لا تُقبل إلا بمنشورات حقيقية من مستخرج x-profile.
    _host = re.sub(r'^https?://(www\.)?', '', source_url).split('/')[0].lower()
    if _host in ('x.com', 'twitter.com', 'mobile.twitter.com'):
        low = raw.lower()
        if "this account doesn" in low or "account doesn\u2019t exist" in low or "account doesn’t exist" in low:
            raise ValueError("x profile: account doesn't exist")
        if 'account suspended' in low:
            raise ValueError('x profile: account suspended')
        raise ValueError('x profile without extractable posts')
    items = parse(raw)
    method = 'rss'
    if not items:
        items = _next_data_items(raw)
        method = 'next-data'
    if not items:
        items = _derived_items(raw, source_url)
        method = 'derived'
        # كل عنصر مشتق يلزمه أن يكون محتوى حقيقيًا لا رابط صورة ولا بند تنقّل.
        if is_real_item is not None:
            items = [it for it in items if is_real_item(it)]
        if len(items) < 3:
            raise ValueError(f'derived items without real content ({len(items)})')
    # عطل ك-82: هيكل تطبيق JS يُنتج «عنصرًا» واحدًا وهميًا من عنوان، فيظهر المصدر ناجحًا
    # بلا محتوى حقيقي. الشرط: أي استخراج مشتق من هيكل تطبيق يلزمه 3 عناصر على الأقل.
    shell = bool(re.search(r'polyfills\.[0-9a-f]{8}|runtime\.[0-9a-f]{8}|/_next/static/', raw, re.I))
    if method == 'derived' and shell and len(items) < 3:
        raise ValueError(f'app shell without real feed items ({len(items)} derived)')
    # عطل ك-81: مواقع Next.js تحمل بياناتها في <script>، فالنص المرئي قصير بطبعه.
    # القياس الصحيح: إن وُجدت عناصر مقروءة فالمحتوى كافٍ؛ وإلا يُقاس النص المرئي.
    if not items:
        if len(text) < MIN_CONTENT_CHARS:
            raise ValueError(f'content too short: {len(text)} chars < {MIN_CONTENT_CHARS}')
        raise ValueError(f'no feed items found (minimum {MIN_ITEMS})')
    # تدقيق المصادر 2026-11-30: صفحات تعيد عنصرًا إلى ثلاثة عناصر بلا تاريخ وكلها تشير إلى الصفحة
    # نفسها هي عناوين قوائم لا مادة (UKMTO 1: «Recent Incidents»، البحرية الملكية 29: «Royal Navy
    # News · 60 Second Update»، MSCIO 34: «Recent Incidents (0)»). تُعدّ فشلًا صريحًا لا نجاحًا.
    _self = source_url.rstrip('/')
    if len(items) <= 3 and all(not (it.get('date') or '').strip() for it in items) \
            and all((it.get('link') or '').rstrip('/') in ('', _self) for it in items):
        raise ValueError(f'placeholder items only ({len(items)} undated, self-linked)')
    content_chars = len(text) if len(text) >= MIN_CONTENT_CHARS else len(raw)
    return items, content_chars


# مسار رسمي يُقدَّم على العنوان الأساسي لأنه أنقى محتوى (عطل ك-82).
# تدقيق المصادر 2026-11-30: 12 و16 كان مسارهما الأساسي «ينجح» بمادة غير صحيحة، فلا يصل الفحص
# إلى البديل الرسمي أبدًا. 12: rss.xml برامج عقوبات أحدثها 655 يومًا ← صفحة الإجراءات الرسمية.
# 16: bahrain.bh يعيد عناصر تنقّل («Text & Colour Settings») ← تغذية بنا العربية الرسمية
# (bna.bh/GenerateRssFeed.aspx?categoryId=153 · text/xml · عناصر مؤرخة 30/11 من الصندوق).
PREFERRED_ROUTE = {25: 'https://t.me/s/wamnews_en',
                   12: 'https://ofac.treasury.gov/recent-actions',
                   16: 'https://www.bna.bh/GenerateRssFeed.aspx?categoryId=153'}


def _try_curl(url: str) -> tuple[bool, bytes, str]:
    """مسار احتياطي محكوم: curl يقرأ كامل الجسم ويتعامل مع القراءة المبتورة وإغلاق الاتصال.

    لا يتجاوز حجبًا: صفحة تحقق بشري أو رمز رفض (401/403/405/429) تُعاد كما هي ليُصنَّف العطل.
    """
    cmd = [
        'curl', '-sS', '-L', '--compressed', '--max-time', '40',
        '--write-out', '\n%{http_code}',
        '-A', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/124.0 Safari/537.36',
        url,
    ]
    try:
        done = subprocess.run(cmd, capture_output=True, timeout=60)
    except Exception as error:                       # noqa: BLE001
        return False, b'', f'curl تعذّر التنفيذ — {error}'
    body = done.stdout or b''
    if b'\n' in body[-8:]:
        head, _, tail = body.rpartition(b'\n')
        code_txt = tail.strip().decode('utf-8', 'replace')
        if code_txt.isdigit():
            body = head
            code = int(code_txt)
            if code in (401, 403, 405, 429):
                blocked = _blocked_reason(body.decode('utf-8', 'replace')[:4000]) or 'رفض الخادم الطلب'
                return False, b'', f'حجب مصدر — {blocked} (HTTP {code})'
            if code >= 400:
                return False, b'', f'HTTP Error {code} عبر curl'
    if done.returncode != 0 and not body:
        return False, b'', f'curl رمز {done.returncode}'
    return True, body, 'curl'


def _routes_for(feed):
    routes = [{'url': feed['url'], 'via': 'primary'}]
    seen = {feed['url']}
    for route in FALLBACK_ROUTES.get(feed['num'], []):
        if route['url'] not in seen:
            routes.append(route)
            seen.add(route['url'])
    preferred = PREFERRED_ROUTE.get(feed['num'])
    if preferred:
        routes.sort(key=lambda r: 0 if r['url'] == preferred else 1)
    return routes


def _error_text(error):
    return str(error).strip()[:180] or repr(error)[:180]


X_SNAPSHOT_MAX_AGE_H = 24



def _forbids_browser_after_official_block(attempts: list) -> bool:
    """يمنع مسار المتصفح إن فشل المسار الرسمي بـ 401 أو 403 أو تحدي Cloudflare (قاعدة فهد)."""
    marks = ('just a moment', 'checking your browser', 'cf-chl', 'blocked page', 'cloudflare')
    for attempt in attempts:
        via = str(attempt.get('via') or '')
        if 'jina' in via.lower():
            continue
        err = str(attempt.get('error') or '').lower()
        if 'http 401' in err or 'http 403' in err:
            return True
        if any(mark in err for mark in marks):
            return True
    return False


def _x_snapshot_items(url):
    """منشورات حساب X من أحدث لقطة X API رسمية مودعة (أو [] مع سبب). بلا شبكة."""
    m = re.match(r'^https?://(?:www\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/?$', url or '')
    if not m:
        return [], ''
    handle = m.group(1).lower()
    files = sorted(OUT.glob('x-api-snapshot-*.json'))[-2:]
    if not files:
        return [], 'x-snapshot: لا لقطة X API مودعة'
    now = dt.datetime.now(dt.timezone.utc)
    for path in reversed(files):
        try:
            snap = json.loads(path.read_text(encoding='utf-8'))
            fetched = dt.datetime.fromisoformat(snap['fetched_utc'].replace('Z', '+00:00'))
        except (OSError, ValueError, KeyError, TypeError) as error:
            return [], f'x-snapshot: لقطة غير مقروءة {path.name}: {type(error).__name__}'
        age_h = (now - fetched).total_seconds() / 3600
        if age_h > X_SNAPSHOT_MAX_AGE_H or age_h < -1:
            continue
        posts = {k.lower(): v for k, v in (snap.get('accounts') or {}).items()}.get(handle) or []
        items = [{'title': re.sub(r'\s+', ' ', p.get('text', '')).strip()[:300],
                  'link': p.get('url') or f'https://x.com/{m.group(1)}/status/{p.get("id")}',
                  'date': p.get('created_at', '')}
                 for p in posts if (p.get('text') or '').strip() and p.get('id')]
        if items:
            return items, f'{path.name} · {snap["fetched_utc"]} · عمرها {age_h:.1f} ساعة'
        return [], f'x-snapshot: لا منشورات للحساب {handle} في {path.name}'
    return [], f'x-snapshot: أحدث لقطة أقدم من {X_SNAPSHOT_MAX_AGE_H} ساعة'


def fetch(f):
    attempts = []
    for route in _routes_for(f):
        try:
            headers = {**HEADERS, 'Referer': f['url']}
            request = urllib.request.Request(route['url'], headers=headers)
            use_unverified_tls = (
                f['num'] in UNVERIFIED_TLS_SOURCE_NUMS and route['via'] != 'primary'
            )
            context = UNVERIFIED_TLS_CONTEXT if use_unverified_tls else None
            tls_verification = ('disabled_source_28_only' if use_unverified_tls else 'verified')
            with urllib.request.urlopen(request, timeout=25, context=context) as response:
                payload = response.read()
            items, content_chars = _payload_items(payload, route['url'])
            if route.get('max_items'):  # تغذية أرشيفية كاملة (بودكاست 36): الأحدث فقط
                items = items[:route['max_items']]
            attempts.append({
                'url': route['url'], 'via': route['via'], 'ok': True,
                'items_count': len(items), 'content_chars': content_chars,
                'tls_verification': tls_verification,
            })
            return {
                **f, 'ok': True, 'items': items, 'items_count': len(items),
                'content_chars': content_chars, 'via': route['via'],
                'fetched_url': route['url'], 'attempts': attempts,
                'tls_verification': tls_verification,
            }
        except Exception as error:
            message = _error_text(error)
            # ك-XX: رفض الخادم (401/403/405/429) أو صفحة تحقق بشري = «حجب مصدر» لا عطل مجهول.
            # سياسة المالك تمنع تجاوز الحجب، فيُسجَّل العطل بلفظ الحجب ليُصنَّف عطلًا معروفًا.
            code = getattr(error, "code", None)
            body_text = ""
            if code in (401, 403, 405, 429):
                try:
                    body_text = error.read().decode("utf-8", "replace")[:4000]
                except Exception:
                    body_text = ""
            blocked = _blocked_reason(body_text) if body_text else ""
            if blocked:
                message = f"حجب مصدر — {blocked} (HTTP {code})"
            elif code in (401, 403, 405, 429):
                message = f"حجب مصدر — رفض الخادم الطلب (HTTP {code})"
            # مسار احتياطي: قراءة مبتورة أو إغلاق اتصال في urllib لا يعني عطلًا نهائيًا.
            if 'حجب مصدر' not in message:
                ok_curl, payload_c, note_c = _try_curl(route['url'])
                if ok_curl:
                    try:
                        items, content_chars = _payload_items(payload_c, route['url'])
                    except Exception as curl_error:      # noqa: BLE001
                        items, content_chars = [], 0
                        message = f'{message} · curl: {curl_error}'
                    if items:
                        attempts.append({
                            'url': route['url'], 'via': f"{route['via']}+curl", 'ok': True,
                            'items_count': len(items), 'content_chars': content_chars,
                            'tls_verification': tls_verification,
                        })
                        return {
                            **f, 'ok': True, 'items': items, 'items_count': len(items),
                            'content_chars': content_chars, 'via': f"{route['via']}+curl",
                            'fetched_url': route['url'], 'attempts': attempts,
                            'tls_verification': tls_verification,
                        }
                    message = f'{message} · curl أعاد محتوى غير مقروء'
                else:
                    message = f'{message} · {note_c}'
            attempts.append({
                'url': route['url'], 'via': route['via'], 'ok': False,
                'error': message, 'tls_verification': tls_verification,
            })
    # تدقيق التغذيات 2026-11-30: x.com يحجب عناوين مشغّل GitHub بتحدي Cloudflare، ولا يُتجاوز.
    # المسار الرسمي البديل: لقطة X API v2 (قراءة فقط) يكتبها الروتين قبل الإطلاق عبر موصّل X
    # بتفويض OAuth للمالك، وتُودَع بيانات في feeds/x-api-snapshot-<DATE>.json. تُقبل اللقطة
    # فقط إن كان عمرها ≤ X_SNAPSHOT_MAX_AGE_H ساعة وفيها منشورات للحساب نفسه؛ وإلا يبقى الفشل.
    snap_items, snap_note = _x_snapshot_items(f['url'])
    if snap_items:
        attempts.append({'url': f['url'], 'via': 'official-api:x-snapshot', 'ok': True,
                         'items_count': len(snap_items), 'note': snap_note})
        return {
            **f, 'ok': True, 'items': snap_items, 'items_count': len(snap_items),
            'content_chars': sum(len(i['title']) for i in snap_items),
            'via': 'official-api:x-snapshot', 'fetched_url': f['url'],
            'attempts': attempts, 'tls_verification': 'verified', 'snapshot_note': snap_note,
        }
    if snap_note:
        attempts.append({'url': f['url'], 'via': 'official-api:x-snapshot', 'ok': False,
                         'error': snap_note, 'tls_verification': 'verified'})
    # مسار المتصفح الثابت: بديل أخير لمصدر يحجب الطلب الآلي ويستجيب لمتصفح حقيقي.
    # قاعدة فهد: لا يُستعمل هذا المسار لتجاوز 401 أو 403 أو تحدي Cloudflare على المسار الرسمي.
    browser_route = BROWSER_ROUTES.get(f['num'])
    if browser_route and not _forbids_browser_after_official_block(attempts):
        try:
            from browser_fetch import fetch_via_browser
            payload, note = fetch_via_browser(browser_route['url'])
            if payload is not None:
                items, content_chars = _payload_items(payload, browser_route['url'])
                attempts.append({'url': browser_route['url'], 'via': 'browser',
                                 'ok': True, 'items_count': len(items),
                                 'content_chars': content_chars, 'note': note})
                return {
                    **f, 'ok': True, 'items': items, 'items_count': len(items),
                    'content_chars': content_chars, 'via': 'browser',
                    'fetched_url': browser_route['url'], 'attempts': attempts,
                    'tls_verification': 'verified', 'browser_note': note,
                }
            attempts.append({'url': browser_route['url'], 'via': 'browser', 'ok': False,
                             'error': note, 'tls_verification': 'verified'})
        except (OSError, RuntimeError, ValueError, ImportError) as error:
            attempts.append({'url': browser_route['url'], 'via': 'browser', 'ok': False,
                             'error': _error_text(error), 'tls_verification': 'verified'})
    block_reason = 'all routes failed: ' + ' | '.join(
        f"{attempt['via']}: {attempt.get('error', 'invalid content')}" for attempt in attempts
    )
    return {
        **f, 'ok': False, 'error': attempts[-1].get('error', 'invalid content'),
        'items': [], 'items_count': 0, 'content_chars': 0, 'via': None,
        'fetched_url': None, 'attempts': attempts, 'block_reason': block_reason,
        'tls_verification': ('disabled_source_28_only'
                             if f['num'] in UNVERIFIED_TLS_SOURCE_NUMS else 'verified'),
    }


def _parse_date(value):
    """يحوّل تاريخ مادة التغذية إلى كائن زمني (RFC-822 أو ISO)، وإلا None."""
    import email.utils as _eu
    text = (value or '').strip()
    if not text:
        return None
    # تدقيق المصادر 2026-11-30: واس (26) تنشر pubDate طابعًا زمنيًا يونكس (مثل 1795956471)،
    # فكانت كل عناصرها «بلا تاريخ» ولا تُقاس حداثتها. يُقبل طابع من 10 أرقام فقط.
    if re.fullmatch(r'\d{10}', text):
        return dt.datetime.fromtimestamp(int(text), dt.timezone.utc)
    try:
        parsed = _eu.parsedate_to_datetime(text)
        if parsed:
            return (parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc))
    except Exception:
        pass
    try:
        parsed = dt.datetime.fromisoformat(text.replace('Z', '+00:00'))
        return (parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc))
    except Exception:
        return None


def _newest_age_days(entry):
    """عمر أحدث مادة في التغذية بالأيام، أو None إذا تعذّر الاستخراج (عطل ك-117)."""
    newest = None
    for item in entry.get('items', []):
        stamp = _parse_date(item.get('date', ''))
        # تدقيق المصادر 2026-11-30: عناصر بتاريخ مستقبلي (مواعيد فعاليات في Seatrade: 2027)
        # كانت تجعل العمر −320 يومًا فتخفي تقادم التغذية. لا يُحتسب تاريخ بعد الآن بأكثر من يومين.
        if stamp and stamp > dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=2):
            continue
        if stamp and (newest is None or stamp > newest):
            newest = stamp
    if not newest:
        return None
    return (dt.datetime.now(dt.timezone.utc) - newest).days


def count_sources(res, browser_only_nums=(), manual_reference_nums=()):
    """عدّ المصادر لا الصفوف (البند هـ): مصدر نجح على مسار وفشل على آخر لا يُحسب مرتين.

    ك-146: كان المنطق مضمَّنًا في main بمتغيّر غير معرّف فانهار الفحص على الشبكة؛ صار دالة
    تُختبر بلا شبكة في tests/test_feed_counters.py.
    """
    manual = set(manual_reference_nums or ())
    attempted = ({r['num'] for r in res} | set(browser_only_nums or ())) - manual
    ok_nums = {r['num'] for r in res if r['ok'] and r['num'] not in manual}
    failed_nums = attempted - ok_nums
    assert len(attempted) == len(ok_nums) + len(failed_nums), (
        f"عدادات التغذيات غير متسقة: {len(attempted)} != {len(ok_nums)}+{len(failed_nums)}")
    return attempted, ok_nums, failed_nums


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--date', default='', help='تاريخ ISO للتسمية (افتراضيًا تاريخ UTC اليوم)')
    ap.add_argument('--frozen', default='', help='مجلد جلب مجمّد (أو FEEDS_FROZEN_DIR): يُعاد استعماله بدل الشبكة')
    a = ap.parse_args()
    frozen_dir = a.frozen or _os.environ.get('FEEDS_FROZEN_DIR', '')
    stamp = a.date or dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d')

    F = [f for f in feeds() if f['num'] not in MANUAL_REFERENCE]
    print(f"  تغذيات مرصودة: {len(F)}")
    if not F:
        print("  ✘ لا تغذيات في sections/10-sources.md — خطأ إعداد")
        return 2
    frozen_meta = None
    if frozen_dir:
        # الجلب المجمّد: يُقرأ سجل المسارات الذي كُتبت منه الإجابات ولا شبكة. بعده المنطق نفسه حرفًا.
        import frozen_fetch
        try:
            res, frozen_meta = frozen_fetch.load_frozen(_Path(frozen_dir), stamp, [f['num'] for f in F])
        except frozen_fetch.FrozenFetchError as error:
            print(f"  ✘ الجلب المجمّد مرفوض (فشل مغلق، لا رجوع صامت إلى الشبكة): {error}")
            return 2
        print(f"  ◐ جلب مجمّد من {frozen_dir} · كُتب {frozen_meta['written_utc']} · عمره {frozen_meta['age_h']} ساعة · بلا شبكة")
    else:
        with ThreadPoolExecutor(max_workers=10) as ex:
            res = list(ex.map(fetch, F))
        # عطل ك-68: انقطاع اتصال عابر لمصدر واحد كان يُسجَّل فشلًا نهائيًا. إعادة محاولة واحدة.
        retry = [r for r in res if not r['ok'] and r['num'] not in BROWSER_ONLY
                 and any(k in str(r.get('error', '')).lower()
                         for k in ('timed out', 'incompleteread', 'connection reset', 'remote end closed'))]
        if retry:
            time.sleep(5)
            again = {r['num']: r for r in [fetch(x) for x in retry]}
            res = [again.get(r['num'], r) if (not r['ok'] and r['num'] in again) else r for r in res]
    ok = [r for r in res if r['ok']]
    browser_only = [r for r in res if not r['ok'] and r['num'] in BROWSER_ONLY]
    failed = [r for r in res if not r['ok'] and r['num'] not in BROWSER_ONLY]
    total = sum(len(r['items']) for r in ok)
    # القياس بعدد المصادر لا بعدد المسارات: المسار الواحد بسطرين لا يعني مصدرين فاشلين (عطل ك-64)
    # البند هـ: مصدر نجح على مسار وفشل على آخر كان يُحسب ناجحًا ومتعذّرًا معًا. فالعدّ بالمجموعات:
    # مفحوصة = المصادر التي جُربت · ناجحة = ما نجح على مسار واحد على الأقل · متعذّرة = الباقي.
    attempted, ok_nums, failed_nums = count_sources(res, BROWSER_ONLY, MANUAL_REFERENCE)
    # ك-XX: «failed_feeds» كانت تحمل مسارات فاشلة لمصادر نجحت على مسار آخر، فيظهر
    # مصدر ناجح في قائمة المتعذّرين ويخالف العدّاد. الصحيح: المتعذّر = مصدر فشلت كل مساراته.
    failed_attempts = [r for r in res if not r['ok']]
    failed = []
    failed_seen = set()
    for r in res:
        if not r['ok'] and r['num'] in failed_nums and r['num'] not in failed_seen:
            failed.append(r)
            failed_seen.add(r['num'])
    n_src = len(attempted)
    n_ok = len(ok_nums)
    n_fail = len(failed_nums)
    assert n_src == n_ok + n_fail, f'عدادات التغذيات غير متسقة: {n_src} != {n_ok}+{n_fail}'
    ratio = n_fail / n_src if n_src else 1.0
    print(f"  نجح: {n_ok} مصدرًا ({len(ok)} مسارًا) · فشل: {n_fail} مصدرًا · يُفحص بالمتصفح: {len({r['num'] for r in browser_only})} · عناصر مقروءة: {total}")
    print(f"  ◻ مرجعية تُراجع يدويًا: {len(MANUAL_REFERENCE)} مصدرًا · الأرقام: {sorted(MANUAL_REFERENCE)}")
    for r in browser_only:
        print(f"   ◐ {r['num']} {r['name'][:34]}: {BROWSER_ONLY[r['num']]}")
    for r in failed:
        print(f"   ✘ {r['num']} {r['name'][:34]}: {r['block_reason']}")
    # ك-117: نجاح الاتصال لا يعني حداثة المحتوى — تُقاس حداثة أحدث مادة وعدد عناصر كل تغذية.
    STALE_DAYS_LIMIT = 14
    empty = [r for r in ok if (r.get('items_count') or 0) == 0]
    stale = []
    for r in ok:
        r['latest_age_days'] = _newest_age_days(r)
        if r['latest_age_days'] is not None and r['latest_age_days'] > STALE_DAYS_LIMIT:
            stale.append(r)
    for r in empty:
        print(f"   ◐ {r['num']} {r['name'][:34]}: تغذية فارغة (صفر عنصر) — تُوسم ولا تُحسب فشلًا")
    for r in stale:
        print(f"   ◐ {r['num']} {r['name'][:34]}: محتوى متقادم — عمر أحدث مادة {r['latest_age_days']} يومًا")

    # Known-fault awareness (per owner directive): X account blocks and gCaptain
    # are disclosed known faults. If all current failures are covered by allowed
    # known-fault entries within their max_items, do not hard-fail the ratio.
    try:
        from known_faults import classify_component
        fail_items = [str(r.get('block_reason') or r.get('error') or r.get('name') or '') for r in failed]
        clf = classify_component('feeds', 'failed' if failed else 'ok', '', items=fail_items, today=stamp)
        known_covered = clf.get('allowed', False) and not clf.get('uncovered')
    except (ImportError, OSError, ValueError, KeyError, TypeError):
        # استثناءات متوقعة فقط: وحدة غير متاحة، أو ملف الإعفاءات غير مقروء/غير صالح، أو بنية ناقصة.
        # أي خطأ آخر يبقى ظاهرًا ولا يُخفى بوصفه «غير مغطى».
        known_covered = False
    if not ok:
        status = 'failed'
    elif ratio > FAIL_RATIO_LIMIT and not known_covered:
        status = 'failed'
    elif failed:
        status = 'degraded'
    else:
        status = 'ok'

    OUT.mkdir(exist_ok=True)
    # JSON اليومي هو سجل المسارات الكامل: لا تُحذف صفوف ok=false؛ فحذفها كان
    # يترك الملف بلا دليل على الفشل بينما يعلن status.json عددًا غير صفري.
    # المستهلكون الذين يريدون المحتوى يرشحون items غير الفارغة، كما يفعل measure_filter_savings.
    (OUT / f'feeds-{stamp}.json').write_text(
        to_latin(json.dumps(res, ensure_ascii=False, indent=1)), encoding='utf-8')
    lines = [f"# مستجدات التغذيات — {stamp} UTC", "",
             f"تغذيات مفحوصة: {n_src} · ناجحة: {n_ok} · فاشلة: {n_fail} · عناصر: {total}",
             f"◻ مرجعية تُراجع يدويًا: {len(MANUAL_REFERENCE)} مصدرًا · الأرقام: {sorted(MANUAL_REFERENCE)}", ""]
    for r in ok:
        lines.append(f"## {r['num']}. {r['name']} — via: {r['via']} · عناصر: {r['items_count']} · محتوى: {r['content_chars']} حرف")
        for it in r['items'][:5]:
            lines.append(f"- {it['date'][:25]} · {it['title'][:110]}")
        lines.append("")
    for r in failed:
        lines.append(f"## {r['num']}. {r['name']} — الحالة: فشل · السبب: {r['block_reason']}")
        lines.append("")
    (OUT / f'feeds-{stamp}.md').write_text(to_latin("\n".join(lines)), encoding='utf-8')
    checked_feeds = [{
        'num': r['num'], 'name': r['name'], 'primary_url': r['url'],
        'ok': r['ok'], 'via': r.get('via'), 'fetched_url': r.get('fetched_url'),
        'items_count': r.get('items_count', 0), 'content_chars': r.get('content_chars', 0),
        'latest_age_days': r.get('latest_age_days'),
        'tls_verification': r.get('tls_verification', 'verified'),
        **({'block_reason': r['block_reason']} if not r['ok'] else {}),
    } for r in res]
    (OUT / f'feeds-{stamp}.status.json').write_text(to_latin(json.dumps({
        'date': stamp, 'status': status, 'checked': n_src, 'ok': len({r['num'] for r in ok}),
        'failed': n_fail, 'browser_only': sorted({r['num'] for r in browser_only}),
        'manual_reference': sorted(MANUAL_REFERENCE),
        'stale': sorted({r['num'] for r in stale}), 'empty': sorted({r['num'] for r in empty}),
        'stale_days_limit': STALE_DAYS_LIMIT,
        'fail_ratio': round(ratio, 3), 'fail_ratio_limit': FAIL_RATIO_LIMIT, 'items': total,
        'checked_feeds': checked_feeds,
        'failed_feeds': [{
            'num': r['num'], 'name': r['name'], 'primary_url': r['url'],
            'error': r['error'], 'block_reason': r['block_reason'], 'attempts': r['attempts'],
        } for r in failed],
        'failed_attempts': [{
            'num': r['num'], 'name': r['name'], 'via': None,
            'error': r['error'], 'block_reason': r['block_reason'],
        } for r in failed_attempts],
        'written_utc': (frozen_meta['written_utc'] if frozen_meta else dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')),
        **({'frozen_from': {'sha256_json': frozen_meta['sha256_json'], 'age_h': frozen_meta['age_h']}} if frozen_meta else {}),
    }, ensure_ascii=False, indent=1)), encoding='utf-8')
    print(f"  ✔ حُفظ: feeds-{stamp}.json / .md / .status.json — الحالة: {status}")
    return {'ok': 0, 'degraded': 1, 'failed': 2}[status]


if __name__ == '__main__':
    raise SystemExit(main())
