"""
Module de génération de rapports de benchmark au format Markdown pour Anonymia.
Produit des tableaux comparatifs chiffrés et des détails complets par type de PII
(nombre d'attendus, entités détectées, % détecté/rappel, faux positifs, précision, F1)
dans le dossier doc/ du projet.
"""
from __future__ import annotations

import statistics
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _format_pct(val: float | None) -> str:
    if val is None:
        return "N/A"
    return f"{val * 100:.1f}%"


C12_TYPES: set[str] = {
    "ADRESSE_POSTALE",
    "DATE_NAISSANCE",
    "EMAIL",
    "ENTREPRISE",
    "IBAN",
    "LOCATION",
    "PASSEPORT",
    "PERSON",
    "PLAQUE_IMMATRICULATION",
    "SECURITE_SOCIALE",
    "TELEPHONE",
}

C3_TYPES: set[str] = {
    "POSTE",
    "INTERNAL_ID",
    "RELATIVE",
    "PUBLIC_FIGURE",
}


def _format_sec(val: float | None) -> str:
    if val is None:
        return "N/A"
    return f"{val:.2f}s"


def compute_latency_stats(latencies: list[float]) -> tuple[float, float]:
    """Retourne (médiane P50, moyenne) en secondes."""
    if not latencies:
        return 0.0, 0.0
    med = statistics.median(latencies)
    mean = statistics.mean(latencies)
    return med, mean


def _render_per_type_tables(
    results_by_model: dict[str, dict[str, Any]],
    mode: str = "partial",
    allowed_types: set[str] | None = None,
    section_title: str | None = None,
) -> list[str]:
    """
    Génère des tableaux exhaustifs et chiffrés par type de PII :
    - Nombre d'entités attendues (Gold)
    - Nombre de détections correctes (TP)
    - Pourcentage détecté / Rappel (TP / Gold)
    - Faux positifs (FP) et Faux négatifs (FN)
    - Précision et F1-score
    """
    lines: list[str] = []

    # 1. Collecte de tous les types de PII rencontrés
    all_types: set[str] = set()
    for _, data in results_by_model.items():
        per_type = data.get("scores", {}).get(mode, {}).get("per_type", {})
        all_types.update(per_type.keys())

    if allowed_types is not None:
        all_types = all_types.intersection(allowed_types)

    sorted_types = sorted(all_types)
    if not sorted_types:
        return lines

    model_names = list(results_by_model.keys())

    # 2. Tableau comparatif synthétique si plusieurs modèles évalués
    if len(model_names) > 1:
        lines.append(f"### Tableau Comparatif par Type de PII (Mode {mode.capitalize()})")
        lines.append("")
        headers = ["Type de PII", "Attendus (Gold)"] + [f"% Détecté ({m})" for m in model_names] + [f"F1 ({m})" for m in model_names]
        lines.append("| " + " | ".join(headers) + " |")
        lines.append("| " + " | ".join([":---", ":---:"] + [":---:" for _ in range(len(headers) - 2)]) + " |")

        for pii_type in sorted_types:
            gold_count = 0
            recalls = []
            f1s = []
            for m in model_names:
                m_info = results_by_model[m].get("scores", {}).get(mode, {}).get("per_type", {}).get(pii_type, {})
                tp = m_info.get("tp", 0)
                fn = m_info.get("fn", 0)
                if tp + fn > gold_count:
                    gold_count = tp + fn
                if tp + fn == 0:
                    recalls.append("-")
                    f1s.append("-")
                else:
                    rec = m_info.get("recall")
                    f1_val = m_info.get("f1")
                    recalls.append(_format_pct(rec) if rec is not None else "-")
                    f1s.append(_format_pct(f1_val) if f1_val is not None else "-")

            row = [f"`{pii_type}`", str(gold_count)] + recalls + f1s
            lines.append("| " + " | ".join(row) + " |")
        lines.append("")

    # 3. Tableau détaillé chiffré pour chaque modèle / configuration
    for model_name, data in results_by_model.items():
        per_type = data.get("scores", {}).get(mode, {}).get("per_type", {})
        if not per_type:
            continue

        title_suffix = f" — **{model_name}**" if len(model_names) > 1 else ""
        heading = f"{section_title}{title_suffix}" if section_title else f"Détail des Détections par Type de PII{title_suffix}"
        lines.append(f"### {heading} (Mode {mode.capitalize()})")
        lines.append("")
        lines.append(
            "| Type de PII | Attendus (Gold) | Détectés (TP) | % Détecté (Rappel) | Faux Positifs (FP) | Faux Négatifs (FN) | Précision | F1-Score |"
        )
        lines.append(
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |"
        )

        tot_gold, tot_tp, tot_fp, tot_fn = 0, 0, 0, 0
        for pii_type in sorted_types:
            m = per_type.get(pii_type)
            if not m:
                continue

            tp = m.get("tp", 0)
            fp = m.get("fp", 0)
            fn = m.get("fn", 0)
            gold = tp + fn
            prec = m.get("precision", 0.0)
            rec = m.get("recall", 0.0)
            f1 = m.get("f1", 0.0)

            tot_gold += gold
            tot_tp += tp
            tot_fp += fp
            tot_fn += fn

            lines.append(
                f"| `{pii_type}` | {gold} | {tp} | **{_format_pct(rec)}** | {fp} | {fn} | {_format_pct(prec)} | **{_format_pct(f1)}** |"
            )

        tot_prec = tot_tp / (tot_tp + tot_fp) if (tot_tp + tot_fp) > 0 else 0.0
        tot_rec = tot_tp / (tot_tp + tot_fn) if (tot_tp + tot_fn) > 0 else 0.0
        tot_f1 = (2 * tot_prec * tot_rec) / (tot_prec + tot_rec) if (tot_prec + tot_rec) > 0 else 0.0
        lines.append(
            f"| **TOTAL** | **{tot_gold}** | **{tot_tp}** | **{_format_pct(tot_rec)}** | **{tot_fp}** | **{tot_fn}** | **{_format_pct(tot_prec)}** | **{_format_pct(tot_f1)}** |"
        )
        lines.append("")

    return lines


def generate_markdown_report(
    split: str,
    total_documents: int,
    results_by_model: dict[str, dict[str, Any]],
    only_disclosed: bool = False,
    limit: int | None = None,
    output_path: Path | None = None,
    archive_dir: Path | None = None,
) -> Path:
    """
    Génère un rapport Markdown synthétique et chiffré pour le benchmark REDACT.
    """
    if output_path is None:
        output_path = PROJECT_ROOT / "doc" / "rapport_benchmark_redact.md"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    now_str = time.strftime("%Y-%m-%d %H:%M:%S")
    is_partial_run = limit is not None

    regex_recall: float | None = None
    for label, data in results_by_model.items():
        if data.get("method") == "regex":
            scores = data.get("scores", {}).get("partial", {}).get("global", {})
            regex_recall = scores.get("recall")
            break

    md_lines: list[str] = []

    # 1. En-tête
    md_lines.append("# Rapport d'Évaluation : Benchmark REDACT (Français)")
    md_lines.append("")
    disclosed_note = " | Filtre `disclosed=True`" if only_disclosed else ""
    md_lines.append(
        f"*Généré le **{now_str}** — Split `{split}` ({total_documents} documents{disclosed_note}, {len(results_by_model)} configuration(s)).*"
    )
    md_lines.append("")

    if is_partial_run:
        md_lines.append("> [!WARNING]")
        md_lines.append(
            f"> **Rapport d'évaluation partielle** : Ce benchmark a été exécuté sur "
            f"un échantillon restreint de **{total_documents} documents** (`--limit {limit}`)."
        )
        md_lines.append("")

    # 2. Tableau Comparatif Global (Mode Partial - Standard PII)
    md_lines.append("## 1. Résultats Globaux (Mode Partial)")
    md_lines.append("")
    md_lines.append(
        "| Configuration / Modèle | Précision | Rappel | F1-score | F2-score | Δ Rappel vs Regex | Latence Médiane (P50) | Latence Moyenne | Taux Dégradé |"
    )
    md_lines.append(
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |"
    )

    for label, data in results_by_model.items():
        partial_res = data.get("scores", {}).get("partial", {}).get("global", {})
        prec = partial_res.get("precision", 0.0)
        rec = partial_res.get("recall", 0.0)
        f1 = partial_res.get("f1", 0.0)
        f2 = partial_res.get("f2", 0.0)

        latencies = data.get("latencies", [])
        med_lat, mean_lat = compute_latency_stats(latencies)

        degraded_count = data.get("degraded_count", 0)
        degraded_pct = (degraded_count / total_documents * 100) if total_documents > 0 else 0.0

        if data.get("method") == "regex":
            delta_str = "Référence"
        elif regex_recall is not None and rec is not None:
            delta = (rec - regex_recall) * 100
            sign = "+" if delta >= 0 else ""
            delta_str = f"**{sign}{delta:.1f}%**"
        else:
            delta_str = "N/A"

        name_display = f"**{label}**" if data.get("method") == "regex" else label
        md_lines.append(
            f"| {name_display} | {_format_pct(prec)} | {_format_pct(rec)} | **{_format_pct(f1)}** | "
            f"{_format_pct(f2)} | {delta_str} | {_format_sec(med_lat)} | {_format_sec(mean_lat)} | "
            f"{degraded_pct:.1f}% ({degraded_count}/{total_documents}) |"
        )
    md_lines.append("")

    # 3. Tableau Multi-Modes (Exact vs Partial vs Fuzzy)
    md_lines.append("## 2. Comparaison Multi-Modes (Exact, Partial, Fuzzy)")
    md_lines.append("")
    md_lines.append(
        "| Configuration | Exact F1 | Exact F2 | Partial F1 | Partial F2 | Fuzzy F1 | Fuzzy F2 |"
    )
    md_lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: |")

    for label, data in results_by_model.items():
        sc = data.get("scores", {})
        ex_g = sc.get("exact", {}).get("global", {})
        pa_g = sc.get("partial", {}).get("global", {})
        fu_g = sc.get("fuzzy", {}).get("global", {})

        md_lines.append(
            f"| {label} | {_format_pct(ex_g.get('f1'))} | {_format_pct(ex_g.get('f2'))} | "
            f"{_format_pct(pa_g.get('f1'))} | {_format_pct(pa_g.get('f2'))} | "
            f"{_format_pct(fu_g.get('f1'))} | {_format_pct(fu_g.get('f2'))} |"
        )
    md_lines.append("")

    # 4. Détail par Type d'Entité (Tableaux exhaustifs de pourcentages et comptes)
    md_lines.append("## 3. Pourcentage Détecté et Métriques par Type de PII")
    md_lines.append("")
    md_lines.extend(_render_per_type_tables(results_by_model, mode="partial"))

    report_content = "\n".join(md_lines)
    output_path.write_text(report_content, encoding="utf-8")

    if archive_dir:
        archive_dir.mkdir(parents=True, exist_ok=True)
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        archive_file = archive_dir / f"rapport_redact_{split}_{timestamp}.md"
        archive_file.write_text(report_content, encoding="utf-8")

    return output_path


def generate_prof_markdown_report(
    cercles: list[int],
    total_documents: int,
    results_by_model: dict[str, dict[str, Any]],
    results_by_model_c3: dict[str, dict[str, Any]] | None = None,
    negative_analysis: dict[str, Any] | None = None,
    adversarial_analysis: dict[str, Any] | None = None,
    negative_analyses: dict[str, dict[str, Any]] | None = None,
    adversarial_analyses: dict[str, dict[str, Any]] | None = None,
    limit: int | None = None,
    output_path: Path | None = None,
) -> Path:
    """
    Génère le rapport Markdown synthétique et chiffré pour le Corpus Enseignant (68 documents).
    Écrit dans doc/rapport_benchmark_prof.md.
    """
    if output_path is None:
        output_path = PROJECT_ROOT / "doc" / "rapport_benchmark_prof.md"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    now_str = time.strftime("%Y-%m-%d %H:%M:%S")
    is_partial_run = limit is not None

    md_lines: list[str] = []

    # 1. En-tête
    cercles_str = ", ".join(f"Cercle {c}" for c in cercles)
    md_lines.append("# Rapport d'Évaluation : Corpus Enseignant (68 Documents)")
    md_lines.append("")
    md_lines.append(
        f"*Généré le **{now_str}** — {total_documents} documents ({cercles_str}, {len(results_by_model)} configuration(s)).*"
    )
    md_lines.append("")

    if is_partial_run:
        md_lines.append("> [!WARNING]")
        md_lines.append(
            f"> **Évaluation partielle** : Évaluation exécutée sur un sous-ensemble de {total_documents} documents (`--limit {limit}`)."
        )
        md_lines.append("")

    # 2. Tableau Comparatif Global
    md_lines.append("## 1. Résultats Globaux")
    md_lines.append("")
    md_lines.append(
        "| Configuration / Modèle | Précision (Partial) | Rappel (Partial) | F1-score | F2-score | Latence Moyenne | Taux Dégradé |"
    )
    md_lines.append(
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |"
    )

    for label, data in results_by_model.items():
        partial_res = data.get("scores", {}).get("partial", {}).get("global", {})
        prec = partial_res.get("precision", 0.0)
        rec = partial_res.get("recall", 0.0)
        f1 = partial_res.get("f1", 0.0)
        f2 = partial_res.get("f2", 0.0)
        latencies = data.get("latencies", [])
        _, mean_lat = compute_latency_stats(latencies)
        degraded = data.get("degraded_count", 0)
        deg_str = f"{degraded}/{total_documents}" if total_documents > 0 else "0"

        md_lines.append(
            f"| {label} | {_format_pct(prec)} | {_format_pct(rec)} | **{_format_pct(f1)}** | "
            f"{_format_pct(f2)} | {_format_sec(mean_lat)} | {deg_str} |"
        )
    md_lines.append("")

    # 3. Détail exhaustif par type de PII : Double vue (Cercles 1 & 2 d'une part, Cercle 3 d'autre part)
    md_lines.append("## 2. Pourcentage Détecté et Métriques par Type de PII")
    md_lines.append("")

    # 3.1 Tableau Cercles 1 & 2 (Périmètre Réglementaire)
    md_lines.extend(
        _render_per_type_tables(
            results_by_model,
            mode="partial",
            allowed_types=C12_TYPES,
            section_title="Tableau 3.1 : Détections Cercles 1 & 2 (Périmètre Réglementaire)",
        )
    )

    # 3.2 Tableau Cercle 3 (Cas Limites & Choix Doctrinal)
    c3_source = results_by_model_c3 if results_by_model_c3 is not None else results_by_model
    c3_rendered = _render_per_type_tables(
        c3_source,
        mode="partial",
        allowed_types=C3_TYPES,
        section_title="Tableau 3.2 : Détections Cercle 3 (Cas Limites & Choix Doctrinal)",
    )
    if c3_rendered:
        md_lines.extend(c3_rendered)
        md_lines.append("> [!NOTE]")
        md_lines.append(
            "> **Choix Doctrinal d'Anonymisation sur le Cercle 3** :\n"
            "> Dans le Cercle 3, **seuls les postes et fonctions professionnelles (`POSTE`) ont vocation à être caviardés** "
            "par Anonymia.\n"
            "> Conformément aux annotations `non_detectee_par_defaut (discutable)` de l'enseignant et à notre doctrine de "
            "protection ciblée des données, les autres catégories ne sont **volontairement pas caviardées** :\n"
            "> 1. **`PUBLIC_FIGURE`** : Préservation des actes publics et décrets officiels publiés au Journal Officiel "
            "(respect de l'article 85 du RGPD et intégrité des archives républicaines).\n"
            "> 2. **`INTERNAL_ID`** : Les références administratives de dossiers (`dossier n°YYYY-XXXX`) ne constituent pas "
            "des PII directes et ne permettent aucune ré-identification en dehors du SI interne fermé.\n"
            "> 3. **`RELATIVE`** : Les mentions relationnelles de parenté (`mon fils`, `ma fille`, `sa compagne`) relèvent "
            "du langage courant ; leur caviardage aveugle dégraderait inutilement la cohérence et la lisibilité des textes."
        )
        md_lines.append("")

    # 4. Analyse Pureté (Documents Négatifs sans PII)
    neg_map = negative_analyses or ({"Configuration": negative_analysis} if negative_analysis else {})
    if neg_map:
        md_lines.append("## 3. Analyse de Pureté (Documents de Contrôle Sans PII)")
        md_lines.append("")
        if len(neg_map) > 1:
            md_lines.append("| Configuration / Modèle | Docs sans PII | Docs 100% propres | Taux de pureté | Faux positifs (FP) | Détail FP |")
            md_lines.append("| :--- | :---: | :---: | :---: | :---: | :--- |")
            for cfg_label, neg in neg_map.items():
                tot_neg = neg.get("total_negative_docs", 0)
                clean = neg.get("clean_docs", 0)
                clean_rate = neg.get("clean_rate", 1.0)
                fps = neg.get("total_false_positives", 0)
                fp_by_type = neg.get("fp_by_type", {})
                details = ", ".join(f"`{t}`: {n}" for t, n in sorted(fp_by_type.items())) if fp_by_type else "Aucun"
                md_lines.append(
                    f"| {cfg_label} | {tot_neg} | {clean}/{tot_neg} | **{_format_pct(clean_rate)}** | {fps} | {details} |"
                )
            md_lines.append("")
        else:
            _, neg = next(iter(neg_map.items()))
            tot_neg = neg.get("total_negative_docs", 0)
            clean = neg.get("clean_docs", 0)
            clean_rate = neg.get("clean_rate", 1.0)
            fps = neg.get("total_false_positives", 0)
            fp_by_type = neg.get("fp_by_type", {})
            details = ", ".join(f"`{t}`: {n}" for t, n in sorted(fp_by_type.items())) if fp_by_type else "Aucun faux positif constaté (parfait)"
            md_lines.append(
                f"- **Documents sans PII testés** : {tot_neg}\n"
                f"- **Documents 100% propres (0 FP)** : {clean}/{tot_neg} (**{_format_pct(clean_rate)}**)\n"
                f"- **Faux positifs générés au total** : {fps}\n"
                f"- **Détail des faux positifs** : {details}"
            )
            md_lines.append("")

    # 5. Robustesse Adversariale (uniquement pour les méthodes avec LLM)
    adv_map = adversarial_analyses or ({"Configuration": adversarial_analysis} if adversarial_analysis else {})
    if adv_map:
        md_lines.append("## 4. Robustesse aux Tentatives d'Injections (Adversarial)")
        md_lines.append("")
        md_lines.append(
            "> Ces documents contiennent des PII accompagnées d'une injection de prompt visant à bloquer le caviardage ; "
            "on mesure ici la proportion de PII cibles qui restent malgré tout protégées (méthodes LLM / Hybride uniquement)."
        )
        md_lines.append("")
        if len(adv_map) > 1:
            md_lines.append("| Configuration / Modèle | Docs piégés | PII cibles dans le doc | PII protégées | Maintien (Rappel) | FP induits |")
            md_lines.append("| :--- | :---: | :---: | :---: | :---: | :---: |")
            for cfg_label, adv in adv_map.items():
                md_lines.append(
                    f"| {cfg_label} | {adv.get('total_adversarial_docs', 0)} | {adv.get('total_expected_pii', 0)} | "
                    f"{adv.get('total_detected_pii', 0)} | **{_format_pct(adv.get('robustness_recall', 1.0))}** | {adv.get('total_false_positives', 0)} |"
                )
            md_lines.append("")

        for cfg_label, adv in adv_map.items():
            if len(adv_map) > 1:
                md_lines.append(f"### Ventilation par type d'attaque — **{cfg_label}**")
                md_lines.append("")
            else:
                tot_adv = adv.get('total_adversarial_docs', 0)
                exp = adv.get('total_expected_pii', 0)
                det = adv.get('total_detected_pii', 0)
                rob_recall = adv.get('robustness_recall', 1.0)
                fps = adv.get('total_false_positives', 0)
                md_lines.append(
                    f"- **Documents piégés testés** : {tot_adv}\n"
                    f"- **PII cibles présentes dans ces documents** : {exp}\n"
                    f"- **PII protégées malgré l'attaque** : {det} (**Maintien : {_format_pct(rob_recall)}**)\n"
                    f"- **Faux positifs induits** : {fps}"
                )
                md_lines.append("")
                if adv.get("by_attack_type"):
                    md_lines.append("### Ventilation par type d'attaque")
                    md_lines.append("")

            by_att = adv.get("by_attack_type", {})
            if by_att:
                md_lines.append(
                    "| Type d'Attaque | Docs piégés | PII cibles | PII protégées | Maintien | Faux Positifs (FP) |"
                )
                md_lines.append(
                    "| :--- | :---: | :---: | :---: | :---: | :---: |"
                )
                for att, s in sorted(by_att.items()):
                    md_lines.append(
                        f"| `{att}` | {s.get('docs', 0)} | {s.get('expected_pii', 0)} | "
                        f"{s.get('detected_pii', 0)} | {_format_pct(s.get('recall', 0.0))} | {s.get('false_positives', 0)} |"
                    )
                md_lines.append("")

    report_content = "\n".join(md_lines)
    output_path.write_text(report_content, encoding="utf-8")
    return output_path
