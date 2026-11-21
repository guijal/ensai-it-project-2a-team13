import os
import re

import streamlit as st

from utils.api_client import api_client
from utils.auth_guard import get_current_user, is_authenticated, logout, render_user_sidebar
from utils.log_init import get_page_logger

# Variable d'environnement pour activer ou masquer le mode démonstration
# DEMO_MODE désactivé par défaut en environnement standard (ER3-1)
DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() in ("true", "1", "yes")

# Profils de test préconfigurés pour environnement de développement
DEMO_ACCOUNTS = {
    "utilisateur": {
        "label": "Mode Utilisateur",
        "email": "agent.redaction@ensai.fr",
        "mdp": "Anonymia!Agent2026#Secure",
        "role": "utilisateur",
        "description": "Agent de rédaction (Anonymisation standard)",
    },
    "superviseur": {
        "label": "Mode Superviseur",
        "email": "superviseur.dpo@ensai.fr",
        "mdp": "Anonymia!Super2026#Secure",
        "role": "superviseur",
        "description": "DPO / Superviseur (Accès aux audits globaux)",
    },
    "administrateur": {
        "label": "Mode Administrateur",
        "email": "admin@anonymia.ensai.fr",
        "mdp": "Anonymia!Admin2026#Secure",
        "role": "administrateur",
        "description": "Administrateur technique (DAO et habilitations)",
    },
}

st.set_page_config(
    page_title="Anonymia - Authentification",
    layout="centered",
)

logger = get_page_logger("Authentification")
render_user_sidebar()

st.title("Espace Authentification")

if is_authenticated():
    current_user = get_current_user()
    st.success(f"Vous êtes actuellement connecté en tant que **{current_user.get('email')}**.")

    col1, col2 = st.columns(2)
    with col1:
        st.write(
            f"**Nom complet :** {current_user.get('prenom', '')} {current_user.get('nom', '')}"
        )
        st.write(f"**Rôle :** `{current_user.get('role')}`")
    with col2:
        st.write(f"**Organisation :** {current_user.get('organisation', 'ENSAI')}")
        st.write(f"**Identifiant :** `{current_user.get('user_id')}`")

    with st.expander("🔒 Modifier mon mot de passe", expanded=False):
        with st.form("change_password_form"):
            curr_pwd = st.text_input("Mot de passe actuel", type="password")
            new_pwd = st.text_input(
                "Nouveau mot de passe",
                type="password",
                help="8 caractères minimum, avec au moins un chiffre et une lettre.",
            )
            confirm_pwd = st.text_input("Confirmer le nouveau mot de passe", type="password")
            submitted_pwd = st.form_submit_button("Mettre à jour le mot de passe", use_container_width=True)

            if submitted_pwd:
                if not curr_pwd or not new_pwd or not confirm_pwd:
                    st.error("Veuillez renseigner tous les champs.")
                elif new_pwd != confirm_pwd:
                    st.error("Le nouveau mot de passe et sa confirmation ne correspondent pas.")
                elif len(new_pwd) < 8 or not re.search(r"\d", new_pwd) or not re.search(r"[A-Za-z]", new_pwd):
                    st.error("Le mot de passe doit comporter au moins 8 caractères, dont une lettre et un chiffre.")
                elif curr_pwd == new_pwd:
                    st.error("Le nouveau mot de passe doit être différent du mot de passe actuel.")
                else:
                    pwd_resp = api_client.put(
                        "/auth/password",
                        json={
                            "current_password": curr_pwd,
                            "new_password": new_pwd,
                            "confirm_password": confirm_pwd,
                        },
                    )
                    if pwd_resp.get("status_code") == 200:
                        data = pwd_resp.get("data", {})
                        if isinstance(data, dict) and "access_token" in data:
                            st.session_state["access_token"] = data["access_token"]
                        st.success("Votre mot de passe a été modifié avec succès. Votre session a été sécurisée.")
                    else:
                        err_msg = pwd_resp.get("data")
                        if isinstance(err_msg, dict):
                            err_msg = err_msg.get("detail", str(err_msg))
                        st.error(f"Échec de la modification : {err_msg or 'Erreur serveur.'}")

    st.markdown("---")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Aller au caviardage", type="primary", use_container_width=True):
            st.switch_page("pages/2_Caviardage.py")
    with c2:
        if st.button("Se deconnecter", use_container_width=True):
            logout()
    st.stop()

# Vérification du statut d'initialisation de la plateforme (Setup Wizard)
is_system_uninitialized = False
try:
    setup_res = api_client.get("/api/v1/setup/status")
    is_system_uninitialized = (
        setup_res.get("status_code") == 200
        and isinstance(setup_res.get("data"), dict)
        and setup_res["data"].get("is_initialized") is False
    )
except Exception as exc:
    logger.debug("Vérification statut setup impossible : %s", exc)

if is_system_uninitialized:
    st.info(
        "👋 **Bienvenue sur Anonymia !** Aucun compte administrateur n'a encore été configuré sur cette instance. "
        "Veuillez définir le compte administrateur principal pour initialiser la plateforme en toute sécurité."
    )
    with st.form("setup_wizard_form"):
        st.subheader("Initialisation du premier compte administrateur")
        col_s1, col_s2 = st.columns(2)
        with col_s1:
            adm_prenom = st.text_input("Prénom", placeholder="Jean")
            adm_nom = st.text_input("Nom", placeholder="Dupont")
        with col_s2:
            adm_email = st.text_input("Adresse e-mail professionnelle (Admin)", placeholder="admin@mon-organisation.fr")
            adm_org = st.text_input("Organisation / Administration", placeholder="ENSAI")

        adm_pass = st.text_input("Mot de passe administrateur", type="password", help="8 caractères minimum, avec au moins une lettre et un chiffre.")
        adm_pass_confirm = st.text_input("Confirmer le mot de passe", type="password")

        submitted_setup = st.form_submit_button("Initialiser la plateforme & Créer l'administrateur", type="primary", use_container_width=True)
        if submitted_setup:
            if not adm_email or not adm_pass:
                st.error("L'adresse e-mail et le mot de passe sont obligatoires.")
            elif adm_pass != adm_pass_confirm:
                st.error("Les deux mots de passe ne correspondent pas.")
            elif len(adm_pass) < 8 or not re.search(r"\d", adm_pass) or not re.search(r"[A-Za-z]", adm_pass):
                st.error("Le mot de passe doit comporter au moins 8 caractères, dont une lettre et un chiffre.")
            else:
                resp = api_client.post(
                    "/api/v1/setup/admin",
                    json={
                        "email": adm_email,
                        "password": adm_pass,
                        "prenom": adm_prenom,
                        "nom": adm_nom,
                        "organisation": adm_org,
                    },
                )
                if resp.get("status_code") in (200, 201) and isinstance(resp.get("data"), dict):
                    data = resp.get("data")
                    st.session_state.clear()
                    st.session_state["access_token"] = data.get("access_token")
                    st.session_state["user_role"] = "administrateur"
                    st.session_state["current_user"] = {
                        "user_id": data.get("user_id"),
                        "email": data.get("email", adm_email),
                        "role": "administrateur",
                        "prenom": data.get("prenom", adm_prenom),
                        "nom": data.get("nom", adm_nom),
                        "organisation": data.get("organisation", adm_org),
                    }
                    st.success("Plateforme initialisée avec succès ! Vous êtes connecté en tant qu'administrateur principal.")
                    st.rerun()
                else:
                    err_detail = resp.get("data")
                    if isinstance(err_detail, dict):
                        err_detail = err_detail.get("detail", str(err_detail))
                    st.error(f"Échec de l'initialisation : {err_detail or 'Erreur serveur.'}")
    st.stop()

if DEMO_MODE:
    tab_login, tab_register, tab_demo = st.tabs(
        ["Connexion", "Création de compte", "Comptes de test (Démo)"]
    )
else:
    tab_login, tab_register = st.tabs(
        ["Connexion", "Création de compte"]
    )

with tab_login:
    st.subheader("Connexion à Anonymia")
    with st.form("login_form"):
        email = st.text_input("Adresse e-mail", placeholder="utilisateur@ensai.fr")
        password = st.text_input("Mot de passe", type="password")
        submitted = st.form_submit_button("Se connecter", type="primary", use_container_width=True)

        if submitted:
            if not email or not password:
                st.error("Veuillez renseigner votre email et votre mot de passe.")
            else:
                logger.info("Tentative de connexion initiée")
                response = api_client.post(
                    "/auth/login",
                    json={"email": email, "password": password},
                )

                if response.get("status_code") == 200:
                    data = response.get("data", {})
                    st.session_state.clear()
                    st.session_state["access_token"] = data.get("access_token", "token_auth")
                    st.session_state["user_role"] = data.get("role", "utilisateur")
                    st.session_state["current_user"] = {
                        "user_id": data.get("user_id", 1),
                        "email": email,
                        "role": data.get("role", "utilisateur"),
                        "prenom": data.get("prenom", "Utilisateur"),
                        "nom": data.get("nom", "Anonymia"),
                        "organisation": data.get("organisation", "ENSAI"),
                    }
                    st.success("Connexion réussie !")
                    st.rerun()
                elif response.get("status_code") == 401:
                    st.error("Identifiants incorrects ou compte inactif.")
                else:
                    err_msg = response.get("data")
                    if isinstance(err_msg, dict):
                        err_msg = err_msg.get("detail", str(err_msg))
                    st.error(
                        f"Erreur de connexion au serveur (code {response.get('status_code')}) : {err_msg or 'Service indisponible'}"
                    )

with tab_register:
    st.subheader("Créer un compte")
    with st.form("register_form"):
        col_r1, col_r2 = st.columns(2)
        with col_r1:
            reg_prenom = st.text_input("Prénom", placeholder="Jean")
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
                logger.info("Tentative de création de compte initiée")
                payload = {
                    "prenom": reg_prenom,
                    "nom": reg_nom,
                    "email": reg_email,
                    "organisation": reg_org,
                    "mdp_hash": reg_pass,
                }
                res = api_client.post("/auth/register", json=payload)
                if res.get("status_code") in [200, 201]:
                    st.success("Compte créé avec succès ! Vous pouvez maintenant vous connecter.")
                else:
                    err_msg = res.get("data")
                    if isinstance(err_msg, dict):
                        err_msg = err_msg.get("detail", str(err_msg))
                    st.error(
                        f"Echec de la création de compte : {err_msg or 'Erreur lors de l\'inscription.'}"
                    )

if DEMO_MODE:
    with tab_demo:
        st.subheader("Connexion rapide aux comptes de test (Démo)")
        st.caption(
            "Ces profils préconfigurés utilisent les comptes réels de la base de données (`pop_db.sql`). "
            "L'authentification s'effectue réellement auprès de l'API backend."
        )
        col_d1, col_d2, col_d3 = st.columns(3)

        for col, (role_key, acc) in zip([col_d1, col_d2, col_d3], DEMO_ACCOUNTS.items(), strict=True):
            with col:
                st.markdown(f"**{acc['label']}**")
                st.caption(acc["description"])
                st.caption(f"Identifiant : `{acc['email']}`")
                if st.button(
                    f"Connexion {acc['role'].capitalize()}",
                    key=f"demo_login_btn_{role_key}",
                    use_container_width=True,
                ):
                    logger.info(f"Tentative de connexion démo initiée ({acc['label']})")
                    demo_resp = api_client.post(
                        "/auth/login",
                        json={"email": acc["email"], "password": acc["mdp"]},
                    )
                    if demo_resp.get("status_code") == 200 and isinstance(demo_resp.get("data"), dict):
                        d_data = demo_resp.get("data")
                        st.session_state.clear()
                        st.session_state["access_token"] = d_data.get("access_token", "token_demo")
                        st.session_state["user_role"] = d_data.get("role", acc["role"])
                        st.session_state["current_user"] = {
                            "user_id": d_data.get("user_id"),
                            "email": d_data.get("email", acc["email"]),
                            "role": d_data.get("role", acc["role"]),
                            "prenom": d_data.get("prenom"),
                            "nom": d_data.get("nom"),
                            "organisation": d_data.get("organisation"),
                        }
                        st.success(f"Connecte avec succes en tant que {acc['role']} !")
                        st.rerun()
                    else:
                        d_err = demo_resp.get("data")
                        if isinstance(d_err, dict):
                            d_err = d_err.get("detail", str(d_err))
                        st.error(f"Echec de la connexion demo : {d_err or 'Serveur indisponible'}")
