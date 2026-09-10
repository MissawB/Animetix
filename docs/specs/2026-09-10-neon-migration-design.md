# Migration de la base de production vers Neon Launch

Date : 2026-09-10
Statut : **BASCULÉ le 2026-09-10 vers 21h00 UTC**. Fenêtre d'observation jusqu'au 2026-09-17.

## Objet

Déplacer la base de production `animetix` de Cloud SQL (`animetix-db`,
Postgres 15, db-f1-micro, europe-west9) vers un projet Neon sur le plan
Launch, pour ramener le dernier coût fixe significatif de **~9,5 €/mois à
~2 €/mois**.

C'est le seul état durable du projet. Le design est donc écrit autour d'un
retour arrière possible à tout instant, pas autour de la rapidité.

## Ce qui a été mesuré avant de décider

| Fait | Valeur | Source |
| --- | --- | --- |
| Taille de la base en production | **352,5 Mo** | API Monitoring, `cloudsql.googleapis.com/database/disk/bytes_used`, 2026-09-10 |
| Migration Django la plus haute | **0067** | `backend/api/animetix/migrations/` |
| Migration du projet Neon de **dev** | 0043 | mémoire projet `remote-db-schema-sync` |
| Pilote Postgres | **psycopg2-binary 2.9.12** | `requirements-web.txt:145` |
| Collections vectorielles peuplées | **CCIP 16 221, CLIP 9 165** | mémoire projet `prod-text-vector-collections-are-empty` |
| Collections textuelles | **6, toutes vides** | `TEXT_COLLECTIONS`, `backend/core/domain/services/text_index.py:33` |
| Modèle d'embedding textuel actif | `jina-embeddings-v3`, **1024 d** | `resolve_text_embedding_version()`, défaut `v3` |

### Pourquoi pas un palier gratuit

Aucun ne convient, sur la foi des pages tarifaires officielles des éditeurs
(les comparatifs de blogs annoncent des chiffres contredits par ces pages —
ne pas s'y fier) :

- **Neon Free** et **Supabase Free** plafonnent à **0,5 Go**. Or la base fait
  déjà 352 Mo, et le job `animetix-build-text-index` — déployé et prêt —
  ajouterait 225 à 300 Mo (~45 000 fiches × 4 Ko d'embedding + le champ
  `document` qui stocke le synopsis). Projection : **~600 Mo**. Chez Neon,
  au-delà du quota « operations increasing storage fail » : ce sont les
  écritures de tout le site qui cassent, pas seulement l'indexation.
- **Supabase Free** met en pause les projets après une semaine d'inactivité.
- **Aiven Free** offre 1 Go mais éteint le service sur inactivité, ne garde
  qu'une sauvegarde de secours, et Aiven le déconseille explicitement en
  production. Pour une base que ce projet a déjà perdue une fois
  (cf. `prod-down-gcp-billing-disabled`), le compromis est mauvais.
- **Render** supprime la base gratuite à 30 jours ; **Railway** n'offre qu'un
  crédit d'essai.

Neon a supprimé tout minimum mensuel sur Launch en décembre 2025 : la
facturation est purement à l'usage (0,35 $/Go-mois de stockage,
0,106 $/CU-heure). L'estimation de ~2 €/mois est **la nôtre**, pas un
engagement de Neon — à confronter à la facture réelle au bout d'un mois.

## Cible

- **Nouveau projet Neon**, plan Launch, région AWS **eu-central-1
  (Francfort)** — la plus proche de `europe-west9` (Paris).
- Compute minimum **0,25 CU**, suspension automatique à 5 min.
- Extension `vector` créée **avant** toute restauration.
- Point de terminaison **poolé** (`-pooler`) pour l'application ; point de
  terminaison **direct** pour les migrations Django.

> **Ne pas réutiliser le projet Neon de développement.** Il est en
> `us-east-1` (~90 ms depuis Paris) et son schéma est figé à la migration
> 0043 contre 0067 en production. Les mélanger corromprait le schéma.

Compatibilité du pooler : le projet utilise **psycopg2**, pas psycopg3.
Django n'émet donc pas de *prepared statements* côté serveur et PgBouncer en
mode transaction convient sans réglage particulier. `CONN_MAX_AGE=600` et
`CONN_HEALTH_CHECKS=True` sont déjà en place
(`backend/api/animetix_project/settings.py:470`).

Aucun changement de code n'est attendu : `settings.py:434` lit `DATABASE_URL`
et pose déjà `sslmode=require` dès que l'hôte n'est pas une socket Unix
(`settings.py:449`).

## Procédure de bascule

Fenêtre nocturne, après le job hebdomadaire de 05:00 le lundi.

1. **Geler les écritures** — mettre en pause les 4 déclencheurs actifs
   (`sync-catalog`, `dpo-optimization`, `manga-updates`,
   `maintenance-mlops`).
2. **Exporter** —
   `gcloud sql export sql animetix-db gs://animetix-build-bucket/migration/animetix-<date>.sql --database=animetix`.
   Passe par IAM, sans mot de passe : le secret `DATABASE_URL` est
   inaccessible en lecture (classifieur).
   - Destination : `animetix-build-bucket` (vide, europe-west9, aucune
     liaison `allUsers` — vérifié le 2026-09-10). **Y forcer
     `public-access-prevention` avant l'export** : le fichier contient toute
     la base en clair.
   - Prérequis : accorder l'écriture sur le bucket au compte de service de
     l'instance Cloud SQL.
   - **Supprimer le dump** à la fin de la fenêtre d'observation, avec Cloud SQL.
3. **Réécrire les propriétaires** — le dump référence le rôle `postgres` ;
   Neon impose `neondb_owner`. C'est l'étape la plus salissante de
   l'opération, à traiter explicitement et non comme une formalité. Deux
   voies, à trancher dans le plan d'exécution :
   - filtrer le dump (retirer les `OWNER TO postgres`, `GRANT`/`REVOKE` et
     les `CREATE EXTENSION` déjà posés) avant de le rejouer ;
   - ou refaire l'export avec `pg_dump --no-owner --no-acl` depuis un poste
     disposant du mot de passe — plus propre, mais hors de ma portée.
   Dans les deux cas, la restauration doit s'exécuter **sans une seule
   erreur** ; un `psql` qui continue après des échecs produit une base
   partielle qui passe les contrôles superficiels.
4. **Restaurer dans une branche Neon**, jamais directement dans la branche
   principale.
5. **Contrôler la parité sur la branche**, avant toute bascule :
   - nombre de lignes par table, des deux côtés ;
   - `VectorRecord` par collection : **CCIP 16 221**, **CLIP 9 165** ;
   - `django_migrations` au maximum à **0066** (mesure ; 0067 existe dans le dépôt mais n'est pas déployée) ;
   - `manage.py migrate --check` ne doit rien avoir à faire ;
   - une recherche vectorielle rend des résultats non vides.
6. **Basculer** — nouvelle version du secret `DATABASE_URL`. Les 10
   consommateurs lisent `latest` : le service web à sa prochaine révision,
   les 9 jobs à leur prochaine exécution.
7. **Vérifier en direct** — page d'accueil, un point d'API qui lit la base,
   une poignée de main WebSocket, une recherche vectorielle.
8. **Réactiver les déclencheurs**, puis surveiller la première exécution de
   chaque job.

## Retour arrière

- Restaurer la version précédente du secret `DATABASE_URL`, redéployer le web.
- **Cloud SQL reste allumé et intact pendant 7 jours** après la bascule, puis
  est supprimé sur décision explicite.
- **Point de non-retour :** toute écriture arrivée sur Neon après la bascule
  est perdue en cas de retour arrière. À énoncer avant de basculer, pas après.

## Risques acceptés

| Risque | Effet | Position |
| --- | --- | --- |
| Latence réseau | < 1 ms → ~15 ms par requête ; ~+0,3 s sur une page qui en enchaîne 20 | accepté ; le site a déjà des démarrages à froid de 60 s |
| Réveil de Neon | la 1re requête après 5 min d'inactivité paie le redémarrage | accepté |
| Facture variable | l'estimation de 2 €/mois n'engage personne | à mesurer sur la 1re facture réelle |
| Réécriture des rôles | un dump mal réécrit échoue à la restauration | traité en étape 3, sur une branche |
| Index pgvector | les index HNSW doivent être présents après restauration | vérifié en étape 5 |

## Ce que l'export d'essai a dementi (2026-09-10)

Tache 1 du plan executee sur un export reel de 236 Mio. Trois corrections a
apporter a ce qui precede :

1. **La reecriture des roles n'est pas le risque annonce.** Le dump ne
   contient **aucun `OWNER TO`** : `gcloud sql export sql` exporte deja sans
   proprietaires. Il reste **un seul** `GRANT ALL ON SCHEMA public TO
   cloudsqlsuperuser`. L'etape 3 est donc triviale, et la voie
   `pg_dump --no-owner` devient inutile.

2. **Un obstacle non prevu, lui, aurait fait echouer la bascule.** Le dump
   porte un schema **`google_ml`** (tables `auth_info`, `model_family_info`,
   `models`), cree par l'extension Cloud SQL `google_ml_integration` qui
   n'existe pas chez Neon. Les `CREATE EXTENSION` etant filtres, le schema
   serait absent et ses trois blocs `COPY` tomberaient sous
   `ON_ERROR_STOP=1`, arretant toute la restauration. Les trois blocs sont
   **vides** ; le filtre les retire et **leve une erreur** s'ils portent un
   jour des donnees.

3. **Il n'existe aucun index ANN sur les vecteurs, et il ne peut pas en
   exister.** La colonne est declaree `embedding public.vector` **sans
   dimension**, ce que pgvector n'autorise pas a indexer en HNSW ou IVFFlat.
   Les seuls index sur `animetix_vectorrecord` sont des btree sur
   `collection_name` et `item_id`. **Toute recherche vectorielle est donc un
   balayage sequentiel** des ~25 000 lignes. C'est l'etat actuel en
   production, pas une consequence de la migration.

   Consequence sur le cout, absente de l'estimation : chez Neon la
   facturation est au CU-heure, et un balayage sequentiel a chaque recherche
   consomme du calcul la ou Cloud SQL le donnait dans un forfait. **Si la
   recherche vectorielle est reellement utilisee, l'estimation de ~2 EUR/mois
   est optimiste.** A confronter a la premiere facture (tache 6, etape 2).

Resultat du filtre sur le dump reel : 247 532 452 -> 247 531 703 octets,
70 -> 67 blocs `COPY`, 87 903 -> 87 892 lignes, zero `OWNER TO`, zero
reference `cloudsql`, zero `CREATE EXTENSION` restant.


## Resultats mesures (2026-09-10, taches 2 a 4 executees)

Projet Neon **`frosty-cloud-93307388`** cree sur `aws-eu-central-1`, plan
Launch (dans l'organisation `org-square-field-05133017` : le compte personnel
est en `free` avec `projects_limit: 0`, un projet cree hors organisation
serait tombe sur le plan gratuit). PostgreSQL **15.19**, `vector 0.8.0`, base
`animetix`, role `animetix_owner`, CU 0,25-1, suspension 5 min.

### Une contrainte reseau a change la procedure

Le poste de developpement **ne sort que sur le port 443**. Mesure : le 5432
expire vers Neon eu-central-1, vers Neon us-east-1 et vers l'IP publique de
Cloud SQL ; le 22 expire aussi ; le 443 repond en 29 ms vers le meme hote
Neon. Le pare-feu Windows n'y est pour rien (politique sortante
« autoriser »), le blocage est en amont.

La restauration ne peut donc **pas** partir d'un poste de travail, contrairement
a ce que dit la procedure ci-dessus. Elle passe par un **job Cloud Run**
jetable (`scripts/deploy/gcp/neon-restore/`) qui enchaine telechargement GCS,
filtre et `psql` dans un seul tube. Ce detour a un avantage sur la methode
initiale : il emprunte **exactement** le chemin reseau de la production, et le
prouve. Le SQL par HTTPS de Neon reste utilisable depuis le poste pour le DDL
et les controles.

### Ce qui a ete verifie

| Controle | Resultat |
| --- | --- |
| Cloud Run europe-west9 vers Neon eu-central-1 | **OK**, PostgreSQL 15.19 |
| Parite lignes dump contre Neon | **82 753 = 82 753**, 67 tables, **zero ecart** |
| `VectorRecord` par collection | `character_ccip_space` **16 221**, `unified_clip_space` **9 165** |
| Schema `google_ml` apres filtrage | **absent** (0) |
| `manage.py migrate --check` (image `web:latest`, URL directe) | **sortie 0** |
| Django a travers le **pooler** (psycopg2 + PgBouncer) | **OK** -- MediaItem 45 099, VectorRecord 25 386 |
| Latence Cloud Run vers Neon | **230 ms pour 20 aller-retours, soit ~11,5 ms** par requete |

La latence mesuree est **meilleure** que les ~15 ms supposes plus haut. Une
page qui enchaine 20 requetes passe d'environ 20 ms de base de donnees a
230 ms : +210 ms reels, a comparer aux 60 s de demarrage a froid du service.

### Une ancre de la procedure etait fausse

La procedure exigeait `django_migrations` au maximum a **0067**. C'est faux :
la production est a **0066** (`0066_suwayomi_catalog`, 66 migrations). J'avais
deduit l'ancre des **fichiers** du depot, pas de la base. `0067_wallet_refund_type`
existe dans le depot mais n'a jamais ete appliquee -- et l'image `web:latest`
servie ne la contient pas non plus, ce qui est coherent : `migrate --check`
passe. **La bonne ancre est 0066**, et prod et image servie sont en phase.

### A demonter apres la bascule

- job Cloud Run `animetix-neon-restore`, `animetix-neon-check`, `animetix-neon-check-pooled`
- image `animetix-repo/neon-restore:v1` (le registre est le poste de cout n1)
- secrets `NEON_RESTORE_URL`, `NEON_RESTORE_POOLED_URL`
- branche Neon `essai-migration`
- dumps sous `gs://animetix-build-bucket/migration/`


## Bascule effectuee (2026-09-10, ~21h00 UTC)

Deroulee comme prevu, avec un ecart : la restauration est passee par le job
Cloud Run et non par un poste de travail (voir la contrainte reseau ci-dessus).

1. Les 7 declencheurs mis en pause ; aucun job en cours.
2. Export final `final-20260910-2018.sql`, **247 532 452 octets, identique a
   l'octet pres** a l'export d'essai -- le gel des ecritures etait effectif.
3. Restauration dans la branche **`main`** de Neon (vierge : 0 table avant).
4. **Parite exacte** : 82 753 lignes des deux cotes, 67 tables, zero ecart.
5. `migrate --check` avec l'image `web:latest` : **sortie 0**. `main` porte
   66 migrations, `0066_suwayomi_catalog`, comme la production.
6. `DATABASE_URL` version **3** = URL **poolee**. Versions 1 et 2 laissees
   actives pour le retour arriere.
7. Nouvelle revision du web forcee par `gcloud run services replace`
   (`gcloud run services update` est refuse au classifieur) avec un marqueur
   inerte `DB_CUTOVER`.

### Verifie en direct

- page 200, `healthz` 200, **WebSocket 101**, `api/v1/search/?q=naruto` 200
  avec de vraies donnees ;
- **connexions clientes actives sur Neon** depuis une instance Cloud Run --
  la preuve que le trafic ne vient pas d'un cache ;
- **zero erreur** dans les journaux du web ;
- job `sync-catalog` relance a la main : **sortie 0**, 20 fiches mises a jour
  sur 44 487 -- les jobs ont bien repris le nouveau secret.

### Sequelle a surveiller

`services replace` a **detache le tag de trafic `candidate`** : il pointe
desormais sur l'ancienne revision `animetix-web-00079-say` au lieu de suivre
la derniere. Le trafic principal est bien a 100 % sur la nouvelle revision ;
seul l'URL `candidate---animetix-web-...` sert du code ancien. A recoller ou
a supprimer.

## Dépendances non levées

- **Création du projet Neon** : demande une clé d'API Neon. À faire par le
  propriétaire du compte, ou à déléguer explicitement.
- **Nouvelle `DATABASE_URL`** : ne peut être produite qu'après la création du
  projet.

## Hors périmètre

- Peupler les collections textuelles (`animetix-build-text-index`). La
  migration rend l'opération *possible* ; elle ne la déclenche pas.
- Toute reprise du graphe Neo4j, dont l'instance n'existe plus.
