-- Jeu de données utilisé par les tests de DAO (schéma project_test_dao).

INSERT INTO utilisateur (email, mdp_hash, prenom, nom, role, organisation, actif)
VALUES
    ('test.admin@anonymia.local',
     '240be518fabd2724ddb6f04eeb1da5967448d7e831c08c8fa822809f74c720a9',
     'Test', 'Admin', 'administrateur', 'Test Org', TRUE),

    ('test.user@anonymia.local',
     'e606e38b0d8c19b24cf0ee3808183162ea7cd63ff7912dbb22b5e803286b4446',
     'Test', 'User', 'utilisateur', 'Test Org', TRUE),

    ('test.inactif@anonymia.local',
     'd2f92d9b73585f972a9329c913400cbca3e530962039d90950e8d35f983b399c',
     'Test', 'Inactif', 'utilisateur', 'Test Org', FALSE);

INSERT INTO audit_log
    (id_utilisateur, email_utilisateur, organisation, doc_hash, nom_fichier,
     statut, nb_pii, types_pii, detecteurs, strategie, methode_detection,
     mode_degrade, latence_ms)
VALUES
    (1, 'test.admin@anonymia.local', 'Test Org',
     'abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890',
     'test_document.txt', 'Succes', 3,
     'EMAIL (1), NOM (1), TELEPHONE (1)',
     'RegexDetector', 'masking', 'regex', FALSE, 50);
