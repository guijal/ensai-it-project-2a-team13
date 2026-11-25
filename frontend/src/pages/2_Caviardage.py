import hashlib

import streamlit as st

from utils.auth_guard import check_authentication, get_current_user, render_user_sidebar
from utils.caviardage_results import render_caviardage_results
from utils.caviardage_stream_ui import run_caviardage_stream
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

            result_data, is_degraded, degraded_reason = run_caviardage_stream(
                payload=payload,
                doc_hash=doc_hash,
                detection_method=detection_method,
                method_key=method_key,
                method_desc=method_desc,
                strat_label=strat_label,
                uses_llm=uses_llm,
                enable_llm_judge=enable_llm_judge,
                strict_injection_filter=strict_injection_filter,
                status_box=status_box,
                step1_box=step1_box,
                step2_box=step2_box,
                step_judge_box=step_judge_box,
                step3_box=step3_box,
                step4_box=step4_box,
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
