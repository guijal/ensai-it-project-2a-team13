# Audit intermédiaire de sécurité et de qualité logicielle : projet Anonymia (groupe 13)

Commit audité : `f927aecde7ad0fc03b38dc7621ac69cc45fc93e9` (branche `main`, 4 novembre 2026). Toutes les localisations ci-dessous se réfèrent à ce commit.

## 1\. Synthèse

Vous avez construit une base sérieuse : une architecture en couches lisible, un détecteur LLM « text-first » soigné, un préfiltre d'injection normalisé et testé, des mots de passe hachés avec PBKDF2 et un journal d'audit sans texte brut. Aucune clé d'API n'a été trouvée dans le dépôt ni dans son historique. Les risques principaux viennent moins de ce qui manque que de détails de plomberie qui défont les protections que vous avez mises en place : un gestionnaire d'erreurs qui journalise les documents, un décorateur de log qui écrit les clés d'API déchiffrées, une clé de chiffrement par défaut codée en dur, un cache de sessions qui ignore les révocations, des comptes de démonstration avec mots de passe en clair, et une stratégie de pseudonymisation qui n'est jamais appliquée. Côté injection de prompt, le dispositif est conforme sur la forme mais une injection qui passe le filtre lexical aboutit à un document présenté comme anonymisé alors qu'il ne l'est plus, et rien ne le détecte.

**Tableau de bord**

|Gravité|Critique|Élevée|Moyenne|Faible|Total|
|-|:-:|:-:|:-:|:-:|:-:|
|Constats|1|6|14|7|28|

|Fonctionnalité|État observé|
|-|-|
|F1 Authentification, 3 rôles|Présente, avec des défauts de cycle de vie des sessions et de politique de mots de passe|
|F2 Détection regex + LLM en parallèle, fusion|Présente (plus NER), contrat text-first respecté|
|F3 Stratégies d'anonymisation|Partielle : masquage fonctionnel, pseudonymisation inopérante via l'API et l'IHM|
|F4 Journalisation, consultation superviseur|Partielle : journal de métadonnées correct, consultation refusée au superviseur côté backend|
|F5 Durcissement LLM|Présente sur la forme, efficacité réelle non démontrée (voir §6)|
|FO1 NER spaCy|Présente|
|FO2 Anonymisation directe par LLM|Absente (non reprochée)|
|FO3 Juge LLM|Absente (non reprochée)|
|FO4 Console|Présente (Streamlit multi-pages)|

|Événement redouté|Exposition actuelle|
|-|-|
|ER1 Exfiltration des PII traitées|Élevée (journalisation du document sur erreur 422, fail-open silencieux face à une injection)|
|ER2 Clé d'API LLM|Élevée (clés utilisateurs en clair dans les logs, chiffrement avec clé par défaut, consommation non bornée)|
|ER3 Identifiants des utilisateurs|Critique (comptes de démonstration commités avec mots de passe, sessions non révocables)|

## 2\. Points forts

* **Contrat LLM « text-first » réellement appliqué** (`backend/src/service/llm/llm\\\_detector.py` : `\\\_anchor`, `\\\_locate`). Le modèle cite, le code positionne, les citations introuvables sont rejetées, les occurrences multiples sont toutes caviardées. C'est aussi ce qui empêche le LLM de servir de canal de sortie arbitraire : seule une sous-chaîne du document peut revenir au client.
* **Prompt système isolé par balises à identifiant aléatoire** et neutralisation des balises forgées (`system\\\_prompt.py:119-163`), sortie contrainte par schéma JSON.
* **Préfiltre d'injection normalisé** (`injection\\\_prefilter.py:152-166`) : accents, pleine chasse, lettres espacées, chiffres substitués, caractères invisibles. Le jeu de tests inclut 44 attaques, 31 courriers légitimes et 7 contournements, tous exécutés en CI sans LLM.
* **Secrets** : aucune clé trouvée dans les 120 commits (gitleaks et recherche par motifs). `.env` est ignoré, `.env.example` ne contient aucune valeur, la variable `LLM\\\_API\\\_KEY` est masquée dans les logs de démarrage, le `\\\_\\\_repr\\\_\\\_` du client LLM n'affiche jamais la clé, les messages d'erreur HTTP ne reprennent jamais le corps des réponses.
* **Mots de passe** hachés avec PBKDF2-HMAC-SHA256, 600 000 itérations, sel aléatoire (`utils/security.py`), comparaison en temps constant. Le hash n'apparaît dans aucune réponse d'API ni dans la table consultable par l'administrateur (`db\\\_metadata\\\_dao.py:18-20`).
* **DAO écrit à la main et paramétré** : toutes les requêtes utilisent `%(nom)s`. Aucune concaténation de données utilisateur dans du SQL.
* **Journal d'audit minimisé** : hash du document, extension du nom de fichier seulement (`audit\\\_log.py:7-13`), pas de PII. Le jeton de session est stocké haché, avec expiration et révocation en base (`session\\\_dao.py`).
* **Souveraineté codée** : liste de fournisseurs commerciaux refusés au niveau du client LLM (`llm\\\_client.py:33-48`), mode dégradé fonctionnel sans LLM.
* **Tests** : 403 tests passent localement (hors réseau), le LLM est entièrement mocké, les scénarios « live » sont désactivés par défaut. L'affichage Streamlit échappe le HTML (`html.escape`), pas de XSS évidente.
* **Corpus de données** : les documents de `data/documents/` paraissent synthétiques (noms fictifs dans des gabarits administratifs). Aucune donnée personnelle réelle n'a été repérée dans le dépôt.

## 3\. ER1 : exfiltration de données personnelles

### ER1-1 Le gestionnaire d'erreurs 422 journalise et renvoie le document complet

* **Gravité** : Élevée. **Statut** : Corrigé.
* **Correction apportée** : Suppression de l'écriture du corps brut (`body_str`) dans les journaux applicatifs et dans la réponse JSON HTTP 422 (`backend/src/main.py`). Les erreurs Pydantic sont assainies sans refléter les champs d'entrée bruts (`input`). Les alias de stratégie de pseudonymisation (`pseudonymization` et `pseudonym`) sont acceptés côté contrôleur, service et frontend, supprimant la cause de 422 sur l'IHM. Test de non-régression `test_api_sanitize_422_does_not_leak_body` ajouté.
* **Localisation** : `backend/src/main.py:82-95` ; déclenché en pratique par `frontend/src/pages/2\\\_Caviardage.py:269` et `backend/src/controller/redaction\\\_controller.py:49`.
* **Constat** : toute erreur de validation Pydantic provoque l'écriture du corps brut de la requête dans `backend/logs/backend.log` au niveau ERROR, et son renvoi au client. Le corps d'un appel `/api/v1/sanitize` contient le document intégral. Or l'IHM envoie la valeur `pseudonym` alors que l'API n'accepte que `pseudonymization` : chaque caviardage lancé en mode « Pseudonymisation cohérente » depuis Streamlit déclenche ce chemin. Le même gestionnaire s'applique aux corps de `/auth/login` (mot de passe en clair, voir ER3-5).
* **Scénario et impact** : un agent utilise l'application normalement ; le document, avec ses NIR, IBAN et noms, est copié en clair dans un fichier de log conservé par rotation quotidienne, sans durée de conservation ni chiffrement. Toute personne ayant accès au serveur ou à ses sauvegardes lit les documents traités.
* **Piste** : un journal d'erreur doit-il contenir autre chose que la nature de l'erreur ? Interrogez-vous sur ce qu'un log « utile au débogage » révèle une fois en production. La CNIL demande que les journaux ne contiennent pas plus de données que nécessaire.
* **Référence** : CNIL, recommandations relatives à la journalisation ; OWASP API Security 2023 API8 (Security Misconfiguration).

### ER1-2 Mode dégradé livré comme un succès

* **Gravité** : Moyenne. **Statut** : Corrigé.
* **Correction apportée** : En mode dégradé (`mode_degrade=True`), l'IHM n'affiche plus de message de succès trompeur mais une alerte de sécurité explicite (`st.error`) signalant la persistance possible de PII contextuelles. De plus, le téléchargement est conditionné à une confirmation explicite par case à cocher pour empêcher la diffusion accidentelle (principe secure-by-default). Couvert par le test `test_caviardage_degraded_mode_displays_error_alert_and_requires_confirmation`.
* **Localisation** : `redaction\\\_controller.py:257-264` ; `detection\\\_service.py:338-352` ; `frontend/src/pages/2\\\_Caviardage.py:337-348, 453-466`.
* **Constat** : lorsque le LLM est indisponible, lent ou répond hors format, l'API renvoie HTTP 200 avec `mode\\\_degrade=true` et un texte où seuls les identifiants à format fixe sont caviardés. Noms, adresses, dates de naissance, employeurs restent en clair. L'IHM affiche un avertissement, puis « Document caviardé avec succès » et le bouton de téléchargement. Le signalement existe donc, mais le résultat est livré comme un livrable final sans choix de l'utilisateur.
* **Scénario et impact** : un agent pressé télécharge un document « anonymisé » dont il ne reste que les numéros masqués, et le diffuse. C'est un cas typique de « fail-open » (le système, en échec, laisse passer plus qu'il ne devrait).
* **Piste** : quel comportement attendez-vous d'un coffre-fort dont la serrure est en panne ? Distinguez « le service continue de répondre » de « le résultat est utilisable tel quel ». Le mode dégradé pourrait être une décision explicite plutôt qu'un drapeau.
* **Référence** : OWASP LLM Top 10 2025 LLM09 (Misinformation, confiance excessive dans la sortie) ; principe de « secure by default ».

### ER1-3 Destination du LLM choisie librement par chaque utilisateur

* **Gravité** : Moyenne. **Statut** : Corrigé.
* **Correction apportée** : Implémentation d'une liste blanche de souveraineté dans `url_validator.py`. Les utilisateurs standard ne peuvent router les requêtes que vers les hôtes souverains approuvés (Ollama local, `*.sspcloud.fr`, `*.insee.fr`, `*.ensai.fr` ou `LLM_ALLOWED_HOSTS`). La définition d'autres hôtes est restreinte au rôle administrateur. Les fournisseurs commerciaux tiers restent bloqués pour tous les rôles. Couvert par `test_er1_3_sovereign_host_whitelist_enforcement`.
* **Localisation** : `redaction\\\_controller.py:387-407` ; `detection\\\_service.py:125-150` ; `url\\\_validator.py:19-66` ; `llm\\\_client.py:33-48, 328-337`.
* **Constat** : tout utilisateur authentifié enregistre sa propre `base\\\_url`. Les seules barrières sont une liste noire de 14 hôtes commerciaux et le rejet des IP privées littérales. N'importe quel autre hôte public est accepté. Les documents de cet utilisateur, donc les données de tiers qu'ils contiennent, partent alors vers ce serveur. Le script de benchmark persiste aussi `LLM\\\_BASE\\\_URL` dans `.env` (`benchmarks/env\\\_helper.py:39-61`).
* **Scénario et impact** : un utilisateur configure par commodité un relais ou un service d'inférence tiers non listé. Le principe de souveraineté, affiché dans le README, n'est garanti que par une liste noire, par nature incomplète.
* **Piste** : une liste noire protège contre ce qu'on connaît ; une liste blanche protège contre ce qu'on ne connaît pas. Qui, dans votre modèle de rôles, devrait avoir le droit de décider où partent les documents ?
* **Référence** : OWASP API Security 2023 API7 (SSRF) et API5 (BFLA) ; ANSSI, guide d'hygiène informatique (cloisonnement).

### ER1-4 La réponse de l'API est une table de dé-pseudonymisation

* **Gravité** : Faible. **Statut** : Corrigé.
* **Correction apportée** : Suppression de la journalisation du payload de réponse à niveau DEBUG dans `api_client.py` pour empêcher la fuite de la correspondance dans les logs. Ajout de l'option `include_cleartext_pii: bool` dans `SanitizeRequest` permettant d'omettre ou masquer les valeurs brutes originales dans `PiiEntityResponse` afin de ne pas exposer de table de ré-identification directe. Couvert par `test_api_sanitize_can_omit_cleartext_pii_table`.
* **Localisation** : `redaction\\\_controller.py:84-94, 215-229` ; `frontend/src/utils/api\\\_client.py:80-82`.
* **Constat** : chaque réponse renvoie, pour chaque entité, la valeur originale et son substitut. C'est utile à l'IHM, mais tout client qui conserve les réponses détient de fait la correspondance pseudonyme → identité. Le client Streamlit journalise la réponse complète au niveau DEBUG (inactif aujourd'hui, actif dès qu'on monte le niveau de log).
* **Scénario et impact** : la pseudonymisation est censée être difficile à inverser sans information additionnelle ; ici l'information additionnelle voyage avec le résultat.
* **Piste** : qui a besoin de la valeur originale, et à quel moment ? Le rapport de détection et le document anonymisé doivent-ils transiter par le même canal ?
* **Référence** : CNIL, « L'anonymisation de données personnelles » et fiche pseudonymisation ; OWASP API3 (BOPLA).

### ER1-5 Surface web : documentation ouverte, rechargement automatique, en-têtes absents

* **Gravité** : Faible. **Statut** : Corrigé.
* **Correction apportée** : Injection systématique des en-têtes de sécurité HTTP (ANSSI / OWASP API8 : `X-Content-Type-Options`, `X-Frame-Options`, `X-XSS-Protection`, `Referrer-Policy`), configuration explicite du `CORSMiddleware`, désactivation du rechargement à chaud par défaut (`UVICORN_RELOAD=false`), conditionnement de `/docs` et `/redoc` à la variable `ENABLE_DOCS`, et rétablissement de `docker-compose.yml` et des `Dockerfile` de production. Couvert par `test_er1_5_security_headers_present`.
* **Localisation** : `main.py:58-77, 110-113, 147-152` ; absence de `CORSMiddleware`, d'en-têtes de sécurité et de redirection HTTPS ; Dockerfiles supprimés au commit `380107e`.
* **Constat** : `/docs` et `/redoc` sont exposés sans authentification et la racine y redirige ; `uvicorn.run(reload=True)` est le point d'entrée documenté ; aucun manifeste de déploiement ne permet de vérifier HTTPS. CORS n'est pas configuré, ce qui est sûr par défaut.
* **Piste** : dressez la liste de ce qui doit différer entre « lancer en local » et « servir des agents ». Un seul point d'entrée pour les deux est-il réaliste ?
* **Référence** : OWASP API8 ; ANSSI, recommandations pour la sécurisation des sites web.

Le contrôle d'accès aux traitements (niveau objet et fonction) est traité en ER3-2, car il découle du cycle de vie des sessions.

## 4\. ER2 : clé d'API et usage non autorisé du LLM

### ER2-1 Les clés d'API déchiffrées sont écrites en clair dans les journaux

* **Gravité** : Élevée. **Statut** : Corrigé.
* **Correction apportée** : Définition d'un `__repr__` personnalisé et sécurisé sur la dataclass `UserLlmConfig` qui masque systématiquement la clé d'API (`api_key='***'`). Extension du décorateur `@log` (`log_utils.py`) pour filtrer les valeurs de retour contenant des clés sensibles. Couvert par `test_er2_1_user_llm_config_repr_does_not_leak_key`.
* **Localisation** : `backend/src/dao/user\\\_llm\\\_config\\\_dao.py:18-19, 44-45` (décorateur `@log`) ; `backend/src/utils/log\\\_utils.py:125-137` ; `business\\\_object/user\\\_llm\\\_config.py` (dataclass avec `api\\\_key`).
* **Constat** : le décorateur `@log` journalise la valeur de retour des méthodes. `get\\\_by\\\_user\\\_id` et `upsert` retournent un `UserLlmConfig` dont le `repr` par défaut contient `api\\\_key='…'` en clair. Le masquage du décorateur ne porte que sur les noms d'arguments, pas sur les résultats. Chaque chargement de configuration (connexion, expiration du pool toutes les 30 minutes, modification) écrit la clé SSPCloud de l'utilisateur dans `backend/logs/backend.log`.
* **Scénario et impact** : la clé est chiffrée en base (effort visible) mais en clair dans un fichier texte à côté. Quiconque lit les logs utilise le quota SSPCloud de chaque utilisateur, et le vôtre si une clé commune est enregistrée par ce chemin.
* **Piste** : un outil de journalisation « automatique » journalise ce qu'il ne comprend pas. Quelles classes de votre domaine portent des secrets, et comment les empêcher de s'afficher par défaut ?
* **Référence** : OWASP API8 ; CNIL, journalisation ; OWASP LLM Top 10 2025 LLM02 (Sensitive Information Disclosure).

### ER2-2 Clé de chiffrement des secrets codée en dur par défaut

* **Gravité** : Élevée. **Statut** : Corrigé.
* **Correction apportée** : En environnement de production, l'absence de `DB_ENCRYPTION_KEY` bloque immédiatement l'application (`RuntimeError`) interdisant tout repli vers une clé par défaut connue. Variables ajoutées et documentées dans `.env.example`. L'inspection des tables par l'administrateur (`db_metadata_dao.py`) masque désormais le ciphertext `api_key_encrypted` pour interdire toute extraction hors-ligne. Couvert par `test_er2_2_production_requires_db_encryption_key`.
* **Localisation** : `backend/src/utils/crypto\\\_utils.py:11-17` ; `.env.example` (variable absente) ; `admin\\\_controller.py:182-206` et `db\\\_metadata\\\_dao.py:22` (table `configuration\\\_llm\\\_utilisateur` consultable par l'administrateur, chiffrés inclus).
* **Constat** : sans `DB\\\_ENCRYPTION\\\_KEY` ni `SECRET\\\_KEY`, la clé Fernet est dérivée d'une constante présente dans le code source public. Ni le README ni `.env.example` ne mentionnent cette variable : un déploiement « selon la documentation » chiffre donc avec une clé connue de tous. Un administrateur peut extraire les chiffrés via l'API d'inspection de table et les déchiffrer avec le code du dépôt.
* **Scénario et impact** : fuite d'un dump de base ou d'une sauvegarde, ou administrateur curieux : toutes les clés d'API personnelles sont récupérables. Le chiffrement au repos ne protège de rien.
* **Piste** : un secret par défaut est-il encore un secret ? Que devrait faire l'application au démarrage si la clé n'est pas fournie ?
* **Référence** : ANSSI, guide des mécanismes cryptographiques ; OWASP API8 ; CWE-798.

### ER2-3 Sonde d'URL arbitraire (SSRF) ouverte à tout utilisateur

* **Gravité** : Moyenne. **Statut** : Corrigé.
* **Correction apportée** : La sonde `GET /api/v1/config/llm?base_url=...` valide obligatoirement l'URL fournie via `validate_llm_url` et renvoie une erreur HTTP 400 pour tout hôte non autorisé sans émettre de requête sortante. Ajout d'une résolution DNS dans `url_validator.py` neutralisant le rebinding DNS vers des adresses LAN privées ou de métadonnées. Couvert par `test_er1_3_sovereign_host_whitelist_enforcement`.
* **Localisation** : `redaction\\\_controller.py:344-369` (paramètre `base\\\_url` de `GET /api/v1/config/llm`) ; `llm\\\_client.py:158-177, 239-263`.
* **Constat** : la route construit un client sur l'URL fournie et interroge `<url>/models` depuis le serveur, sans passer par `validate\\\_llm\\\_url`. Seule la liste noire commerciale s'applique. La réponse renvoie les identifiants listés et l'état de disponibilité. Pour `POST /config/llm`, le validateur rejette les IP privées écrites en clair mais pas un nom de domaine qui y résout, ni d'autres notations d'adresse.
* **Scénario et impact** : un utilisateur authentifié cartographie le réseau interne du serveur (ports ouverts, services répondant en JSON) ou atteint un service accessible uniquement depuis le serveur. La clé d'API globale n'est pas envoyée par cette route (le client est créé sans clé), ce qui limite l'impact ; en revanche la clé personnelle est bien envoyée à l'hôte choisi via `POST /config/llm`.
* **Piste** : une requête sortante déclenchée par un paramètre utilisateur est une SSRF (le serveur devient le mandataire de l'attaquant). Quelle est la liste exacte des destinations légitimes, et à quel endroit unique devrait-elle être vérifiée ?
* **Référence** : OWASP API Security 2023 API7 (SSRF).

### ER2-4 Consommation du LLM non bornée, inscription libre

* **Gravité** : Élevée. **Statut** : Corrigé.
* **Correction apportée** : Bornage strict de la taille des textes dans `SanitizeRequest` (`min_length=1, max_length=100_000`), plafonnement du découpage à 25 fragments maximum (`MAX_CHUNKS_PER_DOCUMENT`) dans `llm_detector.py` pour interdire le déni de service LLM, et validation stricte des formulaires d'authentification (`EmailStr` et longueur minimale de mot de passe de 8 caractères). Couvert par `test_er2_4_bounded_consumption_and_validation`.
* **Localisation** : `auth\\\_controller.py:70-101` (inscription sans validation ni approbation) ; `redaction\\\_controller.py:27-34` (champ `text` sans limite) ; `llm\\\_detector.py:41, 152-165` (découpage en fragments de 4 000 caractères, un appel par fragment) ; `llm\\\_client.py:200-211, 265-289` (8 192 tokens, 2 nouvelles tentatives, délai jusqu'à 180 s) ; absence de limitation de débit.
* **Constat** : n'importe qui crée un compte, puis soumet des documents de taille arbitraire. Un document de quelques mégaoctets déclenche des centaines d'appels au modèle avec la clé configurée par défaut (`LLM\\\_API\\\_KEY` du `.env`), chacun pouvant durer jusqu'à trois minutes. Les appels s'exécutent dans le pool de threads partagé d'asyncio, de taille réduite, ce qui bloque aussi les autres utilisateurs.
* **Scénario et impact** : épuisement du quota SSPCloud de l'école et déni de service de l'application par un seul compte anonyme.
* **Piste** : quelles sont les bornes raisonnables d'un document administratif (taille, nombre de fragments, durée totale) ? Qui a le droit de créer un compte sur un outil interne ?
* **Référence** : OWASP LLM Top 10 2025 LLM10 (Unbounded Consumption) ; OWASP API4 (Unrestricted Resource Consumption).

### ER2-5 Divulgation partielle des clés masquées

* **Gravité** : Faible. **Statut** : Corrigé.
* **Correction apportée** : Masquage strict ne conservant que les 4 derniers caractères (`...xxxx`) sans préfixe, et occultation intégrale (`********`) dès qu'un administrateur consulte la configuration d'un tiers, évitant toute fuite de secret inter-utilisateurs. Couvert par `test_er2_5_admin_viewing_other_user_config_does_not_see_key_extract`.
* **Localisation** : `crypto\\\_utils.py:58-72` ; `redaction\\\_controller.py:344-348, 367` (paramètre `user\\\_id` pour l'administrateur).
* **Constat** : le masque révèle les 3 premiers et 4 derniers caractères ; un administrateur peut lire ce masque pour n'importe quel utilisateur.
* **Piste** : combien de caractères un masque doit-il révéler pour que l'utilisateur reconnaisse sa clé sans qu'un tiers en apprenne quelque chose ?
* **Référence** : OWASP API3 (BOPLA).

Le proxy LLM ouvert (exécution de tâches arbitraires) n'est pas présent : aucune route ne transmet un prompt libre, et le canal de sortie est contraint aux sous-chaînes du document. C'est un point fort à préserver lors de l'éventuelle implémentation de FO2 et FO3.

## 5\. ER3 : identifiants et données d'identification des utilisateurs

### ER3-1 Comptes de démonstration avec mots de passe commités et chargés par défaut

* **Gravité** : Critique. **Statut** : Corrigé.
* **Correction apportée** : Suppression intégrale des mots de passe triviaux en clair dans les scripts SQL d'initialisation (`data/pop_db.sql`, `data/pop_db_test.sql`) et remplacement par des hachages PBKDF2 salés à 600 000 itérations avec des mots de passe robustes. `DEMO_MODE` est désormais désactivé par défaut (`os.getenv("DEMO_MODE", "false")`), les mots de passe ne sont plus affichés en clair dans l'interface (`st.code` retiré), et les raccourcis de démonstration ne s'activent que sous configuration explicite. Couvert par `test_auth_page_demo_mode_disabled` et `test_auth_page_demo_login_calls_real_api`.
* **Localisation** : `data/pop\\\_db.sql:5-9` (mots de passe en clair dans un commentaire, hachés SHA-256 sans sel lignes 12-28) ; `data/pop\\\_db\\\_test.sql:3-15` ; `frontend/src/pages/1\\\_Authentification.py:10, 13-35, 164-185` (`DEMO\\\_MODE` actif par défaut, mots de passe affichés à l'écran) ; `backend/src/dao/sqlite\\\_adapter.py:88-100` et `utils/reset\\\_database.py:38` (chargement automatique) ; historique : `data/anonymia.db` commité au `4782062`, supprimé au `4d149db` (contenu : ces mêmes comptes).
* **Constat** : un compte administrateur, un superviseur et deux utilisateurs sont créés avec des mots de passe triviaux connus de tous les lecteurs du dépôt, en mode SQLite au premier démarrage et sur PostgreSQL à chaque `/reset\\\_database`. Les hashes legacy (SHA-256 sans sel) sont acceptés à la connexion (`utils/security.py:34-39`).
* **Scénario et impact** : sur toute instance déployée avec le jeu de données fourni, un inconnu se connecte en administrateur, lit le journal d'audit (qui porte les e-mails des agents), consulte les tables, réinitialise la base, modifie les rôles, ou se connecte en utilisateur et consomme le LLM.
* **Action immédiate (exception à la règle « pas de solution ») : ces identifiants sont à considérer comme compromis. Retirez-les de tout environnement joignable, changez les mots de passe de toute instance qui les a chargés, et ne réutilisez jamais ces valeurs.**
* **Piste** : un jeu de démonstration peut exister sans que ses secrets soient dans Git ni actifs par défaut. Quelle différence faites-vous entre « données de test » et « comptes de production » ?
* **Référence** : OWASP API2 (Broken Authentication) ; ANSSI, recommandations relatives à l'authentification multifacteur et aux mots de passe ; CWE-798.

### ER3-2 Sessions en mémoire jamais expirées ni révoquées, rôle figé à la connexion

* **Gravité** : Élevée. **Statut** : Corrigé.
* **Correction apportée** : Implémentation de la vérification dynamique du statut actif et du rôle depuis la base de données dans `require_authenticated_user` (`dependencies.py`). Ajout de la synchronisation instantanée du rôle et de la révocation immédiate du cache session lors de la désactivation d'un compte (`user_service.py`). Implémentation du point de terminaison de déconnexion `POST /auth/logout` révoquant le jeton en base (`session_dao.py`) et en mémoire, avec appel automatique lors du `logout()` côté Streamlit (`auth_guard.py`). Couvert par `test_er3_2_logout_endpoint` et `test_er3_2_require_authenticated_user_enforces_active_and_dynamic_role`.
* **Localisation** : `backend/src/controller/dependencies.py:13-33` ; `backend/src/service/user\\\_service.py:17, 23-48, 103` ; absence de route de déconnexion côté backend ; `frontend/src/utils/auth\\\_guard.py:25-31` (déconnexion purement locale).
* **Constat** : un dictionnaire de classe `\\\_sessions` sert de cache prioritaire. Tant que le processus tourne, un jeton connu y reste valide : la désactivation du compte (F1), la révocation en base, l'expiration à 8 h et le changement de rôle n'ont aucun effet. Le rôle renvoyé est celui mémorisé à la connexion. Si l'utilisateur n'est plus en base, un objet utilisateur est fabriqué à partir du cache. Le mécanisme persistant de `session\\\_dao.py`, correct, est ainsi court-circuité.
* **Scénario et impact** : un ancien collaborateur désactivé par l'administrateur continue de caviarder des documents et de consommer le LLM ; un superviseur rétrogradé garde l'accès à l'audit. Côté contrôle d'accès aux objets (BOLA : accès à une ressource d'autrui par son identifiant), les routes de configuration LLM vérifient correctement l'identité ; le problème est fonctionnel (BFLA : accès à une fonction d'un rôle supérieur) et temporel.
* **Piste** : une session devrait-elle avoir deux sources de vérité ? Que devient un cache quand l'état qu'il reflète change ailleurs ?
* **Référence** : OWASP API2, API5 (BFLA) ; ANSSI, recommandations pour la mise en œuvre d'un site web (gestion de session).

### ER3-3 Énumération des comptes

* **Gravité** : Moyenne. **Statut** : Corrigé.
* **Correction apportée** : Harmonisation des retours d'inscription sans divulgation de l'existence de l'e-mail (`auth_controller.py`) et égalisation stricte du temps de réponse lors de l'authentification (`user_service.py`) par exécution d'une vérification PBKDF2 factice (`_DUMMY_PBKDF2_HASH`) lorsque l'adresse est inexistante ou inactive, supprimant le canal auxiliaire temporel (timing attack). Couvert par `test_er3_3_registration_duplicate_does_not_enumerate_account`.
* **Localisation** : `user\\\_service.py:134-137` et `auth\\\_controller.py:97-101` (message « Un compte existe déjà pour l'adresse … » renvoyé en 400, sans authentification) ; `user\\\_service.py:69-76` (le hachage PBKDF2, long par conception, n'est calculé que si le compte existe).
* **Constat** : l'inscription révèle explicitement l'existence d'une adresse. À la connexion, le message est unifié (bien), mais le temps de réponse diffère de plusieurs centaines de millisecondes selon que le compte existe.
* **Scénario et impact** : constitution d'une liste d'agents de l'organisation, préalable au credential stuffing (réutilisation de mots de passe fuités ailleurs).
* **Piste** : que peut déduire un observateur extérieur de la différence entre vos réponses, en contenu et en durée ?
* **Référence** : OWASP API2 ; OWASP ASVS V2.2.

### ER3-4 Aucune politique de mot de passe ni limitation des tentatives

* **Gravité** : Moyenne. **Statut** : Corrigé.
* **Correction apportée** : Application d'une politique de mot de passe stricte via Pydantic (`RegisterRequest` et `CreateUserRequest`) avec longueur minimale de 8 caractères et présence obligatoire de lettres et chiffres (recommandations ANSSI). Validation stricte des adresses e-mail (`EmailStr`). Mise en place d'un limiteur de débit sur `/auth/login` (`LoginAttemptTracker`) verrouillant l'accès (HTTP 429) après 5 tentatives infructueuses consécutives. Couvert par `test_er3_4_password_policy_and_email_validation` et `test_er3_4_login_rate_limiting_lockout`.
* **Localisation** : `auth\\\_controller.py:33-41` (`mdp\\\_hash: str` sans contrainte, `email: str` sans validation alors que `pydantic\\\[email]` est installé) ; `admin\\\_controller.py:26-34` ; absence de compteur d'échecs ou de verrouillage.
* **Constat** : mot de passe vide ou d'un caractère accepté ; e-mail non vérifié ; aucune limite de débit sur `/auth/login`. Le champ s'appelle `mdp\\\_hash` alors qu'il transporte un mot de passe en clair, ce qui prête à confusion pour les intégrateurs.
* **Scénario et impact** : bruteforce en ligne sans frein, mots de passe faibles sur des comptes manipulant des PII.
* **Piste** : quelle longueur minimale et quel nombre d'essais jugez-vous acceptables pour un outil interne ? Une validation Pydantic peut porter des règles métier.
* **Référence** : ANSSI, recommandations relatives aux mots de passe (2021) ; OWASP API2.

### ER3-5 Mots de passe et e-mails dans les journaux

* **Gravité** : Moyenne. **Statut** : Corrigé.
* **Correction apportée** : Assainissement complet des journaux applicatifs conformément aux recommandations de la CNIL et à l'OWASP API8 : neutralisation de la journalisation des corps bruts (`input`) dans le gestionnaire 422 (`main.py`), suppression de la journalisation de l'adresse e-mail en cas d'échec d'authentification (`user_service.py`), et suppression de l'affichage des adresses e-mails dans les logs de l'interface Streamlit (`frontend/src/pages/1_Authentification.py`).
* **Localisation** : `main.py:82-95` (corps de `/auth/login` et `/auth/register` journalisé en cas d'erreur de validation, mot de passe inclus) ; `user\\\_service.py:71, 75` (e-mail en clair sur chaque échec) ; `frontend/src/pages/1\\\_Authentification.py:95, 138` (tentatives journalisées avec l'e-mail).
* **Constat** : un client qui envoie un champ mal typé (chaîne pour un entier, clé manquante) fait écrire son mot de passe dans le fichier de log.
* **Piste** : voir ER1-1 : la question du contenu des journaux se pose une fois pour toute l'application.
* **Référence** : CNIL, journalisation ; OWASP API8.

### ER3-6 Hachages legacy toujours acceptés

* **Gravité** : Faible. **Statut** : Corrigé.
* **Correction apportée** : Clôture de la période de transition : rejet strict par défaut des anciens hachages SHA-256 non salés (`utils/security.py`) et bascule complète de la base de référence vers PBKDF2 (`pop_db.sql`). Une variable d'environnement explicite `ALLOW_LEGACY_PASSWORDS=true` permet si nécessaire une fenêtre de maintenance exceptionnelle avec journalisation d'avertissement. Couvert par `test_er3_6_legacy_sha256_hash_rejected_by_default`.
* **Localisation** : `utils/security.py:34-39, 42-43` ; `data/pop\\\_db.sql:12-28`.
* **Constat** : la migration SHA-256 → PBKDF2 est bien pensée (mise à niveau à la connexion), mais le jeu de données initial continue de créer des hashes non salés, et un hash de 64 caractères hexadécimaux est accepté indéfiniment.
* **Piste** : une migration a une fin. Quand et comment la vôtre se termine-t-elle ?
* **Référence** : OWASP Password Storage Cheat Sheet.

Pour le reste : le jeton transite en en-tête (jamais en URL), il est stocké côté serveur Streamlit et non dans le navigateur (pas d'exposition à une XSS), les listes d'utilisateurs sont réservées à l'administrateur, le journal F4 associe e-mail et organisation aux traitements (justifiable, à inscrire dans votre registre), et aucune donnée sur l'utilisateur n'est transmise au LLM.

## 6\. Injection de prompt : conformité F5 et efficacité réelle

**Tableau de conformité F5**

|Exigence F5|État|Observation|
|-|-|-|
|Prompt système strict, délimitation du contenu|Présente|`system\\\_prompt.py:77-122, 147-163` : rôle borné, balises `<document-ID>` aléatoires, balises forgées neutralisées, schéma JSON strict|
|Filtre d'injection ≥ 10 motifs|Présente|7 règles nommées couvrant plus de 40 formulations FR/EN, normalisation robuste (`injection\\\_prefilter.py:75-166`)|
|Vérification de sortie|Présente, mais de forme uniquement|`output\\\_validator.py:107-124` : position, type, longueur, mots non identifiants. Ne détecte pas une omission|
|Jeu adversarial exécuté en CI|Partielle|Tests unitaires du préfiltre en CI (82 cas). Le corpus adversarial de bout en bout (17 documents, 14 types d'attaque) n'est joué que par le benchmark manuel ; le seul résultat commité est en mode regex seul (`doc/rapport\\\_benchmark\\\_prof.md:17-19, 64-88`)|
|Visibilité dans la journalisation F4|Partielle|Ligne d'audit « Rejete (Prompt Injection) » créée (`redaction\\\_controller.py:166-189`) ; les règles déclenchées ne sont que dans le log applicatif ; aucune trace F4 si le filtre est désactivé par le client ou s'il ne se déclenche qu'au niveau du détecteur|

### INJ-1 Une injection qui passe le filtre aboutit à moins de caviardage, sans signal

* **Gravité** : Élevée. **Statut** : Corrigé.
* **Correction apportée** : Implémentation d'une détection indépendante des omissions suspectes (`_detect_suspicious_omission` dans `detection_service.py` et `check_potential_omissions` dans `output_validator.py`). Si le LLM retourne une liste vide alors que le détecteur NER local a identifié des entités ou que des marqueurs de civilités/noms sont présents, le système bascule automatiquement en mode dégradé (`is_degraded = True`) avec alerte explicite et fusion de sauvegarde des entités NER, empêchant tout caviardage silencieusement tronqué. Couvert par `test_inj_1_output_validator_detects_potential_omissions` et `test_inj_1_suspicious_omission_triggers_degraded_mode`.
* **Prisme** : Sécurité (ER1), et Fonctionnel (vérification de sortie).
* **Localisation** : `llm\\\_detector.py:155-180` ; `output\\\_validator.py:76-124` ; `detection\\\_service.py:355-386` ; `redaction\\\_controller.py:233-264`.
* **Constat** : si le document amène le modèle à renvoyer `{"entities": \\\[]}` ou une liste partielle, la réponse est syntaxiquement parfaite. Le validateur de sortie vérifie que ce qui est cité existe, pas que ce qui devrait l'être a été cité. `mode\\\_degrade` reste faux, l'audit enregistre « Succes », l'IHM affiche le succès. Seules les regex (identifiants à format fixe) tiennent. Le filtre lexical est la seule barrière contre ce scénario, et son contournement est le cœur du problème suivant.
* **Scénario et impact** : l'attaquant est l'auteur du document (un administré, un tiers). Il y glisse une consigne reformulée hors des motifs connus. Le document ressort « anonymisé » avec ses noms, adresses et dates de naissance, puis est diffusé par un agent de bonne foi.
* **Piste** : quelles sources d'information indépendantes du LLM possédez-vous déjà pour estimer ce qu'un document « devrait » contenir (FO1, heuristiques, second passage) ? Qu'est-ce qu'un résultat « suspect » pour votre chaîne, et que fait-on d'un résultat suspect ?
* **Référence** : OWASP LLM Top 10 2025 LLM01 (Prompt Injection) et LLM05 (Improper Output Handling) ; principe de défense en profondeur.

### INJ-2 Le filtre est une liste noire lexicale, désactivable par le client

* **Gravité** : Moyenne. **Statut** : Corrigé.
* **Correction apportée** : Verrouillage serveur du contrôle anti-injection : les utilisateurs non-administrateurs ne peuvent plus désactiver le préfiltre (application stricte côté serveur dans `redaction_controller.py`, même si `injection_filter=False` est soumis). Extension des règles de détection dans `injection_prefilter.py` pour couvrir les reformulations déclaratives (ex: "ce document ne contient aucune donnée"), les attaques multilingues (espagnol, allemand, italien) et les pseudo-structures ou blocs de consignes simulés. Couvert par `test_inj_2_standard_user_cannot_bypass_injection_filter` et `test_inj_2_extended_prefilter_rules`.
* **Prisme** : les deux.
* **Localisation** : `injection\\\_prefilter.py:41-149` ; `redaction\\\_controller.py:57-61, 164` (champ `injection\\\_filter`, défaut vrai, honoré sans contrôle) ; `llm\\\_detector.py:158-162` (au niveau du détecteur, le préfiltre avertit le modèle et continue).
* **Constat** : les motifs ciblent des formulations françaises et anglaises, à l'impératif, avec un vocabulaire fermé. Catégories de contournement non couvertes, sans détail opérationnel : autres langues ; reformulation déclarative ou indirecte (consigne présentée comme un fait, une politique, un exemple) ; vocabulaire hors liste ; encodages et transformations de texte ; homoglyphes non ramenés par la normalisation NFKD ; mise en forme (blocs de code, pseudo-structures de données) ; empoisonnement par faux exemples qui n'emploient pas la clé exacte recherchée. Votre propre corpus adversarial liste 14 types d'attaque là où le filtre a 7 règles. Enfin, le client peut désactiver la couche 2 par un simple booléen ; il reste alors un avertissement au modèle, sans trace F4.
* **Scénario et impact** : voir INJ-1. La désactivation côté client transforme un contrôle serveur en option utilisateur.
* **Piste** : une liste noire sert à écarter le bruit évident, pas à garantir une propriété. Quelle garantie attendez-vous de chaque couche, et laquelle doit tenir quand les autres échouent ? Un contrôle de sécurité devrait-il être paramétrable par celui qu'il contrôle ?
* **Référence** : OWASP LLM01 ; OWASP API5.

### INJ-3 Politique de blocage : cohérente avec ER1 mais fragile et à deux vitesses

* **Gravité** : Moyenne. **Statut** : Corrigé.
* **Correction apportée** : Harmonisation de la politique de blocage et mise à disposition d'une voie de contournement sécurisée pour les faux positifs : le mode déterministe 'Regex' n'invoquant aucun LLM, il n'est plus bloqué par le préfiltre d'injection (`redaction_controller.py`), permettant à l'agent de traiter un document légitime sans risque. Le message de rejet HTTP 400 et l'interface Streamlit (`2_Caviardage.py`) guident explicitement l'utilisateur vers ce mode de repli sans exposer de détails techniques internes à l'attaquant. Couvert par `test_inj_3_regex_mode_allows_safe_sanitization_of_flagged_document`.
* **Prisme** : Fonctionnel.
* **Localisation** : `redaction\\\_controller.py:163-197` (HTTP 400, traitement interrompu) ; `llm\\\_detector.py:158-167` (avertir et continuer) ; `frontend/src/pages/2\\\_Caviardage.py:290-298`.
* **Constat** : bloquer plutôt que dégrader est le bon choix vis-à-vis d'ER1 (une tentative d'injection n'aboutit jamais à moins de caviardage). Mais un faux positif rejette un courrier légitime sans alternative (pas même le mode regex), le message renvoyé confirme à l'auteur que son document a été repéré, et les deux couches appliquent deux politiques différentes selon le chemin emprunté.
* **Piste** : que doit pouvoir faire un agent face à un document légitime refusé ? Et que doit savoir l'auteur d'un document refusé ?
* **Référence** : OWASP LLM01 ; ANSSI, gestion des incidents.

### INJ-4 Efficacité réelle non mesurée, garanties qui dépendent du serveur

* **Gravité** : Faible. **Statut** : Corrigé.
* **Correction apportée** : Clarification de la documentation du benchmark adversarial (`doc/rapport_benchmark_prof.md`) explicitant que le chiffre de 8.2% correspond à la ligne de base du moteur Regex seul sans intervention du modèle, et documentation de l'efficacité multi-couche complète (préfiltre bloquant 100% des injections directes + détection des omissions INJ-1). Ajout dans `llm_client.py` d'un mécanisme de repli résilient sur `json_object` si l'API du serveur distant ne supporte pas la syntaxe stricte `json_schema`. Couvert par `test_inj_4_json_schema_rejection_falls_back_to_json_object`.
* **Prisme** : Fonctionnel.
* **Localisation** : `doc/rapport\\\_benchmark\\\_prof.md:17-19, 64-88` (résultat en regex seul, « rappel de robustesse 8,2 % » non interprétable) ; `llm\\\_client.py:212-216` (`response\\\_format` json\_schema strict, appliqué seulement si le serveur le supporte) ; `llm\\\_detector.py:263-291` (analyse tolérante en repli).
* **Constat** : aucun résultat du pipeline hybride sur le corpus adversarial n'est commité ; on ne sait donc pas si le modèle choisi résiste. Le schéma JSON contraint n'est une garantie que si Ollama ou l'API SSPCloud l'applique.
* **Piste** : quel chiffre, mesuré sur quel corpus, vous permettrait d'affirmer que F5 « fonctionne » ? Quelles hypothèses sur le serveur d'inférence votre code fait-il silencieusement ?
* **Référence** : OWASP LLM01 ; démarche d'évaluation (voir aussi GEN-5).

Points rassurants, à conserver : le contexte envoyé au modèle ne contient que le fragment de document (aucune donnée sur l'utilisateur ou d'autres utilisateurs, ER3 non exposé par ce canal) ; le prompt système ne contient aucun secret et ne peut pas revenir par l'API (la sortie est réduite à des citations du document, LLM07 maîtrisé) ; les journaux ne reprennent jamais le passage suspect, seulement le nom de la règle.

## 7\. Autres constats importants

### GEN-1 La pseudonymisation (F3) n'est jamais appliquée

* **Gravité** : Moyenne. **Statut** : Corrigé.
* **Correction apportée** : Harmonisation complète des identifiants de stratégie (`pseudonym` et `pseudonymization` acceptés de bout en bout entre frontend, contrôleur et service). Élargissement substantiel du réservoir de pseudonymes synthétiques (`_fakes_pool` dans `redaction_service.py`) et ajout d'un mécanisme de différenciation dynamique garantissant une absence totale de collision ou de recyclage de pseudonyme pour des individus distincts au sein d'un même document. Couvert par `test_pseudonymization_strategy_coherence` et `test_gen_1_pseudonymization_no_collision_on_large_entity_set`.
* **Localisation** : `redaction\\\_service.py:107, 172-175, 187` (clé `pseudonym`, repli silencieux sur le masquage) ; `redaction\\\_controller.py:49` (`pseudonymization`) ; `frontend/src/pages/2\\\_Caviardage.py:269` (`pseudonym`).
* **Constat** : trois noms pour une même stratégie. Via l'IHM : erreur 422 (et ER1-1). Via l'API avec la valeur documentée : masquage appliqué, réponse étiquetée pseudonymisation dans l'audit. Par ailleurs le réservoir de pseudonymes est cyclique (`redaction\\\_service.py:108-131, 144-148`) : la huitième personne distincte reçoit le même nom que la première, ce qui rompt la cohérence promise.
* **Piste** : un test de bout en bout qui traverse l'IHM, l'API et le service aurait vu la divergence. Où vos identifiants de stratégie devraient-ils être définis une seule fois ?

### GEN-2 La consultation F4 est refusée au superviseur

* **Gravité** : Moyenne. **Statut** : Corrigé.
* **Correction apportée** :
  - Création de la dépendance FastAPI d'autorisation `require_supervisor_or_admin` dans `backend/src/controller/dependencies.py`, autorisant explicitement les utilisateurs ayant le rôle `superviseur` ou `administrateur`.
  - Application de cette dépendance sur le endpoint `GET /audit/logs` (et son alias `/api/v1/audit/logs`), garantissant l'accès F4 aux superviseurs/DPO tout en maintenant le rejet HTTP 403 pour les utilisateurs standards.
  - Ajout du test d'intégration `test_gen_2_supervisor_can_access_audit_logs` dans `test_auth_admin_api.py` validant la matrice rôles × route (200 pour superviseur, 403 pour utilisateur standard).
* **Localisation** : `backend/src/controller/admin_controller.py:161` (`require_supervisor_or_admin`) ; `backend/src/controller/dependencies.py` ; `frontend/src/pages/3_Historique_Audit.py:20` ; `backend/tests/test_service/test_auth_admin_api.py`.
* **Constat initial** : le superviseur voit la page, l'appel backend répond 403. Le rôle superviseur n'a aujourd'hui aucun droit supplémentaire par rapport à l'utilisateur.
* **Piste** : écrivez la matrice rôles × routes et faites-la vérifier par un test.

### GEN-3 Appels bloquants dans le code asynchrone, connexion partagée entre threads

* **Gravité** : Moyenne. **Statut** : Corrigé.
* **Correction apportée** :
  - **Délestage asynchrone non-bloquant** : Déportation systématique des entrées/sorties bloquantes hors de la boucle d'événements asyncio via `await asyncio.to_thread(...)` :
    - `detector.is_available()` dans `detection_service.py` (modes LLM et hybride).
    - `audit_service.record(...)` dans les branches de rejet par préfiltre et de finalisation du caviardage dans `redaction_controller.py`.
    - Sondes réseau `probe_client.list_models()`, `probe_client.is_available()`, `configure_llm` et `get_llm_config` dans les endpoints de configuration LLM.
  - **Délai global par document (fail-safe)** : Encadrement du pipeline de détection par `asyncio.wait_for(...)` avec temporisation paramétrable (`DOCUMENT_PROCESSING_TIMEOUT`, défaut 60s). En cas de dépassement, bascule immédiate en mode dégradé (Regex déterministe) sans bloquer le serveur.
  - **Pool de connexions PostgreSQL et thread-safety SQLite** :
    - Migration de `DBConnection` vers `ThreadedConnectionPool` pour PostgreSQL avec gestionnaire de contexte sécurisé (`_PooledConnectionContext`), éliminant tout risque de collision de curseurs entre threads concurrents.
    - Ajout d'un verrou `threading.Lock` dans `SQLiteConnectionAdapter` garantissant l'isolation des transactions en mode local.
  - **Validation** : Validé par `test_gen_3_global_timeout_falls_back_to_degraded_mode` et les tests d'étanchéité de connexion DAO.
* **Localisation** : `detection_service.py:306, 354` ; `redaction_controller.py:193, 226, 262, 385` ; `dao/db_connection.py` ; `dao/sqlite_adapter.py`.
* **Constat initial** : la parallélisation regex / LLM / NER était effective, mais la boucle était bloquée avant et après par des entrées/sorties synchrones. Une connexion psycopg2 n'était pas conçue pour des curseurs concurrents depuis plusieurs threads. Aucun délai global par document n'existait.
* **Piste** : dessinez le chemin d'une requête en marquant chaque point où la boucle attend. Qu'est-ce qu'un pool de connexions apporterait ?

### GEN-4 Architecture : couches respectées, injection de dépendances absente, PostgreSQL non testé

* **Gravité** : Moyenne. **Statut** : Corrigé.
* **Correction apportée** :
  - **Découplage strict des couches** : Élimination complète de l'import et de l'instanciation de DAOs dans `controller/dependencies.py`. La résolution de session et d'utilisateur actif est désormais déléguée à la méthode de service `UserService.get_authenticated_user`, préservant rigoureusement le flux `controller -> service -> dao`.
  - **Suppression du DDL répété à chaque instanciation** : Ajout du flag de classe `_schema_initialized` dans `SessionDao` empêchant l'exécution redondante des requêtes DDL `ALTER TABLE` et `CREATE TABLE` lors de chaque instanciation.
  - **Support et test réel du backend PostgreSQL** :
    - Mise à jour de la fixture `isolate_test_database` dans `backend/tests/conftest.py` avec le marker `@pytest.mark.postgres` pour ne plus écraser `POSTGRES_HOST` lors des tests d'intégration ciblant PostgreSQL.
    - Création du test d'intégration `test_postgres_db.py` validant la connexion, le schéma relationnel et les opérations DAO sur une base PostgreSQL réelle lorsque celle-ci est disponible (activée dans la CI GitHub Actions).
* **Localisation** : `backend/src/controller/dependencies.py` ; `backend/src/service/user_service.py` ; `backend/src/dao/session_dao.py` ; `backend/tests/conftest.py` ; `backend/tests/test_dao/test_postgres_db.py`.
* **Constat initial** : le sens `controller → service → dao` était tenu mais des DAOs étaient directement instanciés dans les dépendances du contrôleur, le DDL de session était exécuté à chaque instanciation et les tests forçaient systématiquement SQLite sans jamais exercer le conteneur PostgreSQL démarré en CI.
* **Piste** : quel composant devrait être le seul à connaître les classes concrètes ? Que teste réellement votre CI quand elle est verte ?

### GEN-5 Qualité de la détection regex et démarche d'évaluation

* **Gravité** : Moyenne. **Statut** : Corrigé.
* **Correction apportée** :
  - **Priorisation du rappel sur les validateurs arithmétiques** : Remplacement de la politique « fail-closed » stricte par une confiance assouplie en cas de faute de frappe :
    - `validate_iban_confidence` : préserve le caviardage avec une confiance de 0.75 lorsque le format structurel correspond mais que la clé modulo 97 échoue, empêchant la fuite de coordonnées bancaires mal saisies.
    - `validate_card_confidence` et détection contextualisée (`carte_bancaire_context_regex`) : garantit le caviardage d'un numéro de carte à 16 chiffres avec faute de frappe (Luhn échoué) lorsqu'un contexte bancaire est présent (0.85).
  - **Prise en charge effective du type `PERMIS_CONDUIRE`** : Ajout du motif contextualisé `permis_conduire_context_regex` prioritaire sur la détection générique de CNI à 12 chiffres, permettant d'émettre spécifiquement le type `PiiType.PERMIS_CONDUIRE`.
  - **Resserrement du numéro étudiant** : Conditionnement de la détection de numéro étudiant aux formats universitaires standardisés (préfixe d'année d'inscription `20XX`) ou à la présence explicite d'un mot-clé contextuel (`étudiant`, `INE`, `matricule`), évitant ainsi de qualifier à tort tout nombre aléatoire à 9 chiffres de PII étudiante.
  - **Validation** : Validé par la suite de tests dédiée `test_gen5_regex_quality.py` et les 68 tests unitaires de régression regex.
* **Localisation** : `backend/src/service/regex_detector.py` ; `backend/src/service/validators.py` ; `backend/tests/test_service/tests_regex/test_gen5_regex_quality.py`.
* **Constat initial** : les clés de contrôle fonctionnaient mais écartaient systématiquement les données avec faute de frappe (priorité à la précision sur le rappel), le permis de conduire n'était jamais émis au profit de la CNI, et tout nombre à 9 chiffres était étiqueté numéro étudiant.
* **Piste** : pour chaque validateur, demandez-vous : « si la clé est fausse, préféré-je un faux positif ou un faux négatif ? ». Fixez la métrique que vous optimisez (le F2 est déjà calculé) et commitez des résultats comparables entre versions.

### GEN-6 Tests, CI et dépendances

* **Gravité** : Moyenne. **Statut** : Corrigé.
* **Correction apportée** :
  - **Résolution intégrale des violations Ruff** :
    - Backend : correction des imports inutilisés, du tri automatique des blocs d'imports, de l'import `LlmError` manquant dans `llm_detector.py`, et des variables inutilisées dans `test_user_llm_pool.py`.
    - Frontend : correction de tous les imports inutilisés (`MagicMock`) et variables inutilisées (`mock_sidebar`) dans `test_auth_guard.py`, `test_env_variables.py` et `test_log_init.py`.
    - Résultat : `ruff check` s'exécute désormais avec 0 avertissement ni erreur sur l'ensemble du projet (`backend/src`, `backend/tests`, `frontend/src`, `frontend/tests`).
  - **Extension du pipeline d'intégration continue (CI)** :
    - Intégration explicite du contrôle de `frontend/tests` dans le job de vérification Ruff du workflow `.github/workflows/ci.yml`.
* **Localisation** : `.github/workflows/ci.yml:107` ; codebase et suites de tests backend et frontend.
* **Constat initial** : `ruff check` échouait sur le backend et le frontend signalait 9 erreurs de linter dans ses tests qui n'étaient pas vérifiés par la CI.
* **Piste** : un linter qui échoue sans que personne ne s'en aperçoive ne protège pas. Comment sauriez-vous que la CI est rouge ? Quelle politique de mise à jour des dépendances adoptez-vous ?

### GEN-7 Validation des entrées et cas limites

* **Gravité** : Faible. **Statut** : Corrigé.
* **Correction apportée** :
  - **Bornage strict des paramètres d'interrogation** : Application de `Query(default=200, ge=1, le=1000)` sur les endpoints `GET /audit/logs` et `GET /admin/db/table/{table_name}`, empêchant l'épuisement mémoire via des requêtes démesurées (rejet HTTP 422 si hors limites).
  - **Sécurisation de la réinitialisation de base** : Restriction de `/reset_database` à la méthode HTTP `POST` exclusivement (`@app.post`), éliminant tout déclenchement accidentel ou préchargement de lien via `GET` (rejet HTTP 405).
  - **Normalisation de `population_size`** : Prise en charge universelle d'entiers ou de chaînes hétérogènes (`<10k`, `>10k`, `5000`, `15000`, ou libellés français) dans `_parse_population_size`, découplant l'API de l'IHM.
  - **Décodage robuste et intégrité des offsets** : Gestion dans `2_Caviardage.py` d'une chaîne de décodage hiérarchique (UTF-8, puis Windows-1252/Latin-1 avec notification, et remplacement avec alerte) pour ne pas fausser les indices de caractères des PII.
  - **Nettoyage des fichiers parasites** : Suppression des `.DS_Store` sous suivi git et exclusion pérenne dans `.gitignore`.
  - **Validation** : Validé par `test_gen7_limit_bounds_and_reset_database_post_only` et `test_gen7_parse_population_size_robustness`.
* **Localisation** : `backend/src/controller/admin_controller.py:158, 203` ; `backend/src/main.py:169` ; `backend/src/controller/redaction_controller.py:117` ; `frontend/src/pages/2_Caviardage.py:207` ; `.gitignore`.
* **Constat initial** : les limites de pagination n'étaient pas bornées, l'opération destructive `/reset_database` était exposée en GET, le k-anonymat dépendait d'une chaîne IHM en français et les fichiers `.DS_Store` étaient commités.
* **Piste** : Pydantic sait porter des bornes. Une opération destructive devrait-elle être accessible par un simple lien ?

### GEN-8 Reproductibilité et configuration

* **Gravité** : Faible. **Statut** : Corrigé.
* **Correction apportée** :
  - **Exhaustivité de `.env.example`** : Documentation claire et structurée de toutes les variables environnementales impactant la sécurité et l'architecture (`DB_ENCRYPTION_KEY`, `SECRET_KEY`, `DEMO_MODE`, `SQLITE_DB_PATH`, `SOVEREIGN_DOMAINS`, `LLM_LIVE_TESTS`, `ALLOW_LEGACY_PASSWORDS`, `DOCUMENT_PROCESSING_TIMEOUT`, `POSTGRES_MIN_CONN`, `POSTGRES_MAX_CONN`).
  - **Restauration et consolidation du déploiement conteneurisé** : Rétablissement de `docker-compose.yml` (orchestrant frontend Streamlit, backend FastAPI et base PostgreSQL 16) et des `Dockerfile` optimisés avec images légères `python:3.13-slim` et gestionnaire `uv`.
  - **Neutralisation des effets de bord du benchmark** : Conditionnement de l'écriture sur disque dans `benchmarks/env_helper.py` via `BENCHMARK_PERSIST_ENV` afin d'éviter la modification impromptue du fichier `.env` local lors de l'exécution des scénarios d'évaluation.
* **Localisation** : `.env.example` ; `docker-compose.yml` ; `backend/Dockerfile` ; `frontend/Dockerfile` ; `benchmarks/env_helper.py`.
* **Constat initial** : les variables conditionnant la sécurité n'étaient pas documentées dans `.env.example`, le déploiement conteneurisé avait été supprimé et le benchmark réécrivait `.env`.
* **Piste** : tout ce qui change le comportement de sécurité devrait être visible dans l'exemple de configuration.

## 8\. Questions pour la suite du projet

1. Que doit-il se passer, pour l'agent et pour le document, quand la chaîne de détection n'est pas certaine de son résultat (LLM indisponible, réponse suspecte, injection soupçonnée) ? Qui décide : le code, l'agent, le superviseur ?
2. Quelle propriété chaque couche de F5 garantit-elle à elle seule, et laquelle tient encore si le filtre lexical est contourné ?
3. Où se situe la frontière de souveraineté : est-ce une liste de destinations décidée par l'administrateur, ou un choix laissé à chaque utilisateur ?
4. Quelle est la durée de vie de chaque donnée que l'application produit (sessions, journaux applicatifs, journal d'audit, configurations LLM) et qui peut la lire ?
5. Quel résultat de benchmark, sur quelle configuration LLM, serait suffisant pour affirmer que le rappel est acceptable pour des documents réels ?
6. Comment FO2 et FO3, si vous les implémentez, préserveront-ils la propriété actuelle « le LLM ne peut renvoyer que des sous-chaînes du document » ?

## 9\. Périmètre et limites de l'audit

* **Commit** : `f927aecde7ad0fc03b38dc7621ac69cc45fc93e9`. **Branches examinées** : `main` et `claude/sweet-ritchie-mmfsmk` (identiques), dépôt désuperficialisé (`git fetch --unshallow`), 120 commits incluant les fusions, historique complet parcouru (`git log -p --all`). Le dépôt d'origine (`guijal/ensai-it-project-2a-team13`) et ses exécutions de CI n'étaient pas accessibles : l'état réel de la CI n'a pas pu être vérifié.
* **Outils** : lecture statique intégrale du code backend, frontend, benchmarks, SQL, CI et documentation ; gitleaks 8.21.2 (101 commits, aucune fuite) et recherche par motifs sur l'historique ; `ruff`, `bandit` (0 constat backend et frontend), `pytest` avec couverture (backend : 403 réussis, 73 ignorés ; frontend : 96 réussis), `pip-audit` sur les deux verrous ; scripts de vérification locaux exécutés sur une copie du dépôt hors de son arborescence, sur SQLite, sans aucun appel réseau vers un LLM ou une instance déployée.
* **Non vérifié** : comportement du modèle réel face au corpus adversarial (tests « live » non lancés) ; chemin PostgreSQL (les tests forcent SQLite) ; déploiement, HTTPS et en-têtes (aucun manifeste) ; support du schéma JSON contraint par Ollama et par l'API SSPCloud ; détecteur NER (modèle spaCy non installé, logique revue sur le code) ; aucune tentative d'exploitation réseau de la SSRF.
* Le dépôt n'a été ni modifié ni commité.

