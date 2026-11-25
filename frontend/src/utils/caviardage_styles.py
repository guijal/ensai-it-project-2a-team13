"""Styles, legends, and HTML highlighting helpers for the Caviardage page."""

import html

DETECTION_METHODS = {
    "Hybride (Regex + LLM + NER)": "hybrid",
    "Regex + LLM (sans NER)": "llm",
    "Regex + NER local (sans LLM)": "ner",
    "Regex seules (Normées)": "regex",
    "Caviardage direct par LLM (sans PII)": "llm_direct",
}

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
    else:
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

        html_parts.append(html.escape(source_text[cursor:deb]))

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
