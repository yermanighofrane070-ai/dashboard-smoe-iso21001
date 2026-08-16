# Dashboard Qualité SMOE — ISO 21001

Application autonome (Streamlit) pour analyser chaque année les enquêtes de
satisfaction du SMOE (Apprenants, Enseignants, Personnel administratif,
Partenaires socio-économiques), calculer automatiquement les indicateurs par
processus, et générer un rapport qualité (IA si configurée, sinon méthode
locale automatique — un rapport est **toujours** produit).

## 1. Installation (une seule fois)

```bash
cd streamlit_app
pip install -r requirements.txt
```

## 2. (Optionnel) Configurer la génération IA du rapport

Par défaut, le rapport est généré par une **méthode locale automatique** (sans IA,
sans clé, toujours disponible). Pour activer la rédaction par IA (plus riche en
prose) :

1. Crée un compte gratuit sur https://console.groq.com/keys → **Create API Key**
2. Dans le dossier `streamlit_app/.streamlit/`, copie `secrets.toml.example` en
   `secrets.toml`, et colle ta clé dedans.
3. **Ne partage jamais ce fichier `secrets.toml`** (il est exclu automatiquement
   de git via `.gitignore`) — c'est le seul endroit où la clé doit exister.

Une fois configuré, plus personne n'a besoin de saisir de clé dans l'application :
la génération IA est disponible directement pour tous les utilisateurs du dashboard.

## 3. Lancement

```bash
streamlit run app.py
```

Le navigateur s'ouvre automatiquement sur `http://localhost:8501`.

## 4. Utilisation chaque année

1. **Onglet "Import des enquêtes"** : dépose les fichiers de réponses disponibles,
   clique sur **"Lancer le calcul des indicateurs"**.
2. **Onglet "Résultats & indicateurs"** : export Excel combiné (en haut de page),
   KPIs, vue d'ensemble (répartition des statuts + comparaison par groupe de
   répondants), scores par processus, détail par enquête, commentaires libres.
3. **Onglet "Rapport qualité"** :
   - Choisis les sections à inclure (points forts / points de vigilance / plan d'actions)
   - Génère le rapport (IA si une clé est configurée, sinon méthode locale automatique)
   - Télécharge en **PDF** ou **Word (.docx)**, au choix

## 5. Structure du projet

```
streamlit_app/
├── app.py                          → interface Streamlit (3 onglets)
├── smoe_engine.py                   → calcul des indicateurs + export Excel
├── report_generator.py              → génération du rapport (IA + secours local)
├── pdf_report.py                    → export du rapport en PDF
├── docx_report.py                   → export du rapport en Word
├── assets/template_smoe.xlsx        → structure de référence (NE PAS SUPPRIMER)
├── .streamlit/secrets.toml.example  → modèle pour la clé API (optionnelle)
└── requirements.txt
```

## 6. Aller plus loin (optionnel)

Pour déployer en ligne sur [Streamlit Community Cloud](https://streamlit.io/cloud) :
pousser ce dossier sur GitHub (le fichier `secrets.toml` restera exclu grâce au
`.gitignore`), puis coller la clé API dans le gestionnaire de secrets de Streamlit
Cloud (même principe, juste une interface web au lieu d'un fichier local).
