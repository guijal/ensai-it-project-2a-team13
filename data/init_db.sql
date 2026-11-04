-- Création des tables.
-- Ce script est rejoué intégralement à chaque « Reset Database » :
-- il doit donc rester idempotent (DROP TABLE IF EXISTS avant chaque CREATE).

-- ============================================================================
-- TABLE : utilisateur
-- Gestion des comptes, rôles et habilitations de l'application Anonymia.
-- ============================================================================
DROP TABLE IF EXISTS configuration_llm_utilisateur;
DROP TABLE IF EXISTS audit_log;
DROP TABLE IF EXISTS utilisateur;

CREATE TABLE utilisateur (
    id_utilisateur  SERIAL       PRIMARY KEY,
    email           VARCHAR(150) UNIQUE NOT NULL,
    mdp_hash        VARCHAR(64)  NOT NULL,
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
CREATE TABLE configuration_llm_utilisateur (
    id_config           SERIAL       PRIMARY KEY,
    id_utilisateur      INTEGER      UNIQUE NOT NULL REFERENCES utilisateur(id_utilisateur) ON DELETE CASCADE,
    provider            VARCHAR(50)  NOT NULL DEFAULT 'Ollama (local)',
    base_url            VARCHAR(512) NOT NULL,
    model               VARCHAR(100) NOT NULL,
    timeout             FLOAT        NOT NULL DEFAULT 30.0 CHECK (timeout >= 1.0 AND timeout <= 180.0),
    api_key_encrypted   TEXT,
    date_modification   TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_config_llm_user ON configuration_llm_utilisateur(id_utilisateur);

-- ============================================================================
-- TABLE : audit_log
-- Journal d'audit des opérations de caviardage (métadonnées uniquement,
-- aucun texte brut ni donnée personnelle n'est jamais stocké).
-- ============================================================================
CREATE TABLE audit_log (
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
    latence_ms         INTEGER      DEFAULT 0
);
