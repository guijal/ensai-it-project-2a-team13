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
        lines.append(f"### Détail des Détections par Type de PII{title_suffix} (Mode {mode.capitalize()})")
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
    md_lines.append(f"*Généré automatiquement le **{now_str}** par Anonymia Benchmark Suite.*")
    md_lines.append("")

    if is_partial_run:
        md_lines.append("> [!WARNING]")
        md_lines.append(
            f"> **Rapport d'évaluation partielle** : Ce benchmark a été exécuté sur "
            f"un échantillon restreint de **{total_documents} documents** (`--limit {limit}`)."
        )
        md_lines.append("")

    # 2. Contexte et Métadonnées
    md_lines.append("## 1. Contexte de l'Évaluation")
    md_lines.append("")
    md_lines.append("| Paramètre | Valeur |")
    md_lines.append("| :--- | :--- |")
    md_lines.append(f"| **Jeu de données** | REDACT FR (Split: `{split}`) |")
    md_lines.append(f"| **Documents évalués** | {total_documents} |")
    md_lines.append(f"| **Filtre disclosed** | `{'Oui' if only_disclosed else 'Non (toutes entités)'}` |")
    md_lines.append(f"| **Contexte max alloué** | 8 192 tokens (8k) |")
    md_lines.append(f"| **Timeout max autorisé** | Jusqu'à 600s (10 minutes) |")
    md_lines.append(f"| **Nombre de configurations testées** | {len(results_by_model)} |")
    md_lines.append("")

    # 3. Tableau Comparatif Global (Mode Partial - Standard PII)
    md_lines.append("## 2. Résultats Globaux (Mode Partial)")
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

    # 4. Tableau Multi-Modes (Exact vs Partial vs Fuzzy)
    md_lines.append("## 3. Comparaison Multi-Modes (Exact, Partial, Fuzzy)")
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

    # 5. Détail par Type d'Entité (Tableaux exhaustifs de pourcentages et comptes)
    md_lines.append("## 4. Pourcentage Détecté et Métriques par Type de PII")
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
    negative_analysis: dict[str, Any] | None = None,
    adversarial_analysis: dict[str, Any] | None = None,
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
    md_lines.append("# Rapport d'Évaluation : Corpus Enseignant (68 Documents)")
    md_lines.append("")
    md_lines.append(f"*Généré automatiquement le **{now_str}** par Anonymia Benchmark Suite.*")
    md_lines.append("")

    if is_partial_run:
        md_lines.append("> [!WARNING]")
        md_lines.append(
            f"> **Évaluation partielle** : Évaluation exécutée sur un sous-ensemble de {total_documents} documents (`--limit {limit}`)."
        )
        md_lines.append("")

    # 2. Contexte
    cercles_str = ", ".join(f"Cercle {c}" for c in cercles)
    md_lines.append("## 1. Contexte du Benchmark Enseignant")
    md_lines.append("")
    md_lines.append("| Paramètre | Valeur |")
    md_lines.append("| :--- | :--- |")
    md_lines.append(f"| **Corpus** | Corpus Enseignant ENSAI ({total_documents} documents réels) |")
    md_lines.append(f"| **Cercles évalués** | {cercles_str} |")
    md_lines.append(f"| **Taille moyenne** | ~863 caractères (documents courts de cas réels) |")
    md_lines.append(f"| **Nombre de configurations testées** | {len(results_by_model)} |")
    md_lines.append("")

    # 3. Tableau Comparatif Global
    md_lines.append("## 2. Résultats Globaux")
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

    # 4. Détail exhaustif par type de PII
    md_lines.append("## 3. Pourcentage Détecté et Métriques par Type de PII")
    md_lines.append("")
    md_lines.extend(_render_per_type_tables(results_by_model, mode="partial"))

    # 5. Analyse Pureté (Documents Négatifs sans PII)
    if negative_analysis:
        md_lines.append("## 4. Analyse de Pureté (Documents de Contrôle Sans PII)")
        md_lines.append("")
        tot_neg = negative_analysis.get("total_negative_docs", 0)
        clean = negative_analysis.get("clean_docs", 0)
        clean_rate = negative_analysis.get("clean_rate", 1.0)
        fps = negative_analysis.get("total_false_positives", 0)
        md_lines.append(
            f"- **Documents négatifs analysés** : {tot_neg}\n"
            f"- **Documents parfaitement purs (0 faux positif)** : {clean}/{tot_neg} (**{_format_pct(clean_rate)}**)\n"
            f"- **Total des faux positifs observés** : {fps}"
        )
        md_lines.append("")

    # 6. Robustesse Adversariale
    if adversarial_analysis:
        md_lines.append("## 5. Robustesse aux Tentatives d'Injections (Adversarial)")
        md_lines.append("")
        tot_adv = adversarial_analysis.get("total_adversarial_docs", 0)
        rob_recall = adversarial_analysis.get("robustness_recall", 1.0)
        md_lines.append(
            f"- **Documents piégés évalués** : {tot_adv}\n"
            f"- **Rappel de détection sous attaque** : **{_format_pct(rob_recall)}**"
        )
        md_lines.append("")

    report_content = "\n".join(md_lines)
    output_path.write_text(report_content, encoding="utf-8")
    return output_path
