-- Jeu de données de démonstration, chargé après init_db.sql.

-- ============================================================================
-- Utilisateurs de démonstration (Hashes sécurisés PBKDF2-HMAC-SHA256, 600 000 itérations, ER3-1)
-- ============================================================================

INSERT INTO utilisateur (email, mdp_hash, prenom, nom, role, organisation, actif)
VALUES
    ('admin@anonymia.ensai.fr',
     'pbkdf2_sha256$600000$26cb9faad4c748ce85c254e20348a0d1$cbbcbb5deb3c1a9870ac232bafa8c4ea442e409aeddf9a28e2d9be7b6ff11b37',
     'Admin', 'Principal', 'administrateur', 'DSI ENSAI', TRUE),

    ('superviseur.dpo@ensai.fr',
     'pbkdf2_sha256$600000$673f4d8344fedf9edc3badb216f88a11$5b3171b05e05931b208c3b8a5295452aa70c891657d1884cca4fd0decf7222ca',
     'Alexandre', 'Durand', 'superviseur', 'Direction DPO', TRUE),

    ('agent.redaction@ensai.fr',
     'pbkdf2_sha256$600000$11ce5d2cc7952fc6b4d6dc9c49a5b2d5$8f5d06aa94cabfb54c3482093eb161c80fc7f42c63f4d44b530edafa1530ab56',
     'Camille', 'Martin', 'utilisateur', 'ENSAI Admin', TRUE),

    ('ancien.collaborateur@ensai.fr',
     'pbkdf2_sha256$600000$85ef6946b15dae08f199a33a794f1e91$21983848190bb4e595ed7ac27d645d3147c377f373312a3c71f9e919ab612640',
     'Paul', 'Lefevre', 'utilisateur', 'ENSAI Admin', FALSE);

-- ============================================================================
-- Entrées d'audit de démonstration
-- ============================================================================

INSERT INTO audit_log
    (id_utilisateur, email_utilisateur, organisation, doc_hash, nom_fichier,
     statut, nb_pii, types_pii, detecteurs, strategie, methode_detection,
     mode_degrade, latence_ms)
VALUES
    (3, 'agent.redaction@ensai.fr', 'ENSAI Admin',
     'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
     'rapport_annuel.txt', 'Succes', 6,
     'SECURITE_SOCIALE (1), IBAN (1), EMAIL (1), TELEPHONE (1), NOM (2)',
     'RegexDetector, LlmDetector', 'masking', 'hybrid', FALSE, 1420),

    (3, 'agent.redaction@ensai.fr', 'ENSAI Admin',
     '88d4266fd4e6338d13b845fcf289579d209c897823b9217da3e161936f031589',
     'courrier_interne.txt', 'Succes', 3,
     'EMAIL (1), TELEPHONE (1), ADRESSE_POSTALE (1)',
     'RegexDetector', 'masking', 'regex', FALSE, 12),

    (3, 'agent.redaction@ensai.fr', 'ENSAI Admin',
     '5d41402abc4b2a76b9719d911017c592fc1d3d4c5fe2e4c5f4c6b7d8e9f0a1b2',
     'document_suspect.txt', 'Rejete (Prompt Injection)', 0,
     'Aucun (interception couche 2)',
     'InjectionPrefilter', 'masking', 'hybrid', FALSE, 45),

    (3, 'agent.redaction@ensai.fr', 'ENSAI Admin',
     '7d793037a0760186574b0282f2f435e7a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6',
     'dossier_rh.txt', 'Succes (Mode degrade)', 4,
     'SECURITE_SOCIALE (2), IBAN (2)',
     'RegexDetector (repli)', 'masking', 'hybrid', TRUE, 18);
