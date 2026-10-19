import hashlib

import streamlit as st

from utils.api_client import api_client
from utils.auth_guard import get_current_user, is_authenticated, logout, render_user_sidebar
from utils.log_init import get_page_logger

st.set_page_config(
    page_title="Anonymia - Authentification",
    layout="centered",
)

logger = get_page_logger("Authentification")
render_user_sidebar()

st.title("Espace Authentification")

if is_authenticated():
    current_user = get_current_user()
    st.success(f"Vous etes actuellement connecte en tant que **{current_user.get('email')}**.")

    col1, col2 = st.columns(2)
    with col1:
        st.write(
            f"**Nom complet :** {current_user.get('prenom', '')} {current_user.get('nom', '')}"
        )
        st.write(f"**Role :** `{current_user.get('role')}`")
    with col2:
        st.write(f"**Organisation :** {current_user.get('organisation', 'ENSAI')}")
        st.write(f"**Identifiant :** `{current_user.get('user_id')}`")

    st.markdown("---")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Aller au caviardage", type="primary", use_container_width=True):
            st.switch_page("pages/2_Caviardage.py")
    with c2:
        if st.button("Se deconnecter", use_container_width=True):
            logout()
    st.stop()

tab_login, tab_register, tab_demo = st.tabs(
    ["Connexion", "Creation de compte", "Comptes de test (Demo)"]
)

with tab_login:
    st.subheader("Connexion a Anonymia")
    with st.form("login_form"):
        email = st.text_input("Adresse e-mail", placeholder="utilisateur@ensai.fr")
        password = st.text_input("Mot de passe", type="password")
        submitted = st.form_submit_button("Se connecter", type="primary", use_container_width=True)

        if submitted:
            if not email or not password:
                st.error("Veuillez renseigner votre email et votre mot de passe.")
            else:
                logger.info(f"Login attempt for: {email}")
                response = api_client.post(
                    "/auth/login",
                    json={"email": email, "password": password},
                )

                if response.get("status_code") == 200:
                    data = response.get("data", {})
                    st.session_state["access_token"] = data.get("access_token", "token_mock")
                    st.session_state["user_role"] = data.get("role", "utilisateur")
                    st.session_state["current_user"] = {
                        "user_id": data.get("user_id", 1),
                        "email": email,
                        "role": data.get("role", "utilisateur"),
                        "prenom": data.get("prenom", "Utilisateur"),
                        "nom": data.get("nom", "Anonymia"),
                        "organisation": data.get("organisation", "ENSAI"),
                    }
                    st.success("Connexion reussie !")
                    st.rerun()
                elif response.get("status_code") == 401:
                    st.error("Identifiants incorrects ou compte inactif.")
                else:
                    st.warning(
                        "L'API backend n'a pas pu valider la session (code : "
                        f"{response.get('status_code')}). Vous pouvez utiliser l'onglet "
                        "'Comptes de test (Demo)' pour simuler les differents profils."
                    )

with tab_register:
    st.subheader("Creer un compte")
    with st.form("register_form"):
        col_r1, col_r2 = st.columns(2)
        with col_r1:
            reg_prenom = st.text_input("Prenom", placeholder="Jean")
            reg_nom = st.text_input("Nom", placeholder="Dupont")
        with col_r2:
            reg_email = st.text_input(
                "Adresse e-mail professionnelle", placeholder="jean.dupont@ensai.fr"
            )
            reg_org = st.text_input("Organisation / Administration", placeholder="ENSAI")

        reg_pass = st.text_input("Mot de passe", type="password")
        reg_pass_confirm = st.text_input("Confirmer le mot de passe", type="password")

        reg_submitted = st.form_submit_button("S'inscrire", use_container_width=True)

        if reg_submitted:
            if not reg_email or not reg_pass:
                st.error("L'adresse email et le mot de passe sont obligatoires.")
            elif reg_pass != reg_pass_confirm:
                st.error("Les deux mots de passe ne correspondent pas.")
            else:
                logger.info(f"Registration attempt for: {reg_email}")
                hashed = hashlib.sha256(reg_pass.encode("utf-8")).hexdigest()
                payload = {
                    "prenom": reg_prenom,
                    "nom": reg_nom,
                    "email": reg_email,
                    "organisation": reg_org,
                    "mdp_hash": hashed,
                    "role": "utilisateur",
                }
                res = api_client.post("/auth/register", json=payload)
                if res.get("status_code") in [200, 201]:
                    st.success("Compte cree avec succes ! Vous pouvez maintenant vous connecter.")
                else:
                    st.info(
                        f"Creation soumise (Reponse API : {res.get('status_code')}). "
                        "Connectez-vous des validation de votre compte."
                    )

with tab_demo:
    st.subheader("Test rapide des roles (Developpement)")
    st.caption(
        "Ce selecteur permet de basculer instantanement de role pour tester "
        "les permissions et l'affichage des differentes interfaces."
    )
    col_demo1, col_demo2, col_demo3 = st.columns(3)

    with col_demo1:
        if st.button("Mode Utilisateur", use_container_width=True):
            st.session_state["access_token"] = "mock_token_user"
            st.session_state["user_role"] = "utilisateur"
            st.session_state["current_user"] = {
                "user_id": 101,
                "email": "agent.redaction@ensai.fr",
                "role": "utilisateur",
                "prenom": "Camille",
                "nom": "Martin",
                "organisation": "ENSAI Admin",
            }
            st.rerun()

    with col_demo2:
        if st.button("Mode Superviseur", use_container_width=True):
            st.session_state["access_token"] = "mock_token_superviseur"
            st.session_state["user_role"] = "superviseur"
            st.session_state["current_user"] = {
                "user_id": 102,
                "email": "superviseur.dpo@ensai.fr",
                "role": "superviseur",
                "prenom": "Alexandre",
                "nom": "Durand",
                "organisation": "Direction DPO",
            }
            st.rerun()

    with col_demo3:
        if st.button("Mode Administrateur", use_container_width=True):
            st.session_state["access_token"] = "mock_token_admin"
            st.session_state["user_role"] = "administrateur"
            st.session_state["current_user"] = {
                "user_id": 1,
                "email": "admin@anonymia.ensai.fr",
                "role": "administrateur",
                "prenom": "Admin",
                "nom": "Principal",
                "organisation": "DSI ENSAI",
            }
            st.rerun()
