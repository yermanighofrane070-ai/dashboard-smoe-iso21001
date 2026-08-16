"""
Moteur générique de calcul des indicateurs de satisfaction SMOE / ISO 21001.
Fonctionne pour les 4 enquêtes : EQ-APP, EQ-ENS, EQ-ADM, EQ-PSE.

Usage (voir aussi run_example.py) :

    from smoe_engine import process_survey
    process_survey(
        main_workbook_path="Enquetes_Satisfaction_SMOE_ISO21001.xlsx",
        survey_code="APP",              # APP | ENS | ADM | PSE
        responses_path="reponses_app_2026.xlsx",
        output_path="Enquetes_Satisfaction_SMOE_ISO21001_2026.xlsx",
    )
"""
import re
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

FONT = "Arial"
HEADER_FONT = Font(name=FONT, bold=True, color="FFFFFF", size=11)
HEADER_FILL = PatternFill("solid", start_color="2F5496", end_color="2F5496")
TITLE_FONT = Font(name=FONT, bold=True, size=14, color="2F5496")
BLOC_FONT = Font(name=FONT, bold=True, size=11, color="FFFFFF")
BLOC_FILL = PatternFill("solid", start_color="8EA9DB", end_color="8EA9DB")
THIN = Side(style="thin", color="B7B7B7")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="center")
CENTER = Alignment(horizontal="center", vertical="center")

STATUS_RULES = [
    (3.0, "🔴 Non conforme — action corrective immédiate", "F4CCCC"),
    (3.5, "🟠 Plan d'amélioration à mettre en place", "FCE5CD"),
    (4.0, "🟡 Satisfaisant — à surveiller", "FFF2CC"),
    (float("inf"), "🟢 Excellent — maintenir", "D9EAD3"),
]


def _status_for(score, threshold):
    for limit, label, color in STATUS_RULES:
        if score < limit:
            return label, color
    return STATUS_RULES[-1][1], STATUS_RULES[-1][2]


def _parse_questionnaire_sheet(ws):
    """Extrait N°, texte de question et bloc depuis la feuille '{CODE} — Questionnaire'."""
    qtext, qbloc = {}, {}
    bloc_titles = {}
    current_bloc = None
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
        col_a = row[0].value
        col_b = row[1].value if len(row) > 1 else None
        col_c = row[2].value if len(row) > 2 else None
        if isinstance(col_a, str) and "BLOC" in col_a.upper():
            m = re.search(r"BLOC\s+([A-Z]\d+)", col_a.upper())
            if m:
                current_bloc = m.group(1)
                # Format source : "▌ [BLOC] Bn — <processus> — BLOC Bn  [code]"
                # On isole uniquement le libellé du processus, sans dupliquer "BLOC Bn".
                m2 = re.search(
                    r"[A-Z]\d+\s*—\s*(.+?)\s*—\s*BLOC\s+[A-Z0-9]+\s*(\[.*\])?\s*$",
                    col_a.strip(),
                )
                clean = m2.group(1).strip() if m2 else col_a.strip(" —▌")
                bloc_titles[current_bloc] = clean
        if col_b is not None and str(col_b).strip().isdigit() and current_bloc:
            n = int(str(col_b).strip())
            qtext[n] = col_c
            qbloc[n] = current_bloc
    return qtext, qbloc, bloc_titles


def _parse_responses_file(path, survey_prefix_letter):
    wb = load_workbook(path)
    ws = wb.active
    headers = [c.value for c in ws[1]]

    q_map = {}  # n° -> (bloc, col_idx)
    comment_cols = {}  # bloc -> col_idx
    current_bloc = None
    q_num = 0
    for idx, h in enumerate(headers, start=1):
        if h is None or str(h).strip().lower() == "horodateur":
            continue
        h = str(h).strip()
        if h.lower().startswith("commentaires"):
            comment_cols[current_bloc] = idx
            continue
        m = re.match(rf"^({survey_prefix_letter}\d+)\.\d+", h)
        if not m:
            continue
        current_bloc = m.group(1)
        q_num += 1
        q_map[q_num] = (current_bloc, idx)

    resp_rows = [r for r in ws.iter_rows(min_row=2, max_row=ws.max_row) if r[0].value is not None]
    return q_map, comment_cols, resp_rows


def _threshold_lookup(guide_ws):
    """Lit 'Guide Pilotes' -> {bloc_code: (seuil_float, mono_survey_bool)}"""
    thresholds = {}
    for row in guide_ws.iter_rows(min_row=1, max_row=guide_ws.max_row):
        bloc_cell, processus, enquetes, seuil = (row[1].value, row[2].value, row[3].value, row[4].value)
        if bloc_cell and str(bloc_cell).upper().startswith("BLOC") and seuil:
            codes = re.findall(r"[A-Z]\d+", str(bloc_cell).upper())
            m = re.search(r"([\d.]+)", str(seuil))
            if not m:
                continue
            val = float(m.group(1))
            mono = "+" not in str(enquetes)  # si "EQ-X + EQ-Y" => indicateur combiné
            for code in codes:
                thresholds[code] = (val, mono, processus)
    return thresholds


def compute_scores(main_workbook_path, survey_code, responses_path):
    """
    Version 'calcul pur' (sans écriture Excel), pour affichage direct dans un dashboard.
    Retourne :
        {
          "n_respondents": int,
          "questions": [{"n":1, "bloc":"B1", "text":..., "scores":[4,5], "moyenne":4.5}, ...],
          "blocs": {
             "B1": {"titre":..., "moyenne":4.1, "seuil":3.8, "combine":False,
                    "processus":"PR-CEI-03 ...", "statut_label":..., "statut_color":...}
          },
          "commentaires": {"B1": ["...", "..."]},
        }
    """
    prefix_letter = {"APP": "B", "ENS": "E", "ADM": "A", "PSE": "P"}[survey_code]
    q_sheet_name = f"EQ-{survey_code} — Questionnaire"

    wb = load_workbook(main_workbook_path, data_only=True)
    ws_q = wb[q_sheet_name]
    qtext, qbloc, bloc_titles = _parse_questionnaire_sheet(ws_q)
    thresholds = _threshold_lookup(wb["Guide Pilotes"])

    q_map, comment_cols, resp_rows = _parse_responses_file(responses_path, prefix_letter)
    n_resp = len(resp_rows)
    if n_resp == 0:
        raise ValueError("Aucune réponse trouvée dans le fichier fourni.")

    questions = []
    bloc_scores = {}  # bloc -> list of question means
    for qn in sorted(q_map.keys()):
        bloc, col_idx = q_map[qn]
        raw_scores = []
        for resp_row in resp_rows:
            v = resp_row[col_idx - 1].value
            if isinstance(v, (int, float)):
                raw_scores.append(v)
        moyenne = sum(raw_scores) / len(raw_scores) if raw_scores else None
        questions.append({"n": qn, "bloc": bloc, "text": qtext.get(qn, ""), "scores": raw_scores, "moyenne": moyenne})
        if moyenne is not None:
            bloc_scores.setdefault(bloc, []).append(moyenne)

    blocs = {}
    for bloc, means in bloc_scores.items():
        moyenne = sum(means) / len(means)
        thr = thresholds.get(bloc)
        seuil_val, mono, processus = thr if thr else (None, True, "")
        label, color = _status_for(moyenne, seuil_val) if seuil_val is not None else (None, None)
        blocs[bloc] = {
            "titre": bloc_titles.get(bloc, bloc),
            "moyenne": round(moyenne, 2),
            "seuil": seuil_val,
            "combine": not mono,
            "processus": processus,
            "statut_label": label,
            "statut_color": color,
        }

    commentaires = {}
    for bloc, col_idx in comment_cols.items():
        vals = [r[col_idx - 1].value for r in resp_rows if r[col_idx - 1].value]
        commentaires[bloc] = vals

    return {
        "n_respondents": n_resp,
        "questions": questions,
        "blocs": blocs,
        "commentaires": commentaires,
    }


def consolidate_combined_processes(guide_pilotes_ws, all_survey_blocs):
    """
    Certains processus SMOE dépendent de plusieurs enquêtes (ex. PR-SIC-12 = B7 + A6 + E7).
    all_survey_blocs : {"APP": blocs_dict_APP, "ENS": blocs_dict_ENS, ...} (sortie de compute_scores()["blocs"])
    Retourne : {processus_label: {"moyenne":float, "seuil":float, "contributions":[(survey,bloc,score),...], "statut_label":..., "statut_color":...}}
    """
    # Regrouper tous les blocs connus par libellé de processus (issu du Guide Pilotes)
    groups = {}
    for survey, blocs in all_survey_blocs.items():
        for bloc_code, info in blocs.items():
            key = info["processus"] or bloc_code
            groups.setdefault(key, {"seuil": info["seuil"], "contribs": []})
            groups[key]["contribs"].append((survey, bloc_code, info["moyenne"]))

    consolidated = {}
    for processus, data in groups.items():
        scores = [c[2] for c in data["contribs"]]
        moyenne = sum(scores) / len(scores)
        seuil = data["seuil"]
        label, color = _status_for(moyenne, seuil) if seuil is not None else (None, None)
        consolidated[processus] = {
            "moyenne": round(moyenne, 2),
            "seuil": seuil,
            "contributions": data["contribs"],
            "statut_label": label,
            "statut_color": color,
            "multi_enquete": len(data["contribs"]) > 1,
        }
    return consolidated


def _add_survey_results_to_workbook(wb, survey_code, responses_path):
    """
    Ajoute (ou remplace) la feuille '{CODE} — Résultats' dans le classeur `wb` déjà chargé,
    et relie le tableau de synthèse de la feuille Questionnaire correspondante.
    N'affiche PAS les réponses individuelles (peu importe le nombre de répondants) —
    uniquement la moyenne par question, calculée en Python.
    Ne sauvegarde pas le classeur (à faire par l'appelant, une seule fois à la fin).
    Retourne bloc_rows (utile pour consolidate_combined_processes / tests).
    """
    prefix_letter = {"APP": "B", "ENS": "E", "ADM": "A", "PSE": "P"}[survey_code]
    q_sheet_name = f"EQ-{survey_code} — Questionnaire"
    res_sheet_name = f"EQ-{survey_code} — Résultats"

    ws_q = wb[q_sheet_name]
    qtext, qbloc, bloc_titles = _parse_questionnaire_sheet(ws_q)
    thresholds = _threshold_lookup(wb["Guide Pilotes"])

    q_map, comment_cols, resp_rows = _parse_responses_file(responses_path, prefix_letter)
    n_resp = len(resp_rows)
    if n_resp == 0:
        raise ValueError("Aucune réponse trouvée dans le fichier fourni.")

    if res_sheet_name in wb.sheetnames:
        del wb[res_sheet_name]
    ws_res = wb.create_sheet(res_sheet_name)

    ws_res["A1"] = f"EQ-{survey_code} — RÉSULTATS ({n_resp} répondant(s) — moyennes uniquement)"
    ws_res["A1"].font = TITLE_FONT
    ws_res.merge_cells("A1:D1")

    headers_row = ["N°", "Bloc", "Question", "Moyenne"]
    for col, htext in enumerate(headers_row, start=1):
        c = ws_res.cell(row=3, column=col, value=htext)
        c.font, c.fill, c.alignment, c.border = HEADER_FONT, HEADER_FILL, CENTER, BORDER

    r = 4
    current_bloc = None
    bloc_rows = {}
    n_questions = max(q_map.keys())
    avg_col_letter = "D"

    for qn in range(1, n_questions + 1):
        bloc, col_idx = q_map[qn]
        if bloc != current_bloc:
            title = bloc_titles.get(bloc, bloc)
            cellb = ws_res.cell(row=r, column=1, value=f"BLOC {bloc} — {title}")
            ws_res.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
            cellb.font, cellb.fill = BLOC_FONT, BLOC_FILL
            current_bloc = bloc
            r += 1
        ws_res.cell(row=r, column=1, value=qn).alignment = CENTER
        ws_res.cell(row=r, column=2, value=bloc).alignment = CENTER
        ws_res.cell(row=r, column=3, value=qtext.get(qn, "")).alignment = WRAP

        raw_scores = [resp_row[col_idx - 1].value for resp_row in resp_rows if isinstance(resp_row[col_idx - 1].value, (int, float))]
        moyenne = round(sum(raw_scores) / len(raw_scores), 2) if raw_scores else None
        avg_cell = ws_res.cell(row=r, column=4, value=moyenne)
        avg_cell.number_format = "0.00"
        avg_cell.alignment = CENTER

        for col in range(1, 5):
            ws_res.cell(row=r, column=col).border = BORDER
            ws_res.cell(row=r, column=col).font = Font(name=FONT, size=10)
        bloc_rows.setdefault(bloc, []).append(r)
        r += 1

    # --- commentaires (texte libre uniquement, pas de données chiffrées) ---
    r += 1
    ws_res.cell(row=r, column=1, value="COMMENTAIRES LIBRES PAR BLOC").font = Font(name=FONT, bold=True, size=12, color="2F5496")
    r += 1
    for bloc, col_idx in comment_cols.items():
        ws_res.cell(row=r, column=1, value=bloc).border = BORDER
        comments = [resp_row[col_idx - 1].value for resp_row in resp_rows if resp_row[col_idx - 1].value]
        text = " | ".join(str(c) for c in comments) if comments else "—"
        cell = ws_res.cell(row=r, column=2, value=text)
        ws_res.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4)
        cell.alignment = WRAP
        cell.border = BORDER
        r += 1

    ws_res.column_dimensions["A"].width = 8
    ws_res.column_dimensions["B"].width = 8
    ws_res.column_dimensions["C"].width = 70
    ws_res.column_dimensions["D"].width = 12

    # --- tableau de synthèse dans la feuille Résultats ---
    r += 2
    ws_res.cell(row=r, column=1, value="TABLEAU DE SYNTHÈSE — Scores par processus (calcul automatique)").font = TITLE_FONT
    r += 2
    for col, h in enumerate(["Processus", "Bloc", "Score moyen", "Seuil cible", "Statut"], start=1):
        c = ws_res.cell(row=r, column=col, value=h)
        c.font, c.fill, c.alignment, c.border = HEADER_FONT, HEADER_FILL, CENTER, BORDER
    r += 1
    for bloc, rows in bloc_rows.items():
        first, last = rows[0], rows[-1]
        title = bloc_titles.get(bloc, bloc)
        thr = thresholds.get(bloc)
        ws_res.cell(row=r, column=1, value=title).alignment = WRAP
        ws_res.cell(row=r, column=2, value=bloc).alignment = CENTER
        avg_formula = f"=AVERAGE({avg_col_letter}{first}:{avg_col_letter}{last})"
        avg_cell = ws_res.cell(row=r, column=3, value=avg_formula)
        avg_cell.number_format = "0.00"
        avg_cell.alignment = CENTER
        if thr:
            seuil_val, mono, processus = thr
            ws_res.cell(row=r, column=4, value=f"≥ {seuil_val:.1f}" + ("" if mono else " (combiné)")).alignment = CENTER
        else:
            ws_res.cell(row=r, column=4, value="—").alignment = CENTER
        ws_res.cell(row=r, column=5, value="(à évaluer après recalcul)").alignment = CENTER
        for col in range(1, 6):
            ws_res.cell(row=r, column=col).border = BORDER
            ws_res.cell(row=r, column=col).font = Font(name=FONT, size=10)
        r += 1

    # --- lien vers la feuille Questionnaire (tableau de synthèse déjà existant) ---
    for row_num in range(1, ws_q.max_row + 1):
        cell_c = ws_q.cell(row=row_num, column=3).value
        if cell_c and str(cell_c).upper().startswith("BLOC"):
            bloc_key = re.search(r"BLOC\s+([A-Z0-9]+)", str(cell_c).upper())
            if bloc_key and bloc_key.group(1) in bloc_rows:
                first, last = bloc_rows[bloc_key.group(1)][0], bloc_rows[bloc_key.group(1)][-1]
                ws_q.cell(row=row_num, column=4,
                          value=f"=AVERAGE('{res_sheet_name}'!{avg_col_letter}{first}:{avg_col_letter}{last})").number_format = "0.00"

    return bloc_rows


def process_survey(main_workbook_path, survey_code, responses_path, output_path=None):
    """
    Génère/actualise le classeur pour UNE seule enquête (rétro-compatibilité).
    main_workbook_path : classeur SMOE (contient '{CODE} — Questionnaire' et 'Guide Pilotes')
    survey_code        : 'APP' | 'ENS' | 'ADM' | 'PSE'
    responses_path      : export Google Forms (.xlsx) des réponses collectées
    output_path         : chemin de sauvegarde (par défaut : écrase main_workbook_path)
    """
    wb = load_workbook(main_workbook_path)
    bloc_rows = _add_survey_results_to_workbook(wb, survey_code, responses_path)
    out = output_path or main_workbook_path
    wb.save(out)
    return out, bloc_rows


def build_combined_workbook(main_workbook_path, survey_responses, output_path=None):
    """
    Génère UN SEUL classeur contenant les résultats de plusieurs enquêtes à la fois.
    survey_responses : dict {"APP": chemin_ou_flux, "ENS": ..., "ADM": ..., "PSE": ...}
                        (les enquêtes absentes sont simplement ignorées)
    output_path       : chemin/flux de sauvegarde (par défaut : écrase main_workbook_path)
    Retourne (out, {survey_code: bloc_rows})
    """
    wb = load_workbook(main_workbook_path)
    all_bloc_rows = {}
    for survey_code, responses_path in survey_responses.items():
        all_bloc_rows[survey_code] = _add_survey_results_to_workbook(wb, survey_code, responses_path)
    out = output_path or main_workbook_path
    wb.save(out)
    return out, all_bloc_rows
