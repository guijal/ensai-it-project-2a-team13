-- Création des tables.
-- Source de schéma partagée par PostgreSQL et SQLite. Le reset PostgreSQL
-- supprime le schéma avant ce script ; SQLite ne détruit pas les données au démarrage.

-- ============================================================================
-- TABLE : utilisateur
-- Gestion des comptes, rôles et habilitations de l'application Anonymia.
-- ============================================================================
CREATE TABLE IF NOT EXISTS utilisateur (
    id_utilisateur  SERIAL       PRIMARY KEY,
    email           VARCHAR(150) UNIQUE NOT NULL,
    mdp_hash        VARCHAR(255) NOT NULL,
    prenom          VARCHAR(80)  NOT NULL DEFAULT '',
    nom             VARCHAR(80)  NOT NULL DEFAULT '',
    role            VARCHAR(20)  NOT NULL DEFAULT 'utilisateur'
                    CHECK (role IN ('utilisateur', 'superviseur', 'administrateur')),
    organisation    VARCHAR(120) NOT NULL DEFAULT '',
    actif           BOOLEAN      NOT NULL DEFAULT TRUE,
    date_creation   TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    derniere_connexion TIMESTAMP
);

-- ============================================================================
-- TABLE : configuration_llm_utilisateur
-- Configuration personnalisée du moteur LLM souverain par utilisateur.
-- ============================================================================
CREATE TABLE IF NOT EXISTS configuration_llm_utilisateur (
    id_config           SERIAL       PRIMARY KEY,
    id_utilisateur      INTEGER      UNIQUE NOT NULL REFERENCES utilisateur(id_utilisateur) ON DELETE CASCADE,
    provider            VARCHAR(50)  NOT NULL DEFAULT 'Ollama (local)',
    base_url            VARCHAR(512) NOT NULL,
    model               VARCHAR(100) NOT NULL,
    timeout             FLOAT        NOT NULL DEFAULT 30.0 CHECK (timeout >= 1.0 AND timeout <= 180.0),
    api_key_encrypted   TEXT,
    date_modification   TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_config_llm_user ON configuration_llm_utilisateur(id_utilisateur);

-- ============================================================================
-- TABLE : audit_log
-- Journal d'audit des opérations de caviardage (métadonnées uniquement,
-- aucun texte brut ni donnée personnelle n'est jamais stocké).
-- ============================================================================
CREATE TABLE IF NOT EXISTS audit_log (
    id_audit           SERIAL       PRIMARY KEY,
    date_traitement    TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    id_utilisateur     INTEGER      REFERENCES utilisateur(id_utilisateur),
    email_utilisateur  VARCHAR(150),
    organisation       VARCHAR(120) DEFAULT '',
    doc_hash           VARCHAR(64)  NOT NULL,
    nom_fichier        VARCHAR(255) DEFAULT 'document.txt',
    statut             VARCHAR(50)  NOT NULL DEFAULT 'Succes',
    nb_pii             INTEGER      NOT NULL DEFAULT 0,
    types_pii          TEXT         DEFAULT '',
    detecteurs         TEXT         DEFAULT '',
    strategie          VARCHAR(30)  DEFAULT 'masking',
    methode_detection  VARCHAR(20)  DEFAULT 'hybrid',
    mode_degrade       BOOLEAN      NOT NULL DEFAULT FALSE,
    latence_ms         INTEGER      DEFAULT 0,
    verdict_juge       VARCHAR(100) DEFAULT NULL
);

-- ============================================================================
-- TABLE : session_utilisateur
-- Sessions persistées, expirables et révocables. Seul le hash du jeton est stocké.
-- ============================================================================
CREATE TABLE IF NOT EXISTS session_utilisateur (
    session_id  VARCHAR(36) PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES utilisateur(id_utilisateur),
    token_hash  VARCHAR(64) NOT NULL UNIQUE,
    ip_addresse TEXT NOT NULL DEFAULT '',
    user_agent  TEXT NOT NULL DEFAULT '',
    expire_a    TIMESTAMP NOT NULL,
    fait_le     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actif       BOOLEAN NOT NULL DEFAULT TRUE
);
