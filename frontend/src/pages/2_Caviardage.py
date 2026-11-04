import hashlib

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

# Libelle affiche -> valeur attendue par l'API (champ detection_method)
DETECTION_METHODS = {
    "Hybride (Regex + LLM + NER)": "hybrid",
    "Regex + LLM (sans NER)": "llm",
    "Regex + NER local (sans LLM)": "ner",
    "Regex seules (Normées)": "regex",
}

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
            source_text = uploaded_file.read().decode("utf-8", errors="replace")
            document_filename = uploaded_file.name
            st.success(f"Fichier charge : `{document_filename}` ({len(source_text)} caracteres)")
            st.text_area(
                "Apercu du contenu importe :", value=source_text, height=200, disabled=True
            )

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

        redaction_strategy = st.radio(
            "Strategie de caviardage :",
            [
                "Balises indexées (ex: [NOM_1], [NIR_1])",
                "Pseudonymisation cohérente",
            ],
            help=(
                "Balises : masquage explicite par etiquettes numerotées.\n"
                "Pseudonymisation : remplacement par des données synthétiques crédibles "
                "avec maintien de la cohérence dans tout le texte."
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
            f"Method: {detection_method}, Strategy: {redaction_strategy}"
        )

        doc_hash = hashlib.sha256(source_text.encode("utf-8")).hexdigest()

        payload = {
            "text": source_text,
            "filename": document_filename,
            "detection_method": DETECTION_METHODS[detection_method],
            "redaction_strategy": "masking" if "Balises" in redaction_strategy else "pseudonym",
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
                # Alerte de securite : le backend a rejete le document (couche 2)
                st.error(
                    "**ALERTE SECURITE - TENTATIVE D'INJECTION DETECTEE (Couche 2/3)**\n\n"
                    "Le document soumis contient des motifs suspects visant à detourner les instructions du modèle "
                    "(*Prompt Injection*). Le traitement a été bloqué pour proteger l'integrité du système."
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
                st.error(f"Erreur inattendue de l'API (HTTP {response.get('status_code')}) : {response.get('data')}")
                st.stop()

        # Affichage des alertes de statut
        if is_degraded:
            extra_msg = f"\n\n*Motif : {degraded_reason}*" if degraded_reason else ""
            used = ", ".join(result_data.get("detecteurs_utilises", [])) or "aucun"
            st.warning(
                "**Avertissement : Mode dégradé active**\n\n"
                "Un détecteur requis par la methode choisie (le LLM en mode Hybride ou Regex + LLM, ou le NER en mode Regex + NER) "
                "n'a pas pu repondre ou est indisponible. L'application a poursuivi avec les "
                f"détecteurs disponibles : **{used}**."
                + extra_msg
            )

        st.success(f"Document caviardé avec succès ! Empreinte SHA-256 : `{doc_hash[:16]}...`")

        st.markdown("### 3. Résultats du caviardage")

        tab_compare, tab_pii, tab_export = st.tabs(
            [
                "Comparaison Avant / Après",
                "Entites PII Detectées",
                "Export & Téléchargement",
            ]
        )

        with tab_compare:
            col_orig, col_redacted = st.columns(2)
            with col_orig:
                st.markdown("**Texte d'origine :**")
                st.text_area(
                    "Texte d'origine", value=source_text, height=350, disabled=True, key="orig_res"
                )
            with col_redacted:
                st.markdown("**Texte caviardé :**")
                st.text_area(
                    "Texte caviardé", value=result_data["txt_caviarde"], height=350, key="red_res"
                )

        with tab_pii:
            piis = result_data.get("pii_detectées", [])
            st.markdown(f"**Nombre d'entités sensibles identifiées :** `{len(piis)}`")
            if piis:
                # Mise en forme dans un tableau
                table_data = [
                    {
                        "Type de PII": p["type"],
                        "Valeur originale": p.get("valeur", "***"),
                        "Substitution": p.get("masque", "[MASQUE]"),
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
            output_filename = f"caviarde_{document_filename}"
            st.download_button(
                label=f"Télécharger {output_filename}",
                data=result_data["txt_caviarde"],
                file_name=output_filename,
                mime="text/plain",
                type="primary",
            )
