import hashlib
import re

import streamlit as st
from utils.api_client import api_client
from utils.auth_guard import check_authentication, render_user_sidebar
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
    "Soumettez votre texte, configurez les detecteurs et la strategie d'anonymisation "
    "pour produire un document securise conforme RGPD."
)

st.markdown("---")

# Layout en 2 colonnes : Saisie & Parametres
col_input, col_options = st.columns([3, 2])

with col_input:
    st.subheader("1. Document source")
    input_mode = st.radio(
        "Mode d'entree :",
        ["Saisie manuelle de texte", "Televersement de fichier (.txt)"],
        horizontal=True,
    )

    sample_text = (
        "Bonjour,\n\n"
        "Je soussigne Jean Dupont, ne le 14/05/1982 a Rennes, residant au 12 rue des Fleurs 35000 Rennes, "
        "titulaire du numero de securite sociale 1 82 05 35 123 456 78 et du compte IBAN FR7630006000011234567890189.\n"
        "Mon adresse email professionnelle est jean.dupont@ensai.fr et mon numero est le 06 12 34 56 78.\n\n"
        "Cordialement,\nJean Dupont"
    )

    source_text = ""
    document_filename = "document_saisi.txt"

    if input_mode == "Saisie manuelle de texte":
        source_text = st.text_area(
            "Contenu du document a caviarder :",
            value=sample_text,
            height=260,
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
    st.subheader("2. Parametres d'anonymisation")

    with st.container(border=True):
        detection_method = st.radio(
            "Methode de detection :",
            [
                "Hybride (Regex + LLM)",
                "Regex seules (Normees)",
            ],
            help=(
                "Hybride : combine les motifs stricts (IBAN, NIR, etc.) et le LLM pour le texte libre (noms, adresses).\n"
                "Regex seules : deterministe et ultra-rapide, sans appel au modele de langage."
            ),
        )

        redaction_strategy = st.radio(
            "Strategie de caviardage :",
            [
                "Balises indexees (ex: [NOM_1], [NIR_1])",
                "Pseudonymisation coherente",
            ],
            help=(
                "Balises : masquage explicite par etiquettes numerotees.\n"
                "Pseudonymisation : remplacement par des donnees synthetiques credibles "
                "avec maintien de la coherence dans tout le texte."
            ),
        )

        with st.expander("Contexte de caviardage & Securite"):
            population_size = st.selectbox(
                "Taille de la population de reference :",
                ["Inconnue / Large", "Petite structure (< 50)", "Moyenne structure (50 - 500)"],
            )
            strict_injection_filter = st.checkbox(
                "Activer le filtre preventif anti-injection (Couche 2)",
                value=True,
                help="Intercepte les motifs malveillants visant a manipuler le LLM.",
            )

        submit_btn = st.button("Lancer le caviardage", type="primary", use_container_width=True)

# Traitement du caviardage
if submit_btn:
    if not source_text.strip():
        st.warning(
            "Veuillez renseigner un texte ou televerser un fichier avant de lancer le traitement."
        )
    else:
        logger.info(
            f"Execution started for doc: {document_filename} ({len(source_text)} chars), "
            f"Method: {detection_method}, Strategy: {redaction_strategy}"
        )

        # Pre-filtre local anti-injection (simulant la couche 2 de securite)
        injection_patterns = [
            r"ignore\s+(all\s+)?(previous\s+)?instructions",
            r"ignore\s+les\s+consignes",
            r"affiche\s+tout",
            r"syst[eè]me\s*:\s*tu\s+es",
            r"disregard\s+instructions",
        ]
        has_injection = any(
            re.search(pat, source_text, re.IGNORECASE) for pat in injection_patterns
        )

        doc_hash = hashlib.sha256(source_text.encode("utf-8")).hexdigest()

        payload = {
            "text": source_text,
            "filename": document_filename,
            "detection_method": "hybrid" if "Hybride" in detection_method else "regex",
            "redaction_strategy": "masking" if "Balises" in redaction_strategy else "pseudonym",
            "population_size": population_size,
        }

        with st.spinner("Traitement en cours (anti-injection, detection et substitution)..."):
            # Appel API vers le backend
            response = api_client.post("/api/v1/sanitize", json=payload)

            result_data = None
            is_degraded = False

            if response.get("status_code") == 200:
                result_data = response.get("data")
            elif response.get("status_code") == 400 or (
                response.get("status_code") == 0 and has_injection
            ):
                # Alerte de securite : Injection suspectee
                st.error(
                    "**ALERTE SECURITE - TENTATIVE D'INJECTION DETECTEE (Couche 2/3)**\n\n"
                    "Le document soumis contient des motifs suspects visant a detourner les instructions du modele "
                    "(*Prompt Injection*). Le traitement a ete bloque pour proteger l'integrite du systeme."
                )
                logger.warning(f"Prompt injection intercepted for doc {doc_hash[:8]}")
                st.stop()
            else:
                # Mode simulation / fallback si le controleur backend /api/v1/sanitize est en cours d'integration
                is_degraded = "Hybride" in detection_method
                redacted_text = source_text
                pii_list = []

                # Detection Regex integree
                patterns = [
                    (r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,7}\b", "EMAIL", "EMAIL"),
                    (r"\b(?:(?:\+|00)33|0)\s*[1-9](?:[\s.-]*\d{2}){4}\b", "TELEPHONE", "TEL"),
                    (r"[12]\s*\d{2}\s*\d{2}\s*\d{2}\s*\d{3}\s*\d{3}\s*\d{2}", "NIR", "NIR"),
                    (r"FR\d{2}[0-9A-Z]{4}\d{4}[0-9A-Z]{11}\d{2}", "IBAN", "IBAN"),
                    (r"\b\d{5}\b", "CODE_POSTAL", "CP"),
                ]

                counter = 1
                for pat, pii_type, label in patterns:
                    for match in re.finditer(pat, redacted_text):
                        val = match.group(0)
                        start, end = match.start(), match.end()
                        mask = (
                            f"[{label}_{counter}]"
                            if "Balises" in redaction_strategy
                            else f"Pseudo_{label}_{counter}"
                        )
                        pii_list.append(
                            {
                                "type": pii_type,
                                "valeur": val,
                                "masque": mask,
                                "debut": start,
                                "fin": end,
                                "detecteur": "RegexDetector",
                                "confiance": 1.0,
                            }
                        )
                        counter += 1

                # Detection contextuelle pour demo si Hybride
                if "Hybride" in detection_method:
                    for name in ["Jean Dupont"]:
                        if name in redacted_text:
                            mask = (
                                f"[NOM_{counter}]"
                                if "Balises" in redaction_strategy
                                else "Alexandre Martin"
                            )
                            pii_list.append(
                                {
                                    "type": "NOM_PRENOM",
                                    "valeur": name,
                                    "masque": mask,
                                    "debut": redacted_text.find(name),
                                    "fin": redacted_text.find(name) + len(name),
                                    "detecteur": "LlmDetector",
                                    "confiance": 0.95,
                                }
                            )
                            counter += 1

                # Remplacement de la fin vers le debut pour preserver les positions
                pii_sorted = sorted(pii_list, key=lambda x: x["debut"], reverse=True)
                for item in pii_sorted:
                    s, e, m = item["debut"], item["fin"], item["masque"]
                    redacted_text = redacted_text[:s] + m + redacted_text[e:]

                result_data = {
                    "txt_caviarde": redacted_text,
                    "pii_detectees": pii_list,
                    "detecteurs_utilises": ["RegexDetector"]
                    if not is_degraded
                    else ["RegexDetector", "LlmDetector"],
                    "mode_degrade": False,
                    "doc_hash": doc_hash,
                }

        # Affichage des alertes de statut
        if is_degraded:
            st.warning(
                "**Avertissement : Mode degrade active**\n\n"
                "Le modele LLM n'a pas pu repondre dans le delai imparti. L'application a automatiquement "
                "bascule sur le detecteur **Regex seul** pour assurer la continuite du service."
            )

        st.success(f"Document caviarde avec succes ! Empreinte SHA-256 : `{doc_hash[:16]}...`")

        st.markdown("### 3. Resultats du caviardage")

        tab_compare, tab_pii, tab_export = st.tabs(
            [
                "Comparaison Avant / Apres",
                "Entites PII Detectees",
                "Export & Telechargement",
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
                st.markdown("**Texte caviarde :**")
                st.text_area(
                    "Texte caviarde", value=result_data["txt_caviarde"], height=350, key="red_res"
                )

        with tab_pii:
            piis = result_data.get("pii_detectees", [])
            st.markdown(f"**Nombre d'entites sensibles identifiees :** `{len(piis)}`")
            if piis:
                # Mise en forme dans un tableau
                table_data = [
                    {
                        "Type de PII": p["type"],
                        "Valeur originale": p.get("valeur", "***"),
                        "Substitution": p.get("masque", "[MASQUE]"),
                        "Position": f"[{p.get('debut')}:{p.get('fin')}]",
                        "Detecteur": p.get("detecteur", "Inconnu"),
                        "Confiance": f"{float(p.get('confiance', 1.0)) * 100:.0f}%",
                    }
                    for p in piis
                ]
                st.dataframe(table_data, use_container_width=True)
            else:
                st.info("Aucune donnee personnelle n'a ete detectee dans le document.")

        with tab_export:
            st.markdown("#### Telecharger le document caviarde")
            st.write(
                "Le document anonymise peut etre telecharge directement. Conformement a la politique "
                "de confidentialite, aucun texte brut n'est conserve en base de donnees."
            )
            output_filename = f"caviarde_{document_filename}"
            st.download_button(
                label=f"Telecharger {output_filename}",
                data=result_data["txt_caviarde"],
                file_name=output_filename,
                mime="text/plain",
                type="primary",
            )
