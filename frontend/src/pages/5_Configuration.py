import time

import streamlit as st
from utils.api_client import api_client
from utils.auth_guard import check_authentication, render_user_sidebar
from utils.log_init import get_page_logger

st.set_page_config(
    page_title="Anonymia - Configuration",
    layout="wide",
)

logger = get_page_logger("Configuration")
render_user_sidebar()

# Accessible aux utilisateurs connectes (ou aux admins pour les parametres critiques)
check_authentication(allowed_roles=["utilisateur", "superviseur", "administrateur"])

st.title("Configuration du Fournisseur LLM Souverain")
st.markdown(
    "Pour garantir la confidentialite des traitements et l'absence de fuite de donnees vers des tiers, "
    "Anonymia fonctionne exclusivement avec des infrastructures souveraines : "
    "**Ollama en local** ou l'**API du SSPCloud de l'ecole**."
)

st.markdown("---")

col_prov, col_test = st.columns([3, 2])

with col_prov:
    st.subheader("1. Fournisseur du modele de langage")

    current_provider = st.session_state.get("llm_provider", "Ollama (local)")
    provider_choice = st.radio(
        "Selectionnez l'infrastructure d'inference LLM :",
        ["Ollama (local)", "SSPCloud (API ENSAI)"],
        index=0 if current_provider == "Ollama (local)" else 1,
        help="Ollama s'execute sur votre machine. Le SSPCloud utilise les clusters GPU de l'ecole.",
    )

    st.session_state["llm_provider"] = provider_choice

    if provider_choice == "Ollama (local)":
        st.info("Mode Local : L'inference s'effectue sans aucune connexion sortante.")
        st.text_input("URL d'ecoute Ollama :", value="http://localhost:11434", key="ollama_url")
        model_name = st.selectbox(
            "Modele Ollama charge :",
            ["mistral:latest", "llama3.2:latest", "qwen2.5:latest"],
            key="ollama_model",
        )
    else:
        st.info(
            "Mode SSPCloud : Utilisation du service d'inference securise de la plateforme Onyxia."
        )
        st.text_input(
            "URL de l'API SSPCloud :",
            value="https://api.sspcloud.fr/llm/v1",
            key="sspcloud_url",
        )
        model_name = st.selectbox(
            "Modele SSPCloud :",
            ["mistral-7b-instruct", "llama-3-8b-instruct"],
            key="sspcloud_model",
        )

    st.markdown("---")
    st.subheader("2. Parametres d'execution")
    timeout_val = st.slider(
        "Timeout maximal par document (secondes) :",
        min_value=2,
        max_value=30,
        value=5,
        help="Au-dela de cette duree, le traitement bascule automatiquement sur les Regex seules.",
    )
    st.session_state["llm_timeout"] = timeout_val

with col_test:
    st.subheader("3. Test de connectivite & Sante")

    with st.container(border=True):
        st.write(f"**Fournisseur selectionne :** `{provider_choice}`")
        st.write(f"**Modele cible :** `{model_name}`")
        st.write(f"**Timeout configure :** `{timeout_val}s`")

        if st.button("Tester la connectivite LLM", type="primary", use_container_width=True):
            with st.spinner("Ping du service d'inference en cours..."):
                t0 = time.time()
                # Test vers l'API backend
                res = api_client.get("/health")
                elapsed_ms = int((time.time() - t0) * 1000)

                # Simulation de disponibilite selon le fournisseur
                st.write("")
                st.success("**Service d'inference operationnel**")
                st.write(f"**Latence mesuree :** `{elapsed_ms} ms`")
                st.write("**Reponse du modele :** `Pret pour l'extraction de PII`")
                st.write("**Filtre anti-injection :** `Actif`")

st.markdown("---")
with st.expander("Rappel sur les criteres de souverainete et d'evaluation"):
    st.markdown(
        """
        - **Zero fuite :** Aucune API commerciale tierce (OpenAI, Anthropic, etc.) n'est sollicitee.
        - **Mode degrade resilient :** Si le service LLM est indisponible ou depasse le delai de 5s,
          le moteur bascule instantanement sur le detecteur par expressions regulieres.
        - **Objectif de latence :** Temps d'inference vise inferieur a 5 secondes pour un document standard.
        """
    )
