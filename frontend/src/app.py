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
st.subheader("Plateforme de caviardage de données personnelles")

st.markdown(
    """
    **Anonymia** automatise la détection et le caviardage des données à caractère personnel (PII)
    présentes dans les documents administratifs et techniques, en garantissant la souveraineté des traitements
    et la protection contre les tentatives de manipulation de prompt.
    """
)

st.markdown("---")

# Statut des services
col_status1, col_status2, col_status3 = st.columns(3)

with col_status1:
    health_res = api_client.get("/health")
    backend_ok = health_res.get("status_code") == 200
    if backend_ok:
        st.success("**API Backend** : Connectée (`/health` OK)")
    else:
        st.error(f"**API Backend** : Non disponible ({health_res.get('data')})")

with col_status2:
    if is_authenticated():
        user = get_current_user()
        st.info(f"**Session active** : {user.get('email')} (`{user.get('role')}`)")
    else:
        st.warning("**Session** : Visiteur non connecté")

with col_status3:
    try:
        llm_cfg = api_client.get("/api/v1/config/llm")
        if llm_cfg.get("status_code") == 200 and isinstance(llm_cfg.get("data"), dict):
            cfg_data = llm_cfg["data"]
            b_url = cfg_data.get("base_url", "")
            is_ssp = "sspcloud" in b_url.lower() or "onyxia" in b_url.lower()
            provider = "Cloud souverain" if is_ssp else "Ollama (local)"
            st.session_state["llm_provider"] = provider
            st.session_state["llm_base_url"] = b_url
            st.session_state["llm_model"] = cfg_data.get("model", "")
        else:
            provider = st.session_state.get("llm_provider", "Ollama (local)")
    except Exception:
        provider = st.session_state.get("llm_provider", "Ollama (local)")

    st.info(f"**Moteur LLM** : {provider}")

# Alerte proactive si la plateforme n'est pas encore initialisée
if not is_authenticated():
    try:
        setup_check = api_client.get("/api/v1/setup/status")
        if setup_check.get("status_code") == 200 and isinstance(setup_check.get("data"), dict):
            if setup_check["data"].get("is_initialized") is False:
                st.warning(
                    "⚙️ **Premier démarrage détecté** : Aucun compte administrateur n'a encore été configuré sur cette instance. "
                    "Veuillez initialiser la plateforme en définissant le compte administrateur principal."
                )
                if st.button("Lancer l'assistant d'initialisation (Setup Wizard)", type="primary"):
                    st.switch_page("pages/1_Authentification.py")
    except Exception as exc:
        logger.debug("Vérification statut setup impossible : %s", exc)

st.markdown("### Accès rapide aux fonctionnalités")

col1, col2 = st.columns(2)

with col1:
    with st.container(border=True):
        st.markdown("#### Caviardage de documents")
        st.write(
            "Soumettez un texte ou importez un fichier `.txt` pour détecter les PII et générer une "
            "version anonymisée par balises (`[NOM_1]`) ou pseudonymes cohérents."
        )
        if st.button("Lancer un caviardage", type="primary", use_container_width=True):
            st.switch_page("pages/2_Caviardage.py")

with col2:
    with st.container(border=True):
        st.markdown("#### Historique & Tracabilité (Audit)")
        st.write(
            "Consultez les métadonnées des documents traités (empreintes SHA-256, volumétrie, "
            "détecteurs utilisés). Vos PII et le texte brut ne sont pas stocké."
        )
        if st.button("Consulter l'historique d'audit", use_container_width=True):
            st.switch_page("pages/3_Historique_Audit.py")

col3, col4 = st.columns(2)

with col3:
    with st.container(border=True):
        st.markdown("#### Configuration du LLM")
        st.write(
            "Sélectionnez le fournisseur de modèle souverain (Ollama local ou Cloud souverain), "
            "testez la connectivité et configurez les délais de traitement."
        )
        if st.button("Configurer le modele", use_container_width=True):
            st.switch_page("pages/5_Configuration.py")

with col4:
    with st.container(border=True):
        st.markdown("#### Administration des comptes")
        st.write(
            "Gérez les utilisateurs de l'organisation, les rôles (utilisateur, superviseur, administrateur) "
            "et explorez les tables de la base de données."
        )
        if st.button("Panneau d'administration", use_container_width=True):
            st.switch_page("pages/4_Administration.py")

st.markdown("---")
with st.expander("🚀 Guide de prise en main & Premier démarrage", expanded=False):
    st.markdown(
        """
        ### 1. Initialisation & Attribution des rôles
        - **Premier lancement :** L'assistant d'initialisation sécurisé (*Setup Wizard*) permet à l'administrateur de définir son compte maître dès le premier démarrage.
        - **Délégation des accès :** Une fois connecté, l'administrateur peut créer des comptes **Superviseurs** (DPO) depuis le panneau *Administration*. Les collaborateurs peuvent également créer leur propre compte utilisateur en toute autonomie.

        ### 2. Configuration du Modèle de Langage Souverain
        - Rendez-vous sur la page **Configuration** pour relier l'application à **Ollama en local** (`qwen2.5:3b`, etc.) ou à une infrastructure **Cloud souveraine** (Onyxia / SSPCloud).
        - Testez la connectivité en 1 clic grâce au bouton de test intégré.

        ### 3. Caviardage & Traçabilité (Audit)
        - Rendez-vous sur **Caviardage** pour soumettre un texte ou importer un fichier `.txt`.
        - Choisissez votre méthode de détection (Hybride, Règles, Modèle de langage) et votre stratégie (Masquage par balises ou Pseudonymisation réaliste).
        - Consultez l'empreinte cryptographique SHA-256 et les métadonnées dans l'**Historique d'audit** (sans aucun stockage du texte source ni des données personnelles).
        """
    )

with st.expander("🛡️ Architecture de sécurité & Protection des données", expanded=False):
    st.markdown(
        """
        - **Isolation du prompt** : Confinement hermétique des textes analysés pour empêcher l'exécution d'instructions arbitraires.
        - **Filtrage préventif anti-injection** : Détection syntaxique immédiate des signatures de manipulation (Prompt Injection).
        - **Arbitrage de sécurité par Juge IA** : Évaluation indépendante en tâche de fond pour qualifier la dangerosité du contenu.
        - **Contrôle de conformité des sorties** : Validation stricte des index textuels et de la structure des réponses.
        """
    )
