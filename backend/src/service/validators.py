import re


class Validators:
    """
    Validateurs algorithmiques et arithmétiques pour le contrôle d'intégrité des PII normées,
    conforme au diagramme de classes UML.
    """

    @staticmethod
    def is_valid_nir(value: str) -> bool:
        """
        Valide un numéro de sécurité sociale français (NIR) à 15 chiffres avec sa clé de contrôle INSEE.
        Supporte les spécificités de la Corse (2A remplacé par 19, 2B remplacé par 18).
        """
        clean = re.sub(r"[\s.-]", "", value).strip()
        if len(clean) != 15:
            return False

        # Gestion des départements de Corse (2A / 2B)
        nir_prefix = clean[:5]
        dept = clean[5:7].upper()
        nir_suffix = clean[7:13]
        cle_str = clean[13:15]

        if not cle_str.isdigit():
            return False

        if dept == "2A":
            num_str = nir_prefix + "19" + nir_suffix
        elif dept == "2B":
            num_str = nir_prefix + "18" + nir_suffix
        else:
            num_str = clean[:13]

        if not num_str.isdigit():
            return False

        num_13 = int(num_str)
        cle = int(cle_str)
        cle_attendue = 97 - (num_13 % 97)
        return cle == cle_attendue

    @staticmethod
    def validate_nir_confidence(value: str) -> float | None:
        """
        Évalue la confiance d'un candidat au numéro de sécurité sociale pour le caviardage :
        - 1.0 (100%) si la structure et la clé arithmétique INSEE sont toutes deux valides.
        - 0.7 (70%) si la structure à 15 chiffres est plausible mais que la clé est erronée.
        - None si la structure est fondamentalement invalide.
        """
        clean = re.sub(r"[\s.-]", "", value).strip()
        if len(clean) != 15:
            return None

        # Sexe : 1 (homme) ou 2 (femme)
        if clean[0] not in ("1", "2"):
            return None

        # Clé INSEE arithmétiquement exacte -> Confiance maximale (100%)
        if Validators.is_valid_nir(value):
            return 1.0

        # Clé erronée ou faute de frappe mais structure générale de NIR -> Confiance assouplie (70%)
        return 0.7

    @staticmethod
    def is_valid_iban(value: str) -> bool:
        """
        Valide un IBAN selon la norme ISO 7064 (algorithme Modulo 97).
        """
        clean = re.sub(r"\s+", "", value).strip().upper()
        if len(clean) < 15 or len(clean) > 34:
            return False

        if not clean[:2].isalpha() or not clean[2:4].isdigit():
            return False

        # Déplacer les 4 premiers caractères à la fin
        reordered = clean[4:] + clean[:4]

        # Remplacement de chaque lettre par sa valeur numérique (A=10, ..., Z=35)
        numeric_str = ""
        for char in reordered:
            if char.isdigit():
                numeric_str += char
            elif char.isalpha():
                numeric_str += str(ord(char) - ord("A") + 10)
            else:
                return False

        try:
            return int(numeric_str) % 97 == 1
        except ValueError:
            return False

    @staticmethod
    def validate_iban_confidence(value: str) -> float | None:
        """
        Évalue la confiance d'un candidat IBAN en priorisant le rappel pour le caviardage (GEN-5) :
        - 1.0 si la structure et le modulo 97 sont exacts.
        - 0.75 si le format correspond mais qu'une faute de frappe a altéré la clé (ne pas laisser fuiter).
        """
        clean = re.sub(r"\s+", "", value).strip().upper()
        if len(clean) < 15 or len(clean) > 34:
            return None
        if not clean[:2].isalpha() or not clean[2:4].isdigit():
            return None
        if Validators.is_valid_iban(value):
            return 1.0
        return 0.75

    @staticmethod
    def is_valid_luhn(value: str) -> bool:
        """
        Valide un numéro de carte bancaire avec la formule de Luhn.
        """
        clean = re.sub(r"[\s-]", "", value).strip()
        if not clean.isdigit() or len(clean) < 2:
            return False

        total = 0
        reverse_digits = clean[::-1]

        for i, digit_char in enumerate(reverse_digits):
            n = int(digit_char)
            if i % 2 == 1:
                n *= 2
                if n > 9:
                    n -= 9
            total += n

        return total % 10 == 0

    @staticmethod
    def validate_card_confidence(value: str) -> float | None:
        """
        Évalue la confiance d'une carte bancaire en priorisant le rappel pour le caviardage (GEN-5) :
        - 1.0 si l'algorithme de Luhn est arithmétiquement exact.
        - 0.75 si le bloc de 16 chiffres est plausible mais que la somme de Luhn échoue (faute de frappe).
        """
        clean = re.sub(r"[\s-]", "", value).strip()
        if not clean.isdigit() or len(clean) < 13 or len(clean) > 19:
            return None
        if Validators.is_valid_luhn(value):
            return 1.0
        return 0.75
