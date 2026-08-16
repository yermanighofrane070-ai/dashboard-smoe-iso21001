"""
Conversion du rapport qualité (texte markdown) en document Word (.docx) professionnel.
"""
import re
from datetime import date
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

PRIMARY_COLOR = RGBColor(0x2F, 0x54, 0x96)
TEXT_COLOR = RGBColor(0x1E, 0x1E, 0x1E)
GRAY = RGBColor(0x6E, 0x6E, 0x6E)

RED_FILL, RED_TEXT = "FADCDC", RGBColor(0xAA, 0x28, 0x28)
ORANGE_FILL, ORANGE_TEXT = "FCEBD2", RGBColor(0xAA, 0x64, 0x14)
GREEN_FILL, GREEN_TEXT = "DEF0DE", RGBColor(0x28, 0x78, 0x28)
HEADER_FILL = "2F5496"


def _shade_cell(cell, hex_color):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def _set_cell_text(cell, text, color=None, bold=False, size=10):
    cell.text = ""
    p = cell.paragraphs[0]
    run = p.add_run(text)
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = color


def _is_table_separator(line):
    return bool(re.match(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$", line.strip()))


def _parse_table_row(line):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [_strip_inline_markdown(c.strip()) for c in line.split("|")]


def _strip_inline_markdown(text):
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    text = re.sub(r"`(.+?)`", r"\1", text)
    return text


def _style_for_cell(text, col_name):
    t = text.strip().lower()
    if col_name and "priorit" in col_name.lower():
        if t == "haute":
            return RED_FILL, RED_TEXT
        if t == "moyenne":
            return ORANGE_FILL, ORANGE_TEXT
        if t == "faible":
            return GREEN_FILL, GREEN_TEXT
    m = re.match(r"^([+-])\s?\d", t)
    if m:
        return (RED_FILL, RED_TEXT) if m.group(1) == "-" else (GREEN_FILL, GREEN_TEXT)
    return None, None


def _add_table(doc, rows):
    if len(rows) < 2:
        return
    headers, body = rows[0], rows[1:]
    n_cols = len(headers)
    body = [r + [""] * (n_cols - len(r)) if len(r) < n_cols else r[:n_cols] for r in body]

    table = doc.add_table(rows=1, cols=n_cols)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"

    for j, h in enumerate(headers):
        cell = table.rows[0].cells[j]
        _set_cell_text(cell, h, color=RGBColor(0xFF, 0xFF, 0xFF), bold=True, size=9.5)
        _shade_cell(cell, HEADER_FILL)

    for i, row_data in enumerate(body):
        row = table.add_row()
        for j, value in enumerate(row_data):
            cell = row.cells[j]
            fill, color = _style_for_cell(value, headers[j] if j < len(headers) else "")
            _set_cell_text(cell, value, color=color or TEXT_COLOR, bold=bool(fill), size=9.5)
            if fill:
                _shade_cell(cell, fill)
            elif i % 2 == 1:
                _shade_cell(cell, "F7F8FA")

    doc.add_paragraph()


def markdown_to_docx_bytes(markdown_text, institution_name):
    doc = Document()

    section = doc.sections[0]
    section.left_margin = Cm(2)
    section.right_margin = Cm(2)

    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)

    # --- Page de garde ---
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Pt(120)
    run = title.add_run("Rapport de suivi de la satisfaction")
    run.font.size = Pt(22)
    run.font.bold = True
    run.font.color.rgb = PRIMARY_COLOR

    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = sub.add_run("Conformité ISO 21001")
    run.font.size = Pt(16)
    run.font.bold = True
    run.font.color.rgb = TEXT_COLOR

    inst = doc.add_paragraph()
    inst.alignment = WD_ALIGN_PARAGRAPH.CENTER
    inst.paragraph_format.space_before = Pt(30)
    run = inst.add_run(institution_name)
    run.font.size = Pt(13)
    run.font.color.rgb = RGBColor(0x3C, 0x3C, 0x3C)

    d = doc.add_paragraph()
    d.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = d.add_run(f"Date : {date.today().strftime('%d/%m/%Y')}")
    run.font.size = Pt(11)
    run.font.color.rgb = GRAY

    doc.add_page_break()

    # --- Contenu ---
    lines = markdown_text.split("\n")
    i, n = 0, len(lines)
    while i < n:
        raw = lines[i].rstrip()
        stripped = raw.strip()

        if stripped.startswith("|") and i + 1 < n and _is_table_separator(lines[i + 1]):
            table_rows = [_parse_table_row(stripped)]
            i += 2
            while i < n and lines[i].strip().startswith("|"):
                table_rows.append(_parse_table_row(lines[i]))
                i += 1
            _add_table(doc, table_rows)
            continue

        if not stripped:
            i += 1
            continue

        if stripped.startswith("### "):
            h = doc.add_heading(level=3)
            r = h.add_run(_strip_inline_markdown(stripped[4:]))
            r.font.color.rgb = PRIMARY_COLOR
        elif stripped.startswith("## "):
            h = doc.add_heading(level=2)
            r = h.add_run(_strip_inline_markdown(stripped[3:]))
            r.font.color.rgb = PRIMARY_COLOR
        elif stripped.startswith("# "):
            h = doc.add_heading(level=1)
            r = h.add_run(_strip_inline_markdown(stripped[2:]))
            r.font.color.rgb = PRIMARY_COLOR
        elif re.match(r"^[-*]\s+", stripped):
            p = doc.add_paragraph(style="List Bullet")
            p.add_run(_strip_inline_markdown(re.sub(r"^[-*]\s+", "", stripped)))
        elif re.match(r"^\d+[.)]\s+", stripped):
            p = doc.add_paragraph(style="List Number")
            p.add_run(_strip_inline_markdown(re.sub(r"^\d+[.)]\s+", "", stripped)))
        elif stripped == "---":
            doc.add_paragraph("_" * 60).runs[0].font.color.rgb = RGBColor(0xCC, 0xCC, 0xCC)
        else:
            p = doc.add_paragraph()
            p.add_run(_strip_inline_markdown(stripped))

        i += 1

    from io import BytesIO
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
