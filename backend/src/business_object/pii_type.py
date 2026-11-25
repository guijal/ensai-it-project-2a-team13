from enum import StrEnum


class PiiCategory(StrEnum):
    """
    Catégories de sensibilité des données personnelles selon le rapport d'analyse.
    """

    DIRECT = "DIRECT"
    QUASI = "QUASI"


class PiiType(StrEnum):
    """
    Types d'informations personnellement identifiables (PII).
    """

    # Identifiants directs (traités par Regex)
    IBAN = "IBAN"
    SECURITE_SOCIALE = "SECURITE_SOCIALE"
    CARTE_BANCAIRE = "CARTE_BANCAIRE"
    EMAIL = "EMAIL"
    TELEPHONE = "TELEPHONE"
    CARTE_IDENTITE = "CARTE_IDENTITE"
    PASSEPORT = "PASSEPORT"
    PERMIS_CONDUIRE = "PERMIS_CONDUIRE"
    NUMERO_ETUDIANT = "NUMERO_ETUDIANT"
    ADRESSE_IP = "ADRESSE_IP"
    COORDONNEES_GPS = "COORDONNEES_GPS"
    PLAQUE_IMMATRICULATION = "PLAQUE_IMMATRICULATION"

    # Données contextuelles (traitées par LLM / NER)
    NOM = "NOM"
    PRENOM = "PRENOM"
    DATE_NAISSANCE = "DATE_NAISSANCE"
    ADRESSE_POSTALE = "ADRESSE_POSTALE"
    VILLE = "VILLE"
    ENTREPRISE = "ENTREPRISE"
    ASSOCIATION = "ASSOCIATION"
    POSTE = "POSTE"
    PSEUDO = "PSEUDO"
    NATIONALITE = "NATIONALITE"
    DATE = "DATE"
    AUTRE_IDENTIFIANT = "AUTRE_IDENTIFIANT"

    def category(self) -> PiiCategory:
        """
        Retourne la catégorie de sensibilité associée au type de PII.
        """
        direct_types = {
            PiiType.IBAN,
            PiiType.SECURITE_SOCIALE,
            PiiType.CARTE_BANCAIRE,
            PiiType.EMAIL,
            PiiType.TELEPHONE,
            PiiType.CARTE_IDENTITE,
            PiiType.PASSEPORT,
            PiiType.PERMIS_CONDUIRE,
            PiiType.NUMERO_ETUDIANT,
            PiiType.ADRESSE_IP,
            PiiType.COORDONNEES_GPS,
            PiiType.PLAQUE_IMMATRICULATION,
            PiiType.DATE_NAISSANCE,
            PiiType.ADRESSE_POSTALE,
        }
        return PiiCategory.DIRECT if self in direct_types else PiiCategory.QUASI

    def label(self) -> str:
        """
        Retourne le libellé lisible de la PII.
        """
        return self.value
