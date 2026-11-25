import re
from collections.abc import Callable
from dataclasses import dataclass

from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiType
from src.service.base_detector import PiiDetector
from src.service.validators import Validators

# ==============================================================================
# MOTIFS REGEX COMPILÉS
# ==============================================================================

# 1. Adresse e-mail
email_regex = re.compile(r"\b[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]*[a-zA-Z]{2,}\b")

# 2. IBAN (FR 27 caractères, DE 22 caractères, insensible à la casse)
iban_regex = re.compile(
    r"\b(?:FR\s*\d{2}(?:\s*[0-9A-Z]{4}){5}\s*[0-9A-Z]{3}|DE\s*\d{2}(?:\s*[0-9A-Z]{4}){4}\s*[0-9A-Z]{2})\b",
    re.IGNORECASE,
)

# 3. Numéro de sécurité sociale (NIR à 15 chiffres avec ou sans espaces/tirets)
securite_sociale_regex = re.compile(
    r"\b[12](?:[ -]?\d{2}){2}(?:[ -]?(?:\d{2}|2[ABab]))(?:[ -]?\d{3}){2}[ -]?\d{2}\b"
)

# 4. Carte bancaire (16 chiffres par blocs de 4 ou continus, et motif avec contexte pour tolérer les fautes de frappe, GEN-5)
carte_bancaire_regex = re.compile(
    r"(?<!\d)(?<!\d{4}[ -])\d{4}(?:[ -]?\d{4}){3}(?![ -]?\d{4})(?!\d)"
)
carte_bancaire_context_regex = re.compile(
    r"(?i)\b(?:carte(?:\s+bancaire|\s+bleue)?|cb|visa|mastercard|paiement|règlement)\s*[:#\s]?\s*(\d{4}(?:[ -]?\d{4}){3})\b"
)

# 5. Carte nationale d'identité (CNI française, 12 chiffres)
carte_identite_regex = re.compile(r"\b\d{12}\b")

# 6. Permis de conduire (format français, 12 chiffres avec ou sans contexte explicite, GEN-5)
permis_conduire_regex = re.compile(r"\b\d{12}\b")
permis_conduire_context_regex = re.compile(
    r"(?i)\b(?:permis(?:\s+de\s+conduire)?\s*[:#\s]?\s*)(\d{12})\b"
)

# 7. Numéro d'étudiant / INE (9 chiffres consécutifs préfixés par 20XX ou précédés d'un contexte explicite, GEN-5)
numero_etudiant_regex = re.compile(r"(?<!\d)(?:20\d{7})(?!\d)")
numero_etudiant_context_regex = re.compile(
    r"(?i)\b(?:(?:n°\s*|num(?:éro)?\s*)?(?:étudiant|etudiant|ine|matricule)\s*[:#\s-]?\s*)(\d{8,11}[A-Za-z]?)\b"
)

# 8. Téléphone (standards français avec ou sans espaces, indicatif +33 / 0033 ou 0)
_telephone_pattern = r"(?<!\w)(?:(?:\+|00)33[\s.-]?|0)[1-9](?:[\s.-]?\d{2}){4}(?!\d)"
telephone_regex = re.compile(_telephone_pattern)
numero_telephone_regex = telephone_regex

# 9. Passeport (9 caractères alphanumériques : 2 chiffres, 2 lettres, 5 chiffres)
passeport_regex = re.compile(r"\b\d{2}[A-Za-z]{2}\d{5}\b")

# 10. Plaque d'immatriculation (format SIV français AA-123-AA, insensible à la casse)
plaque_immatriculation_regex = re.compile(r"\b[A-Za-z]{2}-\d{3}-[A-Za-z]{2}\b")

# 11. Adresse IP (IPv4 avec octets 0-255, lookahead tolérant la ponctuation finale)
_octet = r"(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])"
adresse_ip_regex = re.compile(rf"(?<![\d.]){_octet}(?:\.{_octet}){{3}}(?!\.\d|\d)")

# 12. Coordonnées GPS (latitude [-90, +90], longitude [-180, +180] avec décimales obligatoires)
_lat = r"[-+]?(?:90(?:\.0+)?|[1-8]?\d\.\d+)"
_lon = r"[-+]?(?:180(?:\.0+)?|(?:1[0-7]\d|\d{1,2})\.\d+)"
coordonnees_gps_regex = re.compile(
    rf"(?<![a-zA-Z0-9_+.-]){_lat}\s*,\s*{_lon}(?![a-zA-Z0-9_+-]|\.\d)"
)

# 13. URL de profil personnel / professionnel (LinkedIn, GitHub, Twitter/X, Viadeo)
url_profil_regex = re.compile(
    r"\b(?:https?://)?(?:[a-zA-Z0-9-]+\.)?"
    r"(?:linkedin\.com/(?:in|pub)/[\w-]+|github\.com/[\w-]+|twitter\.com/[\w-]+|x\.com/[\w-]+|viadeo\.journaldunet\.com/p/[\w-]+)"
    r"(?:/(?:[^\s.,!?)\";\]>]*[\w/-])?)?",
    re.IGNORECASE,
)


# ==============================================================================
# ARCHITECTURE ORIENTÉE OBJET (DIAGRAMME UML DU RAPPORT INTERMÉDIAIRE)
# ==============================================================================


@dataclass
class RegexPattern:
    """
    Associe un motif d'expression régulière à son type de PII, un score de confiance
    et une fonction de validation arithmétique/algorithmique optionnelle.
    """

    pii_type: PiiType
    regex: re.Pattern
    confidence: float = 1.0
    validator: Callable[[str], bool | float | None] | None = None


class RegexDetector(PiiDetector):
    """
    Détecteur de PII basé sur des expressions régulières et validateurs d'intégrité,
    implémentant l'interface PiiDetector.
    """

    def __init__(self) -> None:
        """Register all compiled PII regex patterns and their integrity validators."""
        super().__init__(name="RegexDetector")
        self.patterns: list[RegexPattern] = [
            RegexPattern(PiiType.EMAIL, email_regex, confidence=1.0),
            RegexPattern(
                PiiType.IBAN,
                iban_regex,
                confidence=1.0,
                validator=Validators.validate_iban_confidence,
            ),
            RegexPattern(
                PiiType.SECURITE_SOCIALE,
                securite_sociale_regex,
                confidence=1.0,
                validator=Validators.validate_nir_confidence,
            ),
            # Carte bancaire contextualisée (tolérante aux fautes de frappe pour maximiser le rappel, GEN-5)
            RegexPattern(
                PiiType.CARTE_BANCAIRE,
                carte_bancaire_context_regex,
                confidence=0.85,
            ),
            # Carte bancaire isolée validée par Luhn
            RegexPattern(
                PiiType.CARTE_BANCAIRE,
                carte_bancaire_regex,
                confidence=1.0,
                validator=Validators.is_valid_luhn,
            ),
            RegexPattern(PiiType.TELEPHONE, telephone_regex, confidence=1.0),
            RegexPattern(PiiType.PASSEPORT, passeport_regex, confidence=1.0),
            RegexPattern(
                PiiType.PLAQUE_IMMATRICULATION, plaque_immatriculation_regex, confidence=1.0
            ),
            RegexPattern(PiiType.ADRESSE_IP, adresse_ip_regex, confidence=1.0),
            RegexPattern(PiiType.COORDONNEES_GPS, coordonnees_gps_regex, confidence=1.0),
            # Permis de conduire contextualisé prioritaire sur la simple CNI 12 chiffres (GEN-5)
            RegexPattern(PiiType.PERMIS_CONDUIRE, permis_conduire_context_regex, confidence=0.95),
            # Numéro étudiant contextualisé ou format standard 20XX
            RegexPattern(PiiType.NUMERO_ETUDIANT, numero_etudiant_context_regex, confidence=0.95),
            RegexPattern(PiiType.NUMERO_ETUDIANT, numero_etudiant_regex, confidence=0.9),
            # URL de profil personnel ou professionnel (LinkedIn, GitHub...)
            RegexPattern(PiiType.AUTRE_IDENTIFIANT, url_profil_regex, confidence=1.0),
            # Les 12 chiffres sans contexte : CARTE_IDENTITE
            RegexPattern(PiiType.CARTE_IDENTITE, carte_identite_regex, confidence=0.85),
        ]

    def detect(self, text: str) -> list[PiiEntity]:
        """
        Parcourt le texte avec chaque motif configuré et retourne la liste des entités détectées.
        Évite les chevauchements redondants en priorisant les matches de confiance supérieure.
        """
        entities: list[PiiEntity] = []

        for p in self.patterns:
            for match in p.regex.finditer(text):
                if match.lastindex:
                    start_pos = match.start(1)
                    end_pos = match.end(1)
                    matched_str = match.group(1)
                else:
                    start_pos = match.start()
                    end_pos = match.end()
                    matched_str = match.group()
                confidence = p.confidence

                # Si un validateur arithmétique ou d'intégrité est défini
                if p.validator is not None:
                    val_result = p.validator(matched_str)
                    if isinstance(val_result, bool):
                        if not val_result:
                            continue
                    elif isinstance(val_result, int | float):
                        confidence = float(val_result)
                    elif val_result is None:
                        continue

                entity = PiiEntity(
                    start=start_pos,
                    end=end_pos,
                    pii_type=p.pii_type,
                    confidence=confidence,
                    detector=self.name,
                )

                # Éviter de dupliquer une détection sur un intervalle qui se chevauche déjà
                if not any(entity.overlaps(existing) for existing in entities):
                    entities.append(entity)

        # Trier les entités par position de début croissante
        entities.sort(key=lambda e: e.start)
        return entities
