import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "report"))
from check_report import check  # noqa: E402

S5 = " ".join(f"Sentence number {i} is here." for i in range(5))
S10 = " ".join(f"Sentence number {i} is here." for i in range(10))
GOOD = [
    "Procedurally Generated Medieval Cities in Minecraft",
    "Summary\nProject Aim: aim text here.\n\nApproach: how it works.",
    f"Related Work\nTitle, Author.\nSummary of Source: {S5}\n\nRelation to Project: taken.\n\nSource Critique: yes.",
    "Illustrative Figure\nFigure 1: a city.",
    f"Data Analysis\nAnalysis: {S10}",
    "Conclusion\nConclusion: it worked in part.",
]


def test_good_report_passes():
    assert check(GOOD) == []


def test_wrong_page_count():
    assert any("exactly 6" in p for p in check(GOOD + ["extra"]))


def test_missing_title_and_label():
    bad = list(GOOD)
    bad[1] = "Overview\nApproach: x."
    out = check(bad)
    assert any("title 'Summary'" in p for p in out) and any("Project Aim:" in p for p in out)


def test_short_analysis():
    bad = list(GOOD)
    bad[4] = "Data Analysis\nAnalysis: Only one sentence here."
    assert any("10 needed" in p for p in check(bad))
