import logging

import streamlit as st


def is_authenticated() -> bool:
    """Returns True if the current user has an active session token."""
    return bool(st.session_state.get("access_token"))


def get_current_user() -> dict:
    """Returns the current user details stored in session state."""
    return st.session_state.get(
        "current_user",
        {
            "user_id": None,
            "email": "visiteur@anonymia.local",
            "role": "visiteur",
            "prenom": "Visiteur",
            "nom": "",
        },
    )


def logout():
    """Clears user session, revokes token on backend and logs out (ER3-2)."""
    token = st.session_state.get("access_token")
    if token:
        try:
            from utils.api_client import api_client
            api_client.post("/auth/logout")
        except Exception as exc:
            logging.warning("Échec notification déconnexion distante : %s", exc)
    for key in ["access_token", "current_user", "user_role"]:
        st.session_state.pop(key, None)
    logging.info("User logged out")
    st.toast("Vous avez ete deconnecte avec succes.")
    st.rerun()


def check_authentication(allowed_roles: list[str] | None = None) -> bool:
    """Checks if the user is authenticated and possesses the required role.

    Args:
        allowed_roles: Optional list of authorized roles (e.g. ['superviseur', 'administrateur']).

    Returns:
        bool: True if authorized, False otherwise.
    """
    if not is_authenticated():
        logging.info("Access denied: user is not authenticated")
        st.error("Vous devez etre connecte pour acceder a cette page.")
        if st.button("Aller a la page de connexion"):
            st.switch_page("pages/1_Authentification.py")
        st.stop()
        return False

    current_role = st.session_state.get("user_role", "utilisateur")
    if allowed_roles and current_role not in allowed_roles:
        logging.warning(
            f"Access forbidden: role '{current_role}' not in allowed roles {allowed_roles}"
        )
        st.error(
            f"Acces restreint. Cette page est reservee aux profils suivants : "
            f"{', '.join(allowed_roles)}. Votre role actuel : **{current_role}**."
        )
        st.stop()
        return False

    return True


def inject_custom_css():
    """Injecte de légers ajustements CSS (les couleurs et polices étant gérées par config.toml)."""
    custom_css = """
    <style>
    div[data-testid="stAlert"] {
        border-radius: 6px;
    }
    </style>
    """
    st.markdown(custom_css, unsafe_allow_html=True)


def render_user_sidebar():
    """Renders user status and quick actions in the Streamlit sidebar."""
    inject_custom_css()
    with st.sidebar:
        st.markdown("---")
        if is_authenticated():
            user = get_current_user()
            role = user.get("role", "utilisateur")
            role_labels = {
                "administrateur": "Administrateur",
                "superviseur": "Superviseur",
                "utilisateur": "Utilisateur",
            }
            badge = role_labels.get(role, role)

            st.write("**Connecte en tant que :**")
            st.write(f"{user.get('prenom', '')} {user.get('nom', '')}".strip() or user.get("email"))
            st.caption(f"Role : `{badge}`")

            if st.button("Se deconnecter", key="sidebar_logout_btn", use_container_width=True):
                logout()
        else:
            st.caption("Statut : **Visiteur non connecte**")
            if st.button(
                "Se connecter / S'inscrire",
                key="sidebar_login_btn",
                use_container_width=True,
            ):
                st.switch_page("pages/1_Authentification.py")
