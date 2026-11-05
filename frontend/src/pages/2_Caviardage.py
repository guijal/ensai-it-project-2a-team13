import hashlib
import html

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


def resolve_entity_style(pii_type: str, confidence: float, mode: str) -> tuple[dict, str]:
    """Retourne le style CSS et l'étiquette selon le mode choisi ('thematic' ou 'confidence')."""
    if mode == "thematic":
        for _cat, cfg in THEMATIC_STYLES.items():
            if pii_type in cfg["types"]:
                return cfg, f"[{pii_type}]"
        return {"bg": "#f1f5f9", "border": "#94a3b8", "text": "#334155"}, f"[{pii_type}]"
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
        style, tag = resolve_entity_style(pii_type, conf_val, color_mode)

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
        "Chef de projet Data au sein de l'entreprise Orange Business Services, ancien etudiant ENSAI (matricule 221045678).\n"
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
        "- Email principal : jean.dupont@ensai.fr | Contact d'urgence : Sophie Martin (sophie.martin@wanadoo.fr, 01 40 50 60 70)\n"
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
            help=(
                "Hybride : combine les motifs stricts (IBAN, NIR, etc.), le LLM et le NER pour le texte libre (noms, adresses).\n"
                "Regex + LLM : combine les motifs stricts et le LLM pour le texte libre, sans passer par le modele NER local.\n"
                "Regex + NER : modele de reconnaissance d'entites local (spaCy), rapide et sans appel au LLM.\n"
                "Regex seules : deterministe et ultra-rapide, sans appel au modele de langage."
            ),
        )

        with st.expander("Paramètres de sécurité"):
            strict_injection_filter = st.checkbox(
                "Activer le filtre préventif anti-injection (Couche 2)",
                value=True,
                help="Intercepte les motifs malveillants visant à manipuler le LLM.",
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
            "redaction_strategy": "masking",
            "injection_filter": strict_injection_filter,
            "user_id": get_current_user().get("user_id"),
            "user_email": get_current_user().get("email"),
            "user_organisation": get_current_user().get("organisation", ""),
        }

        with st.spinner("Traitement en cours (anti-injection, détection et substitution)..."):
            # Appel API vers le backend avec le timeout configure par l'utilisateur
            configured_timeout = float(st.session_state.get("llm_timeout", 90))
            client_timeout = max(240.0, configured_timeout + 30.0)
            response = api_client.post("/api/v1/sanitize", json=payload, timeout=client_timeout)

            result_data = None
            is_degraded = False
            degraded_reason = None

            if response.get("status_code") == 200:
                result_data = response.get("data")
                is_degraded = bool(result_data.get("mode_degrade", False))
                degraded_reason = result_data.get("degraded_reason")
            elif response.get("status_code") == 400:
                # Alerte de sécurité : le backend a rejeté le document pour l'analyse LLM (couche 2) (INJ-3)
                st.error(
                    "**ALERTE SECURITE - ANALYSE LLM BLOQUÉE (Couche 2/3)**\n\n"
                    "Le document soumis contient des motifs incompatibles avec le traitement par modèle de langage (*Prompt Injection*). "
                    "L'appel au modèle a été interrompu par précaution."
                )
                st.info(
                    "💡 **Alternative pour document légitime (faux positif) :** "
                    "Vous pouvez sélectionner la méthode **Expressions régulières (Regex)** "
                    "dans les paramètres ci-dessus pour anonymiser ce document de manière déterministe sans faire appel au LLM."
                )
                logger.warning(f"Prompt injection intercepted for doc {doc_hash[:8]}")
                st.stop()
            elif response.get("data") == "Timeout":
                st.error(
                    f"**Délai d'attente dépassé ({int(configured_timeout)}s)**\n\n"
                    "Le serveur backend n'a pas répondu dans le temps imparti. Vérifiez qu'Ollama est actif "
                    "et que le modèle répond via le bouton de test dans **Configuration**."
                )
                st.stop()
            elif response.get("status_code") == 0:
                st.error(
                    f"**Impossible de joindre le backend FastAPI sur `{api_client.base_url}` :** "
                    f"`{response.get('data')}`\n\n"
                    "Assurez-vous que le serveur backend est bien démarré (`uv run --project backend python backend/src/main.py`)."
                )
                st.stop()
            else:
                st.error(
                    f"Erreur inattendue de l'API (HTTP {response.get('status_code')}) : {response.get('data')}"
                )
                st.stop()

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
        }

# Affichage des résultats persistants
if "last_caviardage_result" in st.session_state:
    cached = st.session_state["last_caviardage_result"]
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
        st.success(f"Document caviarde avec succes ! Empreinte SHA-256 : `{res_hash[:16]}...`")

    st.markdown("### 3. Résultats du caviardage")

    tab_compare, tab_pii, tab_export = st.tabs(
        [
            "Comparaison Avant / Après",
            "Entites PII Detectées",
            "Export & Téléchargement",
        ]
    )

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
                    ["Par thématique de PII", "Par niveau de confiance"],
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
                mode_key = "thematic" if hl_mode == "Par thématique de PII" else "confidence"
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
            st.session_state[active_key] = txt_displayed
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
