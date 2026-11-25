"""UI helpers for the Dynamic Database Engine Manager tab in 4_Administration."""

import streamlit as st

from utils.api_client import api_client


def _render_active_db_reset_section() -> None:
    """Render the reset flow when the selected target database is the active one."""
    st.markdown("---")
    st.info(
        "📌 **Vous avez sélectionné la base de données actuellement active.**\n\n"
        "Cette base est actuellement en cours d'utilisation par l'application. "
        "Pour des raisons d'intégrité et de sécurité, le clonage ou la préservation sur soi-même est impossible.\n\n"
        "**L'unique action autorisée sur la base active est la réinitialisation complète à zéro (Setup Wizard).**"
    )
    with st.expander("🚨 Réinitialiser la base de données active (Maintenance)", expanded=True):
        st.warning(
            "⚠️ **Attention :** La réinitialisation remet la base de données à zéro (état vierge). "
            "Toutes les données, configurations et comptes seront supprimés. "
            "Toutes les sessions seront invalidées et vous serez redirigé vers l'assistant d'initialisation (Setup Wizard)."
        )
        reset_pwd = st.text_input(
            "Saisissez votre mot de passe administrateur pour confirmer :",
            type="password",
            key="admin_pwd_reset_active_input",
        )
        if st.button(
            "🚨 Réinitialiser la base de données active",
            type="primary",
            key="btn_reset_active_db",
        ):
            if not reset_pwd:
                st.error(
                    "Le mot de passe administrateur est obligatoire pour valider la réinitialisation."
                )
            else:
                with st.spinner("Réinitialisation en cours..."):
                    res_reset = api_client.post(
                        "/admin/db/reset_active", json={"admin_password": reset_pwd}
                    )
                if res_reset.get("status_code") == 200:
                    st.success(
                        "Base réinitialisée avec succès ! Redirection vers l'assistant d'initialisation..."
                    )
                    st.session_state.clear()
                    st.switch_page("pages/1_Authentification.py")
                else:
                    err_d = res_reset.get("data")
                    if isinstance(err_d, dict):
                        err_d = err_d.get("detail", str(err_d))
                    st.error(f"Échec de la réinitialisation : {err_d or 'Erreur serveur.'}")


def _render_preflight_report(inspect_data: dict) -> None:
    """Render the pre-flight inspection report and anti-lockout continuity check."""
    st.markdown("##### 3. Diagnostic de Pré-Vol (*Pre-Flight Report*)")
    is_empty_target = inspect_data.get("is_empty", True)
    target_rows = inspect_data.get("total_rows", 0)
    target_tables = inspect_data.get("tables", {})
    adm_status = inspect_data.get("current_admin_status")
    current_user_email = st.session_state.get("current_user", {}).get("email", "administrateur")

    if is_empty_target:
        st.info(
            "ℹ️ **La base cible est vierge** (0 compte enregistré). "
            "La bascule vous redirigera vers l'assistant d'initialisation (Setup Wizard) pour configurer votre premier compte administrateur."
        )
        return

    st.warning(
        f"⚠️ **La base cible contient déjà des données :** {target_rows} ligne(s) au total "
        f"({target_tables.get('utilisateur', 0)} utilisateurs, {target_tables.get('audit_log', 0)} logs d'audit)."
    )
    if not adm_status:
        return

    # Warn the admin before switching if their current account is missing or downgraded on target.
    if adm_status.get("exists"):
        if adm_status.get("role") == "administrateur" and adm_status.get("actif"):
            st.success(
                f"🟢 **Continuité d'accès garantie :** Votre compte (`{current_user_email}`) a été identifié "
                f"sur la base cible avec le rôle **administrateur actif**. Vous pourrez vous y connecter immédiatement."
            )
        else:
            st.warning(
                f"⚠️ **Attention au rôle :** Votre compte (`{current_user_email}`) existe sur la base cible "
                f"mais avec le rôle `{adm_status.get('role')}` (actif: {adm_status.get('actif')}). "
                f"Vous pourriez perdre vos privilèges d'administration après la bascule."
            )
    else:
        st.error(
            f"🚨 **Risque de verrouillage :** Votre compte actuel (`{current_user_email}`) **n'existe pas** dans cette base cible.\n\n"
            f"Assurez-vous de connaître les identifiants d'un compte administrateur déjà présent sur cette base avant de basculer, "
            f"ou utilisez le script CLI de secours (`python scripts/manage_admin.py`) pour créer/réinitialiser un accès."
        )


def _render_target_switch_section(
    is_target_pg: bool,
    tgt_host: str,
    tgt_port: int,
    tgt_db: str,
    tgt_user: str,
    tgt_pwd: str,
    tgt_schema: str,
    tgt_ssl: str,
    tgt_sqlite_path: str | None,
) -> None:
    """Render pre-flight inspection and hot-switching controls for a non-active target."""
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
                err_detail = (
                    insp_res.get("data", {}).get("error")
                    if isinstance(insp_res.get("data"), dict)
                    else str(insp_res.get("data"))
                )
                st.session_state["db_inspect_result"] = None
                st.error(f"❌ {err_detail or 'Impossible de joindre la base cible.'}")

    inspect_data = st.session_state.get("db_inspect_result")
    if not inspect_data:
        return

    _render_preflight_report(inspect_data)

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

    admin_pwd_confirm = ""  # nosec B105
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

    if st.button("🚀 2. Confirmer et Basculer de Base", type="primary"):
        if mode_code in ("clone", "reset") and not admin_pwd_confirm:
            st.error(
                "Le mot de passe administrateur est obligatoire pour valider une opération destructive."
            )
            return

        switch_payload = dict(st.session_state["db_inspect_payload"])
        switch_payload["mode"] = mode_code
        switch_payload["admin_password_confirm"] = admin_pwd_confirm

        with st.spinner("Exécution de la bascule en cours..."):
            switch_res = api_client.post("/admin/db/switch", json=switch_payload)

        if switch_res.get("status_code") == 200:
            res_data = switch_res.get("data", {})
            st.success(res_data.get("message", "Bascule réussie !"))
            st.session_state["db_inspect_result"] = None
            # Clear session state when switching to a blank DB so the Setup Wizard takes over.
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


def _render_sqlite_target_selector(cur_engine: str) -> tuple[str, bool]:
    """Render the SQLite file selector and creation expander; return (filename, is_active)."""
    sqlite_files_res = api_client.get("/admin/db/sqlite/files")
    sqlite_files = (
        sqlite_files_res.get("data")
        if sqlite_files_res.get("status_code") == 200
        and isinstance(sqlite_files_res.get("data"), list)
        else []
    )

    file_options = []
    file_map = {}
    for f in sqlite_files:
        size_kb = round(f.get("size_bytes", 0) / 1024, 1)
        is_act = f.get("is_active", False)
        tag = " (🟢 Active)" if is_act else f" ({size_kb} Ko)"
        label = f"{f['filename']}{tag}"
        file_options.append(label)
        file_map[label] = f

    if not file_options:
        file_options = ["anonymia.db (Active)"]
        file_map = {"anonymia.db (Active)": {"filename": "anonymia.db", "is_active": True}}

    selected_label = st.selectbox(
        "Sélectionner la base SQLite locale (strictement confinée dans data/) :",
        file_options,
        index=0,
        key="tgt_sqlite_select",
    )
    selected_file_info = file_map.get(selected_label, {})
    tgt_sqlite_path = selected_file_info.get("filename", "anonymia.db")
    is_target_active = cur_engine == "sqlite" and selected_file_info.get("is_active", False)

    with st.expander("➕ Créer une nouvelle base de données SQLite locale"):
        c_new1, c_new2 = st.columns([3, 1])
        with c_new1:
            new_db_name = st.text_input(
                "Nom du fichier SQLite (ex: anonymia_dev.db, test.sqlite)",
                key="new_sqlite_name_input",
                placeholder="nouvelle_base.db",
            )
        with c_new2:
            st.write("")
            st.write("")
            if st.button("Créer la base", key="btn_create_sqlite", use_container_width=True):
                if not new_db_name:
                    st.error("Veuillez saisir un nom de fichier.")
                else:
                    create_res = api_client.post(
                        "/admin/db/sqlite/create", json={"filename": new_db_name.strip()}
                    )
                    if create_res.get("status_code") == 201:
                        st.success(f"Base '{new_db_name}' créée avec succès dans data/.")
                        st.rerun()
                    else:
                        err = create_res.get("data")
                        if isinstance(err, dict):
                            err = err.get("detail", str(err))
                        st.error(f"Erreur de création : {err or 'Nom invalide ou existant.'}")

    return tgt_sqlite_path, is_target_active


def render_db_engine_tab() -> None:
    """Render the full Dynamic Database Engine Manager tab."""
    st.subheader("Gestion et Bascule Dynamique du Moteur BDD")
    st.markdown(
        "Ce module permet à l'administrateur de superviser la source de données active et de basculer "
        "à chaud entre **SQLite local** et **PostgreSQL distant** sans redémarrer le serveur."
    )

    cfg_res = api_client.get("/admin/db/config")
    cfg_data = (
        cfg_res.get("data")
        if cfg_res.get("status_code") == 200 and isinstance(cfg_res.get("data"), dict)
        else {}
    )

    cur_engine = cfg_data.get("engine", "sqlite")
    cur_host = cfg_data.get("host", "local")
    cur_db = cfg_data.get("database", "anonymia")
    cur_schema = cfg_data.get("schema_name", "main")
    cur_tables = cfg_data.get("tables", {})
    cur_total = cfg_data.get("total_rows", 0)

    st.markdown("##### 1. Statut du Moteur Actuel")
    c_st1, c_st2, c_st3, c_st4 = st.columns(4)
    with c_st1:
        st.metric(
            "Moteur Actif", "🟢 SQLite Local" if cur_engine == "sqlite" else "🔵 PostgreSQL Distant"
        )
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
            tgt_port = st.number_input(
                "Port", value=5432, min_value=1, max_value=65535, key="tgt_port"
            )
            tgt_db = st.text_input("Nom de la base", value="defaultdb", key="tgt_db")
        with c_p2:
            tgt_user = st.text_input("Utilisateur", value="user", key="tgt_user")
            tgt_pwd = st.text_input("Mot de passe", type="password", key="tgt_pwd")
            tgt_schema = st.text_input("Schéma (search_path)", value="project", key="tgt_schema")
            tgt_ssl = st.selectbox(
                "Mode SSL", ["prefer", "require", "disable"], index=0, key="tgt_ssl"
            )
        tgt_sqlite_path = None
        is_target_active = (
            cur_engine == "postgres"
            and tgt_host.strip().lower() == str(cur_host).strip().lower()
            and int(tgt_port) == int(cfg_data.get("port", 5432))
            and tgt_db.strip() == str(cur_db).strip()
            and tgt_schema.strip() == str(cur_schema).strip()
        )
    else:
        tgt_sqlite_path, is_target_active = _render_sqlite_target_selector(cur_engine)
        tgt_host, tgt_port, tgt_db, tgt_user, tgt_pwd, tgt_schema, tgt_ssl = (
            "localhost",
            5432,
            "anonymia",
            "postgres",
            "",
            "project",
            "prefer",
        )

    # Self-cloning the active database is forbidden (CWE-662); only full reset is exposed.
    if is_target_active:
        _render_active_db_reset_section()
    else:
        _render_target_switch_section(
            is_target_pg=is_target_pg,
            tgt_host=tgt_host,
            tgt_port=int(tgt_port),
            tgt_db=tgt_db,
            tgt_user=tgt_user,
            tgt_pwd=tgt_pwd,
            tgt_schema=tgt_schema,
            tgt_ssl=tgt_ssl,
            tgt_sqlite_path=tgt_sqlite_path,
        )
