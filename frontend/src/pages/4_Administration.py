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

st.title("Administration & Gestion de la Base de Données")
st.markdown(
    "Supervision des comptes utilisateurs, consultation directe des tables de la base PostgreSQL "
    "via le DAO et administration des habilitations."
)

st.markdown("---")

tab_users, tab_database, tab_create = st.tabs(
    [
        "Comptes Utilisateurs",
        "Explorateur Base de Données (DAO)",
        "Creer un Nouvel Utilisateur",
    ]
)

# Recuperation des donnees utilisateurs depuis l'API backend (DAO)
try:
    res = api_client.get("/admin/users")
except Exception as exc:
    res = {"status_code": 0, "data": str(exc)}

if res.get("status_code") != 200 or not isinstance(res.get("data"), list):
    err_detail = res.get("data") or "Erreur de communication avec le serveur."
    st.error(f"Impossible de recuperer la liste des utilisateurs depuis le serveur : {err_detail}")
    st.stop()

users = res.get("data")

with tab_users:
    st.subheader("Liste des comptes")
    if not users:
        st.info("Aucun compte utilisateur n'est actuellement present dans la base de donnees.")
    else:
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
                put_res = api_client.put(f"/admin/users/{target_user['user_id']}", json={"role": new_role})
                if put_res.get("status_code") == 200:
                    target_user["role"] = new_role
                    st.success(f"Role de {selected_email} mis a jour : `{new_role}`")
                    st.rerun()
                else:
                    err_detail = put_res.get("data")
                    if isinstance(err_detail, dict):
                        err_detail = err_detail.get("detail", str(err_detail))
                    st.error(f"Echec de la mise a jour du role : {err_detail}")

        with col_action2:
            new_status = not target_user["actif"]
            btn_label = "Activer le compte" if not target_user["actif"] else "Desactiver le compte"
            btn_type = "secondary" if target_user["actif"] else "primary"

            st.write("")
            st.write("")
            if st.button(btn_label, type=btn_type, use_container_width=True):
                put_res = api_client.put(f"/admin/users/{target_user['user_id']}", json={"actif": new_status})
                if put_res.get("status_code") == 200:
                    target_user["actif"] = new_status
                    st.info(f"Statut du compte {selected_email} : {'Actif' if new_status else 'Desactive'}")
                    st.rerun()
                else:
                    err_detail = put_res.get("data")
                    if isinstance(err_detail, dict):
                        err_detail = err_detail.get("detail", str(err_detail))
                    st.error(f"Echec du changement de statut : {err_detail}")

with tab_database:
    st.subheader("Consultation directe de la Base de Données")
    st.markdown(
        "Cet onglet permet à l'administrateur de visualiser directement les tables "
        "PostgreSQL (`utilisateur` et `audit_log`) via la couche DAO de l'application."
    )

    # Récupération des métadonnées BDD
    db_info = api_client.get("/admin/db/info")
    col_m1, col_m2, col_m3, col_m4 = st.columns(4)

    info_data = db_info.get("data") if db_info.get("status_code") == 200 and isinstance(db_info.get("data"), dict) else {}
    schema_name = info_data.get("schema", "project")
    host_name = info_data.get("host", "postgres")
    tables_counts = info_data.get("tables", {})

    with col_m1:
        st.metric("Schéma PostgreSQL", schema_name)
    with col_m2:
        st.metric("Hôte BDD", host_name)
    with col_m3:
        nb_u = tables_counts.get("utilisateur", len(users))
        st.metric("Table 'utilisateur'", f"{nb_u} lignes")
    with col_m4:
        nb_a = tables_counts.get("audit_log", "N/A")
        st.metric("Table 'audit_log'", f"{nb_a} lignes")

    st.markdown("---")

    selected_table = st.radio(
        "Sélectionnez la table à consulter :",
        ["utilisateur", "audit_log"],
        horizontal=True,
    )

    col_t1, col_t2 = st.columns([4, 1])
    with col_t2:
        if st.button("🔄 Rafraîchir les données", use_container_width=True):
            st.rerun()

    # Récupération des données brutes de la table
    table_res = api_client.get(f"/admin/db/table/{selected_table}")
    if table_res.get("status_code") == 200 and isinstance(table_res.get("data"), list):
        table_rows = table_res.get("data")
        st.caption(f"Affichage de **{len(table_rows)}** enregistrement(s) dans la table `{selected_table}`.")
        if table_rows:
            st.dataframe(pd.DataFrame(table_rows), use_container_width=True)
        else:
            st.info(f"La table `{selected_table}` est actuellement vide.")
    else:
        err_msg = table_res.get("data") or "Erreur lors de la lecture de la table."
        st.error(f"Impossible de consulter la table `{selected_table}` : {err_msg}")

    st.markdown("---")
    with st.expander("🛠️ Maintenance : Réinitialisation de la Base de Données"):
        st.warning(
            "Attention : La réinitialisation remet la base de données à zéro (état vierge). "
            "Toutes les données, comptes et sessions actives seront effacés. "
            "Vous serez automatiquement redirigé vers l'assistant d'initialisation (Setup Wizard)."
        )
        if st.button("Réinitialiser la base de données (Reset Database)", type="secondary"):
            reset_res = api_client.post("/reset_database")
            if reset_res.get("status_code") == 200:
                st.session_state.clear()
                st.switch_page("pages/1_Authentification.py")
            else:
                err_detail = reset_res.get("data")
                if isinstance(err_detail, dict):
                    err_detail = err_detail.get("detail", str(err_detail))
                st.error(f"Échec de la réinitialisation : {err_detail or 'Erreur serveur.'}")

with tab_create:
    st.subheader("Créer un compte habilité")
    with st.form("admin_create_user_form"):
        c1, c2 = st.columns(2)
        with c1:
            new_prenom = st.text_input("Prenom")
            new_nom = st.text_input("Nom")
            new_email = st.text_input("Adresse e-mail")
        with c2:
            new_role_create = st.selectbox(
                "Rôle assigné", ["utilisateur", "superviseur", "administrateur"]
            )
            temp_password = st.text_input("Mot de passe temporaire", type="password")

        create_sub = st.form_submit_button("Creer l'utilisateur", type="primary")
        if create_sub:
            if not new_email or not temp_password:
                st.error("Email et mot de passe temporaire sont obligatoires.")
            else:
                # Appel API pour persistance dans la base de donnees via le DAO
                reg_payload = {
                    "email": new_email,
                    "mdp_hash": temp_password,
                    "prenom": new_prenom,
                    "nom": new_nom,
                    "role": new_role_create,
                    "organisation": "ENSAI",
                }
                reg_res = api_client.post("/admin/users", json=reg_payload)
                if reg_res.get("status_code") in (200, 201):
                    st.success(
                        f"Utilisateur {new_email} cree avec succes en tant que `{new_role_create}`."
                    )
                    st.rerun()
                else:
                    err_reg = reg_res.get("data")
                    if isinstance(err_reg, dict):
                        err_reg = err_reg.get("detail", str(err_reg))
                    st.error(f"Echec de creation de l'utilisateur : {err_reg or 'Erreur lors de la creation.'}")
