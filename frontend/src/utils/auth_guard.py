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
    """Clears user session and logs out."""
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
    """Injecte un style CSS haute visibilite pour garantir une lisibilite parfaite (WCAG AAA)
    notamment pour eviter les polices vertes illisibles sur fond noir/sombre.
    """
    custom_css = """
    <style>
    /* Lisibilite et contraste des alertes de succes (st.success) */
    div[data-testid="stAlert"] {
        border-radius: 8px !important;
    }

    div[data-testid="stAlert"]:has([data-testid="stNotificationContentSuccess"]),
    .stSuccess {
        background-color: #064e3b !important;
        border: 1px solid #34d399 !important;
    }

    div[data-testid="stAlert"] [data-testid="stNotificationContentSuccess"],
    div[data-testid="stAlert"] [data-testid="stNotificationContentSuccess"] p,
    div[data-testid="stAlert"] [data-testid="stNotificationContentSuccess"] span,
    div[data-testid="stAlert"] [data-testid="stNotificationContentSuccess"] strong {
        color: #f0fdf4 !important;
        font-weight: 500 !important;
    }

    div[data-testid="stAlert"] [data-testid="stNotificationContentSuccess"] code {
        background-color: #047857 !important;
        color: #ffffff !important;
        font-weight: 600 !important;
        padding: 2px 6px !important;
        border-radius: 4px !important;
    }

    /* Mode clair : contraste optimal vert fonce sur fond menthe douce */
    @media (prefers-color-scheme: light) {
        div[data-testid="stAlert"]:has([data-testid="stNotificationContentSuccess"]),
        .stSuccess {
            background-color: #ecfdf5 !important;
            border: 1px solid #10b981 !important;
        }
        div[data-testid="stAlert"] [data-testid="stNotificationContentSuccess"],
        div[data-testid="stAlert"] [data-testid="stNotificationContentSuccess"] p,
        div[data-testid="stAlert"] [data-testid="stNotificationContentSuccess"] span,
        div[data-testid="stAlert"] [data-testid="stNotificationContentSuccess"] strong {
            color: #064e3b !important;
        }
        div[data-testid="stAlert"] [data-testid="stNotificationContentSuccess"] code {
            background-color: #d1fae5 !important;
            color: #065f46 !important;
        }
    }

    /* Blocs de code et commandes terminal : texte clair et net */
    div[data-testid="stCodeBlock"] pre,
    div[data-testid="stCode"] pre,
    pre code {
        background-color: #0f172a !important;
        color: #f8fafc !important;
        font-family: 'Consolas', 'Courier New', monospace !important;
    }

    /* Remplacement des tokens syntaxiques vert fonce par un vert menthe lumineux et lisible */
    .token.string, .token.keyword, .token.function, .token.builtin, .token.attr-value {
        color: #4ade80 !important;
    }

    /* Metriques Streamlit */
    div[data-testid="stMetricDelta"] svg {
        fill: #10b981 !important;
    }
    div[data-testid="stMetricDelta"] div {
        color: #10b981 !important;
        font-weight: 600 !important;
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
