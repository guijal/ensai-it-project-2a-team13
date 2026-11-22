#!/usr/bin/env python3
"""Script CLI d'administration d'urgence (Break-Glass) pour Anonymia.

Permet à l'administrateur système (ayant accès au serveur/terminal) de :
- Créer un compte administrateur d'urgence sur la base active.
- Réinitialiser le mot de passe d'un compte administrateur en cas d'oubli ou de verrouillage.
- Lister les comptes enregistrés sur la base actuellement branchée.

Sécurité :
- N'expose aucun endpoint Web (aucun risque HTTP / CWE-306).
- Vérifie la politique de robustesse du mot de passe (>= 8 caractères, lettre + chiffre).
"""
import argparse
import os
import re
import sys
from pathlib import Path

# Injection du répertoire backend dans le sys.path
ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
BACKEND_SRC = BACKEND_DIR / "src"

# Auto-relais vers le virtualenv backend si le python système n'a pas les dépendances
venv_python = BACKEND_DIR / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
if venv_python.exists() and Path(sys.executable).resolve() != venv_python.resolve():
    try:
        import dotenv  # noqa: F401
    except ImportError:
        import subprocess

        sys.exit(subprocess.call([str(venv_python)] + sys.argv))

for p in (str(BACKEND_SRC), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

# Chargement des variables d'environnement
from utils.env_variables import load_environment_variables  # noqa: E402

load_environment_variables()

from src.business_object.user import User  # noqa: E402
from src.dao.db_connection import DBConnection  # noqa: E402
from src.dao.user_dao import UserDao  # noqa: E402
from utils.security import hash_password  # noqa: E402


def validate_password_complexity(password: str) -> None:
    """Valide que le mot de passe respecte la politique de sécurité Anonymia."""
    if len(password) < 8:
        raise ValueError("Le mot de passe doit comporter au moins 8 caractères.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("Le mot de passe doit contenir au moins une lettre et un chiffre.")


def validate_email_format(email: str) -> None:
    """Valide la forme syntaxique de l'adresse e-mail."""
    pattern = r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"
    if not re.match(pattern, email):
        raise ValueError(f"L'adresse e-mail '{email}' est invalide.")


def cmd_list(args: argparse.Namespace) -> int:
    """Affiche la liste de tous les utilisateurs de la base active."""
    user_dao = UserDao()
    db = DBConnection()
    engine_name = "SQLite local" if db.is_sqlite else f"PostgreSQL ({os.getenv('POSTGRES_HOST')})"
    target = os.getenv("SQLITE_DB_PATH", "data/anonymia.db") if db.is_sqlite else os.getenv("POSTGRES_DATABASE")

    print(f"\n📦 Moteur BDD actif : {engine_name} [{target}]")
    users = user_dao.list_all()
    if not users:
        print("ℹ️ Aucun utilisateur enregistré dans cette base de données (base vierge).\n")
        return 0

    print(f"👥 Utilisateurs trouvés ({len(users)}) :\n")
    print(f"{'ID':<6} {'Rôle':<16} {'Actif':<8} {'Email':<35} {'Nom Complet':<25}")
    print("-" * 90)
    for u in users:
        full_name = f"{u.prenom} {u.nom}".strip() or "-"
        actif_str = "Oui" if u.actif else "Non"
        print(f"{u.id_utilisateur:<6} {u.role:<16} {actif_str:<8} {u.email:<35} {full_name:<25}")
    print("")
    return 0


def cmd_create(args: argparse.Namespace) -> int:
    """Crée ou promeut un compte administrateur sur la base active."""
    email = args.email.strip().lower()
    password = args.password

    try:
        validate_email_format(email)
        validate_password_complexity(password)
    except ValueError as exc:
        print(f"❌ Erreur de validation : {exc}")
        return 1

    user_dao = UserDao()
    existing = user_dao.get_by_email(email)

    if existing:
        print(f"⚠️ L'utilisateur '{email}' existe déjà (ID {existing.id_utilisateur}, rôle actuel: {existing.role}).")
        confirm = input("Voulez-vous le promouvoir administrateur et mettre à jour son mot de passe ? [o/N] ").strip().lower()
        if confirm != "o":
            print("Opération annulée.")
            return 0
        user_dao.update_password(existing.id_utilisateur, hash_password(password))
        user_dao.update_role(existing.id_utilisateur, "administrateur")
        user_dao.update_actif(existing.id_utilisateur, True)
        print(f"✅ Compte '{email}' promu administrateur actif avec succès !")
        return 0

    new_user = User(
        id_utilisateur=0,
        email=email,
        mdp_hash=hash_password(password),
        prenom=args.prenom or "Admin",
        nom=args.nom or "Secours",
        role="administrateur",
        organisation=args.organisation or "ENSAI",
        actif=True,
    )
    created = user_dao.create(new_user)
    print(f"✅ Nouveau compte administrateur créé avec succès (ID: {created.id_utilisateur}, Email: {created.email}) !")
    return 0


def cmd_reset_password(args: argparse.Namespace) -> int:
    """Réinitialise le mot de passe d'un compte sur la base active."""
    email = args.email.strip().lower()
    password = args.password

    try:
        validate_email_format(email)
        validate_password_complexity(password)
    except ValueError as exc:
        print(f"❌ Erreur de validation : {exc}")
        return 1

    user_dao = UserDao()
    user = user_dao.get_by_email(email)
    if not user:
        print(f"❌ Aucun utilisateur trouvé avec l'email '{email}'. Utilisez la sous-commande 'create' pour créer un compte.")
        return 1

    user_dao.update_password(user.id_utilisateur, hash_password(password))
    user_dao.update_actif(user.id_utilisateur, True)
    print(f"✅ Mot de passe mis à jour avec succès pour '{email}' (Compte réactivé) !")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Outil CLI de secours pour la gestion des administrateurs Anonymia."
    )
    subparsers = parser.add_subparsers(dest="command", help="Action à exécuter")

    # Commande list
    subparsers.add_parser("list", help="Lister les utilisateurs de la base active")

    # Commande create
    parser_create = subparsers.add_parser("create", help="Créer un compte administrateur")
    parser_create.add_argument("--email", required=True, help="Adresse email de l'administrateur")
    parser_create.add_argument("--password", required=True, help="Mot de passe robuste (>= 8 car., lettre + chiffre)")
    parser_create.add_argument("--prenom", default="Admin", help="Prénom (défaut: Admin)")
    parser_create.add_argument("--nom", default="Secours", help="Nom (défaut: Secours)")
    parser_create.add_argument("--organisation", default="ENSAI", help="Organisation (défaut: ENSAI)")

    # Commande reset-password
    parser_reset = subparsers.add_parser("reset-password", help="Réinitialiser le mot de passe d'un compte")
    parser_reset.add_argument("--email", required=True, help="Adresse email du compte à réinitialiser")
    parser_reset.add_argument("--password", required=True, help="Nouveau mot de passe")

    args = parser.parse_args()

    if args.command == "list":
        return cmd_list(args)
    elif args.command == "create":
        return cmd_create(args)
    elif args.command == "reset-password":
        return cmd_reset_password(args)
    else:
        parser.print_help()
        return 0


if __name__ == "__main__":
    sys.exit(main())
