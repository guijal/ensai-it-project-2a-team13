import re
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

from utils.api_client import api_client
from utils.auth_guard import check_authentication, render_user_sidebar
from utils.log_init import get_page_logger

st.set_page_config(
    page_title="Anonymia - Audit & Historique",
    layout="wide",
)

logger = get_page_logger("Audit_Historique")
render_user_sidebar()

# Acces reserve aux superviseurs et administrateurs
check_authentication(allowed_roles=["superviseur", "administrateur"])

st.title("Traçabilité & Registre d'Audit")
st.markdown("Consultation des métadonnées d'exécution et du journal d'activité. ")

st.markdown(
    "**Conformité & Confidentialité :** Anonymia ne conserve ni les documents originaux ni les données personnelles en base de données."
)
st.markdown("---")

# Recuperation des logs via l'API backend
try:
    api_res = api_client.get("/audit/logs")
except Exception as exc:
    api_res = {"status_code": 0, "data": str(exc)}

if api_res.get("status_code") != 200 or not isinstance(api_res.get("data"), list):
    err_detail = api_res.get("data") or "Erreur de communication avec le serveur."
    st.error(f"Impossible de récuperer le registre d'audit depuis le serveur : {err_detail}")
    st.stop()

audit_data = api_res.get("data")

# Filtres
col_f1, col_f2, col_f3 = st.columns(3)

with col_f1:
    today = date.today()
    default_start = today - timedelta(days=30)
    date_range = st.date_input(
        "Période d'audit :",
        value=(default_start, today),
        max_value=today,
    )

with col_f2:
    available_users = sorted({d["utilisateur"] for d in audit_data if d.get("utilisateur")})
    user_options = ["Tous les utilisateurs"] + available_users
    filter_user = st.selectbox(
        "Filtrer par utilisateur :",
        user_options,
    )

with col_f3:
    filter_detector = st.selectbox(
        "Filtrer par detecteur / modèle :",
        [
            "Tous les modes",
            "Hybride (Regex + LLM + NER)",
            "LLM seul",
            "Regex + LLM (sans NER)",
            "Regex + NER (sans LLM)",
            "Regex seules",
        ],
    )

# Filtrage local
filtered_data = audit_data

# Filtre par plage de dates
start_date, end_date = None, None
if isinstance(date_range, (tuple, list)):
    if len(date_range) == 2:
        start_date, end_date = date_range
    elif len(date_range) == 1:
        start_date = end_date = date_range[0]
elif isinstance(date_range, date):
    start_date = end_date = date_range

if start_date and end_date:

    def _matches_date_range(entry: dict) -> bool:
        """Return True if an audit entry falls within the selected date bounds."""
        val = entry.get("date")
        if not val:
            return False
        try:
            if isinstance(val, str):
                d_obj = datetime.strptime(val[:10], "%Y-%m-%d").date()
            elif isinstance(val, datetime):
                d_obj = val.date()
            elif isinstance(val, date):
                d_obj = val
            else:
                return True
            return start_date <= d_obj <= end_date
        except Exception:
            return True

    filtered_data = [d for d in filtered_data if _matches_date_range(d)]

if filter_user != "Tous les utilisateurs":
    filtered_data = [d for d in filtered_data if d.get("utilisateur") == filter_user]

if filter_detector != "Tous les modes":
    if "Hybride" in filter_detector:
        filtered_data = [
            d
            for d in filtered_data
            if "hybrid" in d.get("methode_detection", "")
            or (
                "LlmDetector" in d.get("detecteurs", "")
                and "NerDetector" in d.get("detecteurs", "")
            )
        ]
    elif filter_detector == "LLM seul":
        filtered_data = [
            d
            for d in filtered_data
            if d.get("methode_detection") in ("llm_direct", "llm_seul")
            or d.get("detecteurs") in ("LlmDirectRedactor", "LlmDetector")
            or (
                "Llm" in d.get("detecteurs", "")
                and "Regex" not in d.get("detecteurs", "")
                and "Ner" not in d.get("detecteurs", "")
            )
        ]
    elif filter_detector.startswith("Regex + NER"):
        filtered_data = [d for d in filtered_data if d.get("methode_detection") == "ner"]
    elif "LLM" in filter_detector:
        filtered_data = [
            d
            for d in filtered_data
            if (
                d.get("methode_detection") == "llm"
                or (
                    "LlmDetector" in d.get("detecteurs", "")
                    and "NerDetector" not in d.get("detecteurs", "")
                )
            )
            and not (
                "Llm" in d.get("detecteurs", "")
                and "Regex" not in d.get("detecteurs", "")
                and "Ner" not in d.get("detecteurs", "")
            )
            and d.get("methode_detection") not in ("llm_direct", "llm_seul")
            and d.get("detecteurs") != "LlmDirectRedactor"
        ]
    elif "Regex" in filter_detector:
        filtered_data = [
            d
            for d in filtered_data
            if "LlmDetector" not in d.get("detecteurs", "")
            and "NerDetector" not in d.get("detecteurs", "")
            and ("Regex" in d.get("detecteurs", "") or "regex" in d.get("methode_detection", ""))
        ]

AUDIT_COLUMNS = [
    "id",
    "date",
    "utilisateur",
    "statut",
    "verdict_juge",
    "nb_pii",
    "types_pii",
    "detecteurs",
    "doc_hash",
    "latence_ms",
]

df = pd.DataFrame(filtered_data, columns=AUDIT_COLUMNS)

st.markdown("### Registre des opérations")

if df.empty:
    if not audit_data:
        st.info(
            "ℹ️ Aucune operation de caviardage n'est actuellement enregistree dans la base de donnees."
        )
    else:
        st.info("ℹ️ Aucun enregistrement ne correspond aux filtres selectionnes.")
    st.dataframe(
        pd.DataFrame(columns=AUDIT_COLUMNS),
        use_container_width=True,
        hide_index=True,
    )
else:
    st.dataframe(
        df[AUDIT_COLUMNS],
        use_container_width=True,
        hide_index=True,
    )

st.markdown("---")

st.markdown("### Statistiques d'activité")

col_metric1, col_metric2, col_metric3, col_metric4 = st.columns(4)
with col_metric1:
    st.metric(
        "Documents traités",
        len(filtered_data),
        help="Nombre total de documents analysés sur la période sélectionnée.",
    )
with col_metric2:
    total_pii = sum(int(d.get("nb_pii", 0)) for d in filtered_data)
    st.metric(
        "Total PII neutralisées",
        total_pii,
        help="Nombre total d'éléments sensibles (identifiants, contacts, coordonnées) caviardés.",
    )
with col_metric3:
    inj_prefilter_count = sum(
        1
        for d in filtered_data
        if "alerte injection" in str(d.get("statut", "")).lower()
        or "prompt injection" in str(d.get("statut", "")).lower()
        or "injectionprefilter" in str(d.get("detecteurs", "")).lower()
    )
    st.metric(
        "Injections détectées (Préfiltre)",
        inj_prefilter_count,
        help="Tentatives de détournement ou instructions cachées détectées par l'analyse syntaxique amont.",
    )
with col_metric4:
    inj_judge_count = sum(
        1 for d in filtered_data if "suspect" in str(d.get("verdict_juge", "")).lower()
    )
    st.metric(
        "Injections détectées (Juge IA)",
        inj_judge_count,
        help="Tentatives de manipulation identifiées par le modèle d'arbitrage de sécurité en tâche de fond.",
    )

total_inj_count = sum(
    1
    for d in filtered_data
    if (
        "alerte injection" in str(d.get("statut", "")).lower()
        or "prompt injection" in str(d.get("statut", "")).lower()
        or "injectionprefilter" in str(d.get("detecteurs", "")).lower()
        or "suspect" in str(d.get("verdict_juge", "")).lower()
    )
)
if total_inj_count > 0:
    st.caption(
        f"**Total injections détectées :** {total_inj_count} document(s) concerné(s) "
        f"(Préfiltre : {inj_prefilter_count} • Juge IA : {inj_judge_count})"
    )

st.markdown("#### Répartition des entités sensibles neutralisées")
if filtered_data:
    pii_counts: dict[str, int] = {}
    for d in filtered_data:
        t_str = d.get("types_pii", "")
        if t_str and "Aucun" not in t_str:
            for part in t_str.split(","):
                part = part.strip()
                if not part:
                    continue
                m = re.match(r"^(.+?)\s*\((\d+)\)$", part)
                if m:
                    label = m.group(1).strip()
                    count = int(m.group(2))
                else:
                    label = part
                    count = 1
                pii_counts[label] = pii_counts.get(label, 0) + count

    if pii_counts:
        df_chart = pd.DataFrame(list(pii_counts.items()), columns=["Type de PII", "Occurrences"])
        st.bar_chart(df_chart.set_index("Type de PII"))
    else:
        st.caption("Aucune entité sensible neutralisée sur les enregistrements selectionnés.")
else:
    st.caption("Aucune donnée d'audit disponible pour afficher le graphique de repartition.")
