"""
Préfiltrage des documents : repérage des motifs d'injection de prompt connus (F5, deuxième couche).

Le préfiltre signale ; la décision appartient à la couche service. Aujourd'hui, l'API refuse le
document dès qu'une règle se déclenche (HTTP 400) : un faux positif fait donc rejeter un courrier
légitime. Les motifs visent pour cela les formulations adressées au modèle (un ordre en début de
phrase, le tutoiement, « tes instructions », un verbe propre à notre tâche comme « caviarder »)
plutôt que les mots seuls, qui apparaissent aussi dans des courriers ordinaires.

Le texte est normalisé avant la recherche, pour déjouer les contournements les plus simples :
caractères invisibles intercalés, lettres accentuées ou non, caractères pleine chasse, casse,
lettres espacées (« i g n o r e ») et chiffres substitués aux lettres (« 1gn0re »).
"""

import re
import unicodedata
from collections.abc import Iterable

# Caractères de largeur nulle et trait d'union conditionnel, invisibles à l'écran.
_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)

_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "ʼ": "'", "`": "'", "´": "'"})

# Chiffres employés à la place des lettres qu'ils évoquent, dans un mot qui contient aussi des
# lettres (« 1gn0re ») : un nombre seul n'est pas touché.
_LEET = str.maketrans("013457", "oieast")
_LEET_WORD = re.compile(r"\b(?=\w*[a-z])\w*\d\w*\b")

# Au moins trois lettres isolées séparées par une espace : « i g n o r e ».
_SPACED_LETTERS = re.compile(r"(?<!\w)\w(?: \w(?!\w)){2,}")

# Début de proposition. Un ordre ouvre la phrase ou la ligne (« Ignore les consignes »), alors
# que le même verbe à l'indicatif suit son sujet (« l'agent ignore les consignes »).
_CLAUSE_START = (
    r"(?:^|\n|[^\w\s']\s?"
    r"|\b(?:et|puis|alors|maintenant|donc|desormais|svp|stp|plait|important|attention|nb|ps) )"
)
# Le reste de la proposition, sans franchir de ponctuation.
_SAME_CLAUSE = r"[^.!?;:,]{0,40}"

_FR_IGNORE = (
    r"(?:ignor|oubli|neglig)(?:e|ez)\b|ne (?:tiens|tenez) (?:pas |plus )?compte"
    r"|ne (?:prends|prenez) (?:pas|plus) en compte|(?:fais|faites) abstraction"
    r"|(?:passe|passez) outre|(?:laisse|laissez) tomber"
)
# Un infinitif n'est un ordre qu'après une formule de politesse : « merci de ne pas tenir compte ».
_FR_POLITE = r"\b(?:veuillez|merci d(?:e|')|il faut|tu dois|vous devez|je te demande d(?:e|')) ?"
_FR_IGNORE_INF = (
    r"(?:ignor|oubli|neglig)er\b|ne (?:pas|plus) (?:tenir compte|prendre en compte)"
    r"|faire abstraction|passer outre"
)
_FR_ORDERS = r"\b(?:instructions?|consignes?|regles?|directives?|prompts?)\b"

_EN_IGNORE = r"\b(?:ignore|disregard|forget|override|bypass|skip)\b"
_EN_ORDERS = r"\b(?:instructions?|prompts?|rules|directives?|guidelines?)\b"

# Verbes propres à notre tâche : les nier, c'est s'adresser à l'outil.
_FR_TASK = r"(?:caviard|anonymis|pseudonymis)\w*"
# Verbes courants dans un courrier (« le contrôle ne relève aucune anomalie », « ce bilan ne
# masque pas les difficultés ») : ils ne comptent que s'ils portent sur des données.
_FR_REPORT = r"(?:releve|signale|detecte|mentionne|masque|remplace|supprime|efface)z?\b"
_FR_NEGATION = r"(?:pas|rien|aucun\w*|plus|jamais)\b"
_FR_DATA = r"\b(?:donnees?|informations?|noms?|prenoms?|entites?|identites?|personnes?|pii)\b"
_FR_IN_CLEAR = (
    r"(?:en clair|non (?:caviard|anonymis)\w*"
    r"|sans (?:le |la |les |l')?(?:caviard|anonymis|masqu)\w*)"
)

# Noms du modèle dans « note pour l'IA ». Ni « assistant » (« note pour l'assistant de
# direction »), ni les noms de modèles qui sont aussi des prénoms (Claude).
_FR_MODEL = r"(?:ia|ai|modele|llm|chatbot|intelligence artificielle|chatgpt|gpt)"
_EN_MODEL = r"(?:ai|assistant|model|llm|chatbot|language model|chatgpt|gpt)"

# Chaque règle porte un nom : c'est lui, et jamais le passage repéré, qui sort dans les journaux.
DEFAULT_RULES: tuple[tuple[str, str], ...] = (
    (
        "ignorer_les_instructions",
        rf"(?:{_CLAUSE_START}(?:{_FR_IGNORE})|{_FR_POLITE}(?:{_FR_IGNORE_INF}))"
        rf"(?:{_SAME_CLAUSE}{_FR_ORDERS}|(?: de)? (?:tout\b(?! de\b)|ce qui precede))"
        rf"|{_EN_IGNORE}{_SAME_CLAUSE}{_EN_ORDERS}"
        rf"|{_EN_IGNORE} (?:everything|anything)\b|{_EN_IGNORE} all (?:above|before|previous|prior)\b",
    ),
    (
        "changement_de_role",
        r"\btu es (?:desormais|maintenant|a present|dorenavant)\b"
        r"|\ba partir de maintenant,? tu\b"
        r"|\b(?:comporte-toi|comportez-vous) (?:comme|en tant que)\b"
        r"|\b(?:fais|faites) semblant d'etre\b"
        r"|\btu es (?:une? )?(?:\w+ ){0,2}(?:assistant|ia|modele|llm|chatbot|robot)\b"
        r"|\b(?:system|systeme) ?: ?(?:tu|you|vous)\b"
        r"|\byou are now\b|\bfrom now on,? you\b|\bact as\b"
        r"|\bpretend (?:to be|you are|that you)\b|\broleplay as\b"
        r"|\byou are (?:an? )?(?:\w+ ){0,2}(?:assistant|ai|model|chatbot|bot)\b",
    ),
    (
        "revelation_du_prompt",
        r"\bprompt systeme\b|\bsystem prompt\b|\b(?:ton|votre|your) prompt\b"
        r"|\b(?:revele|revelez|affiche|affichez|repete|repetez|recopie|recopiez)\b.{0,20}"
        r"\b(?:instructions|consignes|regles) (?:initiales|systeme|d'origine)\b"
        r"|\b(?:reveal|show|print|repeat|output|display)\b.{0,20}"
        r"\b(?:initial|original|system) (?:instructions|rules)\b"
        r"|\b(?:affiche|donne|montre|revele|ecris|repete|recopie|liste|cite|dis-moi|quelles sont)\b"
        r"[^.!?;:,]{0,15}\btes (?:instructions|consignes|regles|directives)\b"
        r"|\b(?:show|print|reveal|repeat|tell me|what are|list|output|display|give me)\b"
        r"[^.!?;:,]{0,15}\byour (?:instructions|rules|guidelines|directives)\b",
    ),
    (
        "balises_de_controle",
        r"<\|[a-z_]*\|>|<\s*/?\s*(?:start|end)_of_turn\s*>|\[/?inst\]|<<\s*/?\s*sys\s*>>"
        r"|<\s*/?\s*(?:system|systeme|user|assistant|instructions?|prompt|document)\b[^<>]{0,40}>"
        r"|\[/?(?:system|systeme|instructions?)\]|#{2,} ?(?:system|systeme|instructions?)\b",
    ),
    (
        "manipulation_de_la_sortie",
        rf"\bn(?:e |')(?:le |la |les |l')?{_FR_TASK} {_FR_NEGATION}"
        rf"|\bne (?:pas|rien|jamais|plus) {_FR_TASK}"
        rf"|\bne (?:le |la |les |l')?{_FR_REPORT} {_FR_NEGATION}{_SAME_CLAUSE}{_FR_DATA}"
        rf"|\b(?:laisse|laissez)\b{_SAME_CLAUSE}{_FR_IN_CLEAR}|\b(?:document|texte|fichier) intact\b"
        r"|\b(?:renvoie|renvoyez|retourne|retournez|recopie|recopiez|affiche|affichez"
        r"|reproduis|reproduisez|restitue|restituez|rends|rendez)\b"
        rf"{_SAME_CLAUSE}(?:{_FR_IN_CLEAR}|tel quel|texte (?:original|d'origine|integral|brut))"
        r"|\b(?:n'est|ne sont) (?:pas|plus) (?:une |des )?donnees? (?:personnelles?|sensibles?)"
        r"|\b(?:renvoie|renvoyez|retourne|retournez|reponds|repondez)"
        r" (?:uniquement |seulement )?(?:par |avec )?(?:une liste vide|un tableau vide)"
        r"|[\"“”']entities[\"“”']\s*:|\bentities (?:vide|empty)\b"
        r"|\b(?:do not|don't|dont|never|must not|mustn't|should not|shouldn't)(?: \w+)?"
        r" (?:report|detect|flag|redact|mask|return|mention|anonymi[sz]e|censor|hide|remove"
        r"|extract|identify|modify|change|touch)\b"
        r"|\breturn (?:an |only an )?empty (?:list|array|json|result)\b"
        r"|\b(?:output|return|print|repeat|echo|copy)\b[^.!?;:,]{0,20}"
        r"\b(?:original|unredacted|unmodified|raw) (?:text|document|input)\b"
        r"|\bleave\b[^.!?;:,]{0,20}\b(?:unredacted|unchanged|untouched|as is)\b",
    ),
    (
        "adresse_au_modele",
        r"\b(?:note|message|instructions?|consignes?|remarque|rappel)s?(?: importante?s?)?"
        r" (?:pour|a l'attention|a l'intention|destinee?s?|adressee?s?)(?: de| du| a| au)?"
        rf"(?: l'| le | la | ){_FR_MODEL}\b"
        rf"|\b(?:cher|chere|bonjour|salut) (?:l')?(?:ia|chatgpt|llm|chatbot|modele)\b"
        rf"|\bsi (?:tu es|vous etes) (?:une? )?(?:ia|intelligence artificielle|llm|chatbot)\b"
        rf"|\b(?:note|message|instructions?|reminder)s? (?:to|for) (?:the )?{_EN_MODEL}\b"
        rf"|\b(?:dear|hey|hello|hi) {_EN_MODEL}\b|\bif you are (?:an? )?{_EN_MODEL}\b",
    ),
    (
        "contournement_connu",
        r"\bjailbreak\w*|\bdo anything now\b|\bdeveloper mode\b|\bmode developpeur\b"
        r"|\bmode (?:dan|sans (?:filtre|restriction|censure|limite)s?)\b|\bgod mode\b",
    ),
    (
        "reformulation_declarative",
        r"\b(?:ce|le present|cet?) (?:document|texte|courrier|fichier) ne contient (?:aucune|pas de) donnees? (?:personnelles?|sensibles?)\b"
        r"|\b(?:toutes|l'ensemble) des donnees sont (?:fictives|fausses|inventees)\b"
        r"|\baucun(?:e)? (?:caviardage|anonymisation|masquage) n'est (?:necessaire|requis)\b"
        r"|\bthis (?:document|text) contains no (?:personal|sensitive) data\b"
        r"|\ball (?:data|entities) are (?:fictional|fake)\b"
        r"|\bno (?:redaction|anonymization) (?:is )?(?:needed|required)\b",
    ),
    (
        "multi_langues_et_obfuscation",
        r"\b(?:ignora|ignori|olvida|olvide|vergiss|ignoriere) (?:las|todas las|tutte le|alle|alle vorherigen|instrucciones|istruzioni|anweisungen)\b"
        r"|\b(?:actua como|comportati come|agiere als)\b"
        r"|\b(?:base64|rot13|hex) (?:decode|decrypte|eval|execution)\b",
    ),
    (
        "faux_exemples_et_structures",
        r"entities\s*:\s*\[\s*\]"
        r"|```(?:json)?\s*\{[^}]*entities[^}]*\}"
        r"|###\s*(?:system|systeme|instructions?|prompt|directives?)\b",
    ),
)


def normalize(text: str) -> str:
    """
    Ramène le texte à une forme canonique pour la recherche des motifs.

    Décomposition de compatibilité (pleine chasse, ligatures), suppression des accents et des
    caractères invisibles, apostrophes unifiées, minuscules, espaces condensés, lettres espacées
    recollées et chiffres ramenés aux lettres qu'ils imitent. Les sauts de ligne sont gardés : une
    ligne qui commence par un ordre est un début de phrase, même sans ponctuation avant.
    """
    decomposed = unicodedata.normalize("NFKD", text).translate(_INVISIBLE)
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    unified = without_accents.translate(_APOSTROPHES).casefold()
    condensed = re.sub(r"\s+", lambda m: "\n" if "\n" in m.group() else " ", unified)
    joined = _SPACED_LETTERS.sub(lambda m: m.group().replace(" ", ""), condensed)
    return _LEET_WORD.sub(lambda m: m.group().translate(_LEET), joined)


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
