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

tab_users, tab_database, tab_create, tab_engine = st.tabs(
    [
        "Comptes Utilisateurs",
        "Explorateur Base de Données (DAO)",
        "Creer un Nouvel Utilisateur",
        "⚙️ Moteur de Base de Données",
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
        current_user = st.session_state.get("current_user", {})
        current_user_id = current_user.get("user_id")
        is_self = (current_user_id is not None and current_user_id == target_user["user_id"])

        with col_action1:
            new_role = st.selectbox(
                "Modifier le role :",
                ["utilisateur", "superviseur", "administrateur"],
                index=["utilisateur", "superviseur", "administrateur"].index(target_user["role"]),
            )
            if st.button("Enregistrer le role", use_container_width=True):
                if is_self and new_role != "administrateur":
                    st.error("Action impossible : vous ne pouvez pas révoquer vos propres privilèges administrateur.")
                else:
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
            disable_deact = is_self and target_user["actif"]

            st.write("")
            st.write("")
            if disable_deact:
                st.caption("🔒 Compte connecté")
                st.button(
                    btn_label,
                    type=btn_type,
                    use_container_width=True,
                    disabled=True,
                    help="Vous ne pouvez pas désactiver votre propre compte administrateur.",
                )
            else:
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

with tab_engine:
    st.subheader("Gestion et Bascule Dynamique du Moteur BDD")
    st.markdown(
        "Ce module permet à l'administrateur de superviser la source de données active et de basculer "
        "à chaud entre **SQLite local** et **PostgreSQL distant** sans redémarrer le serveur."
    )

    # 1. Statut actuel
    cfg_res = api_client.get("/admin/db/config")
    cfg_data = cfg_res.get("data") if cfg_res.get("status_code") == 200 and isinstance(cfg_res.get("data"), dict) else {}

    cur_engine = cfg_data.get("engine", "sqlite")
    cur_host = cfg_data.get("host", "local")
    cur_db = cfg_data.get("database", "anonymia")
    cur_schema = cfg_data.get("schema_name", "main")
    cur_tables = cfg_data.get("tables", {})
    cur_total = cfg_data.get("total_rows", 0)

    st.markdown("##### 1. Statut du Moteur Actuel")
    c_st1, c_st2, c_st3, c_st4 = st.columns(4)
    with c_st1:
        st.metric("Moteur Actif", "🟢 SQLite Local" if cur_engine == "sqlite" else "🔵 PostgreSQL Distant")
    with c_st2:
        st.metric("Hôte / Fichier", cur_host)
    with c_st3:
        st.metric("Base / Schéma", f"{cur_db} ({cur_schema})")
    with c_st4:
        st.metric("Volume Global", f"{cur_total} lignes ({len(cur_tables)} tables)")

    st.markdown("---")
    st.markdown("##### 2. Configuration & Test de la Base Cible")

    target_engine_choice = st.radio(
        "Moteur cible à configurer :",
        ["PostgreSQL (Serveur / Conteneur)", "SQLite (Local autonome)"],
        horizontal=True,
        key="target_engine_radio",
    )
    is_target_pg = "PostgreSQL" in target_engine_choice

    if is_target_pg:
        c_p1, c_p2 = st.columns(2)
        with c_p1:
            tgt_host = st.text_input("Hôte PostgreSQL", value="localhost", key="tgt_host")
            tgt_port = st.number_input("Port", value=5432, min_value=1, max_value=65535, key="tgt_port")
            tgt_db = st.text_input("Nom de la base", value="defaultdb", key="tgt_db")
        with c_p2:
            tgt_user = st.text_input("Utilisateur", value="user", key="tgt_user")
            tgt_pwd = st.text_input("Mot de passe", type="password", key="tgt_pwd")
            tgt_schema = st.text_input("Schéma (search_path)", value="project", key="tgt_schema")
            tgt_ssl = st.selectbox("Mode SSL", ["prefer", "require", "disable"], index=0, key="tgt_ssl")
        tgt_sqlite_path = None
    else:
        tgt_sqlite_path = st.text_input("Chemin du fichier SQLite", value="data/anonymia.db", key="tgt_sqlite_path")
        tgt_host, tgt_port, tgt_db, tgt_user, tgt_pwd, tgt_schema, tgt_ssl = "localhost", 5432, "anonymia", "postgres", "", "project", "prefer"

    # Action 1 : Tester et Inspecter
    c_btn_test, _ = st.columns([2, 3])
    with c_btn_test:
        if st.button("🔌 1. Tester & Inspecter la base cible", use_container_width=True):
            inspect_payload = {
                "engine": "postgres" if is_target_pg else "sqlite",
                "host": tgt_host,
                "port": int(tgt_port),
                "database": tgt_db,
                "username": tgt_user,
                "password": tgt_pwd,
                "schema_name": tgt_schema,
                "sslmode": tgt_ssl,
                "sqlite_path": tgt_sqlite_path,
            }
            with st.spinner("Inspection de la base cible en cours..."):
                insp_res = api_client.post("/admin/db/inspect", json=inspect_payload)
            if insp_res.get("status_code") == 200 and insp_res.get("data", {}).get("connected"):
                st.session_state["db_inspect_result"] = insp_res.get("data")
                st.session_state["db_inspect_payload"] = inspect_payload
                st.success("✅ Connexion à la base cible réussie !")
            else:
                err_detail = insp_res.get("data", {}).get("error") if isinstance(insp_res.get("data"), dict) else str(insp_res.get("data"))
                st.session_state["db_inspect_result"] = None
                st.error(f"❌ {err_detail or 'Impossible de joindre la base cible.'}")

    # Affichage du rapport d'inspection si disponible
    inspect_data = st.session_state.get("db_inspect_result")
    if inspect_data:
        st.markdown("##### 3. Diagnostic de Pré-Vol (*Pre-Flight Report*)")
        is_empty_target = inspect_data.get("is_empty", True)
        target_rows = inspect_data.get("total_rows", 0)
        target_tables = inspect_data.get("tables", {})

        if is_empty_target:
            st.info("ℹ️ **La base cible est vierge** (0 enregistrement détecté).")
        else:
            st.warning(
                f"⚠️ **La base cible contient déjà des données :** {target_rows} ligne(s) au total "
                f"({target_tables.get('utilisateur', 0)} utilisateurs, {target_tables.get('audit_log', 0)} logs d'audit)."
            )

        st.markdown("##### 4. Choix du Mode Opératoire de Bascule")
        mode_choice = st.radio(
            "Sélectionnez le mode de bascule :",
            [
                "Mode 1 : Conserver les données de la cible (Connexion directe sans écrasement)",
                "Mode 2 : Cloner la base actuelle vers la cible (Copie complète des comptes et historiques)",
                "Mode 3 : Initialiser la cible à blanc (Remise à zéro & Setup Wizard)",
            ],
            key="db_mode_choice_radio",
        )

        mode_code = "preserve"
        if "Mode 2" in mode_choice:
            mode_code = "clone"
        elif "Mode 3" in mode_choice:
            mode_code = "reset"

        admin_pwd_confirm = ""
        if mode_code in ("clone", "reset"):
            st.error(
                "🚨 **Opération destructive :** Les données existantes sur la base cible seront écrasées ou remises à zéro."
            )
            admin_pwd_confirm = st.text_input(
                "Saisissez votre mot de passe administrateur pour autoriser cette opération :",
                type="password",
                key="admin_pwd_confirm_input",
            )
        else:
            st.caption("Mode non destructif : les tables existantes de la cible sont préservées.")

        # Action 2 : Confirmer et Basculer
        if st.button("🚀 2. Confirmer et Basculer de Base", type="primary"):
            if mode_code in ("clone", "reset") and not admin_pwd_confirm:
                st.error("Le mot de passe administrateur est obligatoire pour valider une opération destructive.")
            else:
                switch_payload = dict(st.session_state["db_inspect_payload"])
                switch_payload["mode"] = mode_code
                switch_payload["admin_password_confirm"] = admin_pwd_confirm

                with st.spinner("Exécution de la bascule en cours..."):
                    switch_res = api_client.post("/admin/db/switch", json=switch_payload)

                if switch_res.get("status_code") == 200:
                    res_data = switch_res.get("data", {})
                    st.success(res_data.get("message", "Bascule réussie !"))
                    st.session_state["db_inspect_result"] = None
                    if res_data.get("redirect_to_wizard"):
                        st.session_state.clear()
                        st.switch_page("pages/1_Authentification.py")
                    else:
                        st.rerun()
                else:
                    err_detail = switch_res.get("data")
                    if isinstance(err_detail, dict):
                        err_detail = err_detail.get("detail", str(err_detail))
                    st.error(f"Échec de la bascule : {err_detail or 'Erreur serveur.'}")

    st.markdown("---")
