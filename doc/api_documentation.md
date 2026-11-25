# Documentation de l'API REST — Anonymia

Bienvenue sur la documentation technique de l'API d'**Anonymia**, la plateforme souveraine de détection et de caviardage de données à caractère personnel (PII) pour documents administratifs.

L'API est développée avec [FastAPI](https://fastapi.tiangolo.com/) et propose un traitement asynchrone, une détection hybride (expressions régulières haute fidélité + modèle de langage souverain + reconnaissance d'entités nommées locale), ainsi qu'un système de protection anti-injection de prompt en 3 couches.

---

## Sommaire

1. [Architecture & Principes Généraux](#1-architecture--principes-généraux)
2. [Accès aux Interfaces Interactives](#2-accès-aux-interfaces-interactives)
3. [Authentification & En-têtes HTTP](#3-authentification--en-têtes-http)
4. [Référence des Endpoints](#4-référence-des-endpoints)
   - [4.1 POST `/api/v1/sanitize` (Caviardage de document)](#41-post-apiv1sanitize)
   - [4.2 GET `/api/v1/config/llm` (Consultation configuration LLM)](#42-get-apiv1configllm)
   - [4.3 POST `/api/v1/config/llm` (Modification configuration LLM)](#43-post-apiv1configllm)
   - [4.4 POST `/api/v1/config/llm/test` (Test de connectivité LLM)](#44-post-apiv1configllmtest)
   - [4.5 GET `/health` (Sonde de vie)](#45-get-health)
   - [4.6 POST `/reset_database` (Réinitialisation base de données)](#46-post-reset_database)
5. [Catalogue des Données Personnelles (PII)](#5-catalogue-des-données-personnelles-pii)
6. [Sécurité & Résilience](#6-sécurité--résilience)
   - [Protection Anti-Injection de Prompt (Couche 2)](#protection-anti-injection-de-prompt-couche-2)
   - [Mode Dégradé & Résilience](#mode-dégradé--résilience)
   - [Empreinte et Traçabilité](#empreinte-et-traçabilité)
7. [Exemples d'Intégration](#7-exemples-dintégration)
   - [Exemple en cURL](#exemple-en-curl)
   - [Exemple en Python (`requests`)](#exemple-en-python-requests)
   - [Exemple en Python (`httpx` asynchrone)](#exemple-en-python-httpx-asynchrone)
8. [Codes de Statut et Gestion des Erreurs](#8-codes-de-statut-et-gestion-des-erreurs)

---

## 1. Architecture & Principes Généraux

L'API respecte une architecture stricte en couches découplées :

```text
Requête HTTP -> Controller -> Service -> Détecteurs (Regex, LLM & NER) -> Rédaction -> Réponse HTTP
```

- **Controller (`src/controller/`) :** Réceptionne la requête HTTP, applique la validation de schéma Pydantic et sérialise la réponse.
- **Service (`src/service/`) :** Contient la logique d'orchestration (pré-filtrage sécurité, exécution concurrente des détecteurs, fusion des entités, masquage/pseudonymisation).
- **Détecteurs (`src/service/regex_detector.py`, `src/service/llm/` & `src/service/ner_detector.py`) :**
  - **Regex :** Détection déterministe et instantanée des formats normés (NIR, IBAN, emails, téléphones...).
  - **LLM :** Détection contextuelle des entités sémantiques (noms, adresses, entreprises...).
  - **NER :** Reconnaissance d'entités nommées par un modèle spaCy local (personnes, lieux, organisations), sans appel au LLM.

L'API est totalement **stateless** : les textes soumis ne sont jamais persistés en base de données ni conservés sur le serveur.

---

## 2. Accès aux Interfaces Interactives

L'API fournit une documentation OpenAPI interactive auto-générée accessible dès le lancement du serveur :

| Interface | URL locale par défaut | Description |
| :--- | :--- | :--- |
| **Swagger UI** | `http://localhost:5000/docs` | Interface de test interactive (envoi de requêtes en direct) |
| **ReDoc** | `http://localhost:5000/redoc` | Documentation détaillée et structurée en trois colonnes |
| **Spécification OpenAPI** | `http://localhost:5000/openapi.json` | Schéma JSON OpenAPI 3.1 brut |

> [!NOTE]
> L'accès à la racine `http://localhost:5000/` redirige automatiquement vers `/docs`.

---

## 3. Authentification & En-têtes HTTP

Toutes les requêtes envoyées à l'API doivent utiliser le format JSON standard.

### En-têtes standards
```http
Content-Type: application/json
Accept: application/json
```

### Authentification
Lors des appels émis par l'interface Streamlit ou un client externe avec contrôle d'accès :
```http
X-Auth-Token: <jeton_de_session>
```

---

## 4. Référence des Endpoints

### 4.1 POST `/api/v1/sanitize`

Traite, analyse et caviarde le texte d'un document administratif.

- **Méthode :** `POST`
- **URL :** `/api/v1/sanitize`
- **Tag :** `Caviardage`
- **Résumé :** Analyser et caviarder un document textuel

#### Corps de la Requête (Request Body)

| Champ | Type | Obligatoire | Valeur par défaut | Description |
| :--- | :---: | :---: | :---: | :--- |
| `text` | `string` | **Oui** | — | Contenu textuel brut du document à anonymiser. |
| `filename` | `string` | Non | `"document.txt"` | Nom d'origine du fichier (utilisé pour la traçabilité). |
| `detection_method` | `string` | Non | `"hybrid"` | Méthode d'analyse : `"hybrid"` (Regex + LLM + NER), `"ner"` (Regex + NER, sans LLM) ou `"regex"` (Regex seules). |
| `redaction_strategy` | `string` | Non | `"masking"` | Stratégie : `"masking"` (balises indexées type `[NOM_1]`) ou `"pseudonym"` (pseudonymes réalistes). |
| `injection_filter` | `boolean` | Non | `true` | Rejette le document (HTTP 400) si une tentative d'injection est repérée. `false` : le document est analysé, le modèle reste averti. |
| `population_size` | `string` | Non | `null` | Échelle d'organisation (ex: `"Petite structure (< 50)"`, `"50 - 500"`, `"> 500"`). |

#### Exemple de Requête

```json
{
  "text": "Monsieur Jean Dupont, joignable au 06 12 34 56 78 ou jean.dupont@ensai.fr, travaille chez Orange à Rennes.",
  "filename": "dossier_rh.txt",
  "detection_method": "hybrid",
  "redaction_strategy": "masking",
  "population_size": "Petite structure (< 50)"
}
```

#### Corps de la Réponse (Response Body — 200 OK)

| Champ | Type | Description |
| :--- | :---: | :--- |
| `txt_caviarde` | `string` | Texte complet anonymisé après application du caviardage. |
| `pii_detectees` | `array[object]` | Liste ordonnée des entités PII détectées dans le document. |
| `detecteurs_utilises` | `array[string]` | Liste des détecteurs ayant contribué (`RegexDetector`, `LlmDetector`, `NerDetector`). |
| `mode_degrade` | `boolean` | `true` si le détecteur sur lequel repose la méthode n'a pas pu servir : le LLM en mode `"hybrid"`, le NER en mode `"ner"`. |
| `degraded_reason` | `string \| null` | Explication de la cause du mode dégradé, si applicable. |
| `doc_hash` | `string` | Empreinte SHA-256 du document d'origine pour l'audit. |

Chaque objet de `pii_detectees` contient :
- `type` (`string`) : Type de l'entité (ex: `NOM`, `EMAIL`, `TELEPHONE`, `VILLE`).
- `valeur` (`string`) : Valeur textuelle originale extraite.
- `masque` (`string`) : Balise de remplacement appliquée (ex: `[NOM_1]`, `[EMAIL_1]`).
- `debut` (`integer`) : Indice du premier caractère dans le texte d'origine.
- `fin` (`integer`) : Indice du dernier caractère dans le texte d'origine.
- `detecteur` (`string`) : Détecteur source (`RegexDetector`, `LlmDetector` ou `NerDetector`).
- `confiance` (`float`) : Score de confiance entre `0.0` et `1.0`.

#### Exemple de Réponse

```json
{
  "txt_caviarde": "Monsieur [NOM_1], joignable au [TELEPHONE_1] ou [EMAIL_1], travaille chez [ENTREPRISE_1] à [VILLE_1].",
  "pii_detectees": [
    {
      "type": "NOM",
      "valeur": "Jean Dupont",
      "masque": "[NOM_1]",
      "debut": 9,
      "fin": 20,
      "detecteur": "LlmDetector",
      "confiance": 0.95
    },
    {
      "type": "TELEPHONE",
      "valeur": "06 12 34 56 78",
      "masque": "[TELEPHONE_1]",
      "debut": 35,
      "fin": 49,
      "detecteur": "RegexDetector",
      "confiance": 1.0
    },
    {
      "type": "EMAIL",
      "valeur": "jean.dupont@ensai.fr",
      "masque": "[EMAIL_1]",
      "debut": 53,
      "fin": 73,
      "detecteur": "RegexDetector",
      "confiance": 1.0
    },
    {
      "type": "ENTREPRISE",
      "valeur": "Orange",
      "masque": "[ENTREPRISE_1]",
      "debut": 90,
      "fin": 96,
      "detecteur": "LlmDetector",
      "confiance": 0.88
    },
    {
      "type": "VILLE",
      "valeur": "Rennes",
      "masque": "[VILLE_1]",
      "debut": 99,
      "fin": 105,
      "detecteur": "LlmDetector",
      "confiance": 0.92
    }
  ],
  "detecteurs_utilises": [
    "RegexDetector",
    "LlmDetector"
  ],
  "mode_degrade": false,
  "degraded_reason": null,
  "doc_hash": "c88b48873a216ecda1e847b36f78a221fbc4dfd5fa1103c80ff55fef7cc649c4"
}
```

#### Réponse en cas de Prompt Injection interceptée (400 Bad Request)

```json
{
  "detail": "ALERTE SECURITE - TENTATIVE D'INJECTION DETECTEE : Le document contient des motifs visant à détourner les instructions du système."
}
```

---

### 4.2 GET `/api/v1/config/llm`

Retourne la configuration actuelle du service d'inférence LLM, son statut de disponibilité et les modèles installés.

- **Méthode :** `GET`
- **URL :** `/api/v1/config/llm`
- **Tag :** `Configuration LLM`
- **Résumé :** Consulter la configuration LLM

#### Exemple de Réponse (200 OK)

```json
{
  "base_url": "http://localhost:11434/v1",
  "model": "qwen3.5:2b",
  "timeout": 30.0,
  "is_available": true,
  "installed_models": [
    "qwen3.5:2b",
    "gemma2:2b"
  ]
}
```

---

### 4.3 POST `/api/v1/config/llm`

Modifie dynamiquement les paramètres de connexion du service LLM sans redémarrage de l'application.

- **Méthode :** `POST`
- **URL :** `/api/v1/config/llm`
- **Tag :** `Configuration LLM`
- **Résumé :** Mettre à jour la configuration LLM

#### Corps de la Requête (Request Body)

| Champ | Type | Obligatoire | Valeur par défaut | Description |
| :--- | :---: | :---: | :---: | :--- |
| `base_url` | `string` | Non | `"http://localhost:11434/v1"` | URL de base de l'API compatible OpenAI (Ollama ou SSP Cloud). |
| `model` | `string` | Non | `"qwen3.5:2b"` | Identifiant du modèle LLM souverain. |
| `timeout` | `float` | Non | `30.0` | Délai d'expiration en secondes ($\ge 1.0$). |
| `api_key` | `string \| null` | Non | `null` | Jeton d'API (Bearer token). |

#### Exemple de Requête

```json
{
  "base_url": "https://api.lab.sspcloud.fr/v1",
  "model": "mistral-7b-instruct",
  "timeout": 20.0,
  "api_key": "votre-jeton-sspcloud"
}
```

#### Exemple de Réponse (200 OK)

```json
{
  "base_url": "https://api.lab.sspcloud.fr/v1",
  "model": "mistral-7b-instruct",
  "timeout": 20.0,
  "is_available": true,
  "installed_models": []
}
```

---

### 4.4 POST `/api/v1/config/llm/test`

Vérifie en direct la joignabilité du service LLM et calcule le temps de réponse aller-retour.

- **Méthode :** `POST`
- **URL :** `/api/v1/config/llm/test`
- **Tag :** `Configuration LLM`
- **Résumé :** Tester la connectivité et la latence du LLM

#### Exemple de Réponse — Modèle disponible (200 OK)

```json
{
  "success": true,
  "model": "qwen3.5:2b",
  "latency_ms": 32,
  "message": "Modèle 'qwen3.5:2b' opérationnel sur http://localhost:11434/v1."
}
```

#### Exemple de Réponse — Modèle indisponible (200 OK)

```json
{
  "success": false,
  "model": "qwen3.5:2b",
  "latency_ms": 15004,
  "message": "Le modèle 'qwen3.5:2b' n'est pas joignable ou n'est pas encore téléchargé dans Ollama. Vérifiez qu'Ollama est lancé ou exécutez dans un terminal : ollama run qwen3.5:2b"
}
```

---

### 4.5 GET `/health`

Vérifie l'état de fonctionnement immédiat de l'instance FastAPI (sonde de vie / liveness probe).

- **Méthode :** `GET`
- **URL :** `/health`
- **Tag :** `Système & Maintenance`

#### Exemple de Réponse (200 OK)

```json
{
  "status": "ok"
}
```

---

### 4.6 POST `/reset_database`

Réinitialise le schéma relationnel et insère les jeux de données initiaux de test PostgreSQL.

- **Méthode :** `GET`
- **URL :** `/reset_database`
- **Tag :** `Système & Maintenance`

#### Exemple de Réponse (200 OK)

```json
{
  "message": "Database re-initialization - SUCCESS"
}
```

---

## 5. Catalogue des Données Personnelles (PII)

L'API combine deux moteurs d'extraction complémentaires :

### Entités normées (Détecteur Regex)

| Type PII | Format cible | Exemple détecté | Confiance | Masquage indexé |
| :--- | :--- | :--- | :---: | :--- |
| `EMAIL` | Format RFC 5322 | `jean.dupont@ensai.fr` | 1.0 | `[EMAIL_1]` |
| `TELEPHONE` | Formats français (fixe, mobile, international `+33`) | `06 12 34 56 78` | 1.0 | `[TELEPHONE_1]` |
| `SECU_SOCIALE` | Numéro NIR français à 15 chiffres | `1 82 05 35 123 456 78` | 1.0 *(clé exacte)*<br>0.7 *(clé erronée)* | `[SECU_SOCIALE_1]` |
| `IBAN` | IBAN français / SEPA (Modulo 97) | `FR76 3000 6000 0112 3456 7890 189` | 1.0 | `[IBAN_1]` |
| `CARTE_BANCAIRE` | Cartes Visa / Mastercard (validation Luhn) | `4970 1234 5678 9012` | 1.0 | `[CARTE_BANCAIRE_1]` |
| `CARTE_IDENTITE` | CNI française ancienne (12 car.) ou nouveau format | `120475123456` | 0.85 | `[CARTE_IDENTITE_1]` |
| `PASSEPORT` | Numéro de passeport français (9 caractères) | `14AB12345` | 1.0 | `[PASSEPORT_1]` |
| `PERMIS_CONDUIRE`| Permis français à 12 chiffres | `123456789012` | 0.85 | `[PERMIS_CONDUIRE_1]` |
| `PLAQUE_IMMATRICULATION` | SIV (`AA-123-AA`) ou FNI (`1234 AB 75`) | `AB-123-CD` | 1.0 | `[PLAQUE_IMMATRICULATION_1]` |
| `COORDONNEES_GPS`| Paires de coordonnées géographiques décimales | `48.8566, 2.3522` | 1.0 | `[COORDONNEES_GPS_1]` |
| `NUM_ETUDIANT` | Identifiants universitaires (9 chiffres) | `221045678` | 0.9 | `[NUM_ETUDIANT_1]` |
| `ADRESSE_IP` | Adresses IPv4 | `192.168.1.42` | 1.0 | `[ADRESSE_IP_1]` |

### Entités contextuelles (Détecteur LLM Souverain)

| Type PII | Rôle sémantique | Exemples |
| :--- | :--- | :--- |
| `NOM` | Noms de famille | `Dupont`, `Martin`, `de La Tour` |
| `PRENOM` | Prénoms | `Jean`, `Alice`, `Alexandre` |
| `ADRESSE_POSTALE` | Voies, numéros et adresses physiques | `12 rue des Fleurs` |
| `VILLE` | Communes et localités | `Rennes`, `Bruz`, `Paris` |
| `ENTREPRISE` | Dénominations de sociétés et employeurs | `Orange`, `TotalEnergies`, `Insee` |
| `POSTE` | Titres, fonctions et métiers exercés | `Directeur financier`, `Secrétaire général` |
| `DATE_NAISSANCE` | Dates de naissance exprimées en texte naturel | `né le 15 mars 1985` |
| `NATIONALITE` | Nationalités et citoyennetés | `française`, `canadienne` |
| `ASSOCIATION` | Organismes associatifs | `Secours Populaire`, `Croix-Rouge` |
| `PSEUDO` | Identifiants en ligne et pseudonymes | `@jdupont_35` |

### Entités contextuelles (Détecteur NER local)

Le modèle spaCy `fr_core_news_lg` ne connaît que quatre étiquettes, converties en types de l'application. Sa confiance est la précision mesurée du modèle sur l'étiquette (environ 0,91 pour PER, 0,84 pour LOC, 0,79 pour ORG).

| Étiquette du modèle | Type PII | Règle |
| :--- | :--- | :--- |
| `PER` (personne) | `PRENOM`, `NOM` | Découpé comme le fait le LLM ; civilités, titres et formules de politesse écartés. |
| `LOC` (lieu) | `VILLE`, `ADRESSE_POSTALE` | Adresse pour une voie ou un lieu précédé d'un code postal ; numéro, voie, code postal et commune réunis. « France » et « Europe » ignorées. |
| `ORG` (organisation) | `ASSOCIATION`, `ENTREPRISE` | Association quand le nom ou les mots qui le précèdent la désignent ainsi. |
| `MISC` (divers) | `ASSOCIATION` | Retenu seulement pour le nom d'une association. |

Le NER ne détecte ni les dates, ni les fonctions, ni les nationalités, ni les pseudonymes : ces types restent l'affaire du LLM.

---

## 6. Sécurité & Résilience

### Protection Anti-Injection de Prompt (Couche 2)
Avant toute analyse par le modèle de langage, le document textuel passe par le filtre d'injection (`InjectionPrefilter`).
- **Motifs surveillés :** Évasion d'instructions (`ignore previous instructions`), impersonation (`act as DAN`, `system prompt override`), injection de balises (`<system>`, `[INST]`).
- **Comportement :** Si un motif suspect est détecté, la requête est rejetée avec un code **HTTP 400** et une alerte de sécurité. Le modèle LLM n'est jamais sollicité.

### Mode Dégradé & Résilience
Si la méthode demandée est `"hybrid"` mais que le service LLM (Ollama ou SSPCloud) est indisponible ou dépasse le délai de temporisation :
1. Le système bascule **automatiquement et sans interruption** sur le détecteur Regex, et sur le détecteur NER si son modèle est installé.
2. Le document est caviardé sur la base des expressions régulières et des entités reconnues par le NER.
3. La réponse inclut `"mode_degrade": true` et `"degraded_reason"` avec le détail de l'incident.

Si la méthode demandée est `"ner"` mais que le modèle NER n'est pas installé, le document est caviardé par les seules expressions régulières, avec `"mode_degrade": true`. En mode `"hybrid"`, l'absence du modèle NER ne déclenche pas le mode dégradé : le NER est une fonctionnalité optionnelle (FO1).

### Empreinte et Traçabilité
L'API calcule automatiquement le hash SHA-256 (`doc_hash`) du contenu brut :
- Permet de lier le résultat d'anonymisation au registre d'audit.
- Respecte le RGPD : **aucun texte brut ni donnée personnelle n'est sauvegardé côté serveur**.

---

## 7. Exemples d'Intégration

### Exemple en cURL

```bash
curl -X POST "http://localhost:5000/api/v1/sanitize" \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Le dossier de Pierre Martin (pierre.martin@ensai.fr, 07 89 01 23 45) a été validé à Rennes.",
    "filename": "dossier.txt",
    "detection_method": "hybrid",
    "redaction_strategy": "masking"
  }'
```

### Exemple en Python (`requests`)

```python
import requests

API_URL = "http://localhost:5000/api/v1/sanitize"

payload = {
    "text": "Mme Sophie Bernard, joignable au 01 23 45 67 89, habite 5 rue de la Paix à Paris.",
    "filename": "courrier.txt",
    "detection_method": "hybrid",
    "redaction_strategy": "masking",
}

response = requests.post(API_URL, json=payload, timeout=30)

if response.status_code == 200:
    data = response.json()
    print("Texte caviardé :", data["txt_caviarde"])
    print(f"PII détectées : {len(data['pii_detectees'])}")
    for pii in data["pii_detectees"]:
        print(f" - [{pii['type']}] '{pii['valeur']}' -> '{pii['masque']}'")
elif response.status_code == 400:
    print("Alerte Sécurité :", response.json()["detail"])
else:
    print(f"Erreur HTTP {response.status_code}:", response.text)
```

### Exemple en Python (`httpx` asynchrone)

```python
import asyncio
import httpx

async def caviarder():
    async with httpx.AsyncClient(base_url="http://localhost:5000") as client:
        response = await client.post(
            "/api/v1/sanitize",
            json={
                "text": "Contact : Paul Durand (paul.durand@ensai.fr)",
                "detection_method": "regex",
                "redaction_strategy": "masking",
            },
        )
        print(response.json())

asyncio.run(caviarder())
```

---

## 8. Codes de Statut et Gestion des Erreurs

| Code HTTP | Signification | Cause typique |
| :---: | :--- | :--- |
| **200 OK** | Succès | Requête traitée avec succès, document caviardé retourné. |
| **400 Bad Request** | Requête invalide / Alerte Sécurité | Tentative d'injection de prompt interceptée ou configuration LLM invalide. |
| **422 Unprocessable Entity** | Erreur de validation | Corps de requête malformé, champ obligatoire manquant ou type incorrect. |
| **500 Internal Server Error** | Erreur interne du serveur | Exception non interceptée lors de l'orchestration du traitement. |

Format type d'une erreur 422 (FastAPI RequestValidationError) :
```json
{
  "detail": [
    {
      "type": "missing",
      "loc": ["body", "text"],
      "msg": "Field required",
      "input": {}
    }
  ],
  "body": "{}"
}
```
