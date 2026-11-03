import streamlit as st

from utils.api_client import api_client
from utils.auth_guard import get_current_user, is_authenticated, render_user_sidebar
from utils.env_variables import display_values, load_environment_variables
from utils.log_init import get_page_logger, initialize_logs

# Configuration generale de la page
st.set_page_config(
    page_title="Anonymia - Accueil",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Initialisation des journaux et des variables d'environnement
if "logs_initialized" not in st.session_state:
    initialize_logs("Anonymia App")
    load_environment_variables()
    display_values(include_prefix="BACKEND")
    st.session_state["logs_initialized"] = True

logger = get_page_logger("Accueil")

# Barre laterale avec statut utilisateur
render_user_sidebar()

# En-tete principal
st.title("Anonymia")
st.subheader("Plateforme souveraine d'anonymisation et de caviardage de donnees personnelles")

st.markdown(
    """
    **Anonymia** automatise la detection et la neutralisation des donnees a caractere personnel (PII)
    presentes dans les documents administratifs textuels, en garantissant la souverainete des traitements
    et la protection contre les injections de prompt.
    """
)

st.markdown("---")

# Statut des services
col_status1, col_status2, col_status3 = st.columns(3)

with col_status1:
    health_res = api_client.get("/health")
    backend_ok = health_res.get("status_code") == 200
    if backend_ok:
        st.success("**API Backend** : Connectee (`/health` OK)")
    else:
        st.error(f"**API Backend** : Non disponible ({health_res.get('data')})")

with col_status2:
    if is_authenticated():
        user = get_current_user()
        st.info(f"**Session active** : {user.get('email')} (`{user.get('role')}`)")
    else:
        st.warning("**Session** : Visiteur non connecte")

with col_status3:
    try:
        llm_cfg = api_client.get("/api/v1/config/llm")
        if llm_cfg.get("status_code") == 200 and isinstance(llm_cfg.get("data"), dict):
            cfg_data = llm_cfg["data"]
            b_url = cfg_data.get("base_url", "")
            is_ssp = "sspcloud" in b_url.lower() or "onyxia" in b_url.lower()
            provider = "SSPCloud (API ENSAI)" if is_ssp else "Ollama (local)"
            st.session_state["llm_provider"] = provider
            st.session_state["llm_base_url"] = b_url
            st.session_state["llm_model"] = cfg_data.get("model", "")
        else:
            provider = st.session_state.get("llm_provider", "Ollama (local)")
    except Exception:
        provider = st.session_state.get("llm_provider", "Ollama (local)")

    st.info(f"**Moteur LLM** : {provider}")

st.markdown("### Acces rapide aux fonctionnalites")

col1, col2 = st.columns(2)

with col1:
    with st.container(border=True):
        st.markdown("#### Caviardage de documents")
        st.write(
            "Soumettez un texte ou importez un fichier `.txt` pour detecter les PII et generer une "
            "version anonymisee par balises (`[NOM_1]`) ou pseudonymes coherents."
        )
        if st.button("Lancer un caviardage", type="primary", use_container_width=True):
            st.switch_page("pages/2_Caviardage.py")

with col2:
    with st.container(border=True):
        st.markdown("#### Historique & Tracabilite (Audit)")
        st.write(
            "Consultez les metadonnees des documents traites (empreintes SHA-256, volumetrie, "
            "detecteurs utilises) sans aucun stockage de texte brut ni de PII."
        )
        if st.button("Consulter l'historique d'audit", use_container_width=True):
            st.switch_page("pages/3_Historique_Audit.py")

col3, col4 = st.columns(2)

with col3:
    with st.container(border=True):
        st.markdown("#### Configuration du LLM")
        st.write(
            "Selectionnez le fournisseur de modele souverain (Ollama local ou API SSPCloud), "
            "testez la connectivite et configurez les timeouts de traitement."
        )
        if st.button("Configurer le modele", use_container_width=True):
            st.switch_page("pages/5_Configuration.py")

with col4:
    with st.container(border=True):
        st.markdown("#### Administration des comptes")
        st.write(
            "Gerez les utilisateurs de l'organisation, les roles (utilisateur, superviseur, administrateur) "
            "et explorez les tables de la base de donnees."
        )
        if st.button("Panneau d'administration", use_container_width=True):
            st.switch_page("pages/4_Administration.py")

st.markdown("---")
with st.expander("A propos du dispositif de securite en 3 couches"):
    st.markdown(
        """
        - **Couche 1 : Durcissement du prompt** : Consignes strictes au LLM pour traiter les donnees du document comme non fiables.
        - **Couche 2 : Injection Filter** : Pre-filtrage automatise des documents pour bloquer les tentatives connues d'injection de prompt.
        - **Couche 3 : Output Verifier** : Controle structurel de la conformite du format JSON et des index textuels.
        """
    )
