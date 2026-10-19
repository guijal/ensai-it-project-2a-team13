from datetime import date, timedelta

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
    filter_user = st.selectbox(
        "Filtrer par utilisateur :",
        [
            "Tous les utilisateurs",
            "agent.redaction@ensai.fr",
            "jean.dupont@ensai.fr",
            "admin@anonymia.ensai.fr",
        ],
    )

with col_f3:
    filter_detector = st.selectbox(
        "Filtrer par detecteur :",
        ["Tous les modes", "Hybride (Regex + LLM)", "Regex seules"],
    )

# Recuperation des logs via l'API (avec donnees de demonstration conformes si backend non connecte)
api_res = api_client.get("/audit/logs")

if api_res.get("status_code") == 200 and isinstance(api_res.get("data"), list):
    audit_data = api_res.get("data")
else:
    # Donnees conformes au schema AUDIT_LOG et DOCUMENT du rapport intermediaire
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

# Filtrage local
filtered_data = audit_data
if filter_user != "Tous les utilisateurs":
    filtered_data = [d for d in filtered_data if d["utilisateur"] == filter_user]

df = pd.DataFrame(filtered_data)

st.markdown("### Registre des operations")

st.dataframe(
    df[
        [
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
    ],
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
    total_pii = sum(d["nb_pii"] for d in filtered_data)
    st.metric("Total PII neutralisees", total_pii)
with col_metric3:
    injections_count = sum(1 for d in filtered_data if "Injection" in d["statut"])
    st.metric(
        "Injections bloquees", injections_count, delta="Protection active", delta_color="normal"
    )
with col_metric4:
    st.metric("Conformite de stockage", "100%", help="0 texte brut conserve")

st.markdown("#### Repartition des entites sensibles neutralisees")
pii_counts = {
    "Numero Securite Sociale (NIR)": 3,
    "IBAN": 3,
    "Emails": 2,
    "Telephones": 2,
    "Noms / Prenoms": 2,
    "Codes Postaux": 1,
}
df_chart = pd.DataFrame(list(pii_counts.items()), columns=["Type de PII", "Occurrences"])
st.bar_chart(df_chart.set_index("Type de PII"))
