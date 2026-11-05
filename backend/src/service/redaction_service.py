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
        super().__init__(name="masking")

    def apply(self, text: str, entities: list[PiiEntity]) -> RedactionResult:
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
        super().__init__(name="pseudonym")
        self._fakes_pool: dict[PiiType, list[str]] = {
            PiiType.NOM: ["Martin", "Bernard", "Thomas", "Petit", "Robert", "Richard", "Durand"],
            PiiType.PRENOM: ["Alexandre", "Camille", "Nicolas", "Julien", "Sophie", "Lucas", "Lea"],
            PiiType.VILLE: ["Bordeaux", "Nantes", "Toulouse", "Strasbourg", "Lille", "Rennes"],
            PiiType.ENTREPRISE: ["Acme Corp", "TechNova", "Global Services", "InnoSolutions"],
            PiiType.POSTE: ["Directeur de projet", "Consultant", "Analyste", "Responsable administratif"],
            PiiType.EMAIL: ["contact.anonymise@domaine-exemple.fr", "utilisateur.test@exemple.org"],
            PiiType.TELEPHONE: ["01 99 00 11 22", "06 99 88 77 66", "07 12 34 56 78"],
            PiiType.ADRESSE_POSTALE: ["10 rue de la Paix, 75000 Paris", "25 avenue des Lilas, 35000 Rennes"],
            PiiType.DATE_NAISSANCE: ["01/01/1980", "15/06/1985", "20/09/1990"],
            PiiType.IBAN: ["FR7630006000010000000000030"],
            PiiType.SECURITE_SOCIALE: ["1 80 01 75 000 000 00"],
            PiiType.CARTE_BANCAIRE: ["4111 1111 1111 1111"],
            PiiType.PLAQUE_IMMATRICULATION: ["AA-000-AA"],
            PiiType.PASSEPORT: ["00AA00000"],
            PiiType.PERMIS_CONDUIRE: ["000000000000"],
            PiiType.NUMERO_ETUDIANT: ["202600000"],
            PiiType.ADRESSE_IP: ["192.168.1.1"],
            PiiType.COORDONNEES_GPS: ["48.8566, 2.3522"],
            PiiType.ASSOCIATION: ["Association Solidarité Exemple"],
            PiiType.PSEUDO: ["UserAnonyme"],
            PiiType.NATIONALITE: ["Française"],
            PiiType.DATE: ["01/01/2026"],
        }

    def apply(self, text: str, entities: list[PiiEntity]) -> RedactionResult:
        if not entities or not text:
            return RedactionResult(text=text, replacements=0, mapping={})

        mapping: dict[str, str] = {}
        index_tracker: dict[PiiType, int] = {}

        # 1. Attribution d'un pseudonyme cohérent
        for entity in entities:
            val = entity.get_text(text)
            if val not in mapping:
                pool = self._fakes_pool.get(entity.pii_type, [f"Pseudo_{entity.pii_type.value}"])
                idx = index_tracker.get(entity.pii_type, 0)
                pseudo = pool[idx % len(pool)]
                index_tracker[entity.pii_type] = idx + 1
                mapping[val] = pseudo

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
