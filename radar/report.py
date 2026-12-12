"""Excel apply queue (the HTML email arrives in Phase 1c)."""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from radar.store import StoredJob

COLUMNS = [
    ("Verdict", 9),
    ("Score", 7),
    ("Title", 38),
    ("Company", 22),
    ("Location", 20),
    ("Min exp (yrs)", 9),
    ("Flags", 22),
    ("Missing must-haves", 18),
    ("Why", 50),
    ("JD evidence", 70),
    ("Apply link", 45),
    ("Sources", 16),
    ("First seen", 12),
]
FILLS = {
    "apply": PatternFill("solid", fgColor="E2F0D9"),
    "maybe": PatternFill("solid", fgColor="FFF2CC"),
    "skip": PatternFill("solid", fgColor="F2F2F2"),
}


def location_text(j: StoredJob) -> str:
    loc = ", ".join(c.title() for c in j.cities) or j.location_raw
    return f"{loc} (remote)" if j.remote and loc else ("Remote" if j.remote else loc)


def write_excel(jobs: list[StoredJob], path: str | Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Apply queue"
    ws.append([c for c, _ in COLUMNS])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for i, (_, width) in enumerate(COLUMNS, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    for j in jobs:
        link = j.apply_url or j.url
        ws.append(
            [
                j.verdict,
                j.score,
                j.title,
                j.company,
                location_text(j),
                "" if j.exp_min is None else j.exp_min,
                ", ".join(j.flags),
                ", ".join(j.must_missing),
                "; ".join(j.reasons),
                "\n".join(f"{k}: {v}" for k, v in j.evidence.items()),
                link,
                ", ".join(j.sources),
                (j.first_seen or "")[:10],
            ]
        )
        row = ws.max_row
        fill = FILLS.get(j.verdict)
        if fill:
            ws.cell(row=row, column=1).fill = fill
        link_cell = ws.cell(row=row, column=11)
        link_cell.hyperlink = link
        link_cell.font = Font(color="0563C1", underline="single")
        for col in (9, 10):
            ws.cell(row=row, column=col).alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = ws.dimensions
    if any("adzuna" in j.sources for j in jobs):
        ws.append([])
        ws.append(["Jobs by Adzuna (https://www.adzuna.in)"])
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
