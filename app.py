"""
Dashboard SMOE ISO 21001 — Enquêtes de satisfaction
Application Streamlit : upload des 4 enquêtes, calcul automatique des indicateurs,
visualisation, export Excel, génération de rapport qualité (IA avec secours local garanti).
"""
import io
import os
from datetime import datetime

import streamlit as st
import plotly.graph_objects as go
import pandas as pd
import openpyxl

from smoe_engine import compute_scores, consolidate_combined_processes, build_combined_workbook
from report_generator import generate_visual_texts, INSTITUTION_NAME
from report_visual import build_pdf as build_visual_pdf
from report_visual_docx import build_docx as build_visual_docx

TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), "assets", "template_smoe.xlsx")

SURVEY_LABELS = {
    "APP": "🎓 Apprenants (EQ-APP)",
    "ENS": "👨‍🏫 Enseignants (EQ-ENS)",
    "ADM": "🗂️ Personnel administratif (EQ-ADM)",
    "PSE": "🤝 Partenaires socio-économiques (EQ-PSE)",
}

STATUS_COLORS = {
    "🔴 Non conforme — action corrective immédiate": "#E06666",
    "🟠 Plan d'amélioration à mettre en place": "#F6B26B",
    "🟡 Satisfaisant — à surveiller": "#FFD966",
    "🟢 Excellent — maintenir": "#93C47D",
}

st.set_page_config(page_title="SMOE ISO 21001 — Dashboard Qualité", page_icon="🎓", layout="wide")

st.markdown("""
<style>
    .main-header {
        background: linear-gradient(135deg, #1F3864 0%, #2F5496 100%);
        padding: 2rem 2.5rem; border-radius: 10px; color: white; margin-bottom: 1.5rem;
    }
    .main-header h1 { margin: 0; font-size: 1.8rem; }
    .main-header p { margin: 0.3rem 0 0 0; opacity: 0.85; font-size: 0.95rem; }
    div[data-testid="stMetricValue"] { font-size: 1.6rem; }
    .stTabs [data-baseweb="tab-list"] { gap: 6px; }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="main-header">
  <h1>🎓 Dashboard Qualité — SMOE ISO 21001</h1>
  <p>Enquêtes de satisfaction · Apprenants · Enseignants · Personnel administratif · Partenaires socio-économiques</p>
</div>
""", unsafe_allow_html=True)

if "results" not in st.session_state:
    st.session_state.results = {}
if "visual_report_bytes" not in st.session_state:
    st.session_state.visual_report_bytes = None

tab_upload, tab_dashboard, tab_report = st.tabs(
    ["📥 1. Import des enquêtes", "📊 2. Résultats & indicateurs", "📝 3. Rapport qualité"]
)

# ----------------------------------------------------------------------------
# ONGLET 1 — IMPORT
# ----------------------------------------------------------------------------
with tab_upload:
    st.subheader("Déposer les fichiers de réponses de l'année")
    st.caption(
        "Un fichier par enquête (export Excel Google Forms). "
        "Toutes les enquêtes ne sont pas obligatoires : seules celles déposées seront analysées."
    )

    cols = st.columns(4)
    uploaded = {}
    for col, (code, label) in zip(cols, SURVEY_LABELS.items()):
        with col:
            st.markdown(f"**{label}**")
            uploaded[code] = st.file_uploader(
                "Fichier réponses", type=["xlsx"], key=f"upload_{code}", label_visibility="collapsed"
            )

    st.divider()
    if st.button("🚀 Lancer le calcul des indicateurs", type="primary"):
        errors, results = [], {}
        with st.spinner("Calcul en cours..."):
            for code, file in uploaded.items():
                if file is None:
                    continue
                try:
                    file.seek(0)
                    results[code] = compute_scores(TEMPLATE_PATH, code, file)
                except Exception as e:
                    errors.append(f"**{SURVEY_LABELS[code]}** : {e}")
        for e in errors:
            st.error(e)
        if results:
            st.session_state.results = results
            st.session_state.visual_report_bytes = None
            st.success(f"✅ {len(results)} enquête(s) analysée(s). Va voir l'onglet **Résultats & indicateurs**.")
        elif not errors:
            st.warning("Dépose au moins un fichier de réponses avant de lancer le calcul.")

# ----------------------------------------------------------------------------
# ONGLET 2 — DASHBOARD
# ----------------------------------------------------------------------------
with tab_dashboard:
    results = st.session_state.results
    if not results:
        st.info("Aucun résultat pour le moment — importe et calcule au moins une enquête dans l'onglet précédent.")
    else:
        guide_ws = openpyxl.load_workbook(TEMPLATE_PATH)["Guide Pilotes"]
        consolidated = consolidate_combined_processes(guide_ws, {k: v["blocs"] for k, v in results.items()})
        st.session_state.consolidated = consolidated

        # --- Export Excel EN HAUT DE PAGE (demande explicite) ---
        st.subheader("📁 Export Excel — classeur unique")
        st.caption("Un seul fichier Excel regroupant les résultats de toutes les enquêtes analysées (moyennes uniquement).")
        available = {code: uploaded.get(code) for code in results.keys() if uploaded.get(code) is not None}
        if not available:
            st.caption("Fichiers non disponibles, réimporte-les dans l'onglet 1.")
        else:
            out_buffer = io.BytesIO()
            try:
                build_combined_workbook(
                    main_workbook_path=TEMPLATE_PATH,
                    survey_responses={code: io.BytesIO(f.getvalue()) for code, f in available.items()},
                    output_path=out_buffer,
                )
                out_buffer.seek(0)
                st.download_button(
                    f"⬇️ Télécharger le classeur complet ({', '.join(available.keys())})",
                    data=out_buffer,
                    file_name=f"Resultats_SMOE_{datetime.now().strftime('%Y')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            except Exception as e:
                st.error(f"Erreur lors de la génération du classeur : {e}")

        st.divider()

        # --- KPIs globaux ---
        all_blocs = [{**info, "enquete": code, "bloc": bloc} for code, res in results.items() for bloc, info in res["blocs"].items()]
        df_all = pd.DataFrame(all_blocs)

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Enquêtes analysées", len(results))
        k2.metric("Processus évalués", len(consolidated))
        moyenne_globale = sum(i["moyenne"] for i in consolidated.values()) / len(consolidated) if consolidated else 0
        k3.metric("Score moyen global", f"{moyenne_globale:.2f}/5")
        n_nc = sum(1 for i in consolidated.values() if i["seuil"] and i["moyenne"] < i["seuil"])
        k4.metric("Processus sous le seuil", int(n_nc))

        st.divider()

        # --- Vue d'ensemble : répartition des statuts + comparaison par enquête ---
        st.subheader("🧭 Vue d'ensemble")
        vc1, vc2 = st.columns(2)
        with vc1:
            status_counts = pd.Series([i["statut_label"] for i in consolidated.values()]).value_counts()
            fig_donut = go.Figure(go.Pie(
                labels=status_counts.index, values=status_counts.values, hole=0.55,
                marker=dict(colors=[STATUS_COLORS.get(s, "#CCCCCC") for s in status_counts.index]),
                textinfo="value+percent",
            ))
            fig_donut.update_layout(
                title="Répartition des processus par statut", height=340,
                margin=dict(l=10, r=10, t=50, b=10), showlegend=True, legend=dict(orientation="h", y=-0.15),
            )
            st.plotly_chart(fig_donut, use_container_width=True)
        with vc2:
            survey_avg = {SURVEY_LABELS[code].split(" ", 1)[1]: sum(r["moyenne"] for r in res["blocs"].values()) / len(res["blocs"])
                          for code, res in results.items()}
            fig_cmp = go.Figure(go.Bar(
                x=list(survey_avg.keys()), y=list(survey_avg.values()),
                marker_color="#2F5496", text=[f"{v:.2f}" for v in survey_avg.values()], textposition="outside",
            ))
            fig_cmp.add_hline(y=moyenne_globale, line_dash="dot", line_color="gray",
                               annotation_text=f"Moyenne globale {moyenne_globale:.2f}")
            fig_cmp.update_layout(
                title="Score moyen par groupe de répondants", height=340, yaxis_range=[0, 5.3],
                margin=dict(l=10, r=10, t=50, b=10), plot_bgcolor="white",
            )
            st.plotly_chart(fig_cmp, use_container_width=True)

        st.divider()

        # --- Scores consolidés par processus ---
        st.subheader("📊 Scores consolidés par processus SMOE")
        cons_df = pd.DataFrame([
            {"Processus": p, "Score moyen": info["moyenne"], "Seuil cible": info["seuil"], "Statut": info["statut_label"]}
            for p, info in consolidated.items()
        ]).sort_values("Score moyen")

        fig = go.Figure(go.Bar(
            x=cons_df["Score moyen"], y=cons_df["Processus"], orientation="h",
            marker_color=cons_df["Statut"].map(lambda s: STATUS_COLORS.get(s, "#CCCCCC")),
            text=cons_df["Score moyen"], textposition="outside",
        ))
        fig.add_vline(x=3.0, line_dash="dot", line_color="red", annotation_text="Seuil critique 3.0")
        fig.update_layout(height=max(350, 28 * len(cons_df)), xaxis_range=[0, 5.3],
                           margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white")
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(cons_df, use_container_width=True, hide_index=True)

        st.divider()

        # --- Détail par enquête ---
        st.subheader("🔍 Détail par enquête")
        enquete_tabs = st.tabs([SURVEY_LABELS[c] for c in results.keys()])
        for tab, code in zip(enquete_tabs, results.keys()):
            with tab:
                res = results[code]
                st.caption(f"{res['n_respondents']} répondant(s)")
                bloc_df = pd.DataFrame([
                    {"Bloc": b, "Processus": i["titre"], "Score": i["moyenne"], "Seuil": i["seuil"], "Statut": i["statut_label"]}
                    for b, i in res["blocs"].items()
                ])
                c1, c2 = st.columns([2, 1])
                with c1:
                    bar_colors = bloc_df["Statut"].map(lambda s: STATUS_COLORS.get(s, "#CCCCCC"))
                    fig2 = go.Figure(go.Bar(
                        x=bloc_df["Score"], y=bloc_df["Bloc"], orientation="h",
                        marker_color=bar_colors, text=bloc_df["Score"], textposition="outside",
                    ))
                    fig2.add_vline(x=3.0, line_dash="dot", line_color="red")
                    fig2.update_layout(xaxis_range=[0, 5.3], height=max(300, 40 * len(bloc_df)),
                                        margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white", xaxis_title="Score moyen / 5")
                    st.plotly_chart(fig2, use_container_width=True)
                with c2:
                    st.dataframe(bloc_df, use_container_width=True, hide_index=True)

                if res["commentaires"]:
                    with st.expander("💬 Commentaires libres"):
                        for bloc, comments in res["commentaires"].items():
                            if comments:
                                st.markdown(f"**{bloc}**")
                                for c in comments:
                                    st.markdown(f"- {c}")

# ----------------------------------------------------------------------------
# ONGLET 3 — RAPPORT
# ----------------------------------------------------------------------------
with tab_report:
    results = st.session_state.results
    if not results:
        st.info("Calcule d'abord au moins une enquête pour pouvoir générer le rapport.")
    else:
        consolidated = st.session_state.get("consolidated", {})
        st.subheader("Génération du rapport")
        st.caption(
            "Un seul rapport, rédigé par IA (Groq — 5 modèles en cascade) : page de couverture "
            "avec logos, tableaux de classement et graphiques par enquête, avec une analyse "
            "rédigée pour chaque enquête. Une clé API est requise — le rapport n'est généré "
            "que si l'IA répond."
        )

        configured_key = st.secrets.get("GROQ_API_KEY", None) if hasattr(st, "secrets") else None
        if configured_key:
            api_key = configured_key
            st.success("🔑 Clé API Groq configurée par l'établissement — génération IA disponible.")
        else:
            api_key = st.text_input(
                "Clé API Groq (requise)", type="password",
                help="Clé gratuite sur console.groq.com/keys. Ta clé n'est jamais stockée, "
                     "uniquement utilisée pour cette génération.",
            )

        period_label = st.text_input("Période couverte", value="Année académique 2025/2026")

        st.markdown("**Sections optionnelles à inclure** (pour chaque enquête) :")
        sc1, sc2, sc3 = st.columns(3)
        include_sections = []
        if sc1.checkbox("Points forts", value=True):
            include_sections.append("points_forts")
        if sc2.checkbox("Points de vigilance / non-conformités", value=True):
            include_sections.append("points_vigilance")
        if sc3.checkbox("Plan d'actions recommandé", value=True):
            include_sections.append("plan_actions")

        fmt = st.radio("Format de téléchargement", ["PDF", "Word (.docx)"], horizontal=True)

        if st.button("📄 Générer le rapport", type="primary", disabled=not api_key):
            status_placeholder = st.empty()
            status_placeholder.info("Rédaction de l'analyse en cours...")

            def _on_retry(attempt, delay, model):
                status_placeholder.warning(f"⏳ {model} momentanément saturé (tentative {attempt}) — nouvel essai dans {delay}s...")

            def _on_model_switch(model):
                status_placeholder.warning(f"↪️ Bascule sur le modèle de secours : {model}...")

            try:
                texts, source = generate_visual_texts(
                    api_key, results, consolidated, include_sections=include_sections,
                    on_retry=_on_retry, on_model_switch=_on_model_switch,
                )
                survey_notes = {code: texts.get(f"ANALYSE_{code}") for code in results}
                build_kwargs = dict(
                    intro_text=texts.get("INTRO"), conclusion_text=texts.get("CONCLUSION"),
                    survey_notes=survey_notes, section_texts=texts, include_sections=include_sections,
                )
                if fmt == "PDF":
                    file_bytes = build_visual_pdf(results, consolidated, INSTITUTION_NAME, period_label=period_label, **build_kwargs)
                    st.session_state.visual_report_bytes = file_bytes
                    st.session_state.visual_report_ext = "pdf"
                else:
                    file_bytes = build_visual_docx(results, consolidated, INSTITUTION_NAME, period_label=period_label, **build_kwargs)
                    st.session_state.visual_report_bytes = file_bytes
                    st.session_state.visual_report_ext = "docx"
                status_placeholder.success(f"✅ Rapport généré avec {source}.")
            except Exception as e:
                st.session_state.visual_report_bytes = None
                status_placeholder.error(f"❌ Échec de la génération IA — aucun rapport produit. Détail : {e}")

        if st.session_state.get("visual_report_bytes"):
            ext = st.session_state.get("visual_report_ext", "pdf")
            mime = "application/pdf" if ext == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            st.download_button(
                f"⬇️ Télécharger le rapport ({ext.upper()})",
                data=st.session_state.visual_report_bytes,
                file_name=f"rapport_satisfaction_{datetime.now().strftime('%Y%m%d')}.{ext}",
                mime=mime,
            )

