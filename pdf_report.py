"""
Conversion du rapport qualité (texte markdown généré par le LLM) en PDF professionnel.
Gère : titres, listes, VRAIS tableaux markdown (avec couleurs conditionnelles),
et un nettoyage robuste des caractères typographiques non supportés par les polices standard.
"""
import re
from datetime import date
from fpdf import FPDF
from fpdf.fonts import FontFace

PRIMARY_COLOR = (47, 84, 150)       # bleu institutionnel (#2F5496)
PRIMARY_LIGHT = (222, 231, 244)     # bleu clair (en-têtes de tableau)
TEXT_COLOR = (30, 30, 30)
LIGHT_GRAY = (110, 110, 110)
ZEBRA_COLOR = (247, 248, 250)
RED_FILL, RED_TEXT = (250, 220, 220), (170, 40, 40)
ORANGE_FILL, ORANGE_TEXT = (252, 235, 210), (170, 100, 20)
GREEN_FILL, GREEN_TEXT = (222, 240, 222), (40, 120, 40)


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
        self.cell(0, 8, "Rapport qualite ISO 21001", align="R", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(200, 200, 200)
        self.line(self.l_margin, 18, self.w - self.r_margin, 18)
        self.ln(4)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(*LIGHT_GRAY)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")

    def cover_page(self):
        self.add_page()
        self.set_y(70)
        self.set_font("Helvetica", "B", 20)
        self.set_text_color(*PRIMARY_COLOR)
        self.set_x(self.l_margin)
        self.multi_cell(0, 10, "Rapport de suivi de la satisfaction", align="C")
        self.set_font("Helvetica", "B", 15)
        self.set_text_color(*TEXT_COLOR)
        self.set_x(self.l_margin)
        self.multi_cell(0, 9, "Conformite ISO 21001", align="C")
        self.ln(10)
        self.set_font("Helvetica", "", 13)
        self.set_text_color(60, 60, 60)
        self.set_x(self.l_margin)
        self.multi_cell(0, 8, _sanitize(self.institution_name), align="C")
        self.ln(4)
        self.set_font("Helvetica", "", 11)
        self.set_text_color(*LIGHT_GRAY)
        self.set_x(self.l_margin)
        self.multi_cell(0, 7, f"Date : {date.today().strftime('%d/%m/%Y')}", align="C")


def _sanitize(text):
    """Remplace les caractères typographiques non supportés par les polices standard (cp1252/latin-1)."""
    if text is None:
        return ""
    replacements = {
        "\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"',
        "\u2013": "-", "\u2014": "-", "\u2026": "...", "\u2022": "-",
        "\u00a0": " ", "\u202f": " ", "\u2009": " ", "\u2007": " ",
        "\u2008": " ", "\u200a": " ", "\u2011": "-", "\u2010": "-",
        "\u00ab": '"', "\u00bb": '"', "\u2212": "-",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    # Filet de sécurité : tout caractère encore non représentable est retiré (pas remplacé par '?')
    return text.encode("latin-1", "ignore").decode("latin-1")


def _strip_inline_markdown(line):
    line = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
    line = re.sub(r"\*(.+?)\*", r"\1", line)
    line = re.sub(r"`(.+?)`", r"\1", line)
    return line


def _is_table_separator(line):
    """Ligne du type | --- | :--- | ---: |"""
    return bool(re.match(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$", line.strip()))


def _parse_table_row(line):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [_strip_inline_markdown(_sanitize(c.strip())) for c in line.split("|")]


def _cell_style_for(text, col_name):
    """Détermine une couleur de fond/texte selon le contenu de la cellule (priorités, écarts...)."""
    t = text.strip().lower()
    if t == "haute" and col_name and "priorit" in col_name.lower():
        return FontFace(fill_color=RED_FILL, color=RED_TEXT, emphasis="B")
    if t == "moyenne" and col_name and "priorit" in col_name.lower():
        return FontFace(fill_color=ORANGE_FILL, color=ORANGE_TEXT, emphasis="B")
    if t == "faible" and col_name and "priorit" in col_name.lower():
        return FontFace(fill_color=GREEN_FILL, color=GREEN_TEXT, emphasis="B")
    # Écarts / valeurs numériques signées
    m = re.match(r"^([+-])\s?\d", t)
    if m:
        if m.group(1) == "-":
            return FontFace(fill_color=RED_FILL, color=RED_TEXT)
        return FontFace(fill_color=GREEN_FILL, color=GREEN_TEXT)
    return None


def _compute_col_widths(rows, page_width, min_ratio=0.09, max_ratio=0.34):
    """Calcule des largeurs de colonnes proportionnelles au contenu (évite les mots coupés)."""
    n_cols = len(rows[0])
    max_len = [0] * n_cols
    for row in rows:
        for j, cell in enumerate(row):
            longest_word = max((len(w) for w in str(cell).split()), default=0)
            max_len[j] = max(max_len[j], longest_word, min(len(str(cell)), 40) * 0.5)
    total = sum(max_len) or 1
    ratios = [max(min_ratio, min(max_ratio, v / total)) for v in max_len]
    ratio_sum = sum(ratios)
    return [page_width * r / ratio_sum for r in ratios]


def _render_table(pdf, rows):
    if len(rows) < 2:
        return
    headers = rows[0]
    body = rows[1:]
    n_cols = len(headers)
    body = [r + [""] * (n_cols - len(r)) if len(r) < n_cols else r[:n_cols] for r in body]

    page_width = pdf.w - pdf.l_margin - pdf.r_margin
    col_widths = _compute_col_widths([headers] + body, page_width)
    font_size = 8 if n_cols >= 5 else 9.5

    with pdf.table(
        col_widths=col_widths,
        text_align="LEFT",
        width=page_width,
        line_height=4.4,
        headings_style=FontFace(fill_color=PRIMARY_COLOR, color=(255, 255, 255), emphasis="B", size_pt=font_size),
        cell_fill_mode="ROWS",
        cell_fill_color=ZEBRA_COLOR,
        borders_layout="HORIZONTAL_LINES",
        padding=(1.2, 1.6, 1.2, 1.6),
        repeat_headings=1,
    ) as table:
        header_row = table.row()
        for h in headers:
            header_row.cell(h)
        default_style = FontFace(emphasis="", size_pt=font_size, color=TEXT_COLOR)
        for r in body:
            row = table.row()
            for col_idx, value in enumerate(r):
                style = _cell_style_for(value, headers[col_idx] if col_idx < len(headers) else "")
                if style is not None:
                    style = FontFace(fill_color=style.fill_color, color=style.color, emphasis="B", size_pt=font_size)
                else:
                    style = default_style
                row.cell(value, style=style)
    pdf.ln(3)


def markdown_to_pdf_bytes(markdown_text, institution_name):
    pdf = ReportPDF(institution_name)
    pdf.cover_page()
    pdf.add_page()

    lines = markdown_text.split("\n")
    i = 0
    n = len(lines)

    while i < n:
        raw_line = lines[i]
        line = _sanitize(raw_line.rstrip())
        stripped = line.strip()

        # --- Détection d'un bloc de tableau markdown ---
        if stripped.startswith("|") and i + 1 < n and _is_table_separator(lines[i + 1]):
            table_rows = [_parse_table_row(stripped)]
            i += 2  # on saute la ligne de séparation
            while i < n and lines[i].strip().startswith("|"):
                table_rows.append(_parse_table_row(lines[i]))
                i += 1
            _render_table(pdf, table_rows)
            continue

        if not stripped:
            pdf.ln(3)
            i += 1
            continue

        if stripped.startswith("### "):
            pdf.set_font("Helvetica", "B", 12)
            pdf.set_text_color(*PRIMARY_COLOR)
            pdf.ln(2)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(0, 7, _strip_inline_markdown(stripped[4:]))
            pdf.set_text_color(*TEXT_COLOR)
        elif stripped.startswith("## "):
            pdf.set_font("Helvetica", "B", 14)
            pdf.set_text_color(*PRIMARY_COLOR)
            pdf.ln(3)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(0, 8, _strip_inline_markdown(stripped[3:]))
            pdf.set_text_color(*TEXT_COLOR)
        elif stripped.startswith("# "):
            pdf.set_font("Helvetica", "B", 16)
            pdf.set_text_color(*PRIMARY_COLOR)
            pdf.ln(4)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(0, 9, _strip_inline_markdown(stripped[2:]))
            pdf.set_text_color(*TEXT_COLOR)
        elif re.match(r"^[-*]\s+", stripped):
            pdf.set_font("Helvetica", "", 10.5)
            pdf.set_x(pdf.l_margin + 4)
            text = _strip_inline_markdown(re.sub(r"^[-*]\s+", "", stripped))
            pdf.multi_cell(0, 6, f"-  {text}")
        elif re.match(r"^(\d+)[.)]\s+(.*)", stripped):
            m = re.match(r"^(\d+)[.)]\s+(.*)", stripped)
            pdf.set_font("Helvetica", "", 10.5)
            pdf.set_x(pdf.l_margin + 4)
            pdf.multi_cell(0, 6, f"{m.group(1)}. {_strip_inline_markdown(m.group(2))}")
        elif stripped == "---":
            pdf.ln(2)
            pdf.set_draw_color(210, 210, 210)
            pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
            pdf.ln(3)
        else:
            pdf.set_font("Helvetica", "", 10.5)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(0, 6, _strip_inline_markdown(stripped))

        i += 1

    return bytes(pdf.output())
