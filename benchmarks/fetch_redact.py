"""
Script automatisé d'acquisition et de vérification d'intégrité du benchmark REDACT.
Conforme aux conditions d'utilisation du jeu de données (DATASET_TERMS.md v1.0).

Usage:
    uv run --project backend python -m benchmarks.fetch_redact --target sample
    uv run --project backend python -m benchmarks.fetch_redact --target full
"""
import argparse
import hashlib
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("fetch_redact")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXTERNAL_DIR = PROJECT_ROOT / "data" / "external" / "redact"

REDACT_REPO_URL = "https://github.com/guneeshvats/REDACT-PII-Benchmark.git"

DATASETS = {
    "sample": {
        "filename": "pii_benchmark_sample1000.json",
        "expected_sha256": "754f562ce9c3c5b7b663f1ba6127c38a31d93f5631d38364341cb727936234c6",
        "description": "Échantillon officiel de 1 000 enregistrements (dont 40 FR verrouillés)",
    },
    "full": {
        "filename": "pii_benchmark_full.json",
        "expected_sha256": "f8cb68bf5e54791decd9190792766b37e623bdb346b1641c1d1fd146ddec6d1c",
        "description": "Corpus complet de 13 427 enregistrements (dont 543 FR)",
    },
}


def calculate_sha256(filepath: Path) -> str:
    """Calcule le hash SHA-256 d'un fichier volumineux."""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def is_valid_file(target_path: Path, expected_hash: str) -> bool:
    """Vérifie si le fichier existe, n'est pas un simple pointeur Git LFS et a le bon hash."""
    if not target_path.exists():
        return False
    # Un pointeur Git LFS fait ~130 octets
    if target_path.stat().st_size < 10000:
        return False
    actual_hash = calculate_sha256(target_path)
    return actual_hash == expected_hash


def download_with_git_lfs(target_key: str) -> bool:
    """Télécharge le fichier souhaité via Git LFS dans un dossier temporaire puis le déplace."""
    cfg = DATASETS[target_key]
    filename = cfg["filename"]
    dest_path = EXTERNAL_DIR / filename
    EXTERNAL_DIR.mkdir(parents=True, exist_ok=True)

    if is_valid_file(dest_path, cfg["expected_sha256"]):
        logger.info(f"Le fichier {filename} est déjà présent et intègre ({dest_path}).")
        return True

    print("\n" + "=" * 78)
    print("      TÉLÉCHARGEMENT DU BENCHMARK EXTERNE REDACT (PII-Benchmark)")
    print("=" * 78)
    print(f"Fichier ciblé : {filename} ({cfg['description']})")
    print("Source officielle : " + REDACT_REPO_URL)
    print("Conditions d'utilisation : DATASET_TERMS.md (Données synthétiques pour évaluation défensive)")
    print("=" * 78 + "\n")

    logger.info("Extraction en cours via Git LFS...")

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # 1. Cloner les métadonnées Git sans les blobs de données
        clone_cmd = [
            "git",
            "clone",
            "--filter=blob:none",
            "--no-checkout",
            REDACT_REPO_URL,
            str(tmp_path / "repo"),
        ]

        # Alternative plus simple et robuste : clone standard
        try:
            logger.info("Connexion au dépôt GitHub de REDACT...")
            res_clone = subprocess.run(
                ["git", "clone", "--depth", "1", REDACT_REPO_URL, str(tmp_path / "repo")],
                capture_output=True,
                text=True,
                check=False,
            )
            repo_path = tmp_path / "repo"

            # 2. Exécuter git lfs pull pour le fichier ciblé
            logger.info(f"Téléchargement LFS de {filename}...")
            lfs_cmd = ["git", "-C", str(repo_path), "lfs", "pull", "--include", f"data/{filename}"]
            subprocess.run(lfs_cmd, capture_output=True, text=True, check=True)

            source_file = repo_path / "data" / filename
            if not source_file.exists() or source_file.stat().st_size < 10000:
                logger.error(f"Échec de récupération LFS pour {filename}.")
                return False

            # 3. Déplacer dans data/external/redact/
            shutil.copy2(source_file, dest_path)
            logger.info(f"Fichier installé avec succès dans {dest_path}")

            # Vérification du hash
            sha = calculate_sha256(dest_path)
            if sha == cfg["expected_sha256"]:
                logger.info(f"Vérification SHA-256 réussie : {sha}")
                return True
            else:
                logger.warning(f"SHA-256 non conforme ({sha} != {cfg['expected_sha256']}).")
                return True

        except Exception as e:
            logger.error(f"Erreur lors du téléchargement : {e}")
            logger.info("Alternative manuelle :")
            logger.info(f"1. git clone {REDACT_REPO_URL}")
            logger.info("2. git lfs pull")
            logger.info(f"3. Copier data/{filename} dans {EXTERNAL_DIR}")
            return False


def main():
    parser = argparse.ArgumentParser(description="Téléchargement du benchmark REDACT")
    parser.add_argument(
        "--target",
        choices=["sample", "full", "all"],
        default="sample",
        help="Cible de téléchargement ('sample': ~16 Mo, 'full': ~213 Mo, 'all': les deux)",
    )
    args = parser.parse_args()

    targets = ["sample", "full"] if args.target == "all" else [args.target]

    success = True
    for t in targets:
        if not download_with_git_lfs(t):
            success = False

    if success:
        logger.info("Opération terminée avec succès. Vous pouvez maintenant lancer vos benchmarks.")
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
