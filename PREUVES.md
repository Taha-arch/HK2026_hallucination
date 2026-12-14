# Preuves — équipe hallucination

Cochez un point (`- [x]`) seulement quand vous l'avez **constaté**, et écrivez sa preuve juste en dessous : commande lancée et résultat, requête SQL, capture (fichier dans `preuves/`). Le jury refait les mêmes vérifications.

## Partie 1 — Démarrer le socle

- [x] `docker compose up -d --pull never` démarre les 12 services, réseau coupé
  - Preuve : archive extraite dans un dossier vide : 12 services actifs (dont notre `worker`) plus `storage-init`, qui se termine. Image construite avec `docker build --network none`, démarrage avec `--pull never`. Le câble réseau n'a pas été coupé, et MinIO est une image de remplacement (voir README).
- [x] `GET /health` répond `healthy` avec `hot`, `n1`, `n2`, `n3`
  - Preuve : `{"status":"healthy"}` avec `hot`, `n1`, `n2`, `n3` tous `healthy`, 23 s après le démarrage.
- [x] Grafana s'ouvre sur `http://localhost:${HK_GRAFANA_PORT}` sans mot de passe
  - Preuve : `GET http://localhost:19300/api/search` répond sans identifiants.
- [x] Grafana s'ouvre sur la Synthèse du jury ; les 6 tableaux de bord des épreuves sont présents
  - Preuve : `/api/dashboards/home` renvoie « Synthèse du jury » ; 8 tableaux présents : Synthèse, War Room, épreuves A, B, C, D, F, G.
- [x] les tests de `api/tests` passent
  - Preuve : `python -m pytest api/tests` : 81 passed.
- [x] un lot du générateur arrive sur `/ingest/batch`
  - Preuve : `hk2026_generator.py load` : `202` pour 750 lots sur 750.
- [ ] chaque membre de l'équipe sait réinitialiser la plateforme
  - Non coché : à confirmer par chaque membre : `docker compose down -v` puis `docker compose up -d --pull never`.

## Partie 2 — Recevoir les lots sans se faire tromper

- [x] un lot valide du générateur est accepté (`202`)
  - Preuve : `api/tests/e2e_ingest.py` : « lot valide accepté en 202 ».
- [x] chaque lot fautif de `sample-corpus` reçoit le code attendu
  - Preuve : lots du corpus envoyés tels quels : 04 → 403, 07 → 429, 08 → 422. Les lots 01, 02, 03, 05 et 06 ont une date fixe et reçoivent 422 (fraîcheur) ; `api/tests/e2e_ingest.py` refait les mêmes cas avec une date valide, dont le rejeu → 409.
- [x] un lot qui cumule plusieurs défauts reçoit le code du premier contrôle raté
  - Preuve : `api/tests/e2e_ingest.py`, seconde série de refus : structure 422, pow 429, hash 422, key 403.
- [x] un lot signé correctement mais avec une autre clé est refusé en `403`
  - Preuve : `api/tests/e2e_ingest.py` : clé étrangère refusée en 403. Constaté aussi avec une autre clé de confiance dans `.env` : la clé DEV est alors refusée (cause `key`).
- [x] un rejeu est refusé en `409`, un lot décalé de 5 min en `422`
  - Preuve : `api/tests/e2e_ingest.py` : replay 409, clock 422 ; 8 envois simultanés du même lot, un seul accepté.
- [x] après chaque refus : aucune ligne dans `events` ni `custody`, aucun objet MinIO, une ligne dans `rejections`
  - Preuve : `api/tests/e2e_ingest.py` : « rien dans events ni custody, une ligne chacun dans rejections ». Les objets ne sont créés qu'à partir de la file écrite avec le lot accepté.
- [x] au-delà de 20 000 événements/s, `hk_pow_difficulty` passe à 8 en moins de 2 s, puis revient à 6
  - Preuve : suivi de `/metrics` pendant `api/tests/e2e_flood.py` : 6 bits, puis 8 avec 28 000 événements dans la fenêtre, puis retour à 6 bits sous 20 000.
- [x] les 6 métriques de la partie, `hk_rejections_total{cause}` et `hk_pow_window_events` bougent dans Grafana
  - Preuve : via la source Prometheus de Grafana : `hk_rejections_total` non nul pour les 7 causes ; aucun panneau de la War Room vide.
- [ ] tableaux de bord A, B et D : aucune case « pas de mesure » dans la lecture simple
  - Non coché : des panneaux sont sans mesure sur notre poste : CPU, mémoire et réseau par conteneur (Docker Desktop pour Windows), et des panneaux par tranche de 10 s du tableau D.

## Partie 3 — Nettoyer, ranger, prouver

- [x] aucune IP, aucun `subject_id`, aucun `actor` en clair dans `events`, N1, N2, N3 ni dans `docker compose logs`
  - Preuve : `api/tests/e2e_ingest.py` : « aucun secret ni identifiant en clair » pour la base, les logs docker, N1, N2 et N3.
- [x] aucun secret des lots de test ne se retrouve en clair, nulle part
  - Preuve : `api/tests/e2e_ingest.py` : même contrôle, sur un lot contenant des secrets.
- [x] chaque lot accepté a 1 ligne `custody`, ses lignes `events` et un objet dans N1, N2 et N3 en moins de 5 s
  - Preuve : `api/tests/e2e_ingest.py`, 100 lots en parallèle : « copies N1/N2/N3 terminées en moins de 5 s », bon nombre de lignes `events`. Limite : à 15 000 événements/s, les copies prennent de 5 à 23 s et davantage sur 60 s.
- [x] racine Merkle et `current_hash` recalculés à la main identiques aux nôtres
  - Preuve : `api/tests/e2e_ingest.py` : racines identiques à `hklib` ; `api/tests/e2e_trust.py` : chaînes de garde et d'audit recalculées intactes.
- [x] après 100 lots envoyés en parallèle, la chaîne n'a aucune branche
  - Preuve : `api/tests/e2e_ingest.py` : « chaîne de garde intacte et sans branche ».
- [x] suppression ou écrasement d'un objet N2/N3 avec le compte root refusé
  - Preuve : compte root : suppression d'une version refusée sur N2 et N3 (`InvalidRequest`, rétention COMPLIANCE 365 j). Une réécriture crée une nouvelle version ; la version d'origine, celle que nous relisons, reste intacte.
- [x] `/storage/status` répond selon le schéma ; zones 3 et 4 de Grafana alimentées
  - Preuve : `api/tests/e2e_ingest.py` : « /storage/status compte les objets réels » ; `validate.py --base-url` : PASS ; aucun panneau de la War Room vide.
- [x] tableau de bord G : « secrets suspects restés en clair » reste à 0
  - Preuve : tableau G, après les essais de parties 2 à 5 : valeur 0.

## Partie 4 — Détecter et réparer

- [x] un octet modifié dans un objet N1 : incident en moins de 15 s
  - Preuve : `api/tests/e2e_trust.py` : détecté et réparé en 4,7 à 12,8 s selon les essais, y compris pour un octet changé directement sur le disque.
- [x] objet N1 réparé depuis N2 sans action humaine ; incident clos dans l'audit
  - Preuve : `api/tests/e2e_trust.py` : « N1 identique à N2, octet pour octet » ; `audit_log` : 5 lignes `integrity_incident`, 5 lignes `restore / success`.
- [x] N2 arrêté : ingestion sans `5xx`, N2 indisponible visible dans Grafana en moins de 30 s
  - Preuve : `api/tests/e2e_trust.py` : 20 lots acceptés sans erreur 5xx, N2 déclaré indisponible en 2,6 s au plus (`hk_storage_healthy`, affiché par Grafana).
- [x] N2 relancé : objets manquants rattrapés en moins de 2 min
  - Preuve : `api/tests/e2e_trust.py` : rattrapé en 3,7 à 6,5 s.
- [x] âge de la dernière vérification sous 15 s
  - Preuve : `hk_integrity_last_verification_timestamp` : 8,5 s au plus pendant 60 s de charge, 10,2 s pendant le pic d'attaque.
- [x] tableaux de bord C et F : toutes les cases de la lecture simple alimentées pendant ces essais
  - Preuve : après `api/tests/e2e_trust.py` : aucun panneau vide dans C ni F.

## Partie 5 — Enquêter sans surveiller

- [x] sans rôle, dossier ou justification : `403` et une ligne d'audit
  - Preuve : `api/tests/e2e_trust.py` : 403 et une ligne d'audit pour chacun des trois cas.
- [x] avec les trois en-têtes : résultat masqué, preuve Merkle valide, historique de garde
  - Preuve : `api/tests/e2e_trust.py` : « preuve Merkle et garde valides », « aucune donnée personnelle ».
- [x] une seule approbation : pas de contenu déchiffré ; deux : contenu déchiffré, audité
  - Preuve : `api/tests/e2e_trust.py` : A seule, B seule ou fausses, rien de déchiffré ; A et B, contenu déchiffré. `audit_log` : `forensic_decrypt / allowed`.
- [x] export massif refusé
  - Preuve : `api/tests/e2e_trust.py` : `limit=5000` refusé ; pagination répétée bloquée en 429.
- [x] après effacement : données du sujet illisibles partout, Merkle et chaîne de garde toujours valides
  - Preuve : `api/tests/e2e_trust.py` : données illisibles même avec A et B, archives inchangées, Merkle et chaîne valides.
- [x] l'effacement exige les deux approbations et laisse une preuve consultable
  - Preuve : `api/tests/e2e_trust.py` : refusé sans jeton ou avec une seule approbation ; preuve lisible par `/audit/access`.
- [x] chaîne `audit_log` recalculée intacte ; zone 5 de Grafana alimentée
  - Preuve : `api/tests/e2e_trust.py` : chaînes recalculées intactes ; `hk_chain_valid` = 1 ; aucun panneau de la War Room vide.
- [x] tableau de bord G : accès refusés, exports bloqués, personnes effacées, « journal d'audit intact » affichés
  - Preuve : après `api/tests/e2e_trust.py` : panneaux alimentés. Prometheus : refus par motif (dont 6 exports), 1 personne effacée, chaîne valide. Seul « Codes HTTP des routes sensibles (par tranche de 10 s) » était vide.

## Partie 6 — Tenir la charge et remettre

- [ ] 60 s à 15 000 événements/s : zéro `500`, zéro lot légitime perdu, p99 ≤ 50 ms
  - Non coché : non atteint sur notre machine : environ 10 000 événements/s sur 60 s, p99 au-dessus de 50 ms, lots trop vieux refusés par le contrôle de fraîcheur. Sur 25 s : 14 906 événements/s, 750 lots sur 750 (voir README, « Limites connues »).
- [ ] pic au-delà de 20 000 événements/s : lots légitimes acceptés, PoW invalides refusés en `429`, `/health` en moins d'1 s
  - Non coché : partiel. `api/tests/e2e_flood.py` : à chaque essai, tous les lots légitimes acceptés et toutes les attaques refusées en 429. Mais `/health` varie de 0,79 s à 2,75 s au plus selon les essais.
- [x] les 14 métriques obligatoires et les 15 de tableau de bord exposées ; les 5 zones de la War Room avec des données réelles
  - Preuve : `api/tests/e2e_ingest.py` : `metrics-required.txt` et `metrics-dashboard.txt` toutes exposées ; aucun panneau de la War Room vide.
- [ ] la Synthèse et les 6 tableaux de bord des épreuves alimentés pendant nos essais (aucune case « pas de mesure »)
  - Non coché : CPU et mémoire par conteneur sans mesure sous Docker Desktop pour Windows ; le reste de la Synthèse est alimenté.
- [ ] `validate.py --base-url` et `preflight-submission.py --stage final` : PASS
  - Non coché : `validate.py --base-url` : PASS. Le préflight final reste en échec uniquement parce que les points ci-dessus ne sont volontairement pas cochés.
- [x] archive décompressée dans un dossier neuf : démarre réseau coupé, `healthy` en moins de 5 min
  - Preuve : dossier vide, nouveaux secrets et autre clé de générateur : construction avec `--network none`, `healthy` en 23 s, puis `api/tests/e2e_ingest.py` et `api/tests/e2e_trust.py` : TOUT PASSE avec cette clé.
- [x] `README.md` complet, aucun `.env` ni clé privée dans l'archive
  - Preuve : archive produite par `remettre.py` ; contenu contrôlé : ni `.env` ni clé privée.
