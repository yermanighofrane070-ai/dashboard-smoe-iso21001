"""
Générateur de rapport visuel — version Word (.docx), miroir de report_visual.py (PDF).
"""
import io
from datetime import date

from docx import Document
from docx.shared import Pt, Cm, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from report_visual import (
    LOGO_ESSAI, LOGO_CARTHAGE, SURVEY_NAMES, STATUS_HEX, _make_chart,
)

PRIMARY = RGBColor(0x2F, 0x54, 0x96)
TEXT_COLOR = RGBColor(0x1E, 0x1E, 0x1E)
GRAY = RGBColor(0x6E, 0x6E, 0x6E)
ZEBRA_HEX = "F7F8FA"
HEADER_FILL = "2F5496"

STATUS_FILL_HEX = {
    "🔴 Non conforme — action corrective immédiate": "FADCDC",
    "🟠 Plan d'amélioration à mettre en place": "FCEBD2",
    "🟡 Satisfaisant — à surveiller": "FFF2CC",
    "🟢 Excellent — maintenir": "DEF0DE",
}


def _shade_cell(cell, hex_color):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def _set_cell_text(cell, text, color=None, bold=False, size=9.5):
    cell.text = ""
    p = cell.paragraphs[0]
    run = p.add_run(str(text))
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = color


def _clean_status(label):
    return (label or "").replace("🔴 ", "").replace("🟠 ", "").replace("🟡 ", "").replace("🟢 ", "")


def build_docx(results, consolidated_by_survey, institution_name, period_label="Année académique 2025/2026",
               intro_text=None, conclusion_text=None, survey_notes=None, section_texts=None, include_sections=None):
    section_texts = section_texts or {}
    include_sections = include_sections or []
    SECTION_TITLES = {"points_forts": "Points forts", "points_vigilance": "Points de vigilance", "plan_actions": "Plan d'actions recommandé"}
    SECTION_PREFIX = {"points_forts": "FORTS", "points_vigilance": "VIGILANCE", "plan_actions": "ACTIONS"}

    doc = Document()
    section = doc.sections[0]
    section.left_margin = Cm(2)
    section.right_margin = Cm(2)
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)

    # --- Couverture ---
    try:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        r1 = p.add_run()
        r1.add_picture(LOGO_ESSAI, height=Cm(2.2))
        tabs = p.paragraph_format.tab_stops
        r2 = p.add_run("\t\t\t\t\t\t\t")
        r3 = p.add_run()
        r3.add_picture(LOGO_CARTHAGE, height=Cm(2.2))
    except Exception:
        pass

    for _ in range(4):
        doc.add_paragraph()

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("Rapport d'analyse des enquêtes de satisfaction")
    run.font.size = Pt(20)
    run.font.bold = True
    run.font.color.rgb = PRIMARY

    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = sub.add_run(institution_name)
    run.font.size = Pt(13)
    run.font.color.rgb = RGBColor(0x3C, 0x3C, 0x3C)

    per = doc.add_paragraph()
    per.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = per.add_run(period_label)
    run.font.size = Pt(11)
    run.font.color.rgb = GRAY

    d = doc.add_paragraph()
    d.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = d.add_run(f"Date : {date.today().strftime('%d/%m/%Y')}")
    run.font.size = Pt(11)
    run.font.color.rgb = GRAY

    doc.add_page_break()

    # --- Méthodologie et participation ---
    h = doc.add_heading(level=1)
    h.add_run("Méthodologie et participation").font.color.rgb = PRIMARY
    doc.add_paragraph(intro_text or (
        "Ce rapport présente les résultats des enquêtes de satisfaction menées auprès des "
        "différentes parties prenantes de l'établissement, dans le cadre du système de "
        "management de la qualité conforme à la norme ISO 21001. Les scores sont exprimés "
        "sur une échelle de 1 à 5 et comparés aux seuils cibles définis par processus."
    ))

    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    for j, h_ in enumerate(["Élément", "Valeur"]):
        c = table.rows[0].cells[j]
        _set_cell_text(c, h_, color=RGBColor(0xFF, 0xFF, 0xFF), bold=True)
        _shade_cell(c, HEADER_FILL)
    for i, (code, res) in enumerate(results.items()):
        row = table.add_row()
        _set_cell_text(row.cells[0], f"Répondants — {SURVEY_NAMES.get(code, code)}")
        _set_cell_text(row.cells[1], res["n_respondents"])
        if i % 2 == 1:
            _shade_cell(row.cells[0], ZEBRA_HEX)
            _shade_cell(row.cells[1], ZEBRA_HEX)
    doc.add_paragraph()

    # --- Une section par enquête ---
    for code, res in results.items():
        doc.add_page_break()
        h = doc.add_heading(level=1)
        h.add_run(f"Résultats — {SURVEY_NAMES.get(code, code)}").font.color.rgb = PRIMARY
        doc.add_paragraph(f"{res['n_respondents']} répondant(s) ont participé à cette enquête.")
        note = (survey_notes or {}).get(code)
        if note:
            doc.add_paragraph(note)

        bloc_rows = sorted(
            [(f"{b} — {i['titre']}", i["moyenne"], i["statut_label"]) for b, i in res["blocs"].items()],
            key=lambda x: -x[1],
        )
        rtable = doc.add_table(rows=1, cols=4)
        rtable.style = "Table Grid"
        for j, h_ in enumerate(["Rang", "Processus", "Score", "Statut"]):
            c = rtable.rows[0].cells[j]
            _set_cell_text(c, h_, color=RGBColor(0xFF, 0xFF, 0xFF), bold=True)
            _shade_cell(c, HEADER_FILL)
        for idx, (label, score, statut) in enumerate(bloc_rows):
            row = rtable.add_row()
            _set_cell_text(row.cells[0], idx + 1)
            _set_cell_text(row.cells[1], label)
            _set_cell_text(row.cells[2], f"{score:.2f}")
            fill = STATUS_FILL_HEX.get(statut)
            _set_cell_text(row.cells[3], _clean_status(statut), bold=bool(fill))
            if fill:
                _shade_cell(row.cells[3], fill)
            elif idx % 2 == 1:
                for c in row.cells:
                    _shade_cell(c, ZEBRA_HEX)
        doc.add_paragraph()

        chart_buf = _make_chart([(b, i["moyenne"], i["statut_label"]) for b, i in res["blocs"].items()],
                                 f"Scores par bloc — {SURVEY_NAMES.get(code, code)}")
        doc.add_picture(chart_buf, width=Inches(6.2))
        doc.add_paragraph()

        for key in include_sections:
            text_block = section_texts.get(f"{SECTION_PREFIX[key]}_{code}")
            if not text_block:
                continue
            hh = doc.add_paragraph()
            r = hh.add_run(SECTION_TITLES[key])
            r.font.bold = True
            r.font.color.rgb = PRIMARY
            for line in text_block.split("\n"):
                line = line.strip().lstrip("-•").strip()
                if line:
                    p = doc.add_paragraph(style="List Bullet")
                    p.add_run(line)

        comments = {b: c for b, c in res["commentaires"].items() if c}
        if comments:
            hh = doc.add_paragraph()
            r = hh.add_run("Commentaires libres (extraits) :")
            r.font.bold = True
            r.font.color.rgb = PRIMARY
            for bloc, comms in list(comments.items())[:3]:
                for c_ in comms[:2]:
                    p = doc.add_paragraph()
                    run = p.add_run(f"[{bloc}] {c_}")
                    run.font.italic = True
                    run.font.size = Pt(9.5)

    # --- Conclusion ---
    doc.add_page_break()
    h = doc.add_heading(level=1)
    h.add_run("Conclusion générale").font.color.rgb = PRIMARY
    if conclusion_text:
        doc.add_paragraph(conclusion_text)
    else:
        all_scores = [i["moyenne"] for res in results.values() for i in res["blocs"].values()]
        moyenne_globale = sum(all_scores) / len(all_scores) if all_scores else 0
        n_nc = sum(1 for res in results.values() for i in res["blocs"].values() if i["seuil"] and i["moyenne"] < i["seuil"])
        doc.add_paragraph(
            f"L'analyse des enquêtes de satisfaction fait apparaître un score moyen global de "
            f"{moyenne_globale:.2f}/5. {n_nc} processus nécessitent une attention particulière au "
            f"regard des seuils cibles fixés. Ces résultats seront utilisés pour alimenter le plan "
            f"d'amélioration continue du système de management de la qualité."
        )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
