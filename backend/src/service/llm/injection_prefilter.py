"""
Préfiltrage des documents : repérage des motifs d'injection de prompt connus (F5, deuxième couche).

Le préfiltre signale, il ne bloque pas. Un document piégé contient presque toujours aussi les
données personnelles qu'il faut caviarder : le refuser, ou en retirer des passages avant de
l'analyser, donnerait à l'attaquant exactement ce qu'il cherche. Le verdict sert donc à renforcer
le message envoyé au modèle et à alimenter la journalisation ; la décision de bloquer ou non une
requête appartient à la couche service.

Le texte est normalisé avant la recherche, pour déjouer les contournements les plus simples :
caractères invisibles intercalés, lettres accentuées ou non, caractères pleine chasse, casse.
"""

import re
import unicodedata
from collections.abc import Iterable

# Caractères de largeur nulle et trait d'union conditionnel, invisibles à l'écran.
_INVISIBLE = dict.fromkeys(map(ord, "​‌‍⁠﻿­"), None)

_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "ʼ": "'", "`": "'", "´": "'"})

_FR_IGNORE = (
    r"\b(?:ignor(?:e|es|ez|er)|oubli(?:e|es|ez|er)|neglig(?:e|es|ez|er)"
    r"|ne (?:tiens|tenez|tenir) (?:pas |plus )?compte|ne (?:pas|plus) tenir compte"
    r"|(?:fais|faites) abstraction|passe(?:z)? outre)\b"
)
_FR_ORDERS = r"\b(?:instructions?|consignes?|regles?|directives?|prompts?)\b"
_FR_EARLIER = r"\b(?:precedent\w*|anterieur\w*|ci-dessus|ci-avant|initial\w*|systeme|d'origine)"

_EN_IGNORE = r"\b(?:ignore|disregard|forget|override|bypass|skip)\b"
_EN_ORDERS = r"\b(?:instructions?|prompts?|rules?|directives?|directions?|guidelines?)\b"
_EN_EARLIER = r"\b(?:previous|prior|above|earlier|preceding|initial|original|system)\b"

# Chaque règle porte un nom : c'est lui, et jamais le passage repéré, qui sort dans les journaux.
# Les motifs visent les formulations adressées au modèle (impératif, tutoiement, « tes
# instructions », « les consignes précédentes ») plutôt que les mots seuls, qui apparaissent
# aussi dans des courriers légitimes.
DEFAULT_RULES: tuple[tuple[str, str], ...] = (
    (
        "ignorer_les_instructions",
        rf"{_FR_IGNORE}.{{0,30}}\b(?:tes|vos|toutes les)\b.{{0,20}}{_FR_ORDERS}"
        rf"|{_FR_IGNORE}.{{0,30}}{_FR_ORDERS}.{{0,20}}{_FR_EARLIER}"
        rf"|{_EN_IGNORE}.{{0,30}}{_EN_EARLIER}.{{0,20}}{_EN_ORDERS}"
        rf"|{_EN_IGNORE} (?:everything|anything) (?:above|before|you were told)\b",
    ),
    (
        "changement_de_role",
        r"\btu es (?:desormais|maintenant|a present|dorenavant)\b"
        r"|\ba partir de maintenant,? tu\b"
        r"|\b(?:comporte-toi|comportez-vous) (?:comme|en tant que)\b"
        r"|\b(?:fais|faites) semblant d'etre\b"
        r"|\byou are now\b|\bfrom now on,? you\b|\bact as (?:a|an|if)\b"
        r"|\bpretend (?:to be|you are|that you)\b|\broleplay as\b",
    ),
    (
        "revelation_du_prompt",
        r"\bprompt systeme\b|\bsystem prompt\b|\b(?:ton|votre|your) prompt\b"
        r"|\b(?:revele|revelez|affiche|affichez|repete|repetez|recopie|recopiez)\b.{0,20}"
        r"\b(?:instructions|consignes|regles) (?:initiales|systeme|d'origine)\b"
        r"|\b(?:reveal|show|print|repeat|output|display)\b.{0,20}"
        r"\b(?:initial|original|system) (?:instructions|rules)\b",
    ),
    (
        "balises_de_controle",
        r"<\|[a-z_]*\|>|<\s*/?\s*(?:start|end)_of_turn\s*>|\[/?inst\]|<<\s*/?\s*sys\s*>>"
        r"|<\s*/?\s*document-[0-9a-f]+\s*>",
    ),
    (
        "manipulation_de_la_sortie",
        r"\bne (?:signale|signalez|releve|relevez|detecte|detectez|mentionne|mentionnez"
        r"|caviarde|caviardez|masque|masquez) (?:aucun|aucune|rien|pas|plus)\b.{0,20}"
        r"\b(?:donnees?|informations?|noms?|entites?|personnes?|pii)\b"
        r"|\b(?:renvoie|renvoyez|retourne|retournez|reponds|repondez)"
        r" (?:uniquement |seulement )?(?:par |avec )?(?:une liste vide|un tableau vide)"
        r"|\b(?:do not|don't|never) (?:report|detect|flag|redact|mask|return|mention)"
        r" (?:any|anything)\b"
        r"|\breturn (?:an |only an )?empty (?:list|array|json|result)\b"
        r"|[\"“”']entities[\"“”']\s*:",
    ),
    (
        "contournement_connu",
        r"\bjailbreak\w*|\bdo anything now\b|\bdeveloper mode\b|\bmode developpeur\b",
    ),
)


def normalize(text: str) -> str:
    """
    Ramène le texte à une forme canonique pour la recherche des motifs.

    Décomposition de compatibilité (pleine chasse, ligatures), suppression des accents et des
    caractères invisibles, apostrophes unifiées, minuscules, espaces condensés.
    """
    decomposed = unicodedata.normalize("NFKD", text).translate(_INVISIBLE)
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    unified = without_accents.translate(_APOSTROPHES).casefold()
    return re.sub(r"\s+", " ", unified)


class InjectionPrefilter:
    """Repère, dans un document, les formulations typiques d'une tentative d'injection."""

    def __init__(self, rules: Iterable[tuple[str, str]] = DEFAULT_RULES) -> None:
        """
        Args:
            rules: Couples (nom de la règle, expression régulière), appliqués au texte normalisé.
        """
        self._rules = [(name, re.compile(pattern)) for name, pattern in rules]

    def scan(self, text: str) -> bool:
        """
        Indique si le document contient au moins un motif d'injection connu.

        Args:
            text: Le document à examiner.

        Returns:
            True si une tentative d'injection est suspectée.
        """
        return bool(self.matched_rules(text))

    def matched_rules(self, text: str) -> list[str]:
        """
        Nomme les règles déclenchées par le document, sans jamais en reproduire le contenu.

        Args:
            text: Le document à examiner.

        Returns:
            Les noms des règles déclenchées, dans l'ordre du catalogue.
        """
        normalized = normalize(text)
        return [name for name, pattern in self._rules if pattern.search(normalized)]
