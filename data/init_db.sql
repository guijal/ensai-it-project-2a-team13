-- Création des tables.
-- Ce script est rejoué intégralement à chaque « Reset Database » :
-- il doit donc rester idempotent (DROP TABLE IF EXISTS avant chaque CREATE).

-- ============================================================================
-- TABLE : utilisateur
-- Gestion des comptes, rôles et habilitations de l'application Anonymia.
-- ============================================================================
DROP TABLE IF EXISTS audit_log;
DROP TABLE IF EXISTS session_utilisateur;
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

-- ============================================================================
-- TABLE : session_utilisateur
-- Sessions persistées, expirables et révocables. Seul le hash du jeton est stocké.
-- ============================================================================
CREATE TABLE session_utilisateur (
    session_id  VARCHAR(36) PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES utilisateur(id_utilisateur),
    token_hash  VARCHAR(64) NOT NULL UNIQUE,
    ip_addresse TEXT NOT NULL DEFAULT '',
    user_agent  TEXT NOT NULL DEFAULT '',
    expire_a    TIMESTAMP NOT NULL,
    fait_le     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actif       BOOLEAN NOT NULL DEFAULT TRUE
);
