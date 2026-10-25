-- Jeu de données de démonstration, chargé après init_db.sql.

-- ============================================================================
-- Utilisateurs de démonstration
-- Mots de passe hashés SHA-256 (sans sel) :
--   admin123  -> 240be518fabd2724ddb6f04eeb1da5967448d7e831c08c8fa822809f74c720a9
--   super123  -> 4e4c56e4a15f89f05c2f4c72613da2a18c9665d4f0d6acce16415eb06f9be776
--   user123   -> e606e38b0d8c19b24cf0ee3808183162ea7cd63ff7912dbb22b5e803286b4446
--   ancien    -> d2f92d9b73585f972a9329c913400cbca3e530962039d90950e8d35f983b399c
-- ============================================================================

INSERT INTO utilisateur (email, mdp_hash, prenom, nom, role, organisation, actif)
VALUES
    ('admin@anonymia.ensai.fr',
     '240be518fabd2724ddb6f04eeb1da5967448d7e831c08c8fa822809f74c720a9',
     'Admin', 'Principal', 'administrateur', 'DSI ENSAI', TRUE),

    ('superviseur.dpo@ensai.fr',
     '4e4c56e4a15f89f05c2f4c72613da2a18c9665d4f0d6acce16415eb06f9be776',
     'Alexandre', 'Durand', 'superviseur', 'Direction DPO', TRUE),

    ('agent.redaction@ensai.fr',
     'e606e38b0d8c19b24cf0ee3808183162ea7cd63ff7912dbb22b5e803286b4446',
     'Camille', 'Martin', 'utilisateur', 'ENSAI Admin', TRUE),

    ('ancien.collaborateur@ensai.fr',
     'd2f92d9b73585f972a9329c913400cbca3e530962039d90950e8d35f983b399c',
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
