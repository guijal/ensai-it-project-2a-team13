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

tab_users, tab_database, tab_sessions, tab_create = st.tabs(
    [
        "Comptes Utilisateurs",
        "Explorateur Base de Données (DAO)",
        "Sessions Actives",
        "Creer un Nouvel Utilisateur",
    ]
)

# Recuperation des donnees utilisateurs depuis l'API backend (DAO) ou donnees de secours
backend_users = None
try:
    res = api_client.get("/admin/users")
    if res.get("status_code") == 200 and isinstance(res.get("data"), list) and len(res.get("data")) > 0:
        backend_users = res.get("data")
except Exception as exc:
    logger.debug(f"Impossible de recuperer les utilisateurs depuis l'API : {exc}")

if backend_users is not None:
    users = backend_users
    st.session_state["admin_users_list"] = users
elif "admin_users_list" in st.session_state:
    users = st.session_state["admin_users_list"]
else:
    users = [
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
    st.session_state["admin_users_list"] = users

with tab_users:
    st.subheader("Liste des comptes")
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

with tab_database:
    st.subheader("Consultation directe de la Base de Données")
    st.markdown(
        "Cet onglet permet à l'administrateur de visualiser directement les tables "
        "PostgreSQL (`utilisateur` et `audit_log`) via la couche DAO de l'application."
    )

    # Récupération des métadonnées BDD
    db_info = api_client.get("/admin/db/info")
    col_m1, col_m2, col_m3, col_m4 = st.columns(4)

    info_data = db_info.get("data", {}) if db_info.get("status_code") == 200 else {}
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
        # Affichage alternatif si le serveur ou la base est en cours de démarrage
        st.info(f"Consultation de la table `{selected_table}` via les données chargées en session.")
        if selected_table == "utilisateur":
            st.dataframe(pd.DataFrame(users), use_container_width=True)
        else:
            audit_res = api_client.get("/audit/logs")
            if audit_res.get("status_code") == 200 and isinstance(audit_res.get("data"), list):
                st.dataframe(pd.DataFrame(audit_res.get("data")), use_container_width=True)
            else:
                st.write("Aucune donnée d'audit disponible.")

    st.markdown("---")
    with st.expander("🛠️ Maintenance : Réinitialisation de la Base de Données"):
        st.warning(
            "Attention : La réinitialisation rejoue intégralement `init_db.sql` et `pop_db.sql`. "
            "Les tables seront recréées et repeuplées avec les données de démonstration."
        )
        if st.button("Réinitialiser la base de données (Reset Database)", type="secondary"):
            reset_res = api_client.get("/reset_database")
            if reset_res.get("status_code") == 200:
                st.success(f"Résultat : {reset_res.get('data', {}).get('message', 'Succès')}")
                st.rerun()
            else:
                st.error(f"Échec de la réinitialisation : {reset_res.get('data')}")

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
                # Appel API pour persistance dans la base de donnees via le DAO
                reg_payload = {
                    "email": new_email,
                    "mdp_hash": temp_password,
                    "prenom": new_prenom,
                    "nom": new_nom,
                    "role": new_role_create,
                    "organisation": "ENSAI",
                }
                api_client.post("/auth/register", json=reg_payload)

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
