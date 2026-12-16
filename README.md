# WCAGAuditBaran - WCAG 2.2 audit with a white-label client report

**Crawl a site, run axe-core with the WCAG 2.0/2.1/2.2 A+AA rule sets, add a 24x24 target-size check and a keyboard-trap heuristic, group the repeated header/footer errors once with the page count, and hand the client one printable HTML report.**

```bash
python3 wcagaudit_baran.py --url https://example.com --agency "Acme Agency" --client "Globex"
python3 wcagaudit_baran.py --sitemap https://example.com/sitemap.xml --limit 10
python3 wcagaudit_baran.py --url https://app.example.com --session state.json
python3 wcagaudit_baran.py --url https://example.com --json summary.json --no-credit
```

Python 3.8+ with Playwright for Python and local Chrome. axe-core is bundled in `vendor/` (MPL-2.0, Deque).

## The problem it solves

Agencies owe clients a WCAG 2.1/2.2 report, but the free tools emit raw JSON and the SaaS platforms bill monthly. This runs locally, covers the 2.2 AA rule set, and produces the client-facing document - with the same header error counted once, not fifty times.

## What you get

- **One reused browser** - a single Chrome context for every page (`--channel chrome`), optional Playwright `storage_state` session for logged-in pages.
- **axe-core 4.14.1** with `wcag2a, wcag2aa, wcag21aa, wcag22aa`.
- **Target size (WCAG 2.5.8)** - every visible link/button/input rectangle smaller than 24x24 CSS px.
- **Keyboard-trap heuristic** - elements with a `Tab` key handler or a `data-focus-trap` attribute are flagged as *possible* traps to verify manually.
- **Cross-page de-duplication** - a repeated header/footer error becomes one row with `page_count` and `occurrences`; dynamic ids and `:nth-child(n)` are normalised first.
- **Score and grade** - 100 minus weighted unique issues (critical 5, serious 2, moderate 1, minor 0.3), capped at 5 issues per rule. A >= 90, B >= 75, C >= 60, D >= 40, F.
- **White-label HTML report** - agency name, client name, date, pages table, grouped issues with selector, snippet, WCAG tags, affected pages and the official fix link. `--no-credit` removes the generator footer.
- **JSON summary** (`--json`) with pages, counts, score and grouped issues.
- **`--fail-on-critical`** for CI.

## Proof from this build

A local demo page with a missing `lang`, two images without `alt`, an unlabelled input, a tiny button, low contrast and an empty link:

```
$ python3 wcagaudit_baran.py --url demo.html --agency "Baran Agency" --client "Demo Shop"
axe-core 4.14.1 · rules: wcag2a, wcag2aa, wcag21aa, wcag22aa · 1 page(s)
browser: chrome (local, reused)
  OK      file:///.../demo.html                                     6 issue(s)

unique issues: 6  ·  critical 2 · serious 4 · moderate 0 · minor 0
score: 82/100  grade: B
report: wcag-report.html
summary: summary.json
```

**14/14 unit tests pass** (`python3 -m unittest discover -s tests -v`): selector and HTML normalisation, WCAG tag filtering, axe flattening, cross-page grouping with page counts, scoring and grades, sitemap parsing, custom target-size records, impact counts, escaped report rendering with tokens filled, axe version, URL normalisation and the CLI error paths.

## What's in the ZIP

`wcagaudit_baran.py`, `dedupe.py`, `client_report.html`, `vendor/axe.min.js` (axe-core 4.14.1, MPL-2.0), the 14-test suite, README and MIT LICENSE.

## Requirements

Python 3.8+, Playwright for Python (`pip install playwright`) and Chrome installed locally. No account, no paid service.

## Honest scope

- This is an automated audit, not a WCAG certification: axe catches a large part of the machine-checkable criteria, not all of them (focus order, meaningful sequence, plain language).
- The keyboard-trap check is a heuristic: verify with Tab / Shift+Tab.
- Target size is measured on visible elements only, at a 1280x900 viewport.
- Repeated-error grouping depends on normalisation: two errors that differ in real content stay separate.
- The session file is passed to Playwright and never logged; do not commit it.
- A sitemap is parsed by `<loc>` elements; nested sitemaps are not followed.

---

# العربية - WCAGAuditBaran

**تدقيق WCAG 2.2 مع تقرير عميل بعلامتك التجارية: يزحف الموقع، يشغّل axe-core بقواعد 2.0/2.1/2.2 AA، يضيف فحص مقاس الهدف 24×24 وفحصاً استدلالياً لمصائد لوحة المفاتيح، يجمع خطأ الترويسة/التذييل المتكرر مرة واحدة مع عدد الصفحات، ويخرج تقرير HTML واحداً قابلاً للطباعة.**

- **متصفح واحد يُعاد استخدامه** مع دعم ملف جلسة Playwright للصفحات المحمية.
- **axe-core 4.14.1** بقواعد `wcag2a, wcag2aa, wcag21aa, wcag22aa`.
- **مقاس الهدف (2.5.8):** كل رابط/زر/حقل مرئي أصغر من 24×24 بكسل.
- **مصيدة لوحة المفاتيح:** استدلالي — عناصر فيها معالج `Tab` أو `data-focus-trap` تُعلَّم للمراجعة اليدوية.
- **إزالة التكرار عبر الصفحات:** خطأ الترويسة المتكرر يظهر مرة واحدة مع عدد الصفحات والوقوع.
- **درجة وتقدير:** 100 ناقص الأوزان (حرج 5، خطير 2، متوسط 1، بسيط 0.3) بحد أقصى 5 لكل قاعدة · A/B/C/D/F.
- **تقرير HTML أبيض العلامة** باسم الوكالة والعميل والتاريخ، مع المحدد والمقتطف ووسوم WCAG وعدد الصفحات ورابط الإصلاح الرسمي · `--no-credit` يحذف التذييل.
- **ملخص JSON** و`--fail-on-critical` للـCI.
- **14/14 اختباراً ناجحاً** · Python 3.8+ مع Playwright وChrome المحليين.
- **النطاق بصدق:** تدقيق آلي وليس شهادة WCAG؛ وفحص المصيدة استدلالي؛ ومقاس الهدف على العناصر المرئية فقط؛ وملف الجلسة لا يُسجَّل لكن لا ترفعه إلى git؛ والـsitemap المفهرس لا يُتاَبَع.

---

**Support:** bug fixes free for one year - 📧 baranavisat@gmail.com · ☎️ / WhatsApp +90 531 326 37 22 · wa.me/905313263722
BTC: bc1q8dhtdrndxsl70e97t8grydfe6pjue37zrhzf6c · USDT-TRC20: TLWdTjqqogkXNEXGiPWsGdjFP6ioycxeWW

**License:** MIT © 2026 Baran Avisat - free to use, modify and redistribute with the copyright notice kept. Bundled axe-core is MPL-2.0.

**Tags:** accessibility, wcag, a11y, audit, axe-core, playwright, agency, client-report, html-report, python, cli, offline
