# Frontend — Interface graphique Anonymia

Interface web construite avec [Streamlit](https://streamlit.io/) pour l'application **Anonymia**, dediee a l'anonymisation et au caviardage de donnees personnelles (PII). Elle consomme exclusivement l'API REST FastAPI du backend.

## Lancement

Depuis la racine du projet :

```bash
uv sync --project frontend --all-extras
cd frontend
uv run --project . streamlit run src/app.py
```

L'interface sera accessible sur [http://localhost:8000](http://localhost:8000).

---

## Architecture de l'application

| Element | Role |
| --- | --- |
| `src/app.py` | Tableau de bord d'accueil, statut des services et navigation rapide |
| `src/pages/1_Authentification.py` | Connexion, inscription et selection de profils de test (RBAC) |
| `src/pages/2_Caviardage.py` | Saisie/upload `.txt`, choix de detection (Regex / Hybride LLM), strategie (Balises / Pseudonymes), alertes anti-injection, previsualisation et telechargement |
| `src/pages/3_Historique_Audit.py` | Tracabilite et registre d'audit sans texte brut (acces superviseurs et administrateurs) |
| `src/pages/4_Administration.py` | Gestion des comptes (desactivation logique `actif = false`), habilitations et sessions actives |
| `src/pages/5_Configuration.py` | Parametrage du fournisseur LLM souverain (Ollama en local ou API SSPCloud) et mesure de latence |
| `src/utils/api_client.py` | Client HTTP centralise (gestion des en-tetes, token `X-Auth-Token` et timeouts) |
| `src/utils/auth_guard.py` | Controle d'acces par role (`check_authentication`), sessions et barre laterale dynamique |
| `src/utils/log_init.py` | Journalisation rotative dediee par page |
| `src/utils/env_variables.py` | Chargement des variables d'environnement (`BACKEND_URL`, `BACKEND_TIMEOUT`) |

> [!IMPORTANT]
> Conformement aux principes de confidentialite d'Anonymia, le frontend ne communique **jamais directement avec la base de donnees** et ne conserve aucun texte brut ni PII en clair.

---

## Gestion des roles et controle d'acces (RBAC)

L'application distingue quatre niveaux d'acces :
1. **Visiteur non-connecte :** Acces a la page d'accueil et d'authentification.
2. **Utilisateur standard :** Acces au caviardage de documents textuels.
3. **Superviseur :** Droits utilisateur + consultation de l'historique d'audit et des metadonnees anonymisees.
4. **Administrateur :** Droits superviseur + gestion des comptes, habilitations et configuration des modeles.

---

## Dispositif de securite en 3 couches (Cote Frontend)

- **Alerte Rouge Anti-Injection :** Si un document soumis contient une tentative d'injection de prompt (*Prompt Injection*), une alerte visuelle rouge s'affiche et le traitement est intercepte.
- **Mode Degrade (Alerte Orange) :** En cas d'indisponibilite ou de depassement du timeout LLM, l'interface notifie l'utilisateur de la bascule automatique sur le detecteur Regex pour garantir la continuite de service.

---

## Qualite et Tests

```bash
# Verification du code avec Ruff
uv run --project frontend ruff check frontend/src frontend/tests
uv run --project frontend ruff format --check frontend/src frontend/tests

# Execution des tests unitaires
uv run --project frontend pytest -c frontend/pyproject.toml frontend/tests
```
