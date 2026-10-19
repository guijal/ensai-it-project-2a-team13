import pandas as pd
import streamlit as st

from utils.api_client import api_client
from utils.auth_guard import check_authentication, render_user_sidebar
from utils.log_init import get_page_logger

st.set_page_config(
    page_title="Anonymia - Administration",
    layout="wide",
)

logger = get_page_logger("Administration")
render_user_sidebar()

# Acces reserve aux administrateurs
check_authentication(allowed_roles=["administrateur"])

st.title("Administration des Utilisateurs et Habilitations")
st.markdown(
    "Gestion des comptes de l'organisation, attribution des roles et controle des sessions. "
    "La suppression de compte applique une **desactivation logique** (`actif = false`) "
    "afin de preserver l'integrite des journaux d'audit."
)

st.markdown("---")

tab_users, tab_sessions, tab_create = st.tabs(
    ["Comptes Utilisateurs", "Sessions Actives", "Creer un Nouvel Utilisateur"]
)

# Donnees d'utilisateurs
if "admin_users_list" not in st.session_state:
    st.session_state["admin_users_list"] = [
        {
            "user_id": 1,
            "email": "admin@anonymia.ensai.fr",
            "prenom": "Admin",
            "nom": "Principal",
            "role": "administrateur",
            "actif": True,
            "derniere_connexion": "2026-10-15 14:10",
        },
        {
            "user_id": 101,
            "email": "agent.redaction@ensai.fr",
            "prenom": "Camille",
            "nom": "Martin",
            "role": "utilisateur",
            "actif": True,
            "derniere_connexion": "2026-10-15 14:20",
        },
        {
            "user_id": 102,
            "email": "superviseur.dpo@ensai.fr",
            "prenom": "Alexandre",
            "nom": "Durand",
            "role": "superviseur",
            "actif": True,
            "derniere_connexion": "2026-10-14 18:30",
        },
        {
            "user_id": 103,
            "email": "ancien.collaborateur@ensai.fr",
            "prenom": "Paul",
            "nom": "Lefevre",
            "role": "utilisateur",
            "actif": False,
            "derniere_connexion": "2026-09-01 10:00",
        },
    ]

with tab_users:
    st.subheader("Liste des comptes")
    users = st.session_state["admin_users_list"]
    df_users = pd.DataFrame(users)

    st.dataframe(
        df_users[["user_id", "email", "prenom", "nom", "role", "actif", "derniere_connexion"]],
        use_container_width=True,
        hide_index=True,
    )

    st.markdown("#### Modifier un compte")
    col_sel, col_action1, col_action2 = st.columns([2, 1, 1])

    user_emails = [u["email"] for u in users]
    with col_sel:
        selected_email = st.selectbox("Selectionner l'utilisateur :", user_emails)

    target_user = next(u for u in users if u["email"] == selected_email)

    with col_action1:
        new_role = st.selectbox(
            "Modifier le role :",
            ["utilisateur", "superviseur", "administrateur"],
            index=["utilisateur", "superviseur", "administrateur"].index(target_user["role"]),
        )
        if st.button("Enregistrer le role", use_container_width=True):
            target_user["role"] = new_role
            api_client.put(f"/admin/users/{target_user['user_id']}", json={"role": new_role})
            st.success(f"Role de {selected_email} mis a jour : `{new_role}`")
            st.rerun()

    with col_action2:
        new_status = not target_user["actif"]
        btn_label = "Activer le compte" if not target_user["actif"] else "Desactiver le compte"
        btn_type = "secondary" if target_user["actif"] else "primary"

        st.write("")
        st.write("")
        if st.button(btn_label, type=btn_type, use_container_width=True):
            target_user["actif"] = new_status
            api_client.put(f"/admin/users/{target_user['user_id']}", json={"actif": new_status})
            st.info(f"Statut du compte {selected_email} : {'Actif' if new_status else 'Desactive'}")
            st.rerun()

with tab_sessions:
    st.subheader("Sessions actives (SESSION_UTILISATEUR)")
    st.caption("Surveillance des jetons de session actifs avec expiration et IP client.")

    sessions = [
        {
            "session_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
            "utilisateur": "admin@anonymia.ensai.fr",
            "ip_adresse": "192.168.1.10",
            "expire_a": "2026-10-15 20:00",
            "actif": True,
        },
        {
            "session_id": "1b2c3d4e-5f6a-7b8c-9d0e-1f2a3b4c5d6e",
            "utilisateur": "agent.redaction@ensai.fr",
            "ip_adresse": "10.0.5.42",
            "expire_a": "2026-10-15 18:00",
            "actif": True,
        },
    ]

    st.dataframe(pd.DataFrame(sessions), use_container_width=True, hide_index=True)
    if st.button("Revoquer toutes les sessions expirees"):
        st.success("Toutes les sessions expirees ont ete purgees.")

with tab_create:
    st.subheader("Creer un compte habilite")
    with st.form("admin_create_user_form"):
        c1, c2 = st.columns(2)
        with c1:
            new_prenom = st.text_input("Prenom")
            new_nom = st.text_input("Nom")
            new_email = st.text_input("Adresse e-mail")
        with c2:
            new_role_create = st.selectbox(
                "Role assigne", ["utilisateur", "superviseur", "administrateur"]
            )
            temp_password = st.text_input("Mot de passe temporaire", type="password")

        create_sub = st.form_submit_button("Creer l'utilisateur", type="primary")
        if create_sub:
            if not new_email or not temp_password:
                st.error("Email et mot de passe temporaire sont obligatoires.")
            else:
                new_user_obj = {
                    "user_id": len(users) + 100,
                    "email": new_email,
                    "prenom": new_prenom,
                    "nom": new_nom,
                    "role": new_role_create,
                    "actif": True,
                    "derniere_connexion": "Jamais",
                }
                st.session_state["admin_users_list"].append(new_user_obj)
                st.success(
                    f"Utilisateur {new_email} cree avec succes en tant que `{new_role_create}`."
                )
                st.rerun()
