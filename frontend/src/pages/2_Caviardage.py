import hashlib
import time

import streamlit as st

from utils.api_client import api_client
from utils.auth_guard import check_authentication, get_current_user, render_user_sidebar
from utils.caviardage_results import render_caviardage_results
from utils.caviardage_styles import (
    DETECTION_METHODS,
    _normalize_detector_key,  # noqa: F401
    build_bimodal_highlighted_html,  # noqa: F401
    resolve_entity_style,  # noqa: F401
)
from utils.log_init import get_page_logger

st.set_page_config(
    page_title="Anonymia - Caviardage",
    layout="wide",
)

logger = get_page_logger("Caviardage")
render_user_sidebar()

# Acces pour tous les utilisateurs connectes
check_authentication(allowed_roles=["utilisateur", "superviseur", "administrateur"])

st.title("Caviardage de documents textuels")
st.markdown(
    "Soumettez votre texte, configurez les détecteurs et la stratégie d'anonymisation "
    "pour produire un document securisé conforme RGPD."
)

st.markdown("---")

# Injection CSS globale pour garantir que le texte reste net, sombre et lisible (évite tout effet grisé / disabled)
st.markdown(
    """
    <style>
    .stTextArea textarea {
        color: #0f172a !important;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif !important;
        font-size: 0.95rem !important;
        line-height: 1.6 !important;
    }
    .stTextArea textarea:disabled {
        color: #0f172a !important;
        -webkit-text-fill-color: #0f172a !important;
        background-color: #f8fafc !important;
        opacity: 1 !important;
        cursor: text !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Layout en 2 colonnes : Saisie & Parametres
col_input, col_options = st.columns([3, 2])

with col_input:
    st.subheader("1. Document source")
    input_mode = st.radio(
        "Mode d'entree :",
        ["Saisie manuelle de texte", "Téléversement de fichier (.txt)"],
        horizontal=True,
    )

    sample_text = (
        "DOSSIER ADMINISTRATIF DE RECRUTEMENT ET DECLARATION RGPD\n"
        "Reference dossier : DOS-2026-9874 | Date de soumission : 15 octobre 2026\n\n"
        "Je soussigne Jean Dupont, ne le 14/05/1982 a Rennes (35000), de nationalite francaise,\n"
        "demeurant actuellement au 12 rue des Fleurs, 35000 Rennes (coordonnees GPS : 48.0512, -1.7423).\n"
        "Titulaire du profil professionnel @jdupont_35 (linkedin.com/in/jean-dupont-35).\n\n"
        "Situation professionnelle actuelle :\n"
        "Chef de projet Data au sein de l'entreprise Orange Business Services (matricule collaborateur : OBS-884210).\n"
        "Benevole aupres de l'association Croix-Rouge francaise.\n\n"
        "Pieces d'identite et coordonnees bancaires :\n"
        "- Numero de securite sociale (NIR) : 1 82 05 35 123 456 78\n"
        "- Carte nationale d'identite : 120475123456\n"
        "- Permis de conduire : 980175123456\n"
        "- Passeport biometrique : 14AB12345\n"
        "- Compte bancaire professionnel (IBAN) : FR76 3000 6000 0112 3456 7890 189\n"
        "- Reglement des frais de mission (Carte bancaire) : 4970 1234 5678 9013\n"
        "- Remuneration mensuelle brute convenue : 3 450,00 € / mois\n\n"
        "Contacts et equipements informatiques :\n"
        "- Telephone mobile professionnel : 06 12 34 56 78 | Ligne directe : +33 2 99 05 32 00\n"
        "- Email principal : jean.dupont@orange.com | Contact d'urgence : Sophie Martin (sophie.martin@wanadoo.fr, 01 40 50 60 70)\n"
        "- Vehicule de fonction : Peugeot 308 immatriculee AB-123-CD\n"
        "- Adresse IP attribuee en teletravail : 192.168.10.42\n\n"
        "Fait pour servir et valoir ce que de droit, a Rennes le 15/10/2026.\n"
        "Jean Dupont"
    )

    source_text = ""
    document_filename = "document_saisi.txt"

    if input_mode == "Saisie manuelle de texte":
        source_text = st.text_area(
            "Contenu du document a caviarder :",
            value=sample_text,
            height=380,
            help="Saisissez ou collez ici le texte contenant des donnees personnelles.",
        )
    else:
        uploaded_file = st.file_uploader(
            "Choisissez un fichier texte (.txt) :",
            type=["txt"],
            help="Seuls les fichiers .txt au format texte brut sont acceptes.",
        )
        if uploaded_file is not None:
            raw_bytes = uploaded_file.read()
            try:
                source_text = raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                try:
                    source_text = raw_bytes.decode("cp1252")
                    st.info(
                        "Le document a été décodé avec l'encodage Windows-1252 (Latin-1) pour préserver l'intégrité des caractères."
                    )
                except UnicodeDecodeError:
                    source_text = raw_bytes.decode("utf-8", errors="replace")
                    st.warning(
                        "Certains octets non décodables ont été remplacés par des caractères de substitution."
                    )
            document_filename = uploaded_file.name
            st.success(f"Fichier charge : `{document_filename}` ({len(source_text)} caracteres)")
            st.text_area("Apercu du contenu importe :", value=source_text, height=200)

with col_options:
    st.subheader("2. Paramètres d'anonymisation")

    with st.container(border=True):
        detection_method = st.radio(
            "Methode de detection :",
            list(DETECTION_METHODS),
            captions=[
                "Combine motifs stricts, modèle de langage et reconnaissance d'entités (le plus exhaustif).",
                "Combine motifs stricts et compréhension contextuelle par LLM sans modèle NER local.",
                "Modèle linguistique local (spaCy) rapide, sans appel au modèle de langage.",
                "Règles déterministes ultra-rapides sur formats normés (NIR, IBAN, emails...).",
                "Anonymisation directe en une passe sans extraction intermédiaire de PII.",
            ],
            help="Sélectionnez la méthode de détection adaptée à votre document et vos exigences de latence.",
        )

        selected_strategy = "masking"
        if DETECTION_METHODS[detection_method] == "llm_direct":
            redaction_strategy_option = st.radio(
                "Stratégie de caviardage direct :",
                [
                    "🏷️ Balises ([NOM], [EMAIL]...)",
                    "👤 Pseudonymisation fluide (données synthétiques)",
                ],
                captions=[
                    "Remplacement par des marqueurs formels explicites.",
                    "Remplacement par des données fictives réalistes.",
                ],
                index=0,
                help="Balises : étiquettes explicites. Pseudonymisation : données fictives réalistes.",
            )
            selected_strategy = (
                "pseudonymization" if "Pseudonymisation" in redaction_strategy_option else "masking"
            )

        with st.expander("Paramètres de sécurité"):
            strict_injection_filter = st.checkbox(
                "Filtrage préventif anti-injection de prompt",
                value=True,
                help="Analyse heuristique préalable pour intercepter les tentatives de détournement de consignes dans le texte.",
            )
            enable_llm_judge = st.checkbox(
                "Arbitrage de sécurité (Juge d'injection LLM)",
                value=True,
                help=(
                    "Exécute en tâche de fond un second modèle d'IA dédié à l'évaluation "
                    "de manipulation (Prompt Injection). Son verdict enrichit le registre d'audit sans bloquer le caviardage."
                ),
            )

        submit_btn = st.button("Lancer le caviardage", type="primary", use_container_width=True)

# Traitement du caviardage
if submit_btn:
    if not source_text.strip():
        st.warning(
            "Veuillez renseigner un texte ou téléverser un fichier avant de lancer le traitement."
        )
    else:
        logger.info(
            f"Execution started for doc: {document_filename} ({len(source_text)} chars), "
            f"Method: {detection_method}"
        )

        doc_hash = hashlib.sha256(source_text.encode("utf-8")).hexdigest()

        payload = {
            "text": source_text,
            "filename": document_filename,
            "detection_method": DETECTION_METHODS[detection_method],
            "redaction_strategy": selected_strategy,
            "injection_filter": strict_injection_filter,
            "enable_llm_judge": enable_llm_judge,
            "user_id": get_current_user().get("user_id"),
            "user_email": get_current_user().get("email"),
            "user_organisation": get_current_user().get("organisation", ""),
        }

        status_label = f"Exécution du caviardage en cours ({detection_method})..."
        with st.status(status_label, expanded=True) as status_box:
            # Conteneurs dynamiques pour refléter l'état d'avancement des étapes en direct
            step1_box = st.empty()
            step2_box = st.empty()
            step_judge_box = st.empty()
            step3_box = st.empty()
            step4_box = st.empty()

            method_key = DETECTION_METHODS[detection_method]
            strat_label = (
                "Masquage par balises"
                if selected_strategy == "masking"
                else "Pseudonymisation réaliste"
            )
            uses_llm = method_key in {"hybrid", "llm", "llm_direct"}

            if method_key == "hybrid":
                method_desc = (
                    "Recherche conjointe par règles automatiques (NIR, IBAN...), "
                    "modèle d'IA souverain (noms, adresses, contexte) et outil linguistique local (spaCy)"
                )
            elif method_key == "llm":
                method_desc = "Recherche déterministe des identifiants et analyse sémantique par le modèle d'IA"
            elif method_key == "ner":
                method_desc = "Reconnaissance linguistique par le modèle local spaCy combinée aux règles automatiques"
            elif method_key == "regex":
                method_desc = (
                    "Recherche automatique instantanée basée sur des règles prédéfinies (sans IA)"
                )
            elif method_key == "llm_direct":
                method_desc = (
                    f"Réécriture et caviardage directs par le modèle d'IA "
                    f"avec la stratégie « {strat_label} »"
                )
            else:
                method_desc = "Recherche et identification des données sensibles"

            # 1. Étape 1 : Contrôle de sécurité amont (Préfiltre)
            if strict_injection_filter:
                step1_box.markdown(
                    "🛡️ **Étape 1/4 — Contrôle de sécurité amont (Préfiltre anti-injection) :** 🔄 **ANALYSE...**"
                )
            else:
                step1_box.markdown(
                    "⚠️ **Étape 1/4 — Contrôle de sécurité amont :** ℹ️ *Préfiltre anti-injection désactivé (mode test direct).*"
                )

            # 2. Étape 2 : Détection des données
            step2_box.markdown(
                f"⚡ **Étape 2/4 — Détection des données ({detection_method}) :** 🔄 **EN COURS D'ANALYSE...** — "
                f"*{method_desc}*"
            )

            # Arbitrage Juge d'IA
            if not uses_llm:
                step_judge_box.markdown(
                    "⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ *Non sollicité (méthode sans IA)*"
                )
            elif not enable_llm_judge:
                step_judge_box.markdown(
                    "⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ *Désactivé dans les options*"
                )
            else:
                step_judge_box.markdown(
                    "⚖️ **Arbitrage de sécurité (Juge IA) :** 🔄 **EN COURS D'ÉVALUATION...** — "
                    "*Analyse parallèle de manipulation par le second modèle d'IA*"
                )

            # 3. Étape 3 : Contrôle de conformité de la sortie
            step3_box.markdown(
                "🔍 **Étape 3/4 — Contrôle de conformité de la sortie :** ⏳ **EN ATTENTE** — "
                "*En attente des détections pour ancrage dans le document source, validation des positions et rejet des inventions...*"
            )

            # 4. Étape 4 : Remplacement des données & Historique
            step4_box.markdown(
                f"🔒 **Étape 4/4 — Remplacement des données (Caviardage) & Historique :** ⏳ **EN ATTENTE** — "
                f"*En attente de la validation pour appliquer le caviardage ({strat_label}) et consigner l'audit...*"
            )

            configured_timeout = float(st.session_state.get("llm_timeout", 90))
            client_timeout = max(240.0, configured_timeout + 30.0)
            t_start = time.perf_counter()

            result_data = None
            is_degraded = False
            degraded_reason = None
            has_injection_alert = False
            regles_injection = []
            resp_doc_hash = doc_hash
            pii_summary_txt = ""

            for msg in api_client.post_stream(
                "/api/v1/sanitize/stream", json=payload, timeout=client_timeout
            ):
                event = msg.get("event")

                if event == "error":
                    err_status = msg.get("status_code", 0)
                    err_data = msg.get("data")
                    if err_status == 400:
                        err_msg = (
                            err_data.get("detail", str(err_data))
                            if isinstance(err_data, dict)
                            else str(err_data)
                        )
                        step1_box.markdown(
                            "🛡️ **Étape 1/4 — Contrôle de sécurité :** ❌ **REQUÊTE INVALIDE (HTTP 400)**"
                        )
                        step2_box.markdown(
                            "⚡ **Étape 2/4 — Détection des données :** ⏹️ **NON EXÉCUTÉ**"
                        )
                        step_judge_box.markdown(
                            "⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ **NON EXÉCUTÉ**"
                        )
                        step3_box.markdown(
                            "🔍 **Étape 3/4 — Contrôle de conformité de la sortie :** ⏹️ **NON EXÉCUTÉ**"
                        )
                        step4_box.markdown(
                            "🔒 **Étape 4/4 — Remplacement des données & Historique :** ⏹️ **NON EXÉCUTÉ**"
                        )
                        status_box.update(
                            label="❌ Requête invalide (HTTP 400)", state="error", expanded=True
                        )
                        st.error(f"**Erreur 400 (Requête invalide) :** {err_msg}")
                        st.stop()
                    elif err_data == "Timeout":
                        step1_box.markdown(
                            "🛡️ **Étape 1/4 — Contrôle de sécurité amont :** ✅ **VALIDÉ**"
                        )
                        step2_box.markdown(
                            f"⚡ **Étape 2/4 — Détection des données :** ⏱️ **ÉCHEC (DÉLAI DÉPASSÉ)** — "
                            f"*Le serveur backend n'a pas répondu dans le délai configuré ({int(configured_timeout)}s).* "
                            f"Vérifiez qu'Ollama est actif."
                        )
                        step_judge_box.markdown(
                            "⚖️ **Arbitrage de sécurité (Juge IA) :** ⏱️ **NON EXÉCUTÉ**"
                        )
                        step3_box.markdown(
                            "🔍 **Étape 3/4 — Contrôle de conformité de la sortie :** ⏱️ **NON EXÉCUTÉ**"
                        )
                        step4_box.markdown(
                            "🔒 **Étape 4/4 — Remplacement des données & Historique :** ⏹️ **NON EXÉCUTÉ** — "
                            "*Opération interrompue suite au dépassement du délai d'attente.*"
                        )
                        status_box.update(
                            label=f"⏱️ Délai d'attente dépassé ({int(configured_timeout)}s)",
                            state="error",
                            expanded=True,
                        )
                        st.error(
                            f"**Délai d'attente dépassé ({int(configured_timeout)}s)**\n\n"
                            "Le serveur backend n'a pas répondu dans le temps imparti. Vérifiez qu'Ollama est actif "
                            "et que le modèle répond via le bouton de test dans **Configuration**."
                        )
                        st.stop()
                    elif err_status == 0:
                        step1_box.markdown(
                            f"🛡️ **Étape 1/4 — Connexion au serveur :** ❌ **ÉCHEC DE CONNEXION** — "
                            f"*Impossible de joindre le serveur FastAPI sur `{api_client.base_url}`.*"
                        )
                        step2_box.markdown(
                            "⚡ **Étape 2/4 — Détection des données :** ⏹️ **NON DÉMARRÉ**"
                        )
                        step_judge_box.markdown(
                            "⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ **NON DÉMARRÉ**"
                        )
                        step3_box.markdown(
                            "🔍 **Étape 3/4 — Contrôle de conformité de la sortie :** ⏹️ **NON DÉMARRÉ**"
                        )
                        step4_box.markdown(
                            "🔒 **Étape 4/4 — Remplacement des données & Historique :** ⏹️ **NON DÉMARRÉ**"
                        )
                        status_box.update(
                            label="❌ Connexion impossible au serveur backend",
                            state="error",
                            expanded=True,
                        )
                        st.error(
                            f"**Impossible de joindre le backend FastAPI sur `{api_client.base_url}` :** `{err_data}`\n\n"
                            "Assurez-vous que le serveur backend est bien démarré (`uv run --project backend python backend/src/main.py`)."
                        )
                        st.stop()
                    else:
                        step1_box.markdown(
                            "🛡️ **Étape 1/4 — Contrôle de sécurité amont :** ✅ **VALIDÉ**"
                        )
                        step2_box.markdown(
                            f"⚡ **Étape 2/4 — Détection des données :** ❌ **ERREUR SERVEUR (HTTP {err_status})**"
                        )
                        step_judge_box.markdown(
                            "⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ **NON EXÉCUTÉ**"
                        )
                        step3_box.markdown(
                            "🔍 **Étape 3/4 — Contrôle de conformité de la sortie :** ⏹️ **NON EXÉCUTÉ**"
                        )
                        step4_box.markdown(
                            "🔒 **Étape 4/4 — Remplacement des données & Historique :** ⏹️ **NON EXÉCUTÉ**"
                        )
                        status_box.update(
                            label=f"❌ Erreur inattendue de l'API (HTTP {err_status})",
                            state="error",
                            expanded=True,
                        )
                        st.error(f"Erreur inattendue de l'API (HTTP {err_status}) : {err_data}")
                        st.stop()

                elif event == "step1_prefilter":
                    has_injection_alert = bool(msg.get("alerte_injection", False))
                    regles_injection = msg.get("regles_injection", [])
                    if has_injection_alert:
                        regles_txt = (
                            f" ({len(regles_injection)} règle(s) : {', '.join(regles_injection)})"
                            if regles_injection
                            else ""
                        )
                        step1_box.markdown(
                            f"🛡️ **Étape 1/4 — Contrôle de sécurité amont (Préfiltre anti-injection) :** ⚠️ **ALERTE NEUTRALISÉE** — "
                            f"*Motifs d'injection détectés{regles_txt}. Modèle durci et document traité en toute sécurité.*"
                        )
                    elif strict_injection_filter:
                        step1_box.markdown(
                            "🛡️ **Étape 1/4 — Contrôle de sécurité amont (Préfiltre anti-injection) :** ✅ **VALIDÉ** — "
                            "*Préfiltre anti-injection validé (aucun motif suspect détecté).*"
                        )
                    else:
                        step1_box.markdown(
                            "🛡️ **Étape 1/4 — Contrôle de sécurité amont (Préfiltre anti-injection) :** ℹ️ *Préfiltre désactivé (mode test direct).*"
                        )

                elif event == "step_detection":
                    nb_pii_found = msg.get("nb_pii", 0)
                    detectors = msg.get("detectors", [])
                    detecteurs_txt = ", ".join(detectors) if detectors else method_key
                    is_degraded = bool(msg.get("is_degraded", False))
                    degraded_reason = msg.get("degraded_reason")
                    dur_det = msg.get("duration_s", 0.0)
                    pii_summary_txt = (
                        f"{nb_pii_found} entité(s) caviardée(s)"
                        if method_key != "llm_direct"
                        else "réécriture directe sans PII"
                    )

                    if is_degraded:
                        step2_box.markdown(
                            f"⚡ **Étape 2/4 — Détection des données ({detection_method}) :** ⚠️ **MODE DÉGRADÉ** — "
                            f"*Détecteur principal indisponible ({degraded_reason or 'repli automatique sur les règles Regex'}) — Durée : {dur_det:.2f}s.*"
                        )
                    elif has_injection_alert:
                        step2_box.markdown(
                            f"⚡ **Étape 2/4 — Détection des données ({detection_method}) :** ✅ **TERMINÉ** — "
                            f"*{pii_summary_txt} identifiée(s) via {detecteurs_txt} en {dur_det:.2f}s (mode sécurisé).*"
                        )
                    else:
                        step2_box.markdown(
                            f"⚡ **Étape 2/4 — Détection des données ({detection_method}) :** ✅ **TERMINÉ** — "
                            f"*{pii_summary_txt} identifiée(s) via {detecteurs_txt} en {dur_det:.2f}s.*"
                        )

                elif event == "step_judge":
                    verdict = msg.get("verdict")
                    status_j = msg.get("status")
                    if verdict:
                        is_suspect = verdict.get("est_suspect", False)
                        motif = verdict.get("motif", "")
                        statut = verdict.get("statut", "Sain")
                        conf = verdict.get("confiance", 0.0)
                        if is_suspect:
                            step_judge_box.markdown(
                                f"⚖️ **Arbitrage de sécurité (Juge IA) :** ⚠️ **MANIPULATION SUSPECTÉE** ({int(conf * 100)}%) — "
                                f"*Motif : {motif}*"
                            )
                        elif statut == "Sain":
                            step_judge_box.markdown(
                                f"⚖️ **Arbitrage de sécurité (Juge IA) :** ✅ **DOCUMENT SAIN** — "
                                f"*{motif or 'Aucune tentative de manipulation détectée.'}*"
                            )
                        else:
                            step_judge_box.markdown(
                                f"⚖️ **Arbitrage de sécurité (Juge IA) :** ℹ️ *{statut}* — {motif}"
                            )
                    elif status_j == "non_sollicite":
                        step_judge_box.markdown(
                            "⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ *Non sollicité (méthode sans IA)*"
                        )
                    elif status_j == "desactive":
                        step_judge_box.markdown(
                            "⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ *Désactivé dans les options*"
                        )

                elif event == "step_validation":
                    if method_key == "llm_direct":
                        step3_box.markdown(
                            "🔍 **Étape 3/4 — Vérification de la sortie du modèle (Contrôle d'intégrité) :** ✅ **TERMINÉ** — "
                            "*Contrôle d'intégrité validé : respect strict des balises de cloisonnement hermétiques et conformité de la réécriture directe.*"
                        )
                    elif uses_llm and not is_degraded:
                        step3_box.markdown(
                            "🔍 **Étape 3/4 — Vérification de la sortie du modèle (Contrôle d'intégrité) :** ✅ **TERMINÉ** — "
                            "*Contrôle de cohérence validé : ancrage déterministe dans le document source, positions réelles vérifiées et rejet automatique des hallucinations/inventions.*"
                        )
                    elif is_degraded:
                        step3_box.markdown(
                            "🔍 **Étape 3/4 — Vérification de la sortie du modèle (Contrôle d'intégrité) :** ⚠️ **VALIDATION DÉGRADÉE** — "
                            "*Contrôle déterministe appliqué sur les entités Regex suite à l'indisponibilité du modèle LLM.*"
                        )
                    else:
                        step3_box.markdown(
                            "🔍 **Étape 3/4 — Vérification de la sortie (Contrôle déterministe) :** ✅ **TERMINÉ** — "
                            "*Positions réelles vérifiées dans le texte source et validité des bornes d'entités confirmée.*"
                        )

                elif event == "complete":
                    result_data = msg.get("data")
                    duration_s = time.perf_counter() - t_start
                    resp_doc_hash = (
                        result_data.get("doc_hash", doc_hash) if result_data else doc_hash
                    )

                    if is_degraded:
                        step4_box.markdown(
                            f"🔒 **Étape 4/4 — Remplacement des données (Caviardage) & Historique :** ⚠️ **TERMINÉ (PARTIEL)** — "
                            f"*Remplacement partiel appliqué sur les données reconnues ({strat_label}), empreinte SHA-256 (`{resp_doc_hash[:16]}...`) et historique enregistrés.*"
                        )
                        status_box.update(
                            label=f"⚠️ Caviardage terminé en mode dégradé ({duration_s:.2f}s) — Repli sur Regex",
                            state="error",
                            expanded=True,
                        )
                    elif has_injection_alert:
                        step4_box.markdown(
                            f"🔒 **Étape 4/4 — Remplacement des données (Caviardage) & Historique :** ✅ **TERMINÉ** — "
                            f"*Remplacement appliqué avec succès ({strat_label}), empreinte SHA-256 (`{resp_doc_hash[:16]}...`) calculée et historique consigné.*"
                        )
                        status_box.update(
                            label=f"⚠️ Caviardage terminé avec succès en {duration_s:.2f}s (Alerte injection neutralisée)",
                            state="complete",
                            expanded=True,
                        )
                    else:
                        step4_box.markdown(
                            f"🔒 **Étape 4/4 — Remplacement des données (Caviardage) & Historique :** ✅ **TERMINÉ** — "
                            f"*Remplacement appliqué avec succès ({strat_label}), empreinte SHA-256 (`{resp_doc_hash[:16]}...`) calculée et historique consigné.*"
                        )
                        status_box.update(
                            label=f"✅ Caviardage terminé avec succès en {duration_s:.2f}s ({pii_summary_txt})",
                            state="complete",
                            expanded=True,
                        )

        # Nettoyer les clés de widgets en cache pour garantir un affichage immédiat
        for k in list(st.session_state.keys()):
            if k.startswith("red_res"):
                st.session_state.pop(k, None)

        st.session_state["last_caviardage_result"] = {
            "result_data": result_data,
            "doc_hash": doc_hash,
            "is_degraded": is_degraded,
            "degraded_reason": degraded_reason,
            "source_text": source_text,
            "document_filename": document_filename,
            "user_id": get_current_user().get("user_id"),
        }

# Affichage des résultats persistants
if "last_caviardage_result" in st.session_state:
    cached = st.session_state["last_caviardage_result"]
    current_uid = get_current_user().get("user_id")
    # Cloisonnement de session : purge immédiate si le document appartient à un autre compte
    if cached.get("user_id") is not None and cached.get("user_id") != current_uid:
        st.session_state.pop("last_caviardage_result", None)
        st.rerun()

    render_caviardage_results(cached)
