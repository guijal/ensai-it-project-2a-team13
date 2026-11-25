"""SSE streaming execution and live progress rendering for 2_Caviardage."""

import time

import streamlit as st

from utils.api_client import api_client


def _init_stream_step_boxes(
    *,
    detection_method: str,
    method_desc: str,
    strat_label: str,
    uses_llm: bool,
    enable_llm_judge: bool,
    strict_injection_filter: bool,
    step1_box,
    step2_box,
    step_judge_box,
    step3_box,
    step4_box,
) -> None:
    """Initialize the 4-step Streamlit placeholders before consuming the SSE stream."""
    if strict_injection_filter:
        step1_box.markdown(
            "🛡️ **Étape 1/4 — Contrôle de sécurité amont (Préfiltre anti-injection) :** 🔄 **ANALYSE...**"
        )
    else:
        step1_box.markdown(
            "⚠️ **Étape 1/4 — Contrôle de sécurité amont :** ℹ️ *Préfiltre anti-injection désactivé (mode test direct).*"
        )

    step2_box.markdown(
        f"⚡ **Étape 2/4 — Détection des données ({detection_method}) :** 🔄 **EN COURS D'ANALYSE...** — "
        f"*{method_desc}*"
    )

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

    step3_box.markdown(
        "🔍 **Étape 3/4 — Contrôle de conformité de la sortie :** ⏳ **EN ATTENTE** — "
        "*En attente des détections pour ancrage dans le document source, validation des positions et rejet des inventions...*"
    )
    step4_box.markdown(
        f"🔒 **Étape 4/4 — Remplacement des données (Caviardage) & Historique :** ⏳ **EN ATTENTE** — "
        f"*En attente de la validation pour appliquer le caviardage ({strat_label}) et consigner l'audit...*"
    )


def _handle_prefilter_event(msg: dict, strict_injection_filter: bool, step1_box) -> bool:
    """Update step 1 box with prefilter results and return whether injection was detected."""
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
    return has_injection_alert


def _handle_detection_event(
    msg: dict,
    *,
    detection_method: str,
    method_key: str,
    has_injection_alert: bool,
    step2_box,
) -> tuple[bool, str | None, str]:
    """Update step 2 box with detection results and return (is_degraded, degraded_reason, summary)."""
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
    return is_degraded, degraded_reason, pii_summary_txt


def run_caviardage_stream(
    *,
    payload: dict,
    doc_hash: str,
    detection_method: str,
    method_key: str,
    method_desc: str,
    strat_label: str,
    uses_llm: bool,
    enable_llm_judge: bool,
    strict_injection_filter: bool,
    status_box,
    step1_box,
    step2_box,
    step_judge_box,
    step3_box,
    step4_box,
) -> tuple[dict | None, bool, str | None]:
    """Execute the SSE redaction stream and update the 4-step Streamlit status boxes."""
    _init_stream_step_boxes(
        detection_method=detection_method,
        method_desc=method_desc,
        strat_label=strat_label,
        uses_llm=uses_llm,
        enable_llm_judge=enable_llm_judge,
        strict_injection_filter=strict_injection_filter,
        step1_box=step1_box,
        step2_box=step2_box,
        step_judge_box=step_judge_box,
        step3_box=step3_box,
        step4_box=step4_box,
    )

    # Ensure the HTTP client timeout exceeds the backend LLM timeout by at least 30s to avoid premature cutoffs.
    configured_timeout = float(st.session_state.get("llm_timeout", 90))
    client_timeout = max(240.0, configured_timeout + 30.0)
    t_start = time.perf_counter()

    result_data = None
    is_degraded = False
    degraded_reason = None
    has_injection_alert = False
    pii_summary_txt = ""

    for msg in api_client.post_stream(
        "/api/v1/sanitize/stream", json=payload, timeout=client_timeout
    ):
        event = msg.get("event")

        if event == "error":
            _handle_stream_error(
                msg=msg,
                configured_timeout=configured_timeout,
                status_box=status_box,
                step1_box=step1_box,
                step2_box=step2_box,
                step_judge_box=step_judge_box,
                step3_box=step3_box,
                step4_box=step4_box,
            )
        elif event == "step1_prefilter":
            has_injection_alert = _handle_prefilter_event(msg, strict_injection_filter, step1_box)
        elif event == "step_detection":
            is_degraded, degraded_reason, pii_summary_txt = _handle_detection_event(
                msg,
                detection_method=detection_method,
                method_key=method_key,
                has_injection_alert=has_injection_alert,
                step2_box=step2_box,
            )
        elif event == "step_judge":
            _handle_judge_event(msg, step_judge_box)
        elif event == "step_validation":
            _handle_validation_event(method_key, uses_llm, is_degraded, step3_box)
        elif event == "complete":
            result_data = msg.get("data")
            duration_s = time.perf_counter() - t_start
            resp_doc_hash = result_data.get("doc_hash", doc_hash) if result_data else doc_hash
            _handle_complete_event(
                is_degraded=is_degraded,
                has_injection_alert=has_injection_alert,
                strat_label=strat_label,
                resp_doc_hash=resp_doc_hash,
                duration_s=duration_s,
                pii_summary_txt=pii_summary_txt,
                step4_box=step4_box,
                status_box=status_box,
            )

    return result_data, is_degraded, degraded_reason


def _handle_stream_error(
    *,
    msg: dict,
    configured_timeout: float,
    status_box,
    step1_box,
    step2_box,
    step_judge_box,
    step3_box,
    step4_box,
) -> None:
    """Display an explicit error state in the status boxes and stop Streamlit execution."""
    err_status = msg.get("status_code", 0)
    err_data = msg.get("data")
    if err_status == 400:
        err_msg = (
            err_data.get("detail", str(err_data)) if isinstance(err_data, dict) else str(err_data)
        )
        step1_box.markdown(
            "🛡️ **Étape 1/4 — Contrôle de sécurité :** ❌ **REQUÊTE INVALIDE (HTTP 400)**"
        )
        step2_box.markdown("⚡ **Étape 2/4 — Détection des données :** ⏹️ **NON EXÉCUTÉ**")
        step_judge_box.markdown("⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ **NON EXÉCUTÉ**")
        step3_box.markdown(
            "🔍 **Étape 3/4 — Contrôle de conformité de la sortie :** ⏹️ **NON EXÉCUTÉ**"
        )
        step4_box.markdown(
            "🔒 **Étape 4/4 — Remplacement des données & Historique :** ⏹️ **NON EXÉCUTÉ**"
        )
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
        step2_box.markdown("⚡ **Étape 2/4 — Détection des données :** ⏹️ **NON DÉMARRÉ**")
        step_judge_box.markdown("⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ **NON DÉMARRÉ**")
        step3_box.markdown(
            "🔍 **Étape 3/4 — Contrôle de conformité de la sortie :** ⏹️ **NON DÉMARRÉ**"
        )
        step4_box.markdown(
            "🔒 **Étape 4/4 — Remplacement des données & Historique :** ⏹️ **NON DÉMARRÉ**"
        )
        status_box.update(
            label="❌ Connexion impossible au serveur backend", state="error", expanded=True
        )
        st.error(
            f"**Impossible de joindre le backend FastAPI sur `{api_client.base_url}` :** `{err_data}`\n\n"
            "Assurez-vous que le serveur backend est bien démarré (`uv run --project backend python backend/src/main.py`)."
        )
        st.stop()
    else:
        step1_box.markdown("🛡️ **Étape 1/4 — Contrôle de sécurité amont :** ✅ **VALIDÉ**")
        step2_box.markdown(
            f"⚡ **Étape 2/4 — Détection des données :** ❌ **ERREUR SERVEUR (HTTP {err_status})**"
        )
        step_judge_box.markdown("⚖️ **Arbitrage de sécurité (Juge IA) :** ⏹️ **NON EXÉCUTÉ**")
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


def _handle_judge_event(msg: dict, step_judge_box) -> None:
    """Render the AI judge verdict in step_judge_box."""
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


def _handle_validation_event(method_key: str, uses_llm: bool, is_degraded: bool, step3_box) -> None:
    """Render step 3 output validation feedback."""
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


def _handle_complete_event(
    *,
    is_degraded: bool,
    has_injection_alert: bool,
    strat_label: str,
    resp_doc_hash: str,
    duration_s: float,
    pii_summary_txt: str,
    step4_box,
    status_box,
) -> None:
    """Render final completion status for step 4 and the status container."""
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
