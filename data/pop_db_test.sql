-- Jeu de données utilisé par les tests de DAO (schéma project_test_dao).

INSERT INTO utilisateur (email, mdp_hash, prenom, nom, role, organisation, actif)
VALUES
    ('test.admin@anonymia.local',
     'pbkdf2_sha256$600000$26cb9faad4c748ce85c254e20348a0d1$cbbcbb5deb3c1a9870ac232bafa8c4ea442e409aeddf9a28e2d9be7b6ff11b37',
     'Test', 'Admin', 'administrateur', 'Test Org', TRUE),

    ('test.user@anonymia.local',
     'pbkdf2_sha256$600000$11ce5d2cc7952fc6b4d6dc9c49a5b2d5$8f5d06aa94cabfb54c3482093eb161c80fc7f42c63f4d44b530edafa1530ab56',
     'Test', 'User', 'utilisateur', 'Test Org', TRUE),

    ('test.inactif@anonymia.local',
     'pbkdf2_sha256$600000$85ef6946b15dae08f199a33a794f1e91$21983848190bb4e595ed7ac27d645d3147c377f373312a3c71f9e919ab612640',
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
