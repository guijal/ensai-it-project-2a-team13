import streamlit as st

from utils.api_client import api_client
from utils.auth_guard import check_authentication, get_current_user, render_user_sidebar
from utils.log_init import get_page_logger

st.set_page_config(
    page_title="Anonymia - Configuration",
    layout="wide",
)

logger = get_page_logger("Configuration")
render_user_sidebar()

# Accessible aux utilisateurs connectes (ou aux admins pour les parametres critiques)
check_authentication(allowed_roles=["utilisateur", "superviseur", "administrateur"])

st.title("Configuration du fournisseur LLM")
st.markdown(
    "Pour garantir la confidentialité des traitements et l'absence de fuite de données vers des tiers, "
    "Anonymia fonctionne exclusivement avec des infrastructures souveraines : "
    "**Ollama en local** ou un **Cloud souverain** (l'utilisation de modèles publics tiers exploitant vos données est déconseillée)."
)

st.markdown("---")

current_user = get_current_user()
user_email = current_user.get("email", "votre compte")
user_role = current_user.get("role", "utilisateur")
is_admin = user_role == "administrateur"

# 1. Recuperation de la configuration active depuis le backend
backend_config = {}
installed_models = []
try:
    res = api_client.get("/api/v1/config/llm")
    if res.get("status_code") == 200 and isinstance(res.get("data"), dict):
        backend_config = res["data"]
        installed_models = backend_config.get("installed_models", [])
except Exception as exc:
    logger.debug(f"Impossible de récuperer la config backend : {exc}")

active_model = backend_config.get("model", st.session_state.get("llm_model", "qwen3.5:2b"))
active_url = backend_config.get(
    "base_url", st.session_state.get("llm_base_url", "http://localhost:11434")
)
active_timeout = int(backend_config.get("timeout", st.session_state.get("llm_timeout", 90)))
is_custom_cfg = backend_config.get("is_custom", False)

if is_admin:
    st.caption(
        "⚙️ **Mode Administrateur :** Vous configurez le modèle local souverain par défaut de l'organisation. "
        "Les réglages s'appliqueront à l'ensemble des collaborateurs utilisant le modèle local."
    )
elif is_custom_cfg:
    st.info(
        f"👤 **Configuration d'inférence personnelle active pour votre compte** (`{user_email}`). Les modifications effectuées ci-dessous s'appliqueront exclusivement à vos caviardages."
    )
else:
    st.caption(
        f"🌐 **Modèle souverain d'organisation actif pour `{user_email}`.** Vous utilisez l'infrastructure locale gérée par les administrateurs."
    )

col_prov, col_test = st.columns([3, 2])

with col_prov:
    st.subheader("1. Fournisseur du modèle de langage")

    is_sspcloud_backend = "sspcloud" in active_url.lower() or "onyxia" in active_url.lower()
    backend_provider = "Cloud souverain" if is_sspcloud_backend else "Ollama (local)"

    # Synchroniser le fournisseur actif avec celui renvoyé par le backend
    # si la session n'a pas encore été initialisée ou si l'URL backend a changé
    if (
        "last_backend_url" not in st.session_state
        or st.session_state.get("last_backend_url") != active_url
    ):
        st.session_state["llm_provider"] = backend_provider
        st.session_state["last_backend_url"] = active_url

    current_provider = st.session_state.get("llm_provider", backend_provider)
    provider_choice = st.radio(
        "Sélectionnez l'infrastructure d'inférence LLM :",
        ["Ollama (local)", "Cloud souverain"],
        index=0 if current_provider == "Ollama (local)" else 1,
        help="Ollama s'exécute sur votre machine. Le Cloud souverain utilise une infrastructure distante sécurisée.",
    )
    st.session_state["llm_provider"] = provider_choice

    default_ollama_url = (
        active_url.replace("localhost", "127.0.0.1")
        if "11434" in active_url
        else "http://127.0.0.1:11434"
    )
    raw_sys_model = (
        backend_config.get("system_model") or backend_config.get("model") or "qwen3.5:2b"
    )
    default_ollama_model = (
        "qwen3.5:2b"
        if ("sspcloud" in raw_sys_model.lower() or "mistral-7b" in raw_sys_model.lower())
        else raw_sys_model
    )

    if provider_choice == "Ollama (local)":
        if is_admin:
            st.info("Mode Local : L'inférence s'effectue sans aucune connexion sortante.")
            ollama_url = st.text_input(
                "URL d'écoute Ollama :",
                value=default_ollama_url,
                help="Adresse du serveur Ollama local (ex: http://127.0.0.1:11434).",
            )

            col_m_title, col_m_refresh = st.columns([3, 1])
            with col_m_title:
                st.markdown("**Choix ou saisie du modèle Ollama :**")
            with col_m_refresh:
                if st.button(
                    "🔄 Actualiser", help="Scanner immédiatement les modèles installés dans Ollama"
                ):
                    try:
                        refresh_res = api_client.get(
                            "/api/v1/config/llm", params={"base_url": ollama_url}
                        )
                        if refresh_res.get("status_code") == 200 and isinstance(
                            refresh_res.get("data"), dict
                        ):
                            st.session_state["refreshed_models"] = refresh_res["data"].get(
                                "installed_models", []
                            )
                            st.rerun()
                    except Exception as exc:
                        logger.debug(f"Erreur actualisation modèles : {exc}")

            # Scan immédiat si aucun modèle n'était encore détecté pour cette URL locale
            current_installed = st.session_state.get("refreshed_models", installed_models)
            if not current_installed:
                try:
                    probe_res = api_client.get(
                        "/api/v1/config/llm", params={"base_url": ollama_url}
                    )
                    if probe_res.get("status_code") == 200 and isinstance(
                        probe_res.get("data"), dict
                    ):
                        detected = probe_res["data"].get("installed_models", [])
                        if detected:
                            current_installed = detected
                            st.session_state["refreshed_models"] = detected
                except Exception as exc:
                    logger.debug(f"Impossible de scanner les modèles locaux : {exc}")

            # Liste de modeles suggeres + modeles reellement installes dans Ollama
            suggestions = ["qwen3.5:2b", "qwen2.5:latest", "llama3.2:latest", "mistral:latest"]
            all_options = []
            if current_installed:
                all_options.extend([f"📦 {m} (Installe)" for m in current_installed])
            for s in suggestions:
                if s not in current_installed:
                    all_options.append(f"⚡ {s}")
            all_options.append("✍️ Saisie libre d'un autre modèle...")

            def _clean_option(opt: str) -> str:
                """Strip display badges from a model option label."""
                return opt.replace("📦 ", "").replace(" (Installe)", "").replace("⚡ ", "")

            default_idx = 0
            for i, opt in enumerate(all_options):
                if _clean_option(opt) == active_model:
                    default_idx = i
                    break

            selected_opt = st.selectbox(
                "modèles détectés ou recommandés :",
                all_options,
                index=default_idx if all_options else None,
                help="Sélectionnez un modèle ou choisissez 'Saisie libre' pour saisir n'importe quel tag Ollama.",
            )

            if "Saisie libre" in selected_opt:
                target_model = st.text_input(
                    "Nom exact du modèle Ollama :",
                    value=active_model,
                    help="Exemple : qwen3.5:2b, qwen2.5:3b, llama3.2:1b, etc.",
                ).strip()
            else:
                target_model = _clean_option(selected_opt)
                # Champ de saisie pour ajustement fin ou confirmation
                target_model = st.text_input(
                    "Nom du modèle sélectionné :",
                    value=target_model,
                    help="Vous pouvez modifier ce nom directement pour cibler un autre tag.",
                ).strip()

            api_key_val = None
            target_url = ollama_url
        else:
            # Utilisateur et superviseur : affichage informatif et épuré uniquement
            st.info(
                "🏛️ **Modèle souverain de l'organisation (Local)**\n\n"
                "L'inférence s'exécute directement sur l'infrastructure interne sécurisée de votre organisation, "
                "sans aucune transmission de données vers des services tiers ou Internet.\n\n"
                "La configuration technique du serveur et les modèles installés sont gérés de manière centralisée par les administrateurs."
            )
            with st.container(border=True):
                st.markdown(f"**Modèle d'organisation assigné :** `{default_ollama_model}`")
                st.caption("Infrastructure : Serveur local sécurisé (Ollama)")

            target_url = default_ollama_url
            target_model = default_ollama_model
            api_key_val = None

    else:
        st.info("Mode Cloud souverain : Utilisation d'un service d'inférence distant sécurisé.")
        default_ssp_url = (
            active_url
            if ("sspcloud" in active_url.lower() or "onyxia" in active_url.lower())
            else "https://llm.lab.sspcloud.fr/api"
        )
        default_ssp_model = (
            active_model
            if ("sspcloud" in active_url.lower() or "onyxia" in active_url.lower())
            else "mistral-7b-instruct"
        )
        target_url = st.text_input(
            "URL de l'API :",
            value=default_ssp_url,
            key="sspcloud_url",
        )
        target_model = st.text_input(
            "modèle :",
            value=default_ssp_model,
            key="sspcloud_model",
        )
        has_existing_key = backend_config.get("has_api_key", False)
        masked_key = backend_config.get("api_key_masked", "")
        key_help = (
            f"Clé déjà enregistrée ({masked_key}). Laissez vide pour la conserver, ou saisissez-en une nouvelle."
            if has_existing_key
            else "Clè d'API générée dans Paramètres > Compte sur llm.lab.sspcloud.fr"
        )

        api_key_val = st.text_input(
            "Cle d'API (LLM_API_KEY) :",
            type="password",
            value=st.session_state.get("llm_api_key", ""),
            placeholder=f"Clé active : {masked_key}" if has_existing_key else "",
            help=key_help,
        )

    st.markdown("---")
    st.subheader("2. Paramètres d'exécution")
    timeout_val = st.slider(
        "Timeout maximal par document (secondes) :",
        min_value=5,
        max_value=180,
        value=min(max(active_timeout, 5), 180),
        help="Au-delà de cette durée, le traitement bascule automatiquement sur les Regex seules (1.0 à 180.0s).",
    )

    col_btn_save, col_btn_reset = st.columns([2, 1])
    with col_btn_save:
        save_btn = st.button(
            "Enregistrer pour mon profil", type="primary", use_container_width=True
        )
    with col_btn_reset:
        reset_btn = st.button(
            "Réinitialiser",
            help="Rétablit la configuration système par défaut",
            use_container_width=True,
        )

    if reset_btn:
        with st.spinner("Rétablissement des réglages par défaut du système..."):
            res_del = api_client.delete("/api/v1/config/llm")
            if res_del.get("status_code") == 200:
                st.session_state.pop("refreshed_models", None)
                st.session_state.pop("last_backend_url", None)
                st.session_state.pop("llm_provider", None)
                st.session_state.pop("llm_model", None)
                st.session_state.pop("llm_base_url", None)
                st.success("Configuration réinitialisée au défaut système avec succès !")
                st.rerun()
            else:
                st.error(f"Échec de la réinitialisation : {res_del.get('data')}")

    if save_btn:
        with st.spinner("Enregistrement de la configuration dans le backend..."):
            if not is_admin and provider_choice == "Ollama (local)":
                save_res = api_client.delete("/api/v1/config/llm")
            else:
                payload = {
                    "provider": provider_choice,
                    "base_url": target_url,
                    "model": target_model,
                    "timeout": float(timeout_val),
                    "api_key": api_key_val,
                    "is_global": is_admin,
                }
                save_res = api_client.post("/api/v1/config/llm", json=payload)

            if save_res.get("status_code") == 200:
                st.session_state["llm_model"] = target_model
                st.session_state["llm_base_url"] = target_url
                st.session_state["llm_timeout"] = timeout_val
                st.session_state["llm_provider"] = provider_choice
                st.session_state["last_backend_url"] = target_url
                st.success(
                    f"Configuration enregistree avec succes ! modèle actif : `{target_model}`"
                )

                # Verification si le modele est installe localement
                data = save_res.get("data", {})
                is_avail = data.get("is_available", False)
                if not is_avail and provider_choice == "Ollama (local)":
                    if is_admin:
                        st.warning(
                            f"Le modèle `{target_model}` n'est pas encore telecharge dans votre Ollama local.\n\n"
                            f"Pour le récuperer, ouvrez votre terminal et executez :\n\n"
                            f"```powershell\nollama pull {target_model}\n```"
                        )
                    else:
                        st.warning(
                            f"Le modèle `{target_model}` n'est pas encore opérationnel sur le serveur d'organisation. "
                            "Contactez votre administrateur si le problème persiste."
                        )
                elif is_avail:
                    st.info(f"Le modèle `{target_model}` est pret et operationnel.")
            else:
                err_msg = save_res.get("data", "Erreur lors de la mise a jour")
                st.error(f"Echec de la mise a jour : {err_msg}")

with col_test:
    st.subheader("3. Test de connectivité")

    with st.container(border=True):
        st.write(f"**Fournisseur configuré :** `{provider_choice}`")
        st.write(f"**Modèle cible :** `{target_model}`")
        if is_admin or provider_choice != "Ollama (local)":
            st.write(f"**URL d'acces :** `{target_url}`")
        else:
            st.write("**Hébergement :** `Infrastructure locale de l'organisation`")
        st.write(f"**Timeout maximal :** `{timeout_val}s`")

        if st.button("Tester la connectivité LLM", use_container_width=True):
            with st.spinner("Test réel du service d'inférence LLM en cours..."):
                test_res = api_client.post(
                    "/api/v1/config/llm/test",
                    timeout=max(60.0, float(timeout_val) + 15.0),
                )
                if test_res.get("status_code") == 200:
                    data = test_res.get("data", {})
                    success = data.get("success", False)
                    lat = data.get("latency_ms", 0)
                    msg = data.get("message", "")

                    if success:
                        st.success(f"**modèle en ligne et operationnel** (`{lat} ms`)")
                        st.write(f"- Réponse : `{msg}`")
                        st.write("- Mode dégradé : `Inactif (Service nominal)`")
                    else:
                        st.warning(f"**Modèle non joignable ou non installé** (`{lat} ms`)")
                        st.write(f"- Diagnostic : {msg}")
                        st.write("- Mode dégradé : `Actif (Repli automatique sur Regex)`")
                else:
                    st.error("Impossible de joindre l'API backend pour tester le LLM.")

st.markdown("---")
with st.expander("Rappel sur les critères de souveraineté et d'évaluation"):
    st.markdown(
        """
        - **Zéro fuite :** Aucune API commerciale tierce (OpenAI, Anthropic, etc.) n'est sollicitée.
        - **Mode dégradé résilient :** Si le service LLM est indisponible ou dépasse le delai imparti,
          le moteur bascule instantanement sur le détecteur par expressions régulières sans planter.
        - **Modèles souverains recommandés :** `qwen3.5:2b`, `qwen2.5:latest`, `llama3.2:latest`, `mistral:latest`.
        """
    )
