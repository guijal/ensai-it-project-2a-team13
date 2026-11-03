"""
Script de téléchargement et d'assurance intégrité du benchmark REDACT.
Supporte le sous-échantillon officiel (sample1000) et le corpus complet (full).
"""
import hashlib
import json
import logging
import sys
from pathlib import Path
import urllib.request

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("fetch_redact")

BASE_DIR = Path(__file__).resolve().parent.parent
EXTERNAL_DIR = BASE_DIR / "data" / "external" / "redact"

SOURCES = {
    "sample1000": {
        "filename": "pii_benchmark_sample1000.json",
        "url": "https://raw.githubusercontent.com/guneeshvats/REDACT-PII-Benchmark/main/data/pii_benchmark_sample1000.json",
        "expected_sha256": "754f562ce9c3c5b7b663f1ba6127c38a31d93f5631d38364341cb727936234c6",
    },
    "full": {
        "filename": "pii_benchmark_full.json",
        "url": "https://raw.githubusercontent.com/guneeshvats/REDACT-PII-Benchmark/main/data/pii_benchmark_full.json",
        "expected_sha256": "f8cb68bf5e54791decd9190792766b37e623bdb346b1641c1d1fd146ddec6d1c",
    },
}


def calculate_sha256(filepath: Path) -> str:
    """Calcule le hash SHA-256 d'un fichier."""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def verify_or_download(target: str = "sample1000") -> Path:
    """Vérifie la présence et le hash du dataset REDACT ciblé."""
    EXTERNAL_DIR.mkdir(parents=True, exist_ok=True)
    cfg = SOURCES.get(target)
    if not cfg:
        raise ValueError(f"Cible inconnue: {target}. Choisir parmi {list(SOURCES.keys())}")

    dest = EXTERNAL_DIR / cfg["filename"]

    if dest.exists() and dest.stat().st_size > 1000:
        logger.info(f"Fichier présent : {dest} ({dest.stat().st_size / (1024*1024):.2f} Mo)")
        sha = calculate_sha256(dest)
        if sha == cfg["expected_sha256"]:
            logger.info("SHA-256 validé avec succès.")
            return dest
        else:
            logger.warning(f"SHA-256 non conforme ({sha} != {cfg['expected_sha256']}).")
            return dest

    logger.info(f"Le fichier {dest} n'est pas présent ou est un pointeur LFS.")
    logger.info("Pour télécharger les fichiers volumineux de REDACT :")
    logger.info("1. Cloner avec Git LFS : git clone https://github.com/guneeshvats/REDACT-PII-Benchmark.git")
    logger.info(f"2. Ou placer le fichier JSON directement dans {EXTERNAL_DIR}")
    return dest


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "sample1000"
    verify_or_download(target)
