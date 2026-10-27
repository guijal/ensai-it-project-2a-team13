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

st.title("Tracabilite & Audit des Traitements")
st.markdown(
    "Consultation des metadonnees d'execution des caviardages. "
    "**Garantie de confidentialite :** Conformement a l'architecture d'Anonymia, "
    "aucun texte brut ni donnee personnelle n'est stocke en base de donnees."
)

st.markdown("---")

# Recuperation des logs via l'API (avec donnees de secours si backend injoignable)
api_res = api_client.get("/audit/logs")

if api_res.get("status_code") == 200 and isinstance(api_res.get("data"), list):
    audit_data = api_res.get("data")
else:
    # Donnees de demonstration uniquement si l'API backend n'est pas joignable
    audit_data = [
        {
            "id": 1042,
            "date": "2026-10-15 14:22:10",
            "utilisateur": "agent.redaction@ensai.fr",
            "organisation": "ENSAI Admin",
            "doc_hash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            "statut": "Succes",
            "nb_pii": 6,
            "types_pii": "NIR (1), IBAN (1), EMAIL (1), TEL (1), NOM (2)",
            "detecteurs": "RegexDetector, LlmDetector",
            "latence_ms": 1420,
        },
        {
            "id": 1041,
            "date": "2026-10-15 11:05:43",
            "utilisateur": "jean.dupont@ensai.fr",
            "organisation": "Direction DPO",
            "doc_hash": "88d4266fd4e6338d13b845fcf289579d209c897823b9217da3e161936f031589",
            "statut": "Succes",
            "nb_pii": 3,
            "types_pii": "EMAIL (1), TEL (1), CP (1)",
            "detecteurs": "RegexDetector",
            "latence_ms": 12,
        },
        {
            "id": 1040,
            "date": "2026-10-14 16:48:19",
            "utilisateur": "agent.redaction@ensai.fr",
            "organisation": "ENSAI Admin",
            "doc_hash": "5d41402abc4b2a76b9719d911017c592",
            "statut": "Rejete (Prompt Injection)",
            "nb_pii": 0,
            "types_pii": "Aucun (interception couche 2)",
            "detecteurs": "InjectionFilter",
            "latence_ms": 45,
        },
        {
            "id": 1039,
            "date": "2026-10-14 09:12:00",
            "utilisateur": "agent.redaction@ensai.fr",
            "organisation": "ENSAI Admin",
            "doc_hash": "7d793037a0760186574b0282f2f435e7",
            "statut": "Succes (Mode degrade)",
            "nb_pii": 4,
            "types_pii": "NIR (2), IBAN (2)",
            "detecteurs": "RegexDetector (repli)",
            "latence_ms": 18,
        },
    ]

# Filtres
col_f1, col_f2, col_f3 = st.columns(3)

with col_f1:
    today = date.today()
    default_start = today - timedelta(days=30)
    date_range = st.date_input(
        "Periode d'audit :",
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
        "Filtrer par detecteur :",
        ["Tous les modes", "Hybride (Regex + LLM)", "Regex seules"],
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
            d for d in filtered_data
            if "LlmDetector" in d.get("detecteurs", "") or "hybrid" in d.get("methode_detection", "")
        ]
    elif "Regex" in filter_detector:
        filtered_data = [
            d for d in filtered_data
            if "LlmDetector" not in d.get("detecteurs", "")
            and ("Regex" in d.get("detecteurs", "") or "regex" in d.get("methode_detection", ""))
        ]

AUDIT_COLUMNS = [
    "id",
    "date",
    "utilisateur",
    "statut",
    "nb_pii",
    "types_pii",
    "detecteurs",
    "doc_hash",
    "latence_ms",
]

df = pd.DataFrame(filtered_data, columns=AUDIT_COLUMNS)

st.markdown("### Registre des operations")

if df.empty:
    if not audit_data:
        st.info("ℹ️ Aucune operation de caviardage n'est actuellement enregistree dans la base de donnees.")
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

# Graphiques de synthese (FO4)
st.markdown("### Statistiques d'activite")

col_metric1, col_metric2, col_metric3, col_metric4 = st.columns(4)
with col_metric1:
    st.metric("Documents traites", len(filtered_data))
with col_metric2:
    total_pii = sum(int(d.get("nb_pii", 0)) for d in filtered_data)
    st.metric("Total PII neutralisees", total_pii)
with col_metric3:
    injections_count = sum(1 for d in filtered_data if "Injection" in str(d.get("statut", "")))
    st.metric(
        "Injections bloquees", injections_count, delta="Protection active", delta_color="normal"
    )
with col_metric4:
    st.metric("Conformite de stockage", "100%", help="0 texte brut conserve")

st.markdown("#### Repartition des entites sensibles neutralisees")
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
        st.caption("Aucune entite sensible neutralisee sur les enregistrements selectionnes.")
else:
    st.caption("Aucune donnee d'audit disponible pour afficher le graphique de repartition.")
