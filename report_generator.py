"""
Génération du rapport qualité ISO 21001.
Deux chemins :
  1. Via LLM (Groq — quota gratuit dédié, plus fiable qu'une capacité communautaire partagée).
  2. Générateur LOCAL déterministe (sans API, sans LLM) : utilisé automatiquement si
     aucune clé n'est configurée ou si Groq échoue — garantit qu'un rapport est TOUJOURS produit.
"""
import time
import re
from datetime import date
import requests

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODELS = [
    "openai/gpt-oss-120b",                          # principal — meilleure qualité rédactionnelle/analytique
    "openai/gpt-oss-20b",                            # secours 1 — même famille, plus petit donc souvent moins saturé
    "moonshotai/kimi-k2-instruct-0905",              # secours 2 — architecture différente (diversifie le risque de saturation)
    "qwen/qwen3-32b",                                # secours 3 — autre famille, bon niveau rédactionnel
    "meta-llama/llama-4-maverick-17b-128e-instruct", # secours 4 — dernier recours, architecture encore différente
]
MAX_RETRIES = 2
RETRY_DELAY_SECONDS = 8

INSTITUTION_NAME = "École Supérieure de la Statistique et de l'Analyse de l'Information"

SECTION_LABELS = {
    "points_forts": "Points forts",
    "points_vigilance": "Points de vigilance / non-conformités",
    "plan_actions": "Plan d'actions recommandé (priorisé)",
}


def _build_system_prompt(include_sections):
    optional = "\n".join(
        f"{i + 3}. {SECTION_LABELS[key]}" for i, key in enumerate(include_sections)
    )
    return f"""Tu es un expert qualité spécialisé dans les systèmes de management \
pour les organismes d'éducation (norme ISO 21001), rédigeant pour la direction \
de l'établissement suivant : {INSTITUTION_NAME}. \
Utilise ce nom complet et exact de l'établissement partout où un nom d'école doit apparaître \
dans le rapport (titre, en-tête, etc.) — n'invente jamais un autre nom générique comme \
"École d'ingénieurs". Rédige un rapport professionnel, factuel et structuré \
en français, destiné à la direction et aux pilotes de processus. \
Ne mentionne JAMAIS que ce rapport a été généré automatiquement, par une IA, ou par un logiciel — \
il doit se lire comme un document rédigé normalement par le service qualité.
Structure attendue (uniquement ces sections, dans cet ordre, avec ces titres exacts en Markdown "## ") :
1. Contexte et méthodologie (2-4 lignes : enquêtes couvertes, nombre de répondants, période)
2. Résumé exécutif (5-8 lignes)
3. Analyse par processus (sous forme de tableau Markdown : Code processus | Intitulé | Score consolidé | Seuil cible | Écart | Source(s))
{optional if optional else ""}
{len(include_sections) + 4}. Conclusion générale (synthèse globale de la conformité, 3-5 lignes)
Ton : professionnel, factuel, orienté amélioration continue (pas alarmiste, pas complaisant).
Ne fabrique aucune donnée chiffrée : appuie-toi strictement sur les chiffres fournis.
Ne rédige AUCUNE section autre que celles listées ci-dessus."""


def _build_user_prompt(context):
    return f"""Voici les résultats consolidés des enquêtes de satisfaction de l'année en cours :

{context}

Rédige le rapport qualité ISO 21001 à partir de ces données, en respectant strictement \
la structure de sections demandée."""


def _call_groq(api_key, model, system_prompt, user_prompt, on_retry=None):
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        resp = requests.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "max_tokens": 3000,
                "temperature": 0.4,
            },
            timeout=60,
        )
        if resp.status_code == 429 and attempt < MAX_RETRIES:
            if on_retry:
                on_retry(attempt, RETRY_DELAY_SECONDS, model)
            time.sleep(RETRY_DELAY_SECONDS)
            last_error = "429 Too Many Requests"
            continue
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]
    raise RuntimeError(f"Échec après {MAX_RETRIES} tentatives sur {model} ({last_error}).")


def generate_report_llm(api_key, context, include_sections, on_retry=None, on_model_switch=None):
    """Essaie les modèles Groq dans l'ordre (GROQ_MODELS). Retourne (texte, modele) ou lève une exception."""
    system_prompt = _build_system_prompt(include_sections)
    user_prompt = _build_user_prompt(context)
    errors = []
    for i, model in enumerate(GROQ_MODELS):
        if i > 0 and on_model_switch:
            on_model_switch(model)
        try:
            text = _call_groq(api_key, model, system_prompt, user_prompt, on_retry=on_retry)
            return text, model
        except (requests.HTTPError, RuntimeError) as e:
            errors.append(f"{model}: {e}")
    raise RuntimeError(f"Échec de la génération IA sur les {len(GROQ_MODELS)} modèles. Détails : {'; '.join(errors)}")



# ----------------------------------------------------------------------------
# Générateur LOCAL déterministe (aucune API) — garantit un rapport dans tous les cas
# ----------------------------------------------------------------------------
_ACTION_TEMPLATES = {
    "PR-SIC": "Auditer et renforcer le système d'information (plateformes, accès, formation des utilisateurs).",
    "PR-CEI": "Organiser des ateliers de co-construction pédagogique avec les parties prenantes concernées.",
    "PR-EEE": "Renforcer le suivi des pratiques d'enseignement et d'évaluation formative.",
    "PR-EXA": "Standardiser et fiabiliser l'organisation logistique des examens et délibérations.",
    "PR-PFE": "Améliorer le suivi des stages/PFE en lien avec les partenaires socio-économiques.",
    "PR-INS": "Maintenir la qualité des services d'inscription, en veille sur les points faibles résiduels.",
    "PR-VAP": "Poursuivre le développement de la vie associative et des partenariats.",
    "PR-GRH": "Renforcer les actions RH (accompagnement, formation, reconnaissance du personnel).",
    "PR-ACH": "Revoir la priorisation budgétaire et améliorer la communication sur les moyens matériels.",
    "PR-LDS": "Consolider la communication institutionnelle et l'exemplarité du leadership.",
    "PR-PAC": "Maintenir la dynamique d'implication dans la démarche qualité SMOE.",
    "PR-MAS": "Poursuivre l'entretien et l'amélioration continue de l'environnement physique.",
    "PR-EDT": "Poursuivre le développement des activités de recherche et de collaboration R&D.",
}


def _default_action_for(code):
    prefix = code.split(" ")[0].split("(")[0].strip()[:9]
    for key, action in _ACTION_TEMPLATES.items():
        if prefix.startswith(key):
            return action
    return "Analyser les causes de l'écart et définir un plan d'action avec le pilote du processus."


def generate_report_local(all_results, consolidated, include_sections):
    """
    Génère un rapport Markdown structuré, sans aucun appel réseau, à partir des
    indicateurs déjà calculés. Toujours disponible (pas de dépendance externe).
    Se lit comme un document rédigé normalement — pas de mention de génération automatique.
    """
    lines = []
    lines.append("# Rapport de suivi de la satisfaction — ISO 21001")
    lines.append(f"*{INSTITUTION_NAME}*")
    lines.append(f"Date : {date.today().strftime('%d/%m/%Y')}")
    lines.append("")

    procs = list(consolidated.items())
    scores = [info["moyenne"] for _, info in procs]
    n_total = len(procs)
    n_nc = sum(1 for _, info in procs if info["seuil"] and info["moyenne"] < info["seuil"])
    moyenne_globale = round(sum(scores) / len(scores), 2) if scores else 0

    survey_names = {"APP": "Apprenants", "ENS": "Enseignants", "ADM": "Personnel administratif", "PSE": "Partenaires socio-économiques"}
    couverture = ", ".join(f"{survey_names.get(c, c)} ({r['n_respondents']} répondant(s))" for c, r in all_results.items())

    lines.append("## Contexte et méthodologie")
    lines.append(
        f"Ce rapport s'appuie sur les enquêtes de satisfaction suivantes, collectées au titre du "
        f"système de management {INSTITUTION_NAME} (ISO 21001) : {couverture}. "
        f"Les scores sont calculés sur une échelle de 1 à 5 et comparés aux seuils cibles définis "
        f"par processus dans le référentiel qualité de l'établissement."
    )
    lines.append("")

    lines.append("## Résumé exécutif")
    lines.append(
        f"Le dispositif de management de la qualité de {INSTITUTION_NAME} affiche un score moyen "
        f"global de **{moyenne_globale}/5** sur {n_total} processus évalués. "
        f"{n_nc} processus sur {n_total} présentent un score inférieur à leur seuil cible et nécessitent une attention particulière."
    )
    lines.append("")

    lines.append("## Analyse par processus")
    lines.append("| Code processus | Score consolidé | Seuil cible | Écart | Statut |")
    lines.append("|---|---|---|---|---|")
    for processus, info in sorted(procs, key=lambda x: (x[1]["moyenne"] - (x[1]["seuil"] or 0))):
        ecart = round(info["moyenne"] - info["seuil"], 2) if info["seuil"] else None
        ecart_txt = f"{'+' if ecart and ecart >= 0 else ''}{ecart}" if ecart is not None else "—"
        statut = info["statut_label"] or "—"
        lines.append(f"| {processus} | {info['moyenne']} | {info['seuil'] or '—'} | {ecart_txt} | {statut} |")
    lines.append("")

    ranked = [
        (p, info, round(info["moyenne"] - info["seuil"], 2) if info["seuil"] else 0)
        for p, info in procs
    ]

    if "points_forts" in include_sections:
        top = sorted(ranked, key=lambda x: -x[2])[:5]
        lines.append("## Points forts")
        for p, info, ecart in top:
            if ecart > 0:
                lines.append(f"- **{p}** : {info['moyenne']}/5, dépasse le seuil cible de {ecart:+.2f} point(s).")
        lines.append("")

    if "points_vigilance" in include_sections:
        worst = sorted(ranked, key=lambda x: x[2])[:5]
        lines.append("## Points de vigilance / non-conformités")
        any_nc = False
        for p, info, ecart in worst:
            if ecart < 0:
                any_nc = True
                lines.append(f"- **{p}** : {info['moyenne']}/5, en dessous du seuil cible de {abs(ecart):.2f} point(s).")
        if not any_nc:
            lines.append("- Aucun écart négatif significatif détecté sur les processus consolidés.")
        lines.append("")

    if "plan_actions" in include_sections:
        worst = sorted(ranked, key=lambda x: x[2])[:6]
        lines.append("## Plan d'actions recommandé (priorisé)")
        lines.append("| Priorité | Processus | Action recommandée | Écart actuel |")
        lines.append("|---|---|---|---|")
        priority_idx = 1
        for p, info, ecart in worst:
            if ecart < 0:
                lines.append(f"| {priority_idx} | {p} | {_default_action_for(p)} | {ecart:+.2f} |")
                priority_idx += 1
        if priority_idx == 1:
            lines.append("| — | — | Aucune action corrective urgente identifiée. | — |")
        lines.append("")

    lines.append("## Conclusion générale")
    if n_nc == 0:
        conclusion = (
            f"L'ensemble des processus évalués atteint ou dépasse les seuils cibles fixés, "
            f"traduisant un système de management de la qualité conforme et maîtrisé."
        )
    else:
        conclusion = (
            f"Le système de management de la qualité de {INSTITUTION_NAME} présente un niveau de "
            f"conformité globalement satisfaisant (score moyen {moyenne_globale}/5), avec {n_nc} "
            f"processus nécessitant un suivi renforcé pour consolider la conformité continue à la norme ISO 21001."
        )
    lines.append(conclusion)

    return "\n".join(lines)


_SECTION_INSTRUCTIONS = {
    "points_forts": (
        "## FORTS_<CODE>\n"
        "3 à 5 puces (une par ligne, commençant par \"- \") citant les processus de cette enquête qui "
        "dépassent leur seuil cible, avec le score et l'écart en fin de puce."
    ),
    "points_vigilance": (
        "## VIGILANCE_<CODE>\n"
        "Les puces (une par ligne, commençant par \"- \") citant UNIQUEMENT les processus de cette "
        "enquête dont le score est inférieur à leur seuil cible, avec le score et l'écart en fin de "
        "puce. S'il n'y en a aucun, une seule ligne \"- Aucun écart négatif significatif détecté.\"."
    ),
    "plan_actions": (
        "## ACTIONS_<CODE>\n"
        "Pour chaque processus en écart négatif de cette enquête (le plus prioritaire en premier), une "
        "puce (commençant par \"- \") au format : nom du processus — action corrective concrète et "
        "réaliste proposée. S'il n'y en a aucun, une seule ligne \"- Aucune action corrective urgente "
        "identifiée.\"."
    ),
}


def _build_visual_system_prompt(survey_codes, include_sections):
    codes_list = ", ".join(survey_codes)
    optional_instructions = ""
    if include_sections:
        blocks = []
        for code in survey_codes:
            for key in include_sections:
                blocks.append(_SECTION_INSTRUCTIONS[key].replace("<CODE>", code))
        optional_instructions = "\n\nEnsuite, pour CHAQUE enquête (" + codes_list + "), ajoute EN PLUS, juste après son analyse :\n\n" + "\n\n".join(blocks)

    return f"""Tu es un consultant qualité senior, expert de la norme ISO 21001 (systèmes de \
management des organismes d'éducation), rédigeant pour la direction de l'établissement suivant : \
{INSTITUTION_NAME}.

CONTEXTE IMPORTANT : ton texte sera inséré dans un rapport PDF professionnel qui contient déjà, \
pour chaque enquête, un tableau de classement détaillé des scores par processus et un graphique en \
barres. Ton rôle n'est donc PAS de réciter tous les chiffres (ils sont déjà visibles juste à côté \
de ton texte), mais d'apporter une VALEUR AJOUTÉE ANALYTIQUE : interpréter les tendances, relier les \
résultats aux enjeux de conformité ISO 21001, mettre en perspective les points forts et les zones de \
vigilance, et donner un avis de consultant qualifié. Tu peux citer 1 ou 2 chiffres clés maximum par \
paragraphe pour appuyer une affirmation, jamais plus (sauf dans les listes à puces explicitement \
demandées ci-dessous, où chaque puce doit citer son score).

EXIGENCES DE FOND ET DE FORME :
- Registre professionnel, sobre et factuel — celui d'un rapport d'audit qualité destiné à une direction \
d'école d'ingénieurs, jamais familier, jamais dramatisé, jamais complaisant.
- Aucune donnée chiffrée inventée : appuie-toi strictement sur les données fournies ci-dessous.
- N'utilise JAMAIS le nom de l'établissement autrement que sous sa forme exacte donnée ci-dessus.
- Ne mentionne jamais que ce texte a été généré automatiquement, par une IA ou par un logiciel — il \
doit se lire comme rédigé normalement par le service qualité.
- Respecte EXACTEMENT les titres de section demandés (## suivi du nom exact) : c'est le seul markdown \
autorisé en dehors des puces "- " explicitement demandées.
- Reste concis : chaque paragraphe ou liste demandé doit respecter la longueur indiquée, ni plus ni moins.
- Suis ces instructions à la lettre, dans l'ordre indiqué, sans en omettre ni en ajouter.

STRUCTURE EXACTE ATTENDUE (respecte precisément ces titres, rien d'autre, rien en dehors) :

## INTRO
Un paragraphe de 3 à 4 lignes présentant le contexte de ce rapport : quelles enquêtes ont été menées, \
sur quelle période, dans quel objectif (suivi de la satisfaction dans le cadre du SMOE ISO 21001).

## CONCLUSION
Un paragraphe de 4 à 6 lignes de synthèse générale sur le niveau de conformité globale du système de \
management de la qualité, mettant en perspective les résultats de l'ensemble des enquêtes, et évoquant \
brièvement l'utilisation de ces résultats pour le plan d'amélioration continue.

Puis, pour CHACUNE des enquêtes suivantes : {codes_list}
un titre exact "## ANALYSE_<CODE>" (remplace <CODE> par le code exact, ex: ## ANALYSE_APP) suivi d'un \
paragraphe de 2 à 3 lignes d'analyse qualitative de cette enquête spécifique — pas un résumé de tableau, \
une vraie lecture experte des résultats (tendances, cohérence, points notables).{optional_instructions}"""


def _parse_visual_sections(raw_text):
    sections = {}
    parts = re.split(r"^##\s+(\S+)\s*$", raw_text, flags=re.MULTILINE)
    for i in range(1, len(parts) - 1, 2):
        key = parts[i].strip()
        content = parts[i + 1].strip()
        sections[key] = content
    return sections


def generate_visual_texts(api_key, all_results, consolidated, include_sections=None, on_retry=None, on_model_switch=None):
    """
    Génère les textes narratifs du rapport visuel (intro, conclusion, analyse par enquête, et
    sections optionnelles points forts/vigilance/actions par enquête) via un prompt professionnel
    dédié. Retourne (dict_textes, modele_utilise).

    Nécessite une clé API : lève une exception si la clé est absente ou si les 5 modèles Groq
    échouent — AUCUN secours local silencieux, conformément au choix explicite de l'utilisateur.
    """
    include_sections = include_sections or []
    if not api_key:
        raise ValueError("Une clé API Groq est requise pour générer ce rapport.")

    context = build_context_from_results(all_results, consolidated)
    system_prompt = _build_visual_system_prompt(list(all_results.keys()), include_sections)
    user_prompt = f"Voici les données consolidées de l'année en cours :\n\n{context}\n\nRédige les éléments demandés, en respectant strictement la structure indiquée."
    errors = []
    for i, model in enumerate(GROQ_MODELS):
        if i > 0 and on_model_switch:
            on_model_switch(model)
        try:
            raw = _call_groq(api_key, model, system_prompt, user_prompt, on_retry=on_retry)
            parsed = _parse_visual_sections(raw)
            return parsed, model
        except (requests.HTTPError, RuntimeError) as e:
            errors.append(f"{model}: {e}")
    raise RuntimeError(
        f"Échec de la génération IA sur les {len(GROQ_MODELS)} modèles disponibles. Détails : {'; '.join(errors)}"
    )



def generate_report_with_fallback(api_key, all_results, consolidated, include_sections, on_retry=None, on_fallback=None, on_model_switch=None):
    """
    Point d'entrée unique utilisé par l'application :
      - si une clé API Groq est fournie, tente la génération IA (3 modèles en cascade) ;
      - si la clé est absente OU si les 3 modèles échouent, bascule sur le générateur local
        (garantit qu'un rapport est toujours produit).
    Retourne (texte, source) où source ∈ {"openai/gpt-oss-120b", "openai/gpt-oss-20b", "moonshotai/kimi-k2-instruct-0905", "local"}.
    """
    context = build_context_from_results(all_results, consolidated)
    if api_key:
        try:
            return generate_report_llm(api_key, context, include_sections, on_retry=on_retry, on_model_switch=on_model_switch)
        except Exception:
            if on_fallback:
                on_fallback()
    return generate_report_local(all_results, consolidated, include_sections), "local"


def build_context_from_results(all_results, consolidated):
    """
    all_results : {"APP": compute_scores(...), "ENS": ..., ...}
    consolidated : sortie de consolidate_combined_processes(...)
    Construit un texte structuré (pas de données inventées) à donner au LLM.
    """
    lines = [f"Établissement : {INSTITUTION_NAME}", f"Date du rapport : {date.today().strftime('%d/%m/%Y')}", ""]
    lines.append("=== SCORES PAR ENQUÊTE ET PAR BLOC ===")
    survey_names = {"APP": "Apprenants", "ENS": "Enseignants", "ADM": "Personnel administratif", "PSE": "Partenaires socio-économiques"}
    for survey, res in all_results.items():
        lines.append(f"\n-- Enquête {survey} ({survey_names.get(survey, survey)}, {res['n_respondents']} répondant(s)) --")
        for bloc, info in res["blocs"].items():
            seuil_txt = f"seuil {info['seuil']}" if info["seuil"] else "sans seuil"
            lines.append(f"  {bloc} — {info['titre']} : {info['moyenne']}/5 ({seuil_txt})")
        if res["commentaires"]:
            lines.append("  Commentaires libres :")
            for bloc, comments in res["commentaires"].items():
                for c in comments:
                    lines.append(f"    [{bloc}] {c}")

    lines.append("\n=== INDICATEURS CONSOLIDÉS PAR PROCESSUS SMOE (multi-enquêtes le cas échéant) ===")
    for processus, info in consolidated.items():
        contribs = ", ".join(f"{s}/{b}={round(v,2)}" for s, b, v in info["contributions"])
        lines.append(f"- {processus} : {info['moyenne']}/5 (seuil {info['seuil']}) — contributions: {contribs}")

    return "\n".join(lines)
