# -*- coding: utf-8 -*-
"""Aggregation and scoring for WCAGAuditBaran."""
import re

IMPACT_WEIGHT = {"critical": 5.0, "serious": 2.0, "moderate": 1.0, "minor": 0.3,
                 "high": 2.0, "medium": 1.0, "low": 0.3}

NTH_CHILD = re.compile(r":nth-child\(\d+\)")
DIGITS = re.compile(r"\d+")


def normalize_selector(target):
    """Collapse dynamic parts so the header error groups across 50 pages."""
    if isinstance(target, list):
        target = " > ".join(str(part) for part in target)
    target = NTH_CHILD.sub(":nth-child(*)", str(target or ""))
    target = re.sub(r"\[(?:id|data-[\w-]+)=[\"'][^\"']*[\"']\]", "[*]", target)
    return DIGITS.sub("#", target)[:200]


def normalize_html(snippet):
    text = str(snippet or "")
    text = re.sub(r"(id|data-[\w-]+|aria-\w+)=[\"'][^\"']*[\"']", r"\1=*", text)
    text = DIGITS.sub("#", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:160]


def wcag_tags(tags):
    return sorted(tag.upper() for tag in (tags or [])
                  if re.match(r"^(wcag\d|section508)", tag, re.I))


def violation_records(page_url, axe_result):
    """Flatten an axe result into one record per impacted node."""
    records = []
    for violation in axe_result.get("violations", []) or []:
        for node in violation.get("nodes", []) or []:
            records.append({
                "rule": violation.get("id", "?"),
                "impact": violation.get("impact") or "minor",
                "help": violation.get("help", ""),
                "help_url": violation.get("helpUrl", ""),
                "description": violation.get("description", ""),
                "wcag": wcag_tags(violation.get("tags")),
                "selector": normalize_selector(node.get("target")),
                "html": normalize_html(node.get("html")),
                "failure": str(node.get("failureSummary") or "")[:300],
                "page": page_url,
            })
    return records


def custom_records(page_url, small_targets=None, trap_candidates=None):
    records = []
    for item in small_targets or []:
        records.append({
            "rule": "target-size", "impact": "serious",
            "help": "Interactive targets must be at least 24x24 CSS pixels (WCAG 2.5.8)",
            "help_url": "https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html",
            "description": "Touch target smaller than 24x24",
            "wcag": ["WCAG22AA", "WCAG2.5.8"],
            "selector": normalize_selector(item.get("selector")),
            "html": normalize_html(item.get("html")), "failure": item.get("size", ""),
            "page": page_url,
        })
    for item in trap_candidates or []:
        records.append({
            "rule": "keyboard-trap-heuristic", "impact": "moderate",
            "help": "Possible keyboard trap (heuristic) - verify with Tab/Shift+Tab",
            "help_url": "https://www.w3.org/WAI/WCAG22/Understanding/no-keyboard-trap.html",
            "description": "Element intercepts the Tab key",
            "wcag": ["WCAG21A", "WCAG2.1.2"],
            "selector": normalize_selector(item.get("selector")),
            "html": normalize_html(item.get("html")), "failure": item.get("reason", ""),
            "page": page_url,
        })
    return records


def dedupe(records):
    """Group identical issues across pages: one row with pages + count."""
    grouped = {}
    for record in records:
        key = (record["rule"], record["selector"], record["html"])
        if key not in grouped:
            grouped[key] = dict(record, pages=[], occurrences=0)
        entry = grouped[key]
        entry["occurrences"] += 1
        if record["page"] not in entry["pages"]:
            entry["pages"].append(record["page"])
    result = list(grouped.values())
    for entry in result:
        entry["page_count"] = len(entry["pages"])
    result.sort(key=lambda item: (-IMPACT_WEIGHT.get(item["impact"], 0.3),
                                 -item["page_count"], item["rule"]))
    return result


def score(issues):
    """100 minus weighted issues, capped at 5 issues per rule."""
    per_rule = {}
    for issue in issues:
        per_rule.setdefault(issue["rule"], []).append(issue)
    penalty = 0.0
    for items in per_rule.values():
        weight = IMPACT_WEIGHT.get(items[0]["impact"], 0.3)
        penalty += weight * min(len(items), 5)
    value = max(0, int(round(100 - penalty)))
    return value, grade(value)


def grade(value):
    if value >= 90:
        return "A"
    if value >= 75:
        return "B"
    if value >= 60:
        return "C"
    if value >= 40:
        return "D"
    return "F"


def parse_sitemap(xml_text):
    return re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml_text or "", re.I)


def count_by_impact(issues):
    counts = {}
    for issue in issues:
        counts[issue["impact"]] = counts.get(issue["impact"], 0) + 1
    return counts
