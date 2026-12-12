# G045 — روابط الدليل بلا مرساة عميقة (تقرير 11/12/2026)

## الادعاء
فحص G045 (`test_reliability_and_evidence_anchor.py`) يطلب أن كل `ev-link` فيه `#` في الرابط. البطاقات الأربع المتبقية (ما عدا NI-) روابطها قاعدية بلا `#`.

## ما تحقق بالتشغيل
- `straits.live/feed.xml` → 200 (36694 بايت). `windward.ai/feed/` → 200 (157316 بايت). `ukmto.org/recent-incidents` → 403 من هذه الحاوية، فلا يُقرأ منه شيء.
- بطاقة MN-2026-12-11-02 و-03 (straits.live): عناصر الخلاصة تحمل `<link>` من نوع `news.google.com/rss/articles/...` (إعادة توجيه من Google News)، وليس رابط الموقع نفسه. أمثلة مطابقة: «Explosion and fire on two oil tankers in the Strait of Hormuz» (11/12/2026 15:10)، و«Iran Shoots Down US MQM-170 Drone Over Strait of Hormuz Using Electronic Warfare» (11/12/2026 10:19).
- بطاقة MN-2026-12-11-04 (windward): العنصر «Tanker Attacks Spread Beyond the Strait of Hormuz to UAE Anchorages» بتاريخ 08/12/2026 13:47، رابطه `https://windward.ai/blog/tanker-attacks-spread-beyond-the-strait-of-hormuz-to-uae-anchorages/`.
- بطاقة MN-2026-12-11-01 (UKMTO): لا يمكن جلب الصفحة، فلا يوجد عنصر ولا مرساة مثبتة.

## ما لم يُفعل ولماذا
- لم تُغيَّر شيفرة الفحص. لم يُضف `#` إلى أي رابط، لأن أي مرساة لا تُعرف من المصدر تُعد اختلاقًا.
- الروابط المأخوذة من الخلاصة لا تحتوي على `#`. فاستبدال `evidence_ref` بها وحدها لا يجتاز G045.
- يبقى الخياران: (أ) روابط عناصر بمرساة يتحقق منها المالك من الصفحة نفسها، أو (ب) استثناء مكتوب من قاعدة المرساة لروابط الخلاصة/المصدر القاعدي، وهذا تغيير في البوابة يحتاج موافقة كتابية من المالك.

## الحالة
G045 لم يجتز. لم يُنشر شيء. القرار مطلوب من المالك.
