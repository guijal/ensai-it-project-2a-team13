"""Rendering helpers for the Caviardage results section."""

import streamlit as st

from utils.caviardage_styles import (
    CONFIDENCE_STYLES,
    DETECTOR_STYLES,
    THEMATIC_STYLES,
    build_bimodal_highlighted_html,
)


def _render_legend(title: str, styles_iter, label_key: str = "label") -> None:
    """Render a compact horizontal HTML legend for entity highlighting."""
    legend_items = " • ".join(
        f"<span style='background-color: {s['bg']}; color: {s['text']}; border: 1px solid {s['border']}; "
        f"border-radius: 4px; padding: 1px 6px; font-weight: 500; font-size: 0.8rem;'>{s[label_key]}</span>"
        for s in styles_iter
    )
    st.caption(f"**{title} :** {legend_items}", unsafe_allow_html=True)


def _render_status_banners(
    res_data: dict, res_hash: str, res_degraded: bool, res_reason: str | None
) -> None:
    """Render degraded mode, success, injection prefilter, and LLM judge banners."""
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

    if res_data.get("alerte_injection"):
        regles = res_data.get("regles_injection", [])
        regles_str = f" : `{', '.join(regles)}`" if regles else ""
        st.warning(
            f"🛡️ **Sécurité Anti-Injection :** ⚠️ Des motifs d'instructions cachées ont été interceptés par le préfiltre{regles_str}.\n\n"
            f"Conformément à la politique de résilience, les défenses du modèle ont été renforcées "
            f"et le document a été caviardé en toute sécurité sans bloquer le pipeline."
        )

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


def _select_display_strategy(res_data: dict) -> tuple[str, bool]:
    """Resolve the displayed redacted text and whether pseudonymization mode is active."""
    is_direct_llm = "LlmDirectRedactor" in (res_data.get("detecteurs_utilises") or [])
    if is_direct_llm:
        return res_data.get("txt_caviarde") or res_data.get("txt_masque", ""), False

    # Allow instant client-side toggling between masking and pseudonymization without re-calling the LLM.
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
    return txt_displayed, use_pseudonyms


def _render_compare_tab(
    res_source_text: str, txt_displayed: str, piis: list, res_hash: str, use_pseudonyms: bool
) -> None:
    """Render the side-by-side original vs. redacted text comparison with optional PII highlighting."""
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

    if highlight_enabled and piis:
        if hl_mode == "Par thématique de PII":
            _render_legend("Légende thématique", THEMATIC_STYLES.values())
        elif hl_mode == "Par type de détecteur":
            _render_legend(
                "Légende détecteurs",
                (s for k, s in DETECTOR_STYLES.items() if k != "default"),
            )
        else:
            _render_legend("Légende de confiance", CONFIDENCE_STYLES.values(), label_key="badge")

    col_orig, col_redacted = st.columns(2)
    with col_orig:
        st.markdown("**Texte d'origine :**")
        if highlight_enabled and piis:
            mode_map = {
                "Par thématique de PII": "thematic",
                "Par type de détecteur": "detector",
                "Par niveau de confiance": "confidence",
            }
            # build_bimodal_highlighted_html escapes source text before injecting <span> tags.
            html_highlighted = build_bimodal_highlighted_html(
                res_source_text, piis, color_mode=mode_map.get(hl_mode, "confidence")
            )
            st.markdown(html_highlighted, unsafe_allow_html=True)
        else:
            st.text_area("Texte d'origine", value=res_source_text, height=350, key="orig_res")
    with col_redacted:
        strategy_label = "Pseudonymes" if use_pseudonyms else "Balises"
        st.markdown(f"**Texte caviardé ({strategy_label}) :**")
        # Include hash and strategy in widget key so Streamlit refreshes the text area on change.
        active_key = f"red_res_{res_hash[:8]}_{'pseudo' if use_pseudonyms else 'mask'}"
        st.text_area("Texte caviardé", value=txt_displayed, height=350, key=active_key)


def _render_pii_table_tab(res_data: dict, piis: list) -> None:
    """Render the detected PII entities table and confidence score legend."""
    st.markdown(f"**Nombre d'entités sensibles identifiées :** `{len(piis)}`")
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


def _render_export_tab(txt_displayed: str, res_filename: str, res_degraded: bool) -> None:
    """Render the download tab with an explicit confirmation gate when degraded mode occurred."""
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
        # Require explicit user acknowledgment before exporting an incomplete redaction.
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
            st.info("Cochez la case de confirmation ci-dessus pour débloquer le téléchargement.")
    else:
        st.download_button(
            label=f"Télécharger {output_filename}",
            data=txt_displayed,
            file_name=output_filename,
            mime="text/plain",
            type="primary",
        )


def render_caviardage_results(cached: dict) -> None:
    """Render the complete redaction results section (banners, comparison, PII table, export)."""
    res_data = cached["result_data"]
    res_hash = cached["doc_hash"]
    res_degraded = cached["is_degraded"]
    res_reason = cached["degraded_reason"]
    res_source_text = cached["source_text"]
    res_filename = cached["document_filename"]

    _render_status_banners(res_data, res_hash, res_degraded, res_reason)

    st.markdown("### 3. Résultats du caviardage")
    tab_compare, tab_pii, tab_export = st.tabs(
        [
            "Comparaison Avant / Après",
            "Entites PII Detectées",
            "Export & Téléchargement",
        ]
    )

    txt_displayed, use_pseudonyms = _select_display_strategy(res_data)
    piis = res_data.get("pii_detectees") or res_data.get("pii_detectées") or []

    with tab_compare:
        _render_compare_tab(res_source_text, txt_displayed, piis, res_hash, use_pseudonyms)
    with tab_pii:
        _render_pii_table_tab(res_data, piis)
    with tab_export:
        _render_export_tab(txt_displayed, res_filename, res_degraded)
