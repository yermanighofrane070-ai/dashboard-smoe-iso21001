"""
Générateur de rapport "visuel" — structure fixe et fiable (pas de dépendance à un LLM
pour la mise en page), organisée par public répondant, avec logos, tableaux de
classement et un nombre volontairement limité de graphiques.
"""
import io
import os
from datetime import date

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from fpdf import FPDF
from fpdf.fonts import FontFace

ASSETS_DIR = os.path.join(os.path.dirname(__file__), "assets", "logos")
LOGO_ESSAI = os.path.join(ASSETS_DIR, "essai.png")
LOGO_CARTHAGE = os.path.join(ASSETS_DIR, "carthage.png")

PRIMARY = (47, 84, 150)
PRIMARY_HEX = "#2F5496"
TEXT_COLOR = (30, 30, 30)
LIGHT_GRAY = (110, 110, 110)
ZEBRA = (247, 248, 250)

STATUS_COLORS = {
    "🔴 Non conforme — action corrective immédiate": ((250, 220, 220), (170, 40, 40)),
    "🟠 Plan d'amélioration à mettre en place": ((252, 235, 210), (170, 100, 20)),
    "🟡 Satisfaisant — à surveiller": ((255, 242, 204), (150, 120, 10)),
    "🟢 Excellent — maintenir": ((222, 240, 222), (40, 120, 40)),
}
STATUS_HEX = {
    "🔴 Non conforme — action corrective immédiate": "#E06666",
    "🟠 Plan d'amélioration à mettre en place": "#F6B26B",
    "🟡 Satisfaisant — à surveiller": "#FFD966",
    "🟢 Excellent — maintenir": "#93C47D",
}

SURVEY_NAMES = {"APP": "Apprenants", "ENS": "Enseignants", "ADM": "Personnel administratif", "PSE": "Partenaires socio-économiques"}


def _sanitize(text):
    if text is None:
        return ""
    repl = {
        "\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"',
        "\u2013": "-", "\u2014": "-", "\u2026": "...", "\u2022": "-",
        "\u00a0": " ", "\u202f": " ", "\u2009": " ", "\u2011": "-", "\u2010": "-",
    }
    for s, d in repl.items():
        text = text.replace(s, d)
    return text.encode("latin-1", "ignore").decode("latin-1")


def _make_chart(bloc_scores, title):
    """bloc_scores: liste de (label, score, statut_label) -> PNG bytes (graphique en barres horizontales)."""
    bloc_scores = sorted(bloc_scores, key=lambda x: x[1])
    labels = [b[0] for b in bloc_scores]
    scores = [b[1] for b in bloc_scores]
    colors = [STATUS_HEX.get(b[2], "#CCCCCC") for b in bloc_scores]

    fig, ax = plt.subplots(figsize=(6.6, 0.42 * len(labels) + 0.8), dpi=160)
    bars = ax.barh(labels, scores, color=colors, edgecolor="none", height=0.62)
    ax.set_xlim(0, 5.3)
    ax.axvline(3.0, color="#CC0000", linestyle=":", linewidth=1)
    ax.set_xlabel("Score moyen / 5", fontsize=9)
    ax.set_title(title, fontsize=11, fontweight="bold", color=PRIMARY_HEX, loc="left")
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    ax.tick_params(axis="y", labelsize=9)
    ax.tick_params(axis="x", labelsize=8)
    for bar, score in zip(bars, scores):
        ax.text(score + 0.08, bar.get_y() + bar.get_height() / 2, f"{score:.2f}", va="center", fontsize=8.5)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


class ReportPDF(FPDF):
    def __init__(self, institution_name):
        super().__init__(format="A4", unit="mm")
        self.institution_name = institution_name
        self.set_auto_page_break(auto=True, margin=20)
        self.set_margins(16, 16, 16)

    def header(self):
        if self.page_no() == 1:
            return
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(*LIGHT_GRAY)
        self.set_x(self.l_margin)
        self.cell(0, 8, _sanitize(self.institution_name), align="L")
        self.set_x(self.l_margin)
        self.cell(0, 8, "Rapport d'enquêtes de satisfaction - ISO 21001", align="R", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(200, 200, 200)
        self.line(self.l_margin, 18, self.w - self.r_margin, 18)
        self.ln(4)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(*LIGHT_GRAY)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")

    def cover_page(self, period_label):
        self.add_page()
        y0 = 22
        if os.path.exists(LOGO_ESSAI):
            self.image(LOGO_ESSAI, x=self.l_margin, y=y0, h=22)
        if os.path.exists(LOGO_CARTHAGE):
            self.image(LOGO_CARTHAGE, x=self.w - self.r_margin - 18, y=y0, h=22)

        self.set_y(85)
        self.set_font("Helvetica", "B", 21)
        self.set_text_color(*PRIMARY)
        self.set_x(self.l_margin)
        self.multi_cell(0, 10, "Rapport d'analyse des enquêtes de satisfaction", align="C")
        self.ln(4)
        self.set_font("Helvetica", "", 13)
        self.set_text_color(60, 60, 60)
        self.set_x(self.l_margin)
        self.multi_cell(0, 8, _sanitize(self.institution_name), align="C")
        self.ln(6)
        self.set_font("Helvetica", "", 11)
        self.set_text_color(*LIGHT_GRAY)
        self.set_x(self.l_margin)
        self.multi_cell(0, 7, period_label, align="C")
        self.set_x(self.l_margin)
        self.multi_cell(0, 7, f"Date : {date.today().strftime('%d/%m/%Y')}", align="C")

    def section_title(self, text):
        self.ln(3)
        self.set_font("Helvetica", "B", 15)
        self.set_text_color(*PRIMARY)
        self.set_x(self.l_margin)
        self.multi_cell(0, 9, _sanitize(text))
        self.set_text_color(*TEXT_COLOR)
        self.set_draw_color(*PRIMARY)
        self.set_line_width(0.6)
        self.line(self.l_margin, self.get_y(), self.l_margin + 30, self.get_y())
        self.set_line_width(0.2)
        self.ln(4)

    def paragraph(self, text, size=10.5):
        self.set_font("Helvetica", "", size)
        self.set_text_color(*TEXT_COLOR)
        self.set_x(self.l_margin)
        self.multi_cell(0, 6, _sanitize(text))
        self.ln(1)

    def ranking_table(self, rows):
        """rows: liste de (rang, libelle, score, statut_label)"""
        page_width = self.w - self.l_margin - self.r_margin
        col_widths = [page_width * 0.10, page_width * 0.55, page_width * 0.15, page_width * 0.20]
        with self.table(
            col_widths=col_widths, text_align=["CENTER", "LEFT", "CENTER", "CENTER"],
            width=page_width, line_height=5,
            headings_style=FontFace(fill_color=PRIMARY, color=(255, 255, 255), emphasis="B", size_pt=9.5),
            cell_fill_mode="ROWS", cell_fill_color=ZEBRA, borders_layout="HORIZONTAL_LINES",
            padding=(1.4, 1.8, 1.4, 1.8),
        ) as table:
            header_row = table.row()
            for h in ["Rang", "Processus", "Score", "Statut"]:
                header_row.cell(h)
            default_style = FontFace(emphasis="", size_pt=9.5, color=TEXT_COLOR)
            for rang, libelle, score, statut in rows:
                row = table.row()
                row.cell(str(rang), style=default_style)
                row.cell(_sanitize(libelle), style=default_style)
                row.cell(f"{score:.2f}", style=default_style)
                fill, color = STATUS_COLORS.get(statut, (None, None))
                statut_style = FontFace(fill_color=fill, color=color, emphasis="B", size_pt=8.5) if fill else default_style
                row.cell(_sanitize((statut or "").replace("🔴 ", "").replace("🟠 ", "").replace("🟡 ", "").replace("🟢 ", "")), style=statut_style)
        self.ln(3)

    def participation_table(self, rows):
        """rows: liste de (label, valeur)"""
        page_width = self.w - self.l_margin - self.r_margin
        with self.table(
            col_widths=[page_width * 0.6, page_width * 0.4], text_align=["LEFT", "CENTER"],
            width=page_width, line_height=5.5,
            headings_style=FontFace(fill_color=PRIMARY, color=(255, 255, 255), emphasis="B", size_pt=9.5),
            cell_fill_mode="ROWS", cell_fill_color=ZEBRA, borders_layout="HORIZONTAL_LINES",
            padding=(1.6, 2, 1.6, 2),
        ) as table:
            header_row = table.row()
            for h in ["Élément", "Valeur"]:
                header_row.cell(h)
            default_style = FontFace(emphasis="", size_pt=9.5, color=TEXT_COLOR)
            for label, value in rows:
                row = table.row()
                row.cell(_sanitize(label), style=default_style)
                row.cell(_sanitize(str(value)), style=default_style)
        self.ln(3)

    def bullet_list(self, title, text_block):
        if not text_block:
            return
        self.ln(1)
        self.set_font("Helvetica", "B", 10.5)
        self.set_text_color(*PRIMARY)
        self.set_x(self.l_margin)
        self.cell(0, 6, _sanitize(title), new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(*TEXT_COLOR)
        for line in text_block.split("\n"):
            line = line.strip()
            if not line:
                continue
            line = line.lstrip("-•").strip()
            self.set_font("Helvetica", "", 9.8)
            self.set_x(self.l_margin + 3)
            self.multi_cell(0, 5.4, f"-  {_sanitize(line)}")
        self.ln(1)

    def add_chart_image(self, png_buf, width=170):
        self.set_x((self.w - width) / 2)
        self.image(png_buf, w=width)
        self.ln(3)


def build_pdf(results, consolidated_by_survey, institution_name, period_label="Année académique 2025/2026",
              intro_text=None, conclusion_text=None, survey_notes=None, section_texts=None, include_sections=None):
    """
    results : {"APP": compute_scores(...), ...}
    consolidated_by_survey : {"APP": {bloc: info, ...}, ...}  (= res["blocs"] par enquête, déjà dans results)
    section_texts : dict complet renvoyé par generate_visual_texts (clés FORTS_<CODE>, VIGILANCE_<CODE>, ACTIONS_<CODE>)
    include_sections : liste parmi "points_forts", "points_vigilance", "plan_actions"
    Retourne les bytes du PDF.
    """
    section_texts = section_texts or {}
    include_sections = include_sections or []
    SECTION_TITLES = {"points_forts": "Points forts", "points_vigilance": "Points de vigilance", "plan_actions": "Plan d'actions recommandé"}
    SECTION_PREFIX = {"points_forts": "FORTS", "points_vigilance": "VIGILANCE", "plan_actions": "ACTIONS"}

    pdf = ReportPDF(institution_name)
    pdf.cover_page(period_label)

    # --- Page méthodologie ---
    pdf.add_page()
    pdf.section_title("Méthodologie et participation")
    pdf.paragraph(
        intro_text or (
            "Ce rapport présente les résultats des enquêtes de satisfaction menées auprès des "
            "différentes parties prenantes de l'établissement, dans le cadre du système de "
            "management de la qualité conforme à la norme ISO 21001. Les scores sont exprimés "
            "sur une échelle de 1 à 5 et comparés aux seuils cibles définis par processus."
        )
    )
    pdf.ln(2)
    participation_rows = [(f"Répondants — {SURVEY_NAMES.get(code, code)}", res["n_respondents"]) for code, res in results.items()]
    pdf.participation_table(participation_rows)

    # --- Une section par enquête ---
    for code, res in results.items():
        pdf.add_page()
        pdf.section_title(f"Résultats — {SURVEY_NAMES.get(code, code)}")
        pdf.paragraph(f"{res['n_respondents']} répondant(s) ont participé à cette enquête.")
        note = (survey_notes or {}).get(code)
        if note:
            pdf.paragraph(note)

        bloc_rows = [(f"{b} — {i['titre']}", i["moyenne"], i["statut_label"]) for b, i in res["blocs"].items()]
        bloc_rows_sorted = sorted(bloc_rows, key=lambda x: -x[1])
        ranking_rows = [(idx + 1, label, score, statut) for idx, (label, score, statut) in enumerate(bloc_rows_sorted)]
        pdf.ranking_table(ranking_rows)

        chart_buf = _make_chart([(b, i["moyenne"], i["statut_label"]) for b, i in res["blocs"].items()],
                                 f"Scores par bloc — {SURVEY_NAMES.get(code, code)}")
        pdf.add_chart_image(chart_buf)

        for key in include_sections:
            text_block = section_texts.get(f"{SECTION_PREFIX[key]}_{code}")
            pdf.bullet_list(SECTION_TITLES[key], text_block)

        comments = {b: c for b, c in res["commentaires"].items() if c}
        if comments:
            pdf.ln(1)
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.set_text_color(*PRIMARY)
            pdf.set_x(pdf.l_margin)
            pdf.cell(0, 6, "Commentaires libres (extraits) :", new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(*TEXT_COLOR)
            for bloc, comms in list(comments.items())[:3]:
                for c in comms[:2]:
                    pdf.set_font("Helvetica", "I", 9.5)
                    pdf.set_x(pdf.l_margin + 3)
                    pdf.multi_cell(0, 5.5, f"- [{bloc}] {_sanitize(c)}")

    # --- Conclusion ---
    pdf.add_page()
    pdf.section_title("Conclusion générale")
    if conclusion_text:
        pdf.paragraph(conclusion_text)
    else:
        all_scores = [i["moyenne"] for res in results.values() for i in res["blocs"].values()]
        moyenne_globale = sum(all_scores) / len(all_scores) if all_scores else 0
        n_nc = sum(1 for res in results.values() for i in res["blocs"].values() if i["seuil"] and i["moyenne"] < i["seuil"])
        pdf.paragraph(
            f"L'analyse des enquêtes de satisfaction fait apparaître un score moyen global de "
            f"{moyenne_globale:.2f}/5. {n_nc} processus nécessitent une attention particulière au "
            f"regard des seuils cibles fixés. Ces résultats seront utilisés pour alimenter le plan "
            f"d'amélioration continue du système de management de la qualité."
        )

    return bytes(pdf.output())
