import hashlib
import html
import time

import streamlit as st

from utils.api_client import api_client
from utils.auth_guard import check_authentication, get_current_user, render_user_sidebar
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

# Libelle affiche -> valeur attendue par l'API (champ detection_method)
DETECTION_METHODS = {
    "Hybride (Regex + LLM + NER)": "hybrid",
    "Regex + LLM (sans NER)": "llm",
    "Regex + NER local (sans LLM)": "ner",
    "Regex seules (Normées)": "regex",
    "Caviardage direct par LLM (sans PII)": "llm_direct",
}


# Configuration des styles par thématique
THEMATIC_STYLES = {
    "Identite": {
        "types": {
            "PERSON",
            "PRENOM",
            "NOM",
            "DATE_NAISSANCE",
            "SEXE",
            "NATIONALITE",
            "PUBLIC_FIGURE",
            "RELATIVE",
        },
        "bg": "#dbeafe",
        "border": "#3b82f6",
        "text": "#1e40af",
        "label": "🔵 Identité",
    },
    "Contact": {
        "types": {
            "EMAIL",
            "TELEPHONE",
            "ADRESSE_POSTALE",
            "VILLE",
            "CODE_POSTAL",
            "COORDONNEES_GPS",
            "LOCATION",
        },
        "bg": "#d1fae5",
        "border": "#10b981",
        "text": "#065f46",
        "label": "🟢 Contact",
    },
    "Finances": {
        "types": {"IBAN", "CARTE_BANCAIRE", "REMUNERATION", "COMPTE_BANCAIRE"},
        "bg": "#f3e8ff",
        "border": "#a855f7",
        "text": "#6b21a8",
        "label": "🟣 Finances",
    },
    "Officiel": {
        "types": {
            "SECURITE_SOCIALE",
            "PASSEPORT",
            "CARTE_IDENTITE",
            "PERMIS_CONDUIRE",
            "PLAQUE_IMMATRICULATION",
            "INTERNAL_ID",
            "AUTRE_IDENTIFIANT",
        },
        "bg": "#fee2e2",
        "border": "#ef4444",
        "text": "#991b1b",
        "label": "🔴 Identifiants",
    },
    "Professionnel": {
        "types": {"ENTREPRISE", "POSTE", "NUMERO_ETUDIANT"},
        "bg": "#fef3c7",
        "border": "#f59e0b",
        "text": "#92400e",
        "label": "🟡 Emploi / Études",
    },
    "Systeme": {
        "types": {"ADRESSE_IP", "IDENTIFIANT_CONNEXION"},
        "bg": "#f1f5f9",
        "border": "#64748b",
        "text": "#334155",
        "label": "⚪ Système",
    },
}

# Configuration des styles par niveau de confiance
CONFIDENCE_STYLES = {
    "certain": {
        "min": 0.95,
        "max": 1.01,
        "bg": "#dcfce7",
        "border": "#22c55e",
        "text": "#15803d",
        "badge": "🟢 Certain (95–100%)",
    },
    "contextuel": {
        "min": 0.80,
        "max": 0.95,
        "bg": "#e0e7ff",
        "border": "#6366f1",
        "text": "#3730a3",
        "badge": "🔵 IA Contextuel (80–94%)",
    },
    "precaution": {
        "min": 0.0,
        "max": 0.80,
        "bg": "#ffedd5",
        "border": "#f97316",
        "text": "#9a3412",
        "badge": "🟠 Précaution (<80%)",
    },
}

# Configuration des styles par type de détecteur
DETECTOR_STYLES = {
    "regex": {
        "bg": "#cffafe",
        "border": "#06b6d4",
        "text": "#0e7490",
        "label": "⚡ Regex (Règles exactes)",
        "tag": "[Regex]",
    },
    "llm": {
        "bg": "#ede9fe",
        "border": "#8b5cf6",
        "text": "#5b21b6",
        "label": "🤖 LLM (Modèle de langage)",
        "tag": "[LLM]",
    },
    "ner": {
        "bg": "#fef08a",
        "border": "#eab308",
        "text": "#854d0e",
        "label": "🏷️ NER (spaCy local)",
        "tag": "[NER]",
    },
    "default": {
        "bg": "#f1f5f9",
        "border": "#94a3b8",
        "text": "#334155",
        "label": "⚪ Inconnu / Autre",
        "tag": "[Autre]",
    },
}


def _normalize_detector_key(detector: str) -> str:
    """Normalise le nom du détecteur vers la clé de style."""
    d = (detector or "").lower()
    if "regex" in d:
        return "regex"
    if "llm" in d:
        return "llm"
    if "ner" in d or "spacy" in d:
        return "ner"
    return "default"


def resolve_entity_style(
    pii_type: str,
    confidence: float,
    mode: str,
    detector: str = "Inconnu",
) -> tuple[dict, str]:
    """Retourne le style CSS et l'étiquette selon le mode choisi ('thematic', 'confidence' ou 'detector')."""
    if mode == "thematic":
        for _cat, cfg in THEMATIC_STYLES.items():
            if pii_type in cfg["types"]:
                return cfg, f"[{pii_type}]"
        return {"bg": "#f1f5f9", "border": "#94a3b8", "text": "#334155"}, f"[{pii_type}]"
    elif mode == "detector":
        key = _normalize_detector_key(detector)
        cfg = DETECTOR_STYLES.get(key, DETECTOR_STYLES["default"])
        return cfg, cfg["tag"]
    else:  # mode == "confidence"
        conf_pct = f"{confidence * 100:.0f}%"
        if confidence >= 0.95:
            return CONFIDENCE_STYLES["certain"], f"[{conf_pct}]"
        elif confidence >= 0.80:
            return CONFIDENCE_STYLES["contextuel"], f"[{conf_pct}]"
        else:
            return CONFIDENCE_STYLES["precaution"], f"[{conf_pct}]"


def build_bimodal_highlighted_html(
    source_text: str, entities: list[dict], color_mode: str = "thematic"
) -> str:
    """Construit le document HTML sécurisé avec surlignage bimodal sans chevauchement."""
    if not entities:
        return (
            f"<div style='white-space: pre-wrap; font-family: monospace; padding: 12px; "
            f"border: 1px solid #e2e8f0; border-radius: 8px; background-color: #f8fafc;'>"
            f"{html.escape(source_text)}</div>"
        )

    # Trier les entités par début croissant
    sorted_entities = sorted(entities, key=lambda x: x.get("debut", 0))

    html_parts = []
    cursor = 0
    for ent in sorted_entities:
        deb = ent.get("debut", 0)
        fin = ent.get("fin", 0)
        if deb < cursor or deb >= len(source_text) or fin > len(source_text):
            continue

        pii_type = ent.get("type", "PII")
        conf_val = float(ent.get("confiance", 1.0))
        detector = ent.get("detecteur", "Inconnu")
        style, tag = resolve_entity_style(pii_type, conf_val, color_mode, detector=detector)

        # Texte normal précédant
        html_parts.append(html.escape(source_text[cursor:deb]))

        # Segment surligné avec infobulle descriptive
        chunk = html.escape(source_text[deb:fin])
        tooltip = f"Type: {pii_type} | Confiance: {conf_val * 100:.0f}% | Détecteur: {detector}"
        badge_html = (
            f"<mark style='background-color: {style['bg']}; color: {style['text']}; "
            f"border: 1px solid {style['border']}; border-radius: 4px; padding: 2px 5px; margin: 0 1px;' "
            f"title='{tooltip}'>"
            f"<strong>{chunk}</strong> "
            f"<span style='font-size: 0.72em; opacity: 0.85; padding-left: 2px;'>{tag}</span>"
            f"</mark>"
        )
        html_parts.append(badge_html)
        cursor = fin

    html_parts.append(html.escape(source_text[cursor:]))
    body = "".join(html_parts)
    return (
        f"<div style='white-space: pre-wrap; font-family: -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif; "
        f"font-size: 0.92rem; line-height: 1.6; max-height: 350px; overflow-y: auto; padding: 12px; "
        f"border: 1px solid #cbd5e1; border-radius: 8px; background-color: #f8fafc;'>{body}</div>"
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
                "pseudonymization"
                if "Pseudonymisation" in redaction_strategy_option
                else "masking"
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
            strat_label = "Masquage par balises" if selected_strategy == "masking" else "Pseudonymisation réaliste"
            uses_llm = method_key in {"hybrid", "llm", "llm_direct"}

            if method_key == "hybrid":
                method_desc = (
                    "Recherche conjointe par règles automatiques (NIR, IBAN...), "
                    "modèle d'IA souverain (noms, adresses, contexte) et outil linguistique local (spaCy)"
                )
            elif method_key == "llm":
                method_desc = (
                    "Recherche déterministe des identifiants et analyse sémantique par le modèle d'IA"
                )
            elif method_key == "ner":
                method_desc = (
                    "Reconnaissance linguistique par le modèle local spaCy combinée aux règles automatiques"
                )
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
                step_judge_box.markdown("⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ *Non sollicité (méthode sans IA)*")
            elif not enable_llm_judge:
                step_judge_box.markdown("⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ *Désactivé dans les options*")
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

            for msg in api_client.post_stream("/api/v1/sanitize/stream", json=payload, timeout=client_timeout):
                event = msg.get("event")

                if event == "error":
                    err_status = msg.get("status_code", 0)
                    err_data = msg.get("data")
                    if err_status == 400:
                        err_msg = err_data.get("detail", str(err_data)) if isinstance(err_data, dict) else str(err_data)
                        step1_box.markdown("🛡️ **Étape 1/4 — Contrôle de sécurité :** ❌ **REQUÊTE INVALIDE (HTTP 400)**")
                        step2_box.markdown("⚡ **Étape 2/4 — Détection des données :** ⏹️ **NON EXÉCUTÉ**")
                        step_judge_box.markdown("⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ **NON EXÉCUTÉ**")
                        step3_box.markdown("🔍 **Étape 3/4 — Contrôle de conformité de la sortie :** ⏹️ **NON EXÉCUTÉ**")
                        step4_box.markdown("🔒 **Étape 4/4 — Remplacement des données & Historique :** ⏹️ **NON EXÉCUTÉ**")
                        status_box.update(label="❌ Requête invalide (HTTP 400)", state="error", expanded=True)
                        st.error(f"**Erreur 400 (Requête invalide) :** {err_msg}")
                        st.stop()
                    elif err_data == "Timeout":
                        step1_box.markdown("🛡️ **Étape 1/4 — Contrôle de sécurité amont :** ✅ **VALIDÉ**")
                        step2_box.markdown(
                            f"⚡ **Étape 2/4 — Détection des données :** ⏱️ **ÉCHEC (DÉLAI DÉPASSÉ)** — "
                            f"*Le serveur backend n'a pas répondu dans le délai configuré ({int(configured_timeout)}s).* "
                            f"Vérifiez qu'Ollama est actif."
                        )
                        step_judge_box.markdown("⚖️ **Arbitrage de sécurité (Juge IA) :** ⏱️ **NON EXÉCUTÉ**")
                        step3_box.markdown("🔍 **Étape 3/4 — Contrôle de conformité de la sortie :** ⏱️ **NON EXÉCUTÉ**")
                        step4_box.markdown(
                            "🔒 **Étape 4/4 — Remplacement des données & Historique :** ⏹️ **NON EXÉCUTÉ** — "
                            "*Opération interrompue suite au dépassement du délai d'attente.*"
                        )
                        status_box.update(label=f"⏱️ Délai d'attente dépassé ({int(configured_timeout)}s)", state="error", expanded=True)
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
                        step2_box.markdown("⚡ **Étape 2/4 — Détection des données :** ⏹️ **NON DÉMARRÉ**")
                        step_judge_box.markdown("⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ **NON DÉMARRÉ**")
                        step3_box.markdown("🔍 **Étape 3/4 — Contrôle de conformité de la sortie :** ⏹️ **NON DÉMARRÉ**")
                        step4_box.markdown("🔒 **Étape 4/4 — Remplacement des données & Historique :** ⏹️ **NON DÉMARRÉ**")
                        status_box.update(label="❌ Connexion impossible au serveur backend", state="error", expanded=True)
                        st.error(
                            f"**Impossible de joindre le backend FastAPI sur `{api_client.base_url}` :** `{err_data}`\n\n"
                            "Assurez-vous que le serveur backend est bien démarré (`uv run --project backend python backend/src/main.py`)."
                        )
                        st.stop()
                    else:
                        step1_box.markdown("🛡️ **Étape 1/4 — Contrôle de sécurité amont :** ✅ **VALIDÉ**")
                        step2_box.markdown(f"⚡ **Étape 2/4 — Détection des données :** ❌ **ERREUR SERVEUR (HTTP {err_status})**")
                        step_judge_box.markdown("⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ **NON EXÉCUTÉ**")
                        step3_box.markdown("🔍 **Étape 3/4 — Contrôle de conformité de la sortie :** ⏹️ **NON EXÉCUTÉ**")
                        step4_box.markdown("🔒 **Étape 4/4 — Remplacement des données & Historique :** ⏹️ **NON EXÉCUTÉ**")
                        status_box.update(label=f"❌ Erreur inattendue de l'API (HTTP {err_status})", state="error", expanded=True)
                        st.error(f"Erreur inattendue de l'API (HTTP {err_status}) : {err_data}")
                        st.stop()

                elif event == "step1_prefilter":
                    has_injection_alert = bool(msg.get("alerte_injection", False))
                    regles_injection = msg.get("regles_injection", [])
                    if has_injection_alert:
                        regles_txt = f" ({len(regles_injection)} règle(s) : {', '.join(regles_injection)})" if regles_injection else ""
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
                        step_judge_box.markdown("⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ *Non sollicité (méthode sans IA)*")
                    elif status_j == "desactive":
                        step_judge_box.markdown("⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ *Désactivé dans les options*")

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
                    resp_doc_hash = result_data.get("doc_hash", doc_hash) if result_data else doc_hash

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

    res_data = cached["result_data"]
    res_hash = cached["doc_hash"]
    res_degraded = cached["is_degraded"]
    res_reason = cached["degraded_reason"]
    res_source_text = cached["source_text"]
    res_filename = cached["document_filename"]

    # Affichage des alertes de statut
    if res_degraded:
        extra_msg = f"\n\n*Motif : {res_reason}*" if res_reason else ""
        used = ", ".join(res_data.get("detecteurs_utilises", [])) or "aucun"
        st.error(
            "⚠️ **Alerte de Sécurité : Mode dégradé actif (Anonymisation partielle)**\n\n"
            "Un détecteur requis par la méthode choisie (le LLM en mode Hybride ou Regex + LLM, ou le NER en mode Regex + NER) "
            "n'a pas pu répondre ou est indisponible. Seuls les détecteurs suivants ont été exécutés : "
            f"**{used}**.\n\n"
            "**ATTENTION :** Les données contextuelles (noms, prénoms, adresses, communes...) "
            "ne sont PAS intégralement caviardées. Ne diffusez pas ce document sans révision manuelle préalable."
            + extra_msg
        )
    else:
        used_detectors = res_data.get("detecteurs_utilises") or []
        detectors_str = ", ".join(used_detectors) if used_detectors else "aucun"
        pii_list = res_data.get("pii_detectees") or []

        if "LlmDirectRedactor" in used_detectors:
            st.success(
                f"Document caviarde avec succes ! Empreinte SHA-256 : `{res_hash[:16]}...`\n\n"
                f"- **Méthode d'exécution :** Caviardage direct par modèle de langage en une passe\n"
                f"- **Moteur d'inférence mobilisé :** `{detectors_str}`\n"
                f"- **Mode opératoire :** Réécriture directe sans extraction intermédiaire d'entités PII\n"
                f"- **Empreinte SHA-256 complète :** `{res_hash}`"
            )
        else:
            types_detected = sorted({p.get("type") for p in pii_list})
            types_str = ", ".join(types_detected) if types_detected else "Aucun"
            st.success(
                f"Document caviarde avec succes ! Empreinte SHA-256 : `{res_hash[:16]}...`\n\n"
                f"- **Moteurs d'analyse mobilisés :** `{detectors_str}`\n"
                f"- **Entités personnelles identifiées :** **{len(pii_list)}** (catégories : *{types_str}*)\n"
                f"- **Empreinte SHA-256 complète :** `{res_hash}`"
            )

    # Affichage de l'alerte Préfiltre Anti-Injection si détectée
    if res_data.get("alerte_injection"):
        regles = res_data.get("regles_injection", [])
        regles_str = f" : `{', '.join(regles)}`" if regles else ""
        st.warning(
            f"🛡️ **Sécurité Anti-Injection :** ⚠️ Des motifs d'instructions cachées ont été interceptés par le préfiltre{regles_str}.\n\n"
            f"Conformément à la politique de résilience, les défenses du modèle ont été renforcées "
            f"et le document a été caviardé en toute sécurité sans bloquer le pipeline."
        )

    # Affichage du verdict du Juge LLM si disponible
    judge_verdict = res_data.get("verdict_juge")
    if judge_verdict:
        is_suspect = judge_verdict.get("est_suspect", False)
        motif = judge_verdict.get("motif", "")
        statut = judge_verdict.get("statut", "Sain")
        conf = judge_verdict.get("confiance", 0.0)
        if is_suspect:
            st.warning(
                f"🛡️ **Arbitrage de sécurité (Juge IA) :** ⚠️ **Tentative de manipulation suspectée** "
                f"(confiance: {int(conf * 100)}%) — *{motif}*.\n\n"
                f"Conformément à la politique de sécurité non-bloquante, le caviardage a été mené à son terme "
                f"et cet événement a été consigné dans le registre d'audit pour les superviseurs."
            )
        elif statut == "Sain":
            st.caption(f"🛡️ **Juge de sécurité IA :** ✅ Document évalué comme sain (*{motif}*).")

    st.markdown("### 3. Résultats du caviardage")

    tab_compare, tab_pii, tab_export = st.tabs(
        [
            "Comparaison Avant / Après",
            "Entites PII Detectées",
            "Export & Téléchargement",
        ]
    )

    is_direct_llm = "LlmDirectRedactor" in (res_data.get("detecteurs_utilises") or [])
    if is_direct_llm:
        # En mode LLM direct, le format demandé a été directement produit par le modèle en une passe
        txt_displayed = res_data.get("txt_caviarde") or res_data.get("txt_masque", "")
        use_pseudonyms = False
    else:
        # Sélecteur de représentation bimodal instantané (généré en mémoire sans ré-appel LLM)
        with st.container(border=True):
            col_strat, col_info_strat = st.columns([3, 2])
            with col_strat:
                active_view_mode = st.radio(
                    "**Format d'anonymisation affiché (instantané) :**",
                    [
                        "🏷️ Balises indexées (ex: [NOM_1], [NIR_1], [EMAIL_1])",
                        "👤 Pseudonymisation cohérente (ex: Martin, 01 99 00 11 22...)",
                    ],
                    horizontal=True,
                    key="active_redaction_view",
                    help="Basculez instantanément entre masquage et pseudonymisation sans réexécuter l'analyse LLM.",
                )
            with col_info_strat:
                if "Pseudonymisation" in active_view_mode:
                    st.caption(
                        "✨ **Mode Pseudonymisation actif :** Données synthétiques réalistes garantissant la fluidité du texte et la cohérence des identités."
                    )
                else:
                    st.caption(
                        "🏷️ **Mode Balises actif :** Remplacement formel par étiquettes catégorielles indexées pour un audit visuel immédiat."
                    )

        use_pseudonyms = "Pseudonymisation" in active_view_mode
        txt_displayed = (
            res_data.get("txt_pseudonymise")
            if use_pseudonyms and res_data.get("txt_pseudonymise")
            else (res_data.get("txt_masque") or res_data.get("txt_caviarde", ""))
        )

    with tab_compare:
        piis = res_data.get("pii_detectees") or res_data.get("pii_detectées") or []

        # Contrôles de surlignage bimodal
        col_ctrl1, col_ctrl2 = st.columns([1, 2])
        with col_ctrl1:
            highlight_enabled = st.toggle(
                "🎨 Surligner les données personnelles",
                value=True,
                key="hl_toggle",
                help="Colore les données identifiées directement dans le texte d'origine.",
            )
        with col_ctrl2:
            if highlight_enabled and piis:
                hl_mode = st.radio(
                    "Mode de coloration :",
                    ["Par thématique de PII", "Par niveau de confiance", "Par type de détecteur"],
                    horizontal=True,
                    key="hl_mode_radio",
                )
            else:
                hl_mode = "Par thématique de PII"

        # Légende dynamique des couleurs
        if highlight_enabled and piis:
            if hl_mode == "Par thématique de PII":
                legend_items = " • ".join(
                    f"<span style='background-color: {s['bg']}; color: {s['text']}; border: 1px solid {s['border']}; "
                    f"border-radius: 4px; padding: 1px 6px; font-weight: 500; font-size: 0.8rem;'>{s['label']}</span>"
                    for s in THEMATIC_STYLES.values()
                )
                st.caption(f"**Légende thématique :** {legend_items}", unsafe_allow_html=True)
            elif hl_mode == "Par type de détecteur":
                legend_items = " • ".join(
                    f"<span style='background-color: {s['bg']}; color: {s['text']}; border: 1px solid {s['border']}; "
                    f"border-radius: 4px; padding: 1px 6px; font-weight: 500; font-size: 0.8rem;'>{s['label']}</span>"
                    for k, s in DETECTOR_STYLES.items()
                    if k != "default"
                )
                st.caption(f"**Légende détecteurs :** {legend_items}", unsafe_allow_html=True)
            else:
                legend_items = " • ".join(
                    f"<span style='background-color: {s['bg']}; color: {s['text']}; border: 1px solid {s['border']}; "
                    f"border-radius: 4px; padding: 1px 6px; font-weight: 500; font-size: 0.8rem;'>{s['badge']}</span>"
                    for s in CONFIDENCE_STYLES.values()
                )
                st.caption(f"**Légende de confiance :** {legend_items}", unsafe_allow_html=True)

        col_orig, col_redacted = st.columns(2)
        with col_orig:
            st.markdown("**Texte d'origine :**")
            if highlight_enabled and piis:
                if hl_mode == "Par thématique de PII":
                    mode_key = "thematic"
                elif hl_mode == "Par type de détecteur":
                    mode_key = "detector"
                else:
                    mode_key = "confidence"
                html_highlighted = build_bimodal_highlighted_html(
                    res_source_text, piis, color_mode=mode_key
                )
                st.markdown(html_highlighted, unsafe_allow_html=True)
            else:
                st.text_area("Texte d'origine", value=res_source_text, height=350, key="orig_res")
        with col_redacted:
            strategy_label = "Pseudonymes" if use_pseudonyms else "Balises"
            st.markdown(f"**Texte caviardé ({strategy_label}) :**")
            active_key = f"red_res_{res_hash[:8]}_{'pseudo' if use_pseudonyms else 'mask'}"
            st.text_area(
                "Texte caviardé",
                value=txt_displayed,
                height=350,
                key=active_key,
            )

    with tab_pii:
        piis = res_data.get("pii_detectees") or res_data.get("pii_detectées") or []
        st.markdown(f"**Nombre d'entités sensibles identifiées :** `{len(piis)}`")

        # --- Encadré pédagogique explicatif sur l'indice de confiance ---
        with st.expander(
            "ℹ️ Comprendre l'indice de confiance et les choix d'anonymisation", expanded=False
        ):
            st.markdown(
                """
                **L'indice de confiance (70% à 100%)** reflète le niveau de certitude du système dans l'identification d'une donnée personnelle (PII).

                * 🟢 **95% à 100% — Certitude absolue (Normes officielles) :**
                  Données validées par des contrôles d'intégrité stricts (format officiel d'email/téléphone, clé de contrôle de carte bancaire, IBAN ou numéro de Sécurité sociale).
                * 🔵 **80% à 94% — Confiance contextuelle élevée (IA souveraine & Sémantique) :**
                  Noms, prénoms, fonctions professionnelles ou entreprises repérés par nos modèles linguistiques locaux selon le contexte de la phrase.
                * 🟠 **70% à 79% — Alerte & Caviardage de précaution (Protection maximale) :**
                  Chaîne ressemblant fortement à un identifiant personnel mais comportant une possible anomalie formelle ou clé invalide.
                """
            )

        if piis:
            # Mise en forme dans un tableau bimodal
            table_data = [
                {
                    "Type de PII": p["type"],
                    "Valeur originale": p.get("valeur", "***"),
                    "Balise indexée": p.get("masque", "[MASQUE]"),
                    "Pseudonyme crédible": p.get("pseudonyme", p.get("masque", "[MASQUE]")),
                    "Position": f"[{p.get('debut')}:{p.get('fin')}]",
                    "Détecteur": p.get("detecteur", "Inconnu"),
                    "Confiance": f"{float(p.get('confiance', 1.0)) * 100:.0f}%",
                }
                for p in piis
            ]
            st.dataframe(table_data, use_container_width=True)
        else:
            used_detectors = res_data.get("detecteurs_utilises") or []
            if "LlmDirectRedactor" in used_detectors:
                st.info(
                    "ℹ️ **Caviardage direct par LLM en une passe (sans extraction de PII) :** "
                    "Le document a été réécrit et anonymisé directement par le modèle de langage en préservant la fluidité textuelle, "
                    "sans passer par une table intermédiaire d'entités PII."
                )
            else:
                st.info("Aucune donnée personnelle n'a été détectée dans le document.")

    with tab_export:
        st.markdown("#### Télécharger le document caviardé")
        st.write(
            "Le document anonymisé peut être téléchargé directement. Conformément à la politique "
            "de confidentialité, aucun texte brut n'est conservé en base de donnees."
        )
        output_filename = f"caviarde_{res_filename}"
        if res_degraded:
            st.warning(
                "⚠️ **Mode dégradé détecté :** le caviardage est incomplet et ne protège pas toutes les PII."
            )
            confirm_download = st.checkbox(
                "Je confirme avoir conscience que ce document est incomplet et peut contenir des PII résiduelles.",
                key="confirm_degraded_download",
            )
            if confirm_download:
                st.download_button(
                    label=f"Télécharger {output_filename} (Version partielle)",
                    data=txt_displayed,
                    file_name=output_filename,
                    mime="text/plain",
                    type="primary",
                )
            else:
                st.info(
                    "Cochez la case de confirmation ci-dessus pour débloquer le téléchargement."
                )
        else:
            st.download_button(
                label=f"Télécharger {output_filename}",
                data=txt_displayed,
                file_name=output_filename,
                mime="text/plain",
                type="primary",
            )
