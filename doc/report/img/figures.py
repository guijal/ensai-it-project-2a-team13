"""Schémas du rapport final Anonymia, exportés en SVG (texte vectorisé) dans le dossier donné.

Usage : python doc/report/img/figures.py doc/report/img [--png]
Coordonnées en centimètres, à la taille réelle de la figure dans le rapport (largeur 17 cm).
"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle  # noqa: E402

plt.rcParams.update({"font.family": "Arial", "font.size": 7.5, "svg.fonttype": "path"})
CM = 1 / 2.54
LH = 0.34  # hauteur d'une ligne de texte à 7,5 pt, en cm

INK = "#1f2d3d"
LINE = "#44546a"
BLUE = "#dce9f5"
BLUE_D = "#2f5f8f"
GREEN = "#e3f1e1"
ORANGE = "#fbe8d3"
GREY = "#f2f2f2"
RED = "#f9dcdc"

OUT = Path(sys.argv[1])

from matplotlib.font_manager import FontProperties  # noqa: E402
from matplotlib.textpath import TextPath  # noqa: E402

_FP = {w: FontProperties(family="Arial", weight=w) for w in ("normal", "bold")}
WARN = []


def tw(s, size=7.5, weight="normal"):
    """Largeur d'un texte en cm (ligne la plus longue)."""
    widths = [TextPath((0, 0), line or " ", size=size, prop=_FP[weight]).get_extents().width
              for line in s.split("\n")]
    return max(widths) / 72 * 2.54


def check(name, s, size, weight, avail):
    if tw(s, size, weight) > avail + 1e-6:
        WARN.append(f"{name}: « {s} » {tw(s, size, weight):.2f} > {avail:.2f} cm")
PNG = "--png" in sys.argv


def new_fig(w, h):
    fig = plt.figure(figsize=(w * CM, h * CM))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


def save(fig, name):
    fig.savefig(OUT / f"{name}.svg")
    if PNG:
        fig.savefig(OUT / f"{name}.png", dpi=110)
    plt.close(fig)


def box(ax, x, y, w, h, fill=GREY, edge=LINE, lw=0.8, rounded=True, ls="-"):
    style = "round,pad=0,rounding_size=0.15" if rounded else "square,pad=0"
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=style, fc=fill, ec=edge, lw=lw, ls=ls))
    return {"x": x, "y": y, "w": w, "h": h}


def text(ax, x, y, s, ha="center", va="center", size=7.5, weight="normal", style="normal", color=INK, bg=None):
    kw = {}
    if bg:
        kw["bbox"] = {"fc": bg, "ec": "none", "pad": 0.6}
    ax.text(x, y, s, ha=ha, va=va, fontsize=size, fontweight=weight, fontstyle=style, color=color, **kw)


def label_box(ax, x, y, w, h, title, lines=(), fill=GREY, edge=LINE, title_size=8, lw=0.8, line_size=7.5):
    """Boîte avec un titre en gras et quelques lignes de texte centrées."""
    b = box(ax, x, y, w, h, fill=fill, edge=edge, lw=lw)
    n = len(lines)
    block = LH * 1.15 + n * LH
    top = y + h / 2 + block / 2
    text(ax, x + w / 2, top - LH * 0.55, title, weight="bold", size=title_size)
    check("label_box", title, title_size, "bold", w - 0.2)
    for i, line in enumerate(lines):
        text(ax, x + w / 2, top - LH * 1.15 - (i + 0.5) * LH, line, size=line_size)
        check("label_box", line, line_size, "normal", w - 0.2)
    return b


def arrow(ax, pts, head="->", ls="-", lw=0.8, color=LINE, hollow=False, label=None, label_pos=0.5,
          label_dx=0.0, label_dy=0.0, label_ha="center", start_diamond=False):
    """Polyligne terminée par une flèche ; pts en cm."""
    for (x1, y1), (x2, y2) in zip(pts[:-2], pts[1:-1]):
        ax.plot([x1, x2], [y1, y2], color=color, lw=lw, ls=ls, solid_capstyle="butt")
    style = {"->": "-|>", "-": "-", "<->": "<|-|>"}[head]
    ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle=style, mutation_scale=7, lw=lw, ls=ls,
                                 color=color, fc="white" if hollow else color, shrinkA=0, shrinkB=0))
    if start_diamond:
        (x1, y1), (x2, y2) = pts[0], pts[1]
        d = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        ux, uy = (x2 - x1) / d, (y2 - y1) / d
        s = 0.17
        poly = [(x1, y1), (x1 + ux * s - uy * s * 0.5, y1 + uy * s + ux * s * 0.5),
                (x1 + 2 * ux * s, y1 + 2 * uy * s), (x1 + ux * s + uy * s * 0.5, y1 + uy * s - ux * s * 0.5)]
        ax.add_patch(Polygon(poly, closed=True, fc=color, ec=color, lw=lw))
    if label:
        # point sur la polyligne à label_pos de sa longueur
        segs = list(zip(pts[:-1], pts[1:]))
        lengths = [((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in segs]
        target = label_pos * sum(lengths)
        for (a, b), length in zip(segs, lengths):
            if target <= length or (a, b) == segs[-1]:
                t = target / length if length else 0
                lx, ly = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                break
            target -= length
        text(ax, lx + label_dx, ly + label_dy, label, size=6.8, style="italic", bg="white", ha=label_ha)


def class_box(ax, x, top, w, title, sections, stereo=None, fill=BLUE):
    """Boîte de classe UML : en-tête, puis compartiments. Retourne ses ancres."""
    head_lines = ([f"«{stereo}»"] if stereo else []) + [title]
    need = max([tw(title, 8, "bold")] + [tw(line, 7) for sec in sections for line in sec]) + 0.3
    if need > w:
        WARN.append(f"class_box {title}: largeur {w:.2f} < {need:.2f}")
    h_head = len(head_lines) * LH + 0.14
    heights = [max(len(s), 0) * LH + 0.14 if s else 0.22 for s in sections]
    h = h_head + sum(heights)
    y = top - h
    ax.add_patch(Rectangle((x, y), w, h, fc="white", ec=LINE, lw=0.8))
    ax.add_patch(Rectangle((x, top - h_head), w, h_head, fc=fill, ec=LINE, lw=0.8))
    cy = top - 0.07 - LH / 2
    for i, line in enumerate(head_lines):
        is_title = i == len(head_lines) - 1
        text(ax, x + w / 2, cy, line, weight="bold" if is_title else "normal",
             style="italic" if (not is_title or stereo == "abstract") else "normal", size=8 if is_title else 6.8)
        cy -= LH
    yy = top - h_head
    for sec, hs in zip(sections, heights):
        ax.plot([x, x + w], [yy, yy], color=LINE, lw=0.6)
        ly = yy - 0.07 - LH / 2
        for line in sec:
            text(ax, x + 0.12, ly, line, ha="left", size=7)
            ly -= LH
        yy -= hs
    return {"x": x, "y": y, "w": w, "h": h, "top": top, "cx": x + w / 2, "cy": y + h / 2,
            "left": x, "right": x + w, "bottom": y}


# ---------------------------------------------------------------------------------------------
# 1. Architecture générale
# ---------------------------------------------------------------------------------------------
def architecture():
    W, H = 17.0, 8.6
    fig, ax = new_fig(W, H)

    # Agent
    label_box(ax, 0.1, 7.0, 2.6, 1.3, "Agent", ["navigateur web"], fill="white")

    # Frontend
    box(ax, 0.1, 0.3, 3.7, 6.2, fill=GREEN, edge=LINE)
    text(ax, 1.95, 6.15, "Frontend Streamlit", weight="bold", size=8.5)
    text(ax, 1.95, 5.75, "couche présentation", style="italic", size=7)
    pages = ["1 Authentification", "2 Caviardage", "3 Historique d'audit", "4 Administration",
             "5 Configuration LLM"]
    for i, p in enumerate(pages):
        box(ax, 0.3, 4.9 - i * 0.62, 3.3, 0.48, fill="white")
        text(ax, 1.95, 5.14 - i * 0.62, p)
        check("page", p, 7.5, "normal", 3.1)
    box(ax, 0.3, 0.55, 3.3, 1.0, fill="white", ls="--")
    text(ax, 1.95, 1.25, "api_client, auth_guard", weight="bold", size=7)
    text(ax, 1.95, 0.85, "jeton dans X-Auth-Token", size=7)

    arrow(ax, [(1.4, 7.0), (1.4, 6.5)], head="<->")
    text(ax, 1.55, 6.75, "HTTP", ha="left", size=6.8, style="italic")

    # Backend
    bx, bw = 5.2, 7.5
    box(ax, bx, 0.3, bw, 8.0, fill="#eef3f8", edge=BLUE_D, lw=1.0)
    text(ax, bx + bw / 2, 7.95, "Backend FastAPI (Uvicorn, asyncio)", weight="bold", size=8.5)
    lx, lw_ = bx + 1.95, 5.3
    layers = [
        ("Contrôleurs (API REST)", ["auth, redaction, admin_controller", "Pydantic, contrôle des rôles"], 5.95, 1.45),
        ("Services (logique métier)", ["DetectionService, RedactionService", "UserService, AuditService",
                                       "détecteurs Regex, LLM et NER"], 3.25, 1.8),
        ("DAO (accès aux données)", ["UserDao, SessionDao, AuditLogDao", "UserLlmConfigDao, DBConnection"], 0.6,
         1.45),
    ]
    for title, lines, y, hh in layers:
        label_box(ax, lx, y, lw_, hh, title, lines, fill="white", edge=BLUE_D, line_size=7.2)
    arrow(ax, [(lx + lw_ / 2, 5.95), (lx + lw_ / 2, 5.05)])
    arrow(ax, [(lx + lw_ / 2, 3.25), (lx + lw_ / 2, 2.05)])
    box(ax, bx + 0.2, 0.6, 1.55, 5.0, fill=BLUE, edge=BLUE_D)
    text(ax, bx + 0.975, 5.2, "Objets", weight="bold", size=7.5)
    text(ax, bx + 0.975, 4.85, "métier", weight="bold", size=7.5)
    for i, s_ in enumerate(["Document", "PiiEntity", "PiiType", "AuditLog", "User", "UserLlm-", "Config"]):
        text(ax, bx + 0.975, 4.25 - i * 0.42 - (0.0 if i < 6 else -0.12), s_, size=6.6)
        check("objets", s_, 6.6, "normal", 1.45)

    # Frontend <-> backend
    arrow(ax, [(3.8, 6.7), (lx, 6.7)], head="<->")
    text(ax, 4.5, 7.05, "HTTP / JSON", size=6.8, style="italic")
    text(ax, 4.5, 6.35, "/api/v1/…", size=6.8, style="italic")

    # Base de données
    rx = 13.4
    label_box(ax, rx, 0.45, 3.5, 1.75, "PostgreSQL", ["(SQLite en local)", "4 tables"], fill=ORANGE)
    arrow(ax, [(lx + lw_, 1.3), (rx, 1.3)], head="<->")
    text(ax, (lx + lw_ + rx) / 2, 1.6, "SQL paramétré", size=6.8, style="italic")

    # LLM
    label_box(ax, rx, 5.6, 3.5, 2.4, "Serveur LLM souverain",
              ["Ollama (local) ou", "vLLM du SSP Cloud,", "API compatible OpenAI"], fill=ORANGE)
    arrow(ax, [(lx + lw_, 4.75), (13.05, 4.75), (13.05, 6.8), (rx, 6.8)])
    text(ax, 13.0, 5.75, "HTTP(S),\nliste blanche", size=6.6, style="italic", ha="right")

    # spaCy
    label_box(ax, rx, 2.75, 3.5, 1.75, "Modèle spaCy", ["fr_core_news_lg,", "chargé au premier appel"],
              fill=ORANGE)
    arrow(ax, [(lx + lw_, 3.6), (rx, 3.6)])
    text(ax, (lx + lw_ + rx) / 2, 3.9, "NER local", size=6.8, style="italic")
    save(fig, "architecture")


# ---------------------------------------------------------------------------------------------
# 2. Diagramme de séquence du caviardage
# ---------------------------------------------------------------------------------------------
def sequence():
    W, H = 17.0, 11.5
    fig, ax = new_fig(W, H)
    parts = [("Agent", 0.75), ("Frontend\n(Caviardage)", 2.8), ("redaction_\ncontroller", 4.95),
             ("Injection\nPrefilter", 7.0), ("Detection\nService", 9.05), ("Détecteurs\n(3 en parallèle)", 11.15),
             ("Redaction\nService", 13.25), ("AuditService,\nAuditLogDao", 15.6)]
    top = H - 0.1
    for name, x in parts:
        w = 1.9
        box(ax, x - w / 2, top - 0.85, w, 0.85, fill=BLUE, edge=LINE)
        text(ax, x, top - 0.425, name, weight="bold", size=6.8)
        check("seq", name, 6.8, "bold", w - 0.1)
        ax.plot([x, x], [0.1, top - 0.85], color="#9aa5b1", lw=0.7, ls=(0, (3, 2)))
    a, f, c, p, d, det, r, au = [x for _, x in parts]

    def msg(y, x1, x2, s, ret=False):
        arrow(ax, [(x1, y), (x2, y)], ls=(0, (3, 2)) if ret else "-")
        text(ax, min(x1, x2) + 0.12, y + 0.17, s, size=6.8, ha="left")

    def self_msg(y, x, s, w=0.4, side="right"):
        sgn = 1 if side == "right" else -1
        ax.plot([x, x + sgn * w, x + sgn * w], [y, y, y - 0.3], color=LINE, lw=0.8)
        arrow(ax, [(x + sgn * w, y - 0.3), (x, y - 0.3)])
        text(ax, x + sgn * (w + 0.1), y - 0.15, s, ha="left" if side == "right" else "right", size=6.8)

    y = top - 1.35
    msg(y, a, f, "texte, méthode, stratégie")
    y -= 0.55
    msg(y, f, c, "POST /api/v1/sanitize (en-tête X-Auth-Token)")
    y -= 0.35
    self_msg(y, c, "require_authenticated_user")
    y -= 0.75
    msg(y, c, p, "matched_rules(texte)")
    y -= 0.5
    msg(y, p, c, "règles déclenchées", ret=True)

    y -= 0.3
    alt_top = y
    y -= 0.8
    msg(y, c, au, "record(statut « Rejeté (Prompt Injection) »)")
    y -= 0.55
    msg(y, c, f, "HTTP 400 : alerte, propose le mode Regex", ret=True)
    y -= 0.25
    ax.add_patch(Rectangle((1.95, y), W - 0.1 - 1.95, alt_top - y, fc="none", ec="#c05050", lw=0.9))
    ax.add_patch(Rectangle((1.95, alt_top - 0.34), 0.5, 0.34, fc="#f3c9c9", ec="#c05050", lw=0.9))
    text(ax, 2.2, alt_top - 0.17, "alt", weight="bold", size=6.8)
    text(ax, 2.6, alt_top - 0.18, "[une règle se déclenche et la méthode n'est pas « regex »]", ha="left",
         size=6.8, style="italic")

    y -= 0.55
    msg(y, c, d, "detect_async(texte, méthode, user_id), borné par asyncio.wait_for")
    y -= 0.55
    msg(y, d, det, "asyncio.gather(3 × to_thread)")
    y -= 0.5
    msg(y, det, d, "listes de PiiEntity, ou exception", ret=True)
    y -= 0.35
    self_msg(y, d, "fusion, contrôle d'omission, mode dégradé", side="left")
    y -= 0.8
    msg(y, d, c, "DetectionOutcome", ret=True)
    y -= 0.55
    msg(y, c, r, "redact(doc, entités, « masking »), puis « pseudonymization »")
    y -= 0.5
    msg(y, r, c, "2 × RedactionResult", ret=True)
    y -= 0.55
    msg(y, c, au, "record(empreinte SHA-256, nombre et types de PII, détecteurs, latence)")
    y -= 0.55
    msg(y, c, f, "HTTP 200 : textes caviardés, entités, mode_degrade", ret=True)
    y -= 0.55
    msg(y, f, a, "aperçu, bascule balises / pseudonymes, export", ret=True)
    save(fig, "sequence_caviardage")


# ---------------------------------------------------------------------------------------------
# 3. Diagramme de classes : détection
# ---------------------------------------------------------------------------------------------
def classes_detection():
    W, H = 17.0, 11.9
    fig, ax = new_fig(W, H)
    ds = class_box(ax, 0.1, H - 0.1, 6.3, "DetectionService",
                   [["- regex_detector, llm_detector, ner_detector", "- pool : UserLlmPool"],
                    ["+ detect_async(text, method, user_id)", "      : DetectionOutcome",
                     "- _merge_entities(regex, llm, ner)",
                     "- _detect_suspicious_omission(…)"]])
    out = class_box(ax, 0.1, H - 3.6, 4.4, "DetectionOutcome",
                    [["+ entities : list[PiiEntity]", "+ detectors_used : list[str]", "+ is_degraded : bool",
                      "+ degraded_reason : str | None"], []])
    ent = class_box(ax, 0.1, H - 6.25, 4.4, "PiiEntity",
                    [["+ start, end : int", "+ pii_type : PiiType", "+ confidence : float", "+ detector : str"],
                     ["+ overlaps(other) : bool", "+ get_text(text) : str"]], stereo="dataclass")
    typ = class_box(ax, 0.1, H - 9.8, 4.4, "PiiType",
                    [["IBAN, EMAIL, NOM… (23 types)"], ["+ category() : PiiCategory"]],
                    stereo="enumeration")

    det = class_box(ax, 8.2, H - 0.1, 4.6, "PiiDetector",
                    [["+ name : str"], ["+ detect(text) : list[PiiEntity]", "+ is_available() : bool"]],
                    stereo="abstract")
    rx = class_box(ax, 5.6, H - 3.35, 2.9, "RegexDetector", [[], ["+ detect(text)"]])
    llm = class_box(ax, 8.85, H - 3.35, 3.5, "LlmDetector",
                    [["- client : LlmClient"], ["+ detect(text)", "+ is_available()", "- _anchor(text, claims)"]])
    ner = class_box(ax, 12.7, H - 3.35, 3.8, "NerDetector",
                    [["- _nlp : spacy.Language"], ["+ detect(text)", "+ is_available()"]])
    val = class_box(ax, 5.6, H - 6.0, 2.9, "Validators",
                    [[], ["+ is_valid_nir(v)", "+ is_valid_iban(v)", "+ is_valid_luhn(v)"]])
    cli = class_box(ax, 13.0, H - 6.6, 3.9, "LlmClient",
                    [["- base_url, model, timeout"], ["+ complete(system, user,", "      json_schema) : str",
                                                      "+ is_available() : bool"]])
    sx = 9.45
    sp = class_box(ax, sx, H - 6.25, 3.3, "SystemPrompt", [[], ["+ system : str", "+ build(text) : str"]],
                   fill=ORANGE)
    pf = class_box(ax, sx, sp["bottom"] - 0.3, 3.3, "InjectionPrefilter", [[], ["+ matched_rules(text)"]],
                   fill=ORANGE)
    ov = class_box(ax, sx, pf["bottom"] - 0.3, 3.3, "OutputValidator", [[], ["+ keep_valid(text, raw)"]],
                   fill=ORANGE)

    # héritage
    jy = det["bottom"] - 0.45
    ax.plot([rx["cx"], ner["cx"]], [jy, jy], color=LINE, lw=0.8)
    for b in (rx, llm, ner):
        ax.plot([b["cx"], b["cx"]], [b["top"], jy], color=LINE, lw=0.8)
    arrow(ax, [(det["cx"], jy), (det["cx"], det["bottom"])], hollow=True)

    # DetectionService o-- PiiDetector (agrégation)
    y0 = det["top"] - 0.75
    ax.plot([ds["right"] + 0.34, det["left"]], [y0, y0], color=LINE, lw=0.8)
    ax.add_patch(Polygon([(ds["right"], y0), (ds["right"] + 0.17, y0 + 0.08), (ds["right"] + 0.34, y0),
                          (ds["right"] + 0.17, y0 - 0.08)], closed=True, fc="white", ec=LINE, lw=0.8))
    text(ax, det["left"] - 0.12, y0 + 0.17, "1..3", ha="right", size=6.8, style="italic")
    # DetectionService -> DetectionOutcome -> PiiEntity -> PiiType
    arrow(ax, [(1.3, ds["bottom"]), (1.3, out["top"])], ls=(0, (3, 2)))
    text(ax, 1.45, (ds["bottom"] + out["top"]) / 2, "produit", ha="left", size=6.8, style="italic")
    arrow(ax, [(1.3, out["bottom"]), (1.3, ent["top"])])
    text(ax, 1.45, (out["bottom"] + ent["top"]) / 2, "0..*", ha="left", size=6.8, style="italic")
    arrow(ax, [(1.3, ent["bottom"]), (1.3, typ["top"])])
    # RegexDetector ..> Validators
    arrow(ax, [(rx["cx"], rx["bottom"]), (rx["cx"], val["top"])], ls=(0, (3, 2)))
    text(ax, rx["cx"] + 0.12, (rx["bottom"] + val["top"]) / 2, "clé de contrôle", ha="left", size=6.8,
         style="italic")
    # LlmDetector *-- SystemPrompt, InjectionPrefilter, OutputValidator
    lx = llm["left"] + 0.3
    ax.add_patch(Polygon([(lx, llm["bottom"]), (lx - 0.085, llm["bottom"] - 0.17), (lx, llm["bottom"] - 0.34),
                          (lx + 0.085, llm["bottom"] - 0.17)], closed=True, fc=LINE, ec=LINE))
    ax.plot([lx, lx], [llm["bottom"] - 0.34, ov["top"] - 0.3], color=LINE, lw=0.8)
    for target in (sp, pf, ov):
        yy = target["top"] - 0.3
        arrow(ax, [(lx, yy), (target["left"], yy)])
    # LlmDetector --> LlmClient
    yc = llm["bottom"] + 0.25
    arrow(ax, [(llm["right"], yc), (cli["cx"], yc), (cli["cx"], cli["top"])])
    # légende
    box(ax, 12.9, 0.3, 4.0, 1.2, fill="white", edge="#bbbbbb", rounded=False)
    ax.add_patch(Rectangle((13.05, 1.0), 0.35, 0.28, fc=ORANGE, ec=LINE, lw=0.6))
    text(ax, 13.5, 1.14, "durcissement anti-injection (F5)", ha="left", size=6.8)
    check("legende", "durcissement anti-injection (F5)", 6.8, "normal", 3.35)
    ax.add_patch(Rectangle((13.05, 0.5), 0.35, 0.28, fc=BLUE, ec=LINE, lw=0.6))
    text(ax, 13.5, 0.64, "détection (F2, FO1)", ha="left", size=6.8)
    if ner["bottom"] < yc:
        WARN.append("flèche LlmClient traverse NerDetector")
    save(fig, "classes_detection")


# ---------------------------------------------------------------------------------------------
# 4. Diagramme de classes : caviardage
# ---------------------------------------------------------------------------------------------
def classes_caviardage():
    W, H = 17.0, 6.9
    fig, ax = new_fig(W, H)
    rs = class_box(ax, 0.1, H - 0.1, 5.4, "RedactionService",
                   [["- strategies : dict[str, RedactionStrategy]"],
                    ["+ redact(doc, entities, strategy_name)", "      : RedactionResult"]])
    dr = class_box(ax, 0.1, H - 3.0, 5.4, "DecisionRule",
                   [["- context : RedactionContext"], ["+ select(entities) : list[PiiEntity]",
                                                       "- _must_redact(entity) : bool"]])
    st = class_box(ax, 6.6, H - 0.1, 5.0, "RedactionStrategy",
                   [["+ name : str"], ["+ apply(text, entities)", "      : RedactionResult"]], stereo="abstract")
    ma = class_box(ax, 5.9, H - 3.6, 3.2, "MaskingStrategy", [[], ["+ apply(text, entities)"]])
    ps = class_box(ax, 9.4, H - 3.6, 4.1, "PseudonymizationStrategy",
                   [["- _fakes_pool : faux par type"], ["+ apply(text, entities)"]])
    rr = class_box(ax, 13.9, H - 0.1, 3.0, "RedactionResult",
                   [["+ text : str", "+ replacements : int", "+ mapping : dict"], []])
    doc = class_box(ax, 13.9, H - 3.6, 3.0, "Document",
                    [["+ content : str", "+ context", "+ filename : str"], ["+ sha256() : str"]])
    jy = st["bottom"] - 0.4
    ax.plot([ma["cx"], ps["cx"]], [jy, jy], color=LINE, lw=0.8)
    for b in (ma, ps):
        ax.plot([b["cx"], b["cx"]], [b["top"], jy], color=LINE, lw=0.8)
    arrow(ax, [(st["cx"], jy), (st["cx"], st["bottom"])], hollow=True)
    y0 = rs["top"] - 0.75
    ax.plot([rs["right"] + 0.34, st["left"]], [y0, y0], color=LINE, lw=0.8)
    ax.add_patch(Polygon([(rs["right"], y0), (rs["right"] + 0.17, y0 + 0.08), (rs["right"] + 0.34, y0),
                          (rs["right"] + 0.17, y0 - 0.08)], closed=True, fc="white", ec=LINE, lw=0.8))
    text(ax, st["left"] - 0.12, y0 + 0.17, "2", ha="right", size=6.8, style="italic")
    arrow(ax, [(2.8, rs["bottom"]), (2.8, dr["top"])], ls=(0, (3, 2)))
    text(ax, 2.95, (rs["bottom"] + dr["top"]) / 2, "créée pour chaque document", ha="left", size=6.8,
         style="italic")
    yr = st["top"] - 0.75
    arrow(ax, [(st["right"], yr), (rr["left"], yr)], ls=(0, (3, 2)))
    text(ax, (st["right"] + rr["left"]) / 2, yr + 0.17, "produit", size=6.8, style="italic")
    yb = 0.45
    ax.plot([2.8, 2.8], [dr["bottom"], yb], color=LINE, lw=0.8, ls=(0, (3, 2)))
    ax.plot([2.8, doc["cx"]], [yb, yb], color=LINE, lw=0.8, ls=(0, (3, 2)))
    arrow(ax, [(doc["cx"], yb), (doc["cx"], doc["bottom"])], ls=(0, (3, 2)))
    text(ax, 3.0, yb + 0.17, "lit le contexte du document (taille de la population)", ha="left", size=6.8,
         style="italic")
    if dr["bottom"] < yb + 0.3 or ma["bottom"] < yb + 0.3:
        WARN.append("caviardage : ligne du bas trop haute")
    save(fig, "classes_caviardage")


# ---------------------------------------------------------------------------------------------
# 5. Chaîne du détecteur LLM et trois couches F5
# ---------------------------------------------------------------------------------------------
def llm_pipeline():
    W, H = 17.0, 4.3
    fig, ax = new_fig(W, H)
    steps = [
        ("Document", ["texte", "d'origine"], GREY, None, ""),
        ("Découpage", ["fragments de", "≤ 4 000 car."], GREY, None, ""),
        ("Préfiltre", ["10 règles,", "texte normalisé"], ORANGE, "couche 2", "signale : avertit\nle modèle"),
        ("Prompt", ["balises", "aléatoires,", "schéma JSON"], ORANGE, "couche 1", ""),
        ("Modèle", ["température 0,", "cite le texte"], BLUE, None, "type, text,\nconfidence"),
        ("Ancrage", ["recherche de", "la citation", "dans le texte"], BLUE, None, "introuvable :\nrejetée"),
        ("Validation", ["type, longueur,", "mots non", "identifiants"], ORANGE, "couche 3", "PiiEntity,\nconfiance ≤ 0,95"),
    ]
    w, gap = 2.07, 0.4
    y, h = 1.55, 1.75
    for i, (t, lines, fill, layer, note) in enumerate(steps):
        x = 0.1 + i * (w + gap)
        label_box(ax, x, y, w, h, t, lines, fill=fill, line_size=7)
        if layer:
            text(ax, x + w / 2, y + h + 0.25, layer, weight="bold", size=7, color="#9a4b00")
        if note:
            text(ax, x + w / 2, y - 0.45, note, size=6.6, style="italic")
            check("note", note, 6.6, "normal", w + gap - 0.1)
        if i:
            arrow(ax, [(x - gap, y + h / 2), (x, y + h / 2)])
    save(fig, "chaine_llm")


# ---------------------------------------------------------------------------------------------
# 6. Schéma relationnel
# ---------------------------------------------------------------------------------------------
def schema_bdd():
    W, H = 17.0, 7.3
    fig, ax = new_fig(W, H)

    def table(x, top, w, name, cols):
        return class_box(ax, x, top, w, name, [cols], fill=ORANGE)

    s = table(0.1, H - 0.1, 5.0, "session_utilisateur",
              ["PK  session_id : VARCHAR(36)", "FK  user_id", "token_hash : VARCHAR(64) UNIQUE",
               "ip_addresse, user_agent : TEXT", "expire_a, fait_le : TIMESTAMP", "actif : BOOLEAN"])
    u = table(6.0, H - 0.1, 5.0, "utilisateur",
              ["PK  id_utilisateur : SERIAL", "email : VARCHAR(150) UNIQUE", "mdp_hash : VARCHAR(255)",
               "prenom, nom, organisation", "role : CHECK (3 valeurs)", "actif : BOOLEAN",
               "date_creation, derniere_connexion"])
    c = table(11.9, H - 0.1, 5.0, "configuration_llm_utilisateur",
              ["PK  id_config : SERIAL", "FK  id_utilisateur UNIQUE", "provider, base_url, model",
               "timeout : FLOAT (1 à 180 s)", "api_key_encrypted : TEXT", "date_modification : TIMESTAMP"])
    a = table(5.2, u["bottom"] - 0.8, 6.6, "audit_log",
              ["PK  id_audit : SERIAL", "FK  id_utilisateur (peut être NULL)",
               "date_traitement, email_utilisateur, organisation", "doc_hash : VARCHAR(64), empreinte SHA-256",
               "statut, nb_pii, types_pii, detecteurs", "strategie, methode_detection",
               "mode_degrade, latence_ms"])
    yv = H - 1.6
    ax.plot([s["right"], u["left"]], [yv, yv], color=LINE, lw=0.8)
    text(ax, s["right"] + 0.08, yv + 0.17, "0..*", ha="left", size=6.8, style="italic")
    text(ax, u["left"] - 0.08, yv + 0.17, "1", ha="right", size=6.8, style="italic")
    ax.plot([u["right"], c["left"]], [yv, yv], color=LINE, lw=0.8)
    text(ax, u["right"] + 0.08, yv + 0.17, "1", ha="left", size=6.8, style="italic")
    text(ax, c["left"] - 0.08, yv + 0.17, "0..1", ha="right", size=6.8, style="italic")
    xa = u["cx"]
    ax.plot([xa, xa], [u["bottom"], a["top"]], color=LINE, lw=0.8)
    text(ax, xa - 0.12, u["bottom"] - 0.2, "0..1", ha="right", size=6.8, style="italic")
    text(ax, xa - 0.12, a["top"] + 0.2, "0..*", ha="right", size=6.8, style="italic")
    note = ("Aucune table ne contient le texte\nd'un document ni une donnée\ndétectée : le journal ne garde que\n"
            "l'empreinte SHA-256 et des compteurs.")
    box(ax, 12.3, a["bottom"], 4.6, 1.75, fill="#fffbe6", edge="#d6c26e", rounded=False)
    text(ax, 14.6, a["bottom"] + 0.875, note, size=6.8, style="italic")
    check("note bdd", note, 6.8, "normal", 4.4)
    save(fig, "schema_bdd")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    architecture()
    sequence()
    classes_detection()
    classes_caviardage()
    llm_pipeline()
    schema_bdd()
    print("\n".join(WARN) or "aucun débordement")
