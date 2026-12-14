# Équipe hallucination — Chronique de confiance

## Démarrer, arrêter, repartir de zéro

```bash
cp .env.example .env                   # puis renseigner les valeurs (le jury injecte les siennes)
docker compose build --pull=false
docker compose up -d --pull never      # API : http://localhost:19443  ·  Grafana : http://localhost:19300 (Synthèse du jury)
docker compose down                    # arrêter (les données restent)
docker compose down -v                 # tout effacer
```

Aucune autre action n'est nécessaire : les migrations SQL et les buckets sont créés au démarrage. Tests, avec le chemin du KIT en argument :

```bash
python -m pytest api/tests                       # tests unitaires
python api/tests/e2e_ingest.py <KIT>             # parties 2 et 3
python api/tests/e2e_trust.py <KIT>              # parties 4 et 5
python api/tests/e2e_flood.py <KIT> 50000 12     # pic d'attaque
```

Les scripts `e2e_*` signent avec la clé DEV du kit : ils supposent donc son empreinte dans `.env`.

## Notre architecture

1. L'**API** reçoit le lot et applique les sept contrôles dans l'ordre : structure, preuve de travail, hash, clé, signature, fraîcheur, rejeu. Le premier échec arrête tout.
2. Elle masque les secrets, pseudonymise les identifiants et chiffre les données de chaque personne avec la clé de cette personne.
3. Une seule transaction TimescaleDB enregistre les événements, le maillon de garde, l'archive à copier et les ordres de copie. Le `202` n'est envoyé qu'après cette validation.
4. Le service ajouté, **`worker`**, copie ensuite l'archive et son manifeste vers N1, N2 et N3, avec un fil par nœud : un nœud en panne ne bloque pas les autres, ses copies attendent en file.
5. Toutes les 8 s environ, le worker contrôle N1. Il compare l'empreinte de stockage de tous les objets, puis relit octet par octet les plus récents et les plus anciennement vérifiés. Un objet altéré est restauré depuis N2 (sinon N3), relu, puis l'incident est clos dans l'audit.
6. La référence n'est jamais N1 : c'est le hash de la chaîne de garde, confirmé par le manifeste verrouillé (WORM) de N2 ou N3.

Code : `ingest.py` (contrôles et enregistrement), `privacy.py` (masquage et clés), `worker.py` et `s3put.py` (copies), `integrity.py` (vérification et réparation), `forensics.py` (enquête et effacement), `audit.py` (journal chaîné).

## Nos choix de vie privée

- **Gardé en base rapide** : date, type et nœud source, action, statut, type d'événement, texte masqué. Ces champs suffisent pour repérer et dater un incident.
- **Remplacé** : IP source et destination, `subject_id` et `actor` deviennent des pseudonymes HMAC-SHA-256. On peut relier les événements d'une même personne sans connaître son identité.
- **Secrets** : des règles détectent jetons, mots de passe, cookies et clés, y compris encodés en `%xx`. Ils sont remplacés avant tout stockage par `[SECRET-type]`. IP, e-mails et identifiants trouvés dans le texte sont masqués aussi.
- **Archives** : les données d'origine d'une personne (secrets déjà masqués) forment un bloc AES-256-GCM chiffré avec sa clé, elle-même chiffrée par `HK_MASTER_KEY`.
- **Effacement** : on détruit cette clé. Les archives verrouillées ne changent pas, les preuves restent valides, mais les données deviennent illisibles. Il faut le jeton du jury et deux approbations.
- **Accès** : rôle, dossier et justification obligatoires ; contenu déchiffré seulement avec deux approbations ; chaque accès ou refus est journalisé.
- **Export** : 100 résultats par page, 500 par recherche, 1 000 par dossier et 5 000 par poste sur 10 minutes.

## Nos choix techniques

- **File de copie en base (« outbox »)** plutôt que des fichiers temporaires : un lot accepté ne peut pas perdre son ordre de copie, et on évite une écriture disque forcée par lot.
- **Trois écrivains parallèles, un verrou court pour la chaîne** plutôt qu'un écrivain unique : les événements s'écrivent en parallèle, seul l'ajout du maillon est exclusif. La chaîne ne peut pas se diviser ; une contrainte UNIQUE le garantit aussi en base.
- **Worker séparé** plutôt que des copies dans l'API : N2 arrêté, 20 lots sur 20 acceptés sans erreur 5xx.
- **Moins d'index** : chaque index ralentit toutes les écritures. En contrepartie, la recherche par hash de feuille parcourt la table.
- **Limites CPU redistribuées** entre services, total inchangé : 4 vCPU et moins de 6 Gio.

### Mesures

Portable Windows 11 sous Docker Desktop, 16 Gio de RAM, sur batterie lors des derniers essais ; générateur et plateforme sur la même machine.

| Essai | Meilleur résultat | Autres essais du jour, même code |
|---|---|---|
| 25 s à 15 000 événements/s | **14 906/s, 750 lots sur 750 acceptés**, latence client p50 127 ms, p99 712 ms | 10 181 à 14 890/s, toujours 750 sur 750 |
| 25 s à 10 000 événements/s | 9 993/s, 500 lots sur 500, p50 150 ms | 9 921/s, 500 sur 500 |
| Pic d'attaque | 43 358 événements/s, tous les lots légitimes acceptés, toutes les attaques refusées, `/health` en 0,79 s au plus | 35 282 à 45 075/s, mêmes décisions, `/health` jusqu'à 2,75 s |
| Objet N1 altéré ou supprimé | réparé en 4,7 s | jusqu'à 12,8 s |
| Archive extraite dans un dossier vide | `healthy` en 23 s | — |

Le meilleur essai de charge a été obtenu après fermeture des autres applications.

## Limites connues

- **Latence** : l'objectif p99 de 50 ms n'est pas atteint à 15 000 événements/s.
- **60 s à 15 000 événements/s** : non tenu sur notre machine (environ 10 000/s). L'envoi ayant pris du retard, 55 puis 108 lots sur 1 800 ont dépassé 2 minutes d'âge et ont été refusés par le contrôle de fraîcheur (`422`) ; 2 autres ont expiré côté client lors d'un essai.
- **Copies** : moins de 5 s hors forte charge, mais 5 à 23 s après 25 s de pleine charge et jusqu'à 52 s après 60 s. Aucune n'est perdue, elles sont rattrapées ensuite.
- **`/health`** peut dépasser 1 s pendant un pic d'attaque.
- **Recherche par hash de feuille** : jusqu'à 2,9 s sur une base très remplie.
- **Image MinIO** : l'image officielle `hk2026/minio:2025-04-22` n'était pas disponible pour nous. Nos essais utilisent une image MinIO de remplacement ; le rendu, lui, référence bien l'image officielle.
- **Panneaux CPU et mémoire par conteneur** de Grafana : vides sous Docker Desktop pour Windows sur notre poste.

## Outils d'assistance et licences

**IA générative : Claude Code (Anthropic).** Elle a été utilisée de façon importante : elle a écrit la plus grande partie du code ajouté au socle (`api/app/`, migrations 002 à 004, tests, réglages de `docker-compose.yml`), aidé au diagnostic, à l'optimisation et à la rédaction de ce dossier. L'équipe a fixé les objectifs et les priorités, mis en place l'environnement, lancé la plateforme, demandé les campagnes de test et décidé de la remise. Elle est responsable de l'ensemble du rendu.

**Code repris** : le socle de l'organisation (`hklib.py`, `init_storage.py` et la migration 001 inchangés ; `main.py` et `docker-compose.yml` modifiés).

**Bibliothèques ajoutées** : orjson (MPL-2.0 et Apache-2.0 ou MIT), uvloop (MIT ou Apache-2.0), httptools (MIT).
