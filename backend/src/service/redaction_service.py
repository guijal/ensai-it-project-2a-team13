import abc
from dataclasses import dataclass, field

from src.business_object.document import Document, RedactionContext
from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiCategory, PiiType


@dataclass
class RedactionResult:
    """Résultat du caviardage d'un document."""

    text: str
    replacements: int
    mapping: dict[str, str] = field(default_factory=dict)


class DecisionRule:
    """
    Règle décisionnelle déterminant quelles entités PII doivent être caviardées
    selon la sensibilité de la donnée (Directe vs Quasi-identifiant) et le contexte.
    """

    def __init__(self, context: RedactionContext | None = None) -> None:
        """Initialize the decision rule with the document's redaction context."""
        self.context = context if context is not None else RedactionContext()

    def select(self, entities: list[PiiEntity]) -> list[PiiEntity]:
        """Filtre les entités qui doivent être effectivement caviardées."""
        return [e for e in entities if self._must_redact(e)]

    def _must_redact(self, entity: PiiEntity) -> bool:
        """
        Un identifiant direct est TOUJOURS caviardé.
        Un quasi-identifiant l'est systématiquement en petite population (< 50) ou par défaut.
        """
        if entity.pii_type.category() == PiiCategory.DIRECT:
            return True

        # Quasi-identifiants (ex: poste, ville, association)
        if self.context.population_size is not None and self.context.population_size > 500:
            # Grande population : les quasi-identifiants très génériques (ex: VILLE seule) peuvent être tolérés
            if entity.pii_type in {PiiType.VILLE, PiiType.NATIONALITE}:
                return False

        return True


class RedactionStrategy(abc.ABC):
    """Interface de base pour les stratégies de substitution (masquage ou pseudonymisation)."""

    def __init__(self, name: str) -> None:
        """Initialize the redaction strategy with its identifier."""
        self.name = name

    @abc.abstractmethod
    def apply(self, text: str, entities: list[PiiEntity]) -> RedactionResult:
        """Applique la substitution sur le texte fourni pour la liste d'entités sélectionnées."""
        pass


class MaskingStrategy(RedactionStrategy):
    """
    Stratégie de masquage par balises indexées (ex : [NOM_1], [IBAN_1], [EMAIL_1]).
    Garantit la cohérence : deux occurrences identiques reçoivent la même balise.
    """

    def __init__(self) -> None:
        """Initialize the masking strategy."""
        super().__init__(name="masking")

    def apply(self, text: str, entities: list[PiiEntity]) -> RedactionResult:
        """Remplace chaque entité détectée par une balise indexée cohérente."""
        if not entities or not text:
            return RedactionResult(text=text, replacements=0, mapping={})

        mapping: dict[str, str] = {}
        counters: dict[str, int] = {}

        # 1. Génération cohérente des balises
        for entity in entities:
            original_value = entity.get_text(text)
            if original_value not in mapping:
                label = entity.pii_type.value
                current_count = counters.get(label, 0) + 1
                counters[label] = current_count
                mapping[original_value] = f"[{label}_{current_count}]"

        # 2. Substitution de la fin du document vers le début (préserve les index de position)
        sorted_entities = sorted(entities, key=lambda e: e.start, reverse=True)
        redacted = text
        for entity in sorted_entities:
            val = entity.get_text(text)
            mask = mapping[val]
            redacted = redacted[: entity.start] + mask + redacted[entity.end :]

        return RedactionResult(
            text=redacted,
            replacements=len(entities),
            mapping=mapping,
        )


class PseudonymizationStrategy(RedactionStrategy):
    """
    Stratégie de pseudonymisation cohérente par données synthétiques crédibles.
    Garantit qu'une personne ou donnée conserve le même pseudonyme dans tout le document.
    """

    def __init__(self) -> None:
        """Initialize the pseudonymization strategy with synthetic replacement pools."""
        super().__init__(name="pseudonym")
        # Réservoir étendu de données synthétiques (GEN-1)
        self._fakes_pool: dict[PiiType, list[str]] = {
            PiiType.NOM: [
                "Martin",
                "Bernard",
                "Thomas",
                "Petit",
                "Robert",
                "Richard",
                "Durand",
                "Dubois",
                "Moreau",
                "Laurent",
                "Simon",
                "Michel",
                "Lefebvre",
                "Leroy",
                "Roux",
                "David",
                "Bertrand",
                "Morel",
                "Fournier",
                "Girard",
                "Bonnet",
                "Dupont",
                "Lambert",
                "Fontaine",
                "Rousseau",
                "Vincent",
                "Muller",
                "Lefevre",
                "Faure",
                "Andre",
                "Mercier",
                "Blanc",
                "Guerin",
                "Boyer",
                "Garnier",
                "Chevalier",
                "Francois",
                "Legrand",
                "Gauthier",
                "Garcia",
            ],
            PiiType.PRENOM: [
                "Alexandre",
                "Camille",
                "Nicolas",
                "Julien",
                "Sophie",
                "Lucas",
                "Lea",
                "Thomas",
                "Emma",
                "Maxime",
                "Chloe",
                "Antoine",
                "Manon",
                "Hugo",
                "Sarah",
                "Clément",
                "Inès",
                "Louis",
                "Jade",
                "Arthur",
                "Louise",
                "Gabriel",
                "Alice",
                "Jules",
                "Lina",
                "Paul",
                "Rose",
                "Mathis",
                "Anna",
                "Nathan",
            ],
            PiiType.VILLE: [
                "Bordeaux",
                "Nantes",
                "Toulouse",
                "Strasbourg",
                "Lille",
                "Rennes",
                "Lyon",
                "Marseille",
                "Montpellier",
                "Nice",
            ],
            PiiType.ENTREPRISE: [
                "Acme Corp",
                "TechNova",
                "Global Services",
                "InnoSolutions",
                "DataSphere",
                "Nexum Conseil",
                "Avenir Digital",
            ],
            PiiType.POSTE: [
                "Directeur de projet",
                "Consultant",
                "Analyste",
                "Responsable administratif",
                "Chef de division",
                "Ingénieur d'études",
            ],
            PiiType.EMAIL: [
                "contact.anonymise@domaine-exemple.fr",
                "utilisateur.test@exemple.org",
                "agent.fictif@service-anonyme.fr",
            ],
            PiiType.TELEPHONE: [
                "01 99 00 11 22",
                "06 99 88 77 66",
                "07 12 34 56 78",
                "06 01 02 03 04",
            ],
            PiiType.ADRESSE_POSTALE: [
                "10 rue de la Paix, 75000 Paris",
                "25 avenue des Lilas, 35000 Rennes",
                "42 boulevard Voltaire, 69003 Lyon",
            ],
            PiiType.DATE_NAISSANCE: ["01/01/1980", "15/06/1985", "20/09/1990", "12/03/1975"],
            PiiType.IBAN: ["FR7630006000010000000000030", "FR7630006000010000000000031"],
            PiiType.SECURITE_SOCIALE: ["1 80 01 75 000 000 00", "2 85 06 35 000 000 00"],
            PiiType.CARTE_BANCAIRE: ["4111 1111 1111 1111", "5500 0000 0000 0004"],
            PiiType.CARTE_IDENTITE: ["100000000000", "200000000000", "300000000000"],
            PiiType.PLAQUE_IMMATRICULATION: ["AA-000-AA", "BB-111-BB"],
            PiiType.PASSEPORT: ["00AA00000", "11BB11111"],
            PiiType.PERMIS_CONDUIRE: ["000000000000", "111111111111"],
            PiiType.NUMERO_ETUDIANT: ["202600000", "202600001"],
            PiiType.ADRESSE_IP: ["192.168.1.1", "10.0.0.1"],
            PiiType.COORDONNEES_GPS: ["48.8566, 2.3522", "45.7640, 4.8357"],
            PiiType.ASSOCIATION: ["Association Solidarité Exemple", "Fondation Entraide"],
            PiiType.PSEUDO: ["UserAnonyme", "CitoyenVirtuel"],
            PiiType.NATIONALITE: ["Française", "Européenne"],
            PiiType.DATE: ["01/01/2026", "15/02/2026"],
            PiiType.AUTRE_IDENTIFIANT: [
                "https://www.linkedin.com/in/profil-anonyme-exemple",
                "https://portfolio.exemple-anonyme.fr/projets",
                "ID-REF-9842",
                "https://github.com/collaborateur-anonyme",
            ],
        }

    def apply(self, text: str, entities: list[PiiEntity]) -> RedactionResult:
        """Remplace chaque entité détectée par un pseudonyme réaliste et cohérent."""
        if not entities or not text:
            return RedactionResult(text=text, replacements=0, mapping={})

        mapping: dict[str, str] = {}
        used_pseudos: set[str] = set()
        index_tracker: dict[PiiType, int] = {}

        # 1. Attribution d'un pseudonyme strictement unique et cohérent (GEN-1)
        for entity in entities:
            val = entity.get_text(text)
            if val not in mapping:
                pool = self._fakes_pool.get(entity.pii_type, [f"Pseudo_{entity.pii_type.value}"])
                idx = index_tracker.get(entity.pii_type, 0)
                base = pool[idx % len(pool)]
                cycle = idx // len(pool)

                # Si le pool est épuisé par un grand nombre d'entités, suffixer pour garantir l'unicité
                candidate = f"{base}-{cycle + 1}" if cycle > 0 else base
                counter = 1
                while candidate in used_pseudos:
                    candidate = f"{base}-{cycle + counter}"
                    counter += 1

                index_tracker[entity.pii_type] = idx + 1
                used_pseudos.add(candidate)
                mapping[val] = candidate

        # 2. Substitution de la fin vers le début
        sorted_entities = sorted(entities, key=lambda e: e.start, reverse=True)
        redacted = text
        for entity in sorted_entities:
            val = entity.get_text(text)
            pseudo = mapping[val]
            redacted = redacted[: entity.start] + pseudo + redacted[entity.end :]

        return RedactionResult(
            text=redacted,
            replacements=len(entities),
            mapping=mapping,
        )


class RedactionService:
    """
    Service gérant l'application des règles décisionnelles et des stratégies de caviardage
    sur un Document conformément au cahier des charges.
    """

    def __init__(self) -> None:
        """Initialize the redaction service and register masking/pseudonymization strategies."""
        pseudonym_strat = PseudonymizationStrategy()
        self.strategies: dict[str, RedactionStrategy] = {
            "masking": MaskingStrategy(),
            "pseudonym": pseudonym_strat,
            "pseudonymization": pseudonym_strat,
        }

    def redact(
        self,
        doc: Document,
        entities: list[PiiEntity],
        strategy_name: str = "masking",
    ) -> RedactionResult:
        """Sélectionne les entités selon le contexte et applique la stratégie de caviardage."""
        decision_rule = DecisionRule(context=doc.context)
        selected_entities = decision_rule.select(entities)

        strategy = self.strategies.get(strategy_name, self.strategies["masking"])
        return strategy.apply(doc.content, selected_entities)
