"""Check the report PDF against the fixed shape in docs/rubric.md.

    python report/check_report.py report/main.pdf

Needs pdftotext (poppler). Exit code 1 and a list of problems if any check fails.
"""
import re
import subprocess
import sys

PAGES = [  # (title the page must start with, labels that must open a paragraph, min sentences per label)
    (None, [], {}),
    ("Summary", ["Project Aim:", "Approach:"], {}),
    ("Related Work", ["Summary of Source:", "Relation to Project", "Source Critique:"], {"Summary of Source:": 5}),
    ("Illustrative Figure", [], {}),
    ("Data Analysis", ["Analysis:"], {"Analysis:": 10}),
    ("Conclusion", ["Conclusion:"], {}),
]


def sentences(text):
    return len([s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(])", text.strip()) if len(s.split()) >= 3])


def paragraph(page, label):
    """Text from the label to the next blank line, the next label or the end of the page."""
    i = page.find(label)
    if i < 0:
        return None
    rest = page[i + len(label):]
    stop = [m.start() for m in [re.search(r"\n\s*\n", rest)] if m]
    stop += [rest.find(lb) for _, lbs, _ in PAGES for lb in lbs if rest.find(lb) > 0]
    return rest[: min(stop)] if stop else rest


def check(pages):
    """pages: list of page texts. Returns a list of problems (empty = pass)."""
    bad = []
    if len(pages) != 6:
        bad.append(f"the report has {len(pages)} pages; it must have exactly 6")
    for n, (title, labels, mins) in enumerate(PAGES):
        if n >= len(pages):
            break
        page = pages[n]
        body = [ln.strip() for ln in page.splitlines() if ln.strip()]
        if title and (not body or not body[0].startswith(title)):
            first = body[0][:40] if body else ""
            bad.append(f"page {n + 1} must start with the title '{title}' (starts with '{first}')")
        for lb in labels:
            p = paragraph(page, lb)
            if p is None:
                bad.append(f"page {n + 1} has no paragraph starting '{lb}'")
            elif lb in mins and sentences(p) < mins[lb]:
                bad.append(f"page {n + 1}: '{lb}' has {sentences(p)} sentences; at least {mins[lb]} needed")
    if pages and "Procedurally Generated Medieval Cities" not in pages[0].replace("\n", " "):
        bad.append("page 1 must carry the project name")
    return bad


def pdf_pages(path):
    out = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True, check=True).stdout
    pages = out.split("\f")
    return pages[:-1] if pages and not pages[-1].strip() else pages


if __name__ == "__main__":
    problems = check(pdf_pages(sys.argv[1] if len(sys.argv) > 1 else "report/main.pdf"))
    print("\n".join(problems) if problems else "report check passed")
    sys.exit(1 if problems else 0)
