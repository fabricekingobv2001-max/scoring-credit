"""
Moteur de scoring de crédit — Application Streamlit
=====================================================
Lancement :
    streamlit run app.py

Dépendances :
    pip install streamlit plotly fpdf2 pandas
"""

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import sys
import os
from pathlib import Path

# Résolution robuste pour Streamlit Cloud :
# on cherche le dossier qui contient effectivement 'utils/'
_candidates = [
    Path(__file__).resolve().parent,   # chemin absolu du fichier
    Path(os.getcwd()),                  # répertoire de travail courant
]
for _p in _candidates:
    if (_p / "utils").is_dir():
        if str(_p) not in sys.path:
            sys.path.insert(0, str(_p))
        break

from utils.scoring import DossierCredit, scorer, ScoreResult
from utils.rapport_pdf import generer_pdf
from data.dossiers_demo import DOSSIERS_DEMO


# ---------------------------------------------------------------------------
# Configuration de la page
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Moteur de scoring de crédit",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    .main-title  { font-size: 1.6rem; font-weight: 600; margin-bottom: 0; }
    .sub-title   { color: #888780; font-size: 0.9rem; margin-bottom: 1.5rem; }
    .metric-card { background: #f8f8f6; border-radius: 8px; padding: 1rem; text-align: center; }
    .verdict-ok  { background: #E1F5EE; color: #085041; padding: 0.6rem 1.2rem; border-radius: 6px; font-weight: 600; display: inline-block; }
    .verdict-mid { background: #FAEEDA; color: #633806; padding: 0.6rem 1.2rem; border-radius: 6px; font-weight: 600; display: inline-block; }
    .verdict-ko  { background: #FCEBEB; color: #791F1F; padding: 0.6rem 1.2rem; border-radius: 6px; font-weight: 600; display: inline-block; }
    .cond-item   { background: #FAEEDA; border-left: 3px solid #BA7517; padding: 0.5rem 0.8rem; border-radius: 0 6px 6px 0; margin-bottom: 6px; font-size: 0.88rem; }
    .ko-item     { background: #FCEBEB; border-left: 3px solid #E24B4A; padding: 0.5rem 0.8rem; border-radius: 0 6px 6px 0; margin-bottom: 6px; font-size: 0.88rem; }
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Sidebar — saisie du dossier
# ---------------------------------------------------------------------------

with st.sidebar:
    st.markdown("### Dossier de crédit")

    noms_demo = ["— Nouveau dossier —"] + [d["nom_emprunteur"] for d in DOSSIERS_DEMO]
    choix_demo = st.selectbox("Charger un dossier de démonstration", noms_demo)

    if choix_demo != "— Nouveau dossier —":
        demo = next(d for d in DOSSIERS_DEMO if d["nom_emprunteur"] == choix_demo)
    else:
        demo = {
            "nom_emprunteur": "",
            "revenus_annuels": 1000,
            "baiia": 180,
            "dette_totale": 600,
            "service_dette_annuel": 120,
            "actif_total": 1500,
            "montant_demande": 300,
            "interet_annuel": 48,
        }

    st.divider()
    nom = st.text_input("Nom de l'emprunteur", value=demo["nom_emprunteur"])

    st.markdown("**Données financières (en k$)**")
    revenus = st.number_input("Revenus annuels",        value=float(demo["revenus_annuels"]),      min_value=0.0, step=10.0)
    baiia   = st.number_input("BAIIA",                  value=float(demo["baiia"]),                min_value=0.0, step=5.0)
    dette   = st.number_input("Dette totale",            value=float(demo["dette_totale"]),         min_value=0.0, step=10.0)
    sda     = st.number_input("Service de la dette/an", value=float(demo["service_dette_annuel"]), min_value=1.0, step=5.0)
    actif   = st.number_input("Actif total",             value=float(demo["actif_total"]),          min_value=1.0, step=10.0)
    pret    = st.number_input("Montant demandé",         value=float(demo["montant_demande"]),      min_value=0.0, step=10.0)
    interet = st.number_input("Intérêts annuels",        value=float(demo["interet_annuel"]),       min_value=0.1, step=2.0,
                               help="Si inconnu, laissez à 0 pour estimation automatique (40 % du service de la dette)")

    analyser = st.button("Analyser le dossier", type="primary", use_container_width=True)


# ---------------------------------------------------------------------------
# Moteur — construction du dossier
# ---------------------------------------------------------------------------

dossier = DossierCredit(
    nom_emprunteur=nom or "Emprunteur non nommé",
    revenus_annuels=revenus,
    baiia=baiia,
    dette_totale=dette,
    service_dette_annuel=sda,
    actif_total=actif,
    montant_demande=pret,
    interet_annuel=interet if interet > 0 else 0.0,
)

# FIX 2 : calcul déclenché par le bouton OU chargement d'un dossier démo,
#          avec mise en cache dans session_state pour ne pas perdre le résultat
#          après un rerender partiel (ex: clic sur download PDF)
if analyser or ("resultat" not in st.session_state) or (choix_demo != st.session_state.get("dernier_demo")):
    st.session_state["resultat"] = scorer(dossier)
    st.session_state["dernier_demo"] = choix_demo

resultat: ScoreResult = st.session_state["resultat"]


# ---------------------------------------------------------------------------
# En-tête principal
# ---------------------------------------------------------------------------

st.markdown('<p class="main-title">Moteur de scoring de crédit</p>', unsafe_allow_html=True)
st.markdown(
    f'<p class="sub-title">Analyse du dossier : <strong>{dossier.nom_emprunteur}</strong>'
    f' — {dossier.montant_demande:,.0f} k$ demandés</p>',
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Ligne de métriques
# ---------------------------------------------------------------------------

cols = st.columns(5)
metrique_data = [
    ("RCSD",        f"{dossier.baiia / max(dossier.service_dette_annuel, 0.01):.2f}x", "≥ 1.25x recommandé"),
    ("Levier",      f"{dossier.dette_totale / max(dossier.actif_total, 0.01) * 100:.1f}%", "≤ 50% souhaitable"),
    ("Marge BAIIA", f"{dossier.baiia / max(dossier.revenus_annuels, 0.01) * 100:.1f}%", "≥ 15% recommandé"),
    ("Prêt / Actif",f"{dossier.montant_demande / max(dossier.actif_total, 0.01) * 100:.1f}%", "≤ 20% préférable"),
    ("Score",       f"{resultat.score_total:.0f} / 100", resultat.verdict),
]

for col, (label, valeur, aide) in zip(cols, metrique_data):
    with col:
        st.metric(label=label, value=valeur, help=aide)

st.divider()


# ---------------------------------------------------------------------------
# Colonnes : Jauge + Tableau des ratios
# ---------------------------------------------------------------------------

col_gauche, col_droite = st.columns([1, 1.6])

with col_gauche:
    couleur_jauge = "#1D9E75" if resultat.score_total >= 72 else "#BA7517" if resultat.score_total >= 50 else "#E24B4A"
    fig_jauge = go.Figure(go.Indicator(
        mode="gauge+number",
        value=resultat.score_total,
        domain={"x": [0, 1], "y": [0, 1]},
        title={"text": "Score de crédit", "font": {"size": 14}},
        gauge={
            "axis": {"range": [0, 100], "tickwidth": 1},
            "bar":  {"color": couleur_jauge, "thickness": 0.25},
            "steps": [
                {"range": [0,  50], "color": "#FCEBEB"},
                {"range": [50, 72], "color": "#FAEEDA"},
                {"range": [72, 100],"color": "#E1F5EE"},
            ],
            "threshold": {
                "line": {"color": couleur_jauge, "width": 3},
                "thickness": 0.75,
                "value": resultat.score_total,
            },
        },
        number={"suffix": "/100", "font": {"size": 32, "color": couleur_jauge}},
    ))
    fig_jauge.update_layout(height=280, margin=dict(t=30, b=10, l=20, r=20))
    st.plotly_chart(fig_jauge, use_container_width=True)

    classes = {"Approuvé": "verdict-ok", "Approuvé sous conditions": "verdict-mid", "Refusé": "verdict-ko"}
    st.markdown(
        f'<div style="text-align:center"><span class="{classes[resultat.verdict]}">{resultat.verdict}</span></div>',
        unsafe_allow_html=True,
    )

    if resultat.conditions:
        st.markdown("**Conditions / Motifs**")
        css_cls = "cond-item" if resultat.verdict != "Refusé" else "ko-item"
        for c in resultat.conditions:
            st.markdown(f'<div class="{css_cls}">{c}</div>', unsafe_allow_html=True)


with col_droite:
    st.markdown("##### Détail des ratios pondérés")

    data_table = []
    for r in resultat.ratios:
        if "Levier" in r.nom or "Marge" in r.nom or "prêt" in r.nom:
            val_fmt = f"{r.valeur * 100:.1f} %"
        else:
            val_fmt = f"{r.valeur:.2f} x"

        etoiles = "●●●" if r.note >= 75 else "●●○" if r.note >= 50 else "●○○"
        data_table.append({
            "Ratio":        r.nom,
            "Valeur":       val_fmt,
            "Note /100":    int(r.note),
            "Poids":        f"{r.poids*100:.0f} %",
            "Contribution": f"{r.contribution:.1f} pts",
            "Appréciation": etoiles,
        })

    df = pd.DataFrame(data_table)
    st.dataframe(df, use_container_width=True, hide_index=True)

    contributions = [float(c.replace(" pts", "")) for c in df["Contribution"]]
    fig_bar = px.bar(
        df,
        x="Ratio",
        y=contributions,
        color=contributions,
        color_continuous_scale=["#E24B4A", "#BA7517", "#1D9E75"],
        range_color=[0, max(r.poids * 100 for r in resultat.ratios)],
        labels={"y": "Contribution (pts)", "color": "pts"},
        title="Contribution de chaque ratio au score total",
    )
    fig_bar.update_layout(
        height=240,
        showlegend=False,
        margin=dict(t=40, b=40, l=10, r=10),
        coloraxis_showscale=False,
    )
    st.plotly_chart(fig_bar, use_container_width=True)


# ---------------------------------------------------------------------------
# Recommandation
# ---------------------------------------------------------------------------

st.divider()
st.markdown("##### Recommandation")
st.info(resultat.recommandation)


# ---------------------------------------------------------------------------
# Export PDF
# ---------------------------------------------------------------------------

st.divider()
st.markdown("##### Exporter le rapport")

col_pdf, col_info = st.columns([1, 3])

with col_pdf:
    # FIX 3 : exception correctement nommée (ImportError, pas ImportFPDF)
    try:
        pdf_bytes = generer_pdf(resultat)
        st.download_button(
            label="Télécharger le rapport PDF",
            data=pdf_bytes,
            file_name=f"scoring_{dossier.nom_emprunteur.replace(' ', '_')}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
    except ImportError:
        st.warning("Installez fpdf2 pour activer l'export PDF : `pip install fpdf2`")

with col_info:
    st.caption(
        "Le rapport PDF inclut : données financières, grille de ratios notée, "
        "verdict coloré, conditions d'octroi et recommandation de l'analyste."
    )