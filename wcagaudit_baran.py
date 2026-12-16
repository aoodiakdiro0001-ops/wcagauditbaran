#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""wcagaudit_baran.py - WCAG 2.2 audit with a white-label client report.

Crawls a URL or sitemap with one reused local Chrome (Playwright), injects
axe-core with the WCAG 2.0/2.1/2.2 A+AA rule sets, adds a 24x24 target-size
check and a keyboard-trap heuristic, groups repeated header/footer errors
across pages, and writes one printable HTML report plus a JSON summary.

Python 3.8+. Playwright for Python and Chrome are used locally; axe-core is
bundled in vendor/ (MPL-2.0, Deque Systems).

Usage:
    python3 wcagaudit_baran.py --url https://example.com --agency "Acme" --client "Globex"
    python3 wcagaudit_baran.py --sitemap https://example.com/sitemap.xml --limit 10
    python3 wcagaudit_baran.py --url https://app.example.com --session state.json
"""
import argparse
import html
import json
import os
import re
import ssl
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from dedupe import (count_by_impact, custom_records, dedupe, parse_sitemap,  # noqa: E402
                    score, violation_records)

VERSION = "1.0.0"
AXE_PATH = os.path.join(HERE, "vendor", "axe.min.js")
TEMPLATE = os.path.join(HERE, "client_report.html")
AXE_TAGS = ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]
CA_BUNDLE = "/etc/ssl/cert.pem"

TARGET_SIZE_JS = """() => {
  const out = [];
  const nodes = document.querySelectorAll('a, button, [role="button"], input[type="submit"], input[type="button"]');
  for (const el of nodes) {
    const rect = el.getBoundingClientRect();
    const style = getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || rect.width === 0 || rect.height === 0) continue;
    if (rect.width < 24 || rect.height < 24) {
      out.push({
        selector: el.tagName.toLowerCase() + (el.id ? '#' + el.id : ''),
        html: el.outerHTML.slice(0, 120),
        size: Math.round(rect.width) + 'x' + Math.round(rect.height),
      });
    }
  }
  return out.slice(0, 50);
}"""

TRAP_JS = """() => {
  const out = [];
  for (const el of document.querySelectorAll('[data-focus-trap], [onkeydown]')) {
    const handler = (el.getAttribute('onkeydown') || '').toLowerCase();
    if (handler.includes('tab') || el.hasAttribute('data-focus-trap')) {
      out.push({
        selector: el.tagName.toLowerCase() + (el.id ? '#' + el.id : ''),
        html: el.outerHTML.slice(0, 120),
        reason: el.hasAttribute('data-focus-trap') ? 'focus trap attribute' : 'Tab key handler',
      });
    }
  }
  return out.slice(0, 20);
}"""


# --------------------------------------------------------------------- helpers
def axe_version():
    try:
        with open(AXE_PATH, "r", encoding="utf-8", errors="ignore") as fh:
            head = fh.read(400)
    except OSError:
        return "?"
    match = re.search(r"axe(?:-core)?\s+v?(\d+\.\d+\.\d+)", head)
    return match.group(1) if match else "?"


def ssl_context():
    context = ssl.create_default_context()
    if not os.environ.get("SSL_CERT_FILE") and os.path.exists(CA_BUNDLE):
        try:
            context.load_verify_locations(CA_BUNDLE)
        except (ssl.SSLError, OSError):
            pass
    return context


def fetch_sitemap(url):
    request = urllib.request.Request(url, headers={"User-Agent": "WCAGAuditBaran/" + VERSION})
    with urllib.request.urlopen(request, timeout=30,
                                context=ssl_context() if url.startswith("https") else None) as response:
        return parse_sitemap(response.read().decode("utf-8", "replace"))


def normalize_url(value):
    if os.path.isfile(value):
        return "file://" + os.path.abspath(value)
    if not re.match(r"^[a-z]+://", value, re.I):
        return "https://" + value
    return value


# ----------------------------------------------------------------------- audit
def audit_pages(urls, channel="chrome", session=None):
    from playwright.sync_api import sync_playwright  # local import: tests run without it

    with open(AXE_PATH, "r", encoding="utf-8") as fh:
        axe_source = fh.read()

    records, page_results = [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=channel, headless=True)
        context = browser.new_context(
            storage_state=session if session else None,
            viewport={"width": 1280, "height": 900})
        page = context.new_page()
        for url in urls:
            try:
                page.goto(url, wait_until="load", timeout=30000)
                page.add_script_tag(content=axe_source)
                result = page.evaluate(
                    "async () => await axe.run(document, {runOnly: {type: 'tag', values: %s}})"
                    % json.dumps(AXE_TAGS))
                small = page.evaluate(TARGET_SIZE_JS)
                traps = page.evaluate(TRAP_JS)
            except Exception as error:  # one bad page must not stop the audit
                page_results.append({"url": url, "error": str(error)[:200],
                                     "issues": 0, "critical": 0})
                continue
            page_records = violation_records(url, result) + custom_records(url, small, traps)
            records.extend(page_records)
            page_results.append({
                "url": url, "error": None, "issues": len(page_records),
                "critical": sum(1 for item in page_records if item["impact"] == "critical"),
            })
        context.close()
        browser.close()
    return records, page_results


# ---------------------------------------------------------------------- report
def render_issue(item):
    pages = item.get("pages") or []
    shown = ", ".join(pages[:2]) + (" +%d" % (len(pages) - 2) if len(pages) > 2 else "")
    return (
        '<div class="issue"><div class="head">'
        '<span class="sev %s">%s</span> <b>%s</b> '
        '<span class="mono">%s</span> '
        '<span class="pages">%d page(s) · %d occurrence(s) · %s · %s</span></div>'
        '<p>%s</p><pre>%s</pre><a href="%s">%s</a></div>'
        % (html.escape(item["impact"]), html.escape(item["impact"]),
           html.escape(item["help"]), html.escape(item["selector"]),
           item["page_count"], item["occurrences"], html.escape(", ".join(item["wcag"])),
           html.escape(shown), html.escape(item["description"]),
           html.escape(item["html"] + "\n" + item["failure"]),
           html.escape(item["help_url"]), html.escape(item["help_url"])))


def build_report(agency, client, url, issues, pages, value, letter, axe_ver,
                 credit=True):
    with open(TEMPLATE, "r", encoding="utf-8") as fh:
        template = fh.read()
    counts = count_by_impact(issues)
    page_rows = "\n".join(
        "<tr><td class='mono'>%s</td><td>%d</td><td>%d</td></tr>" % (
            html.escape(item["url"]), item["issues"], item["critical"])
        for item in pages) or "<tr><td colspan=3>none</td></tr>"
    replacements = {
        "{{AGENCY}}": html.escape(agency),
        "{{CLIENT}}": html.escape(client),
        "{{URL}}": html.escape(url),
        "{{DATE}}": time.strftime("%Y-%m-%d"),
        "{{PAGES}}": str(len(pages)),
        "{{SCORE}}": str(value),
        "{{GRADE}}": letter,
        "{{TOTAL}}": str(len(issues)),
        "{{CRITICAL}}": str(counts.get("critical", 0)),
        "{{SERIOUS}}": str(counts.get("serious", 0)),
        "{{MODERATE}}": str(counts.get("moderate", 0)),
        "{{MINOR}}": str(counts.get("minor", 0)),
        "{{PAGE_ROWS}}": page_rows,
        "{{ISSUES}}": "\n".join(render_issue(item) for item in issues)
        or "<p>No issues found.</p>",
        "{{AXE_VERSION}}": axe_ver,
        "{{CREDIT}}": ("Generated with WCAGAuditBaran. " if credit else ""),
    }
    for token, value_ in replacements.items():
        template = template.replace(token, value_)
    return template


# ------------------------------------------------------------------------ CLI
def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="wcagaudit_baran.py",
        description="WCAG 2.2 audit with a white-label client report.")
    parser.add_argument("--version", action="version", version="WCAGAuditBaran " + VERSION)
    parser.add_argument("--url", default=None, help="a page or a local HTML file")
    parser.add_argument("--sitemap", default=None, help="sitemap.xml URL")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--session", default=None,
                        help="Playwright storage state JSON for logged-in pages")
    parser.add_argument("--channel", default="chrome", help="browser channel (chrome)")
    parser.add_argument("--agency", default="Your Agency")
    parser.add_argument("--client", default="Your Client")
    parser.add_argument("--out", default="wcag-report.html")
    parser.add_argument("--json", default=None, help="write the JSON summary here")
    parser.add_argument("--no-credit", action="store_true")
    parser.add_argument("--fail-on-critical", action="store_true")
    args = parser.parse_args(argv)

    if not args.url and not args.sitemap:
        print("pass --url or --sitemap", file=sys.stderr)
        return 2
    if args.session and not os.path.isfile(args.session):
        print("session file not found: " + args.session, file=sys.stderr)
        return 2
    if not os.path.isfile(AXE_PATH):
        print("axe-core missing: vendor/axe.min.js", file=sys.stderr)
        return 2

    urls = []
    if args.sitemap:
        try:
            urls = fetch_sitemap(args.sitemap)
        except Exception as error:
            print("cannot read sitemap: %s" % error, file=sys.stderr)
            return 2
    if args.url:
        urls.insert(0, normalize_url(args.url))
    urls = list(dict.fromkeys(urls))[:args.limit]
    if not urls:
        print("no URL to audit", file=sys.stderr)
        return 2

    axe_ver = axe_version()
    print("WCAGAuditBaran %s - WCAG 2.2 audit" % VERSION)
    print("=" * 58)
    print("axe-core %s · rules: %s · %d page(s)" % (axe_ver, ", ".join(AXE_TAGS), len(urls)))
    print("browser: %s (local, reused)" % args.channel)
    for url in urls:
        print("  " + url)

    records, pages = audit_pages(urls, channel=args.channel, session=args.session)
    issues = dedupe(records)
    value, letter = score(issues)
    counts = count_by_impact(issues)

    print("")
    for page in pages:
        if page["error"]:
            print("  FAILED  %s  (%s)" % (page["url"][:70], page["error"][:80]))
        else:
            print("  OK      %-60s %3d issue(s)" % (page["url"][:60], page["issues"]))
    print("")
    print("unique issues: %d  ·  critical %d · serious %d · moderate %d · minor %d" % (
        len(issues), counts.get("critical", 0), counts.get("serious", 0),
        counts.get("moderate", 0), counts.get("minor", 0)))
    print("score: %d/100  grade: %s" % (value, letter))

    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(build_report(args.agency, args.client, urls[0], issues, pages,
                              value, letter, axe_ver, credit=not args.no_credit))
    print("report: " + os.path.abspath(args.out))

    if args.json:
        summary = {"tool": "wcagaudit", "version": VERSION, "agency": args.agency,
                   "client": args.client, "urls": urls, "axe_version": axe_ver,
                   "score": value, "grade": letter, "counts": counts, "pages": pages,
                   "issues": [{key: item[key] for key in
                               ("rule", "impact", "help", "selector", "page_count",
                                "occurrences", "wcag")} for item in issues]}
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        print("summary: " + os.path.abspath(args.json))

    if args.fail_on_critical and counts.get("critical"):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
