# Migration de la base de production vers Neon — plan d'exécution

> **Pour un exécutant agentique :** SOUS-COMPÉTENCE REQUISE — utiliser
> `superpowers:subagent-driven-development` ou `superpowers:executing-plans`
> pour dérouler ce plan tâche par tâche. Les étapes utilisent des cases à
> cocher (`- [ ]`).

**But :** déplacer la base `animetix` de Cloud SQL vers Neon Launch
(Francfort) sans perte de données et avec un retour arrière possible pendant
7 jours.

**Approche :** un export IAM depuis Cloud SQL, filtré pour retirer les rôles
propres à Cloud SQL, restauré d'abord dans une **branche** Neon où l'on
contrôle la parité, puis dans la branche principale pendant une fenêtre de
gel des écritures. La bascule est un simple ajout de version au secret
`DATABASE_URL` ; le retour arrière est la désactivation de cette version.

**Pile :** Cloud SQL Postgres 15, Neon Launch, pgvector, Django 5 +
psycopg2-binary 2.9.12, Cloud Run, Secret Manager.

**Spec :** [`docs/specs/2026-09-10-neon-migration-design.md`](../specs/2026-09-10-neon-migration-design.md)

## Contraintes globales

- Base de production : `animetix` sur `animetix-db`, **352,5 Mo**, europe-west9.
- Cible : projet Neon **neuf**, plan **Launch**, région AWS **eu-central-1**,
  compute minimum **0,25 CU**, suspension 5 min.
- **Ne jamais viser le projet Neon de dev** (`ep-orange-cell-anis8rmr`,
  us-east-1, schéma figé à 0043).
- Ancres de parité, non négociables : `VectorRecord` **CCIP 16 221**,
  **CLIP 9 165** ; `django_migrations` au maximum à **0066** (mesure ; 0067 existe dans le dépôt mais n'est pas déployée).
- Toute restauration s'exécute avec `ON_ERROR_STOP=1`. Une seule erreur
  arrête tout.
- Compte de service Cloud SQL :
  `p836616987676-xmto7t@gcp-sa-cloud-sql.iam.gserviceaccount.com`.
- Secret `DATABASE_URL` : versions 1 et 2 actives, `latest` = **2**.

### Étapes refusées par le classifieur

Ces commandes doivent être lancées **par le propriétaire du compte** ; elles
sont signalées 🔑 dans les tâches. Le reste est exécutable par l'agent.

- `gcloud storage buckets update` (prévention d'accès public)
- `gcloud run services update` / `update-traffic` (forcer une révision)
- `gcloud secrets versions access` (lecture d'un secret)
- `gcloud artifacts repositories set-cleanup-policies`

---

### Tâche 1 : Export d'essai et diagnostic du dump

Objectif : **remplacer par des faits** la question laissée ouverte dans la
spec — que faut-il exactement filtrer pour qu'un dump Cloud SQL se rejoue sur
Neon ? Aucune dépendance à Neon. Sans effet sur la production (lecture seule).

**Fichiers :**
- Créer : `scripts/deploy/gcp/neon_dump_rewrite.py`
- Créer : `tests/scripts/test_neon_dump_rewrite.py`

- [ ] **Étape 1 : donner au compte de service Cloud SQL le droit d'écrire sur le bucket**

```bash
gcloud storage buckets add-iam-policy-binding gs://animetix-build-bucket \
  --member=serviceAccount:p836616987676-xmto7t@gcp-sa-cloud-sql.iam.gserviceaccount.com \
  --role=roles/storage.objectAdmin
```

- [ ] **Étape 2 : 🔑 forcer la prévention d'accès public sur le bucket**

Le dump contient toute la base en clair.

```bash
gcloud storage buckets update gs://animetix-build-bucket --public-access-prevention
```

Attendu : `public_access_prevention: enforced` sur
`gcloud storage buckets describe gs://animetix-build-bucket`.

- [ ] **Étape 3 : lancer l'export d'essai**

```bash
gcloud sql export sql animetix-db \
  gs://animetix-build-bucket/migration/essai-$(date +%Y%m%d).sql \
  --database=animetix
```

Attendu : opération `DONE`, objet présent dans le bucket. Compter quelques
minutes sur une db-f1-micro.

- [ ] **Étape 4 : rapatrier le dump et l'inventorier**

```bash
gcloud storage cp gs://animetix-build-bucket/migration/essai-*.sql /tmp/essai.sql
grep -c "OWNER TO" /tmp/essai.sql
grep -oE "OWNER TO [a-z_\"]+" /tmp/essai.sql | sort | uniq -c
grep -nE "^(CREATE EXTENSION|GRANT|REVOKE|CREATE ROLE|ALTER ROLE)" /tmp/essai.sql | head -40
grep -nE "cloudsql(superuser|admin)" /tmp/essai.sql | head -10
grep -nE "USING (hnsw|ivfflat)" /tmp/essai.sql
grep -nE "^COPY .* FROM stdin" /tmp/essai.sql | wc -l
```

Consigner les résultats : ce sont eux qui définissent le filtre, pas une
supposition. Vérifier en particulier qu'un index **HNSW** existe bien sur
`animetix_vectorrecord` — s'il n'y en a pas, la recherche vectorielle est en
balayage complet et ce n'est pas la migration qui l'a cassée.

- [ ] **Étape 5 : écrire le test du filtre, à partir des motifs réellement observés**

```python
# tests/scripts/test_neon_dump_rewrite.py
from scripts.deploy.gcp.neon_dump_rewrite import rewrite_line, rewrite_dump


def test_strips_owner_to_postgres():
    assert rewrite_line('ALTER TABLE public.foo OWNER TO postgres;\n') is None


def test_strips_cloudsql_grants():
    assert rewrite_line('GRANT ALL ON SCHEMA public TO cloudsqlsuperuser;\n') is None


def test_strips_create_extension_vector():
    # l'extension est posee a la main sur Neon avant restauration
    assert rewrite_line('CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;\n') is None


def test_keeps_table_data():
    line = '1\tanime_thematic\t42\n'
    assert rewrite_line(line) == line


def test_keeps_create_table():
    line = 'CREATE TABLE public.animetix_vectorrecord (\n'
    assert rewrite_line(line) == line


def test_rewrite_dump_reports_what_it_dropped():
    src = [
        'CREATE TABLE public.t (id integer);\n',
        'ALTER TABLE public.t OWNER TO postgres;\n',
    ]
    kept, dropped = rewrite_dump(src)
    assert kept == ['CREATE TABLE public.t (id integer);\n']
    assert dropped == 1
```

- [ ] **Étape 6 : lancer le test, vérifier qu'il échoue**

Run : `pytest tests/scripts/test_neon_dump_rewrite.py -v`
Attendu : ÉCHEC, `ModuleNotFoundError: scripts.deploy.gcp.neon_dump_rewrite`.

- [ ] **Étape 7 : écrire le filtre minimal**

```python
"""Reecrit un dump `gcloud sql export sql` pour qu'il se rejoue sur Neon.

Cloud SQL emet des `OWNER TO postgres` et des droits sur les roles
`cloudsqlsuperuser`/`cloudsqladmin`, qui n'existent pas chez Neon. On les
retire plutot que de les traduire : la restauration se fait sous
`neondb_owner`, qui possede donc tout ce qu'il cree.
"""
from __future__ import annotations

import re
import sys
from typing import Iterable, Optional

_DROP = re.compile(
    r"^\s*(?:"
    r"ALTER\s+\w+.*\s+OWNER\s+TO\s+|"
    r"(?:GRANT|REVOKE)\b.*\b(?:cloudsqlsuperuser|cloudsqladmin|postgres)\b|"
    r"CREATE\s+EXTENSION\b|"
    r"COMMENT\s+ON\s+EXTENSION\b|"
    r"(?:CREATE|ALTER|DROP)\s+ROLE\b"
    r")",
    re.IGNORECASE,
)


def rewrite_line(line: str) -> Optional[str]:
    """None = ligne a retirer ; sinon la ligne telle quelle."""
    return None if _DROP.match(line) else line


def rewrite_dump(lines: Iterable[str]) -> tuple[list[str], int]:
    kept: list[str] = []
    dropped = 0
    for line in lines:
        out = rewrite_line(line)
        if out is None:
            dropped += 1
        else:
            kept.append(out)
    return kept, dropped


def main() -> int:
    kept, dropped = rewrite_dump(sys.stdin)
    sys.stdout.writelines(kept)
    print(f"lignes retirees : {dropped}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

> **Attention aux données.** Le filtre travaille ligne à ligne, or les blocs
> `COPY ... FROM stdin` contiennent des données brutes qui peuvent commencer
> par n'importe quoi. Si l'étape 4 montre des lignes de données susceptibles
> de déclencher `_DROP`, ajouter un état « dans un bloc COPY » qui désactive
> le filtre jusqu'au `\.` de fin, **et un test qui le prouve**.

- [ ] **Étape 8 : lancer le test, vérifier qu'il passe**

Run : `pytest tests/scripts/test_neon_dump_rewrite.py -v`
Attendu : 6 tests PASS.

- [ ] **Étape 9 : appliquer le filtre au vrai dump et contrôler le résultat**

```bash
python scripts/deploy/gcp/neon_dump_rewrite.py < /tmp/essai.sql > /tmp/essai.neon.sql
grep -c "OWNER TO" /tmp/essai.neon.sql          # attendu : 0
grep -cE "cloudsql(superuser|admin)" /tmp/essai.neon.sql   # attendu : 0
grep -cE "^COPY .* FROM stdin" /tmp/essai.neon.sql  # doit egaler l'etape 4
```

Le nombre de blocs `COPY` doit être **identique** avant et après filtrage.
S'il a baissé, le filtre mange des données : arrêter et corriger.

- [ ] **Étape 10 : commit**

```bash
git add scripts/deploy/gcp/neon_dump_rewrite.py tests/scripts/test_neon_dump_rewrite.py
git commit -m "feat(migration): filtre de dump Cloud SQL vers Neon"
```

---

### Tâche 2 : Création du projet Neon — 🔑 BLOQUANTE

Rien en aval ne peut avancer sans elle. À faire par le propriétaire du
compte, ou en fournissant une clé d'API Neon à l'agent.

**Interfaces produites :** `NEON_DIRECT_URL` (point de terminaison direct,
pour les migrations et la restauration) et `NEON_POOLED_URL` (point de
terminaison `-pooler`, pour l'application).

- [ ] **Étape 1 : créer le projet**

Console Neon → nouveau projet, **plan Launch**, région **AWS eu-central-1
(Francfort)**, Postgres 15 ou plus, compute minimum **0,25 CU**, suspension
5 min. Nom suggéré : `animetix-prod`, pour qu'aucune confusion avec le projet
de dev ne soit possible.

- [ ] **Étape 2 : poser l'extension pgvector**

```bash
psql "$NEON_DIRECT_URL" -c "CREATE EXTENSION IF NOT EXISTS vector;"
psql "$NEON_DIRECT_URL" -c "SELECT extversion FROM pg_extension WHERE extname='vector';"
```

Attendu : une version non vide.

- [ ] **Étape 3 : relever les deux URL et vérifier qu'elles ne sont pas celles du dev**

```bash
echo "$NEON_DIRECT_URL" | grep -q "us-east-1" && echo "STOP : c'est le projet de DEV"
echo "$NEON_DIRECT_URL" | grep -q "eu-central-1" && echo "OK : region correcte"
```

---

### Tâche 3 : Restauration d'essai dans une branche et contrôle de parité

Dépend des tâches 1 et 2. Toujours sans effet sur la production.

- [ ] **Étape 1 : créer une branche Neon dédiée à l'essai**

Console Neon → branche `essai-migration` depuis `main`. Relever son URL
directe dans `NEON_BRANCH_URL`.

- [ ] **Étape 2 : restaurer, en s'arrêtant à la première erreur**

```bash
psql "$NEON_BRANCH_URL" -v ON_ERROR_STOP=1 -f /tmp/essai.neon.sql 2>&1 | tee /tmp/restore.log
echo "code de sortie : $?"
```

Attendu : code **0**. Tout code non nul signifie une base partielle : lire
`/tmp/restore.log`, corriger le filtre de la tâche 1, recommencer sur une
branche neuve. **Ne jamais rejouer par-dessus une restauration ratée.**

- [ ] **Étape 3 : contrôler la parité par rapport au dump**

La comparaison se fait **dump contre Neon**, et non Cloud SQL contre Neon :
le mot de passe de production est inaccessible, et c'est de toute façon
l'invariant qui compte.

```bash
psql "$NEON_BRANCH_URL" -c "
  SELECT collection_name, count(*)
  FROM animetix_vectorrecord
  GROUP BY collection_name ORDER BY 2 DESC;"
```

Attendu : la collection CCIP à **16 221** et la CLIP à **9 165**.

```bash
psql "$NEON_BRANCH_URL" -c "SELECT max(name) FROM django_migrations WHERE app='animetix';"
```

Attendu : **0066_suwayomi_catalog**. 0067 existe dans le dépôt mais n'a jamais été appliquée, et l'image servie ne la contient pas.

```bash
psql "$NEON_BRANCH_URL" -c "
  SELECT relname, n_live_tup FROM pg_stat_user_tables
  ORDER BY n_live_tup DESC LIMIT 20;"
```

Comparer aux comptes de lignes des blocs `COPY` du dump. Tout écart non
expliqué arrête la migration.

- [ ] **Étape 4 : vérifier que les index vectoriels ont suivi**

```bash
psql "$NEON_BRANCH_URL" -c "
  SELECT indexname, indexdef FROM pg_indexes
  WHERE tablename='animetix_vectorrecord';"
```

Attendu : les mêmes index qu'au dump, index HNSW compris s'il y en avait un.

---

### Tâche 4 : Répétition générale de l'application contre la branche

Dépend de la tâche 3. Vérifie que Django est d'accord avec la base restaurée
**avant** de toucher à la production.

- [ ] **Étape 1 : Django ne doit avoir aucune migration à appliquer**

```bash
cd backend/api && DATABASE_URL="$NEON_BRANCH_URL" python manage.py migrate --check
```

Attendu : sortie 0, aucune migration en attente. Un échec ici signifie que
le schéma restauré diverge du code : ne pas basculer.

- [ ] **Étape 2 : une recherche vectorielle rend des résultats**

```bash
cd backend/api && DATABASE_URL="$NEON_BRANCH_URL" python manage.py shell -c "
from animetix.models import VectorRecord
print('collections :', VectorRecord.objects.values_list('collection_name', flat=True).distinct().count())
print('total :', VectorRecord.objects.count())
"
```

Attendu : un total non nul, cohérent avec la tâche 3.

- [ ] **Étape 3 : mesurer la latence réelle, plutôt que de la supposer**

```bash
cd backend/api && DATABASE_URL="$NEON_BRANCH_URL" python -c "
import os, time, django
os.environ.setdefault('DJANGO_SETTINGS_MODULE','animetix_project.settings')
django.setup()
from django.db import connection
with connection.cursor() as c:
    c.execute('SELECT 1')            # paie le reveil
    t=time.perf_counter()
    for _ in range(20): c.execute('SELECT 1')
    print('20 aller-retours :', round((time.perf_counter()-t)*1000), 'ms')
"
```

Consigner la valeur. La spec fait l'hypothèse de ~15 ms par requête, soit
~300 ms pour 20. **Si la mesure dépasse largement, la remonter avant de
basculer** : c'est le moment où l'arbitrage coût/latence peut encore être
rejoué.

---

### Tâche 5 : Fenêtre de bascule

Dépend des tâches 3 et 4, toutes vertes. Nuit du lundi, après le job de
05:00. **C'est ici que la production change.**

- [ ] **Étape 1 : geler les écritures**

```bash
for j in sync-catalog dpo-optimization manga-updates maintenance-mlops; do
  gcloud scheduler jobs pause animetix-$j-trigger --location=europe-west1
done
gcloud scheduler jobs list --location=europe-west1 --format="value(name,state)"
```

Attendu : les 7 déclencheurs en `PAUSED`.

- [ ] **Étape 2 : export définitif**

```bash
gcloud sql export sql animetix-db \
  gs://animetix-build-bucket/migration/final-$(date +%Y%m%d).sql --database=animetix
gcloud storage cp gs://animetix-build-bucket/migration/final-*.sql /tmp/final.sql
python scripts/deploy/gcp/neon_dump_rewrite.py < /tmp/final.sql > /tmp/final.neon.sql
```

- [ ] **Étape 3 : restaurer dans la branche principale de Neon**

```bash
psql "$NEON_DIRECT_URL" -c "CREATE EXTENSION IF NOT EXISTS vector;"
psql "$NEON_DIRECT_URL" -v ON_ERROR_STOP=1 -f /tmp/final.neon.sql
```

Attendu : code 0. Rejouer les contrôles de parité de la tâche 3, étape 3,
contre `NEON_DIRECT_URL`.

- [ ] **Étape 4 : ajouter la version 3 du secret, avec l'URL POOLÉE**

L'application passe par le pooler ; seules les migrations utilisent l'URL
directe.

```bash
printf '%s' "$NEON_POOLED_URL" | gcloud secrets versions add DATABASE_URL --data-file=-
gcloud secrets versions list DATABASE_URL --format="value(name,state)"
```

Attendu : la version **3** active, `latest` = 3.

- [ ] **Étape 5 : 🔑 forcer une nouvelle révision du service web**

Le service ne relit le secret qu'au démarrage d'une révision.

```bash
gcloud run services update animetix-web --region=europe-west9 \
  --update-env-vars=DB_CUTOVER=$(date +%s)
```

- [ ] **Étape 6 : vérifier en direct**

```bash
curl.exe -s -L -o /dev/null -w "site  -> %{http_code} en %{time_total}s\n" https://animetix.xyz/
# 2. un point d'API qui lit reellement la base
curl.exe -s -o /dev/null -w "api   -> %{http_code}
" https://animetix.xyz/api/media/?page=1
# 3. la poignee de main WebSocket (les routes WS exigent le slash final)
curl.exe -s -o /dev/null -w "ws    -> %{http_code}
"   -H "Connection: Upgrade" -H "Upgrade: websocket"   -H "Sec-WebSocket-Version: 13" -H "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ=="   https://animetix.xyz/ws/notifications/
```

Attendu : **200** sur la page, **200** sur l'API, **101** sur le WebSocket.
Un 500 sur le WebSocket alors que la page rend 200 signale que la couche
*channels* ou la base est mal cablee — ce n'est pas un faux positif.

Puis vérifier dans les journaux du web qu'aucune erreur
de connexion n'apparaît, et que l'hôte contacté est bien `eu-central-1` :

```bash
gcloud logging read 'resource.labels.service_name="animetix-web" AND severity>=ERROR' \
  --freshness=15m --format="value(timestamp,textPayload)" | head -20
```

Attendu : aucune ligne.

- [ ] **Étape 7 : réactiver les déclencheurs et surveiller la première exécution**

```bash
for j in sync-catalog dpo-optimization manga-updates maintenance-mlops; do
  gcloud scheduler jobs resume animetix-$j-trigger --location=europe-west1
done
gcloud run jobs execute animetix-sync-catalog --region=europe-west9 --wait
```

Attendu : exécution `Completed`. Un job qui échoue ici lit encore l'ancienne
version du secret ou n'atteint pas Neon : diagnostiquer avant d'aller plus
loin.

---

### Tâche 6 : Fenêtre d'observation puis démontage

- [ ] **Étape 1 : pendant 7 jours, Cloud SQL reste allumé et intact**

Aucune suppression. Le retour arrière consiste à désactiver la version 3 du
secret — `latest` retombe alors sur la version 2, qui pointe toujours sur
Cloud SQL — puis à reforcer une révision du web :

```bash
gcloud secrets versions disable 3 --secret=DATABASE_URL
# puis 🔑 : gcloud run services update animetix-web --region=europe-west9 \
#             --update-env-vars=DB_ROLLBACK=$(date +%s)
```

> **Point de non-retour.** Toute écriture arrivée sur Neon après la bascule
> est perdue par ce retour arrière. Passé quelques jours d'usage réel, le
> retour arrière n'est plus une option gratuite : c'est une perte de données
> assumée.

- [ ] **Étape 2 : relever la première facture Neon réelle**

Console Neon → usage. Comparer à l'estimation de ~2 €/mois de la spec.
**Consigner l'écart**, y compris s'il est défavorable : c'est ce chiffre qui
juge la décision, pas l'estimation.

- [ ] **Étape 3 : après 7 jours sans incident, démonter**

```bash
gcloud storage rm gs://animetix-build-bucket/migration/**
gcloud sql instances delete animetix-db
```

> Vérifier une dernière fois qu'une sauvegarde exportée existe hors de
> l'instance avant de la supprimer. Cette base a déjà été perdue une fois.

- [ ] **Étape 4 : mettre les documents et la mémoire à jour**

- `docs/COST_AUDIT.md` : la ligne Cloud SQL devient Neon, avec le coût réel
  mesuré à l'étape 2.
- Mémoire projet : `gcp-fixed-costs-inventory` et `remote-db-schema-sync`
  disent tous deux que la production est sur Cloud SQL et que Neon est
  réservé au développement. Les deux deviennent faux le jour de la bascule.

- [ ] **Étape 5 : commit**

```bash
git add docs/COST_AUDIT.md
git commit -m "docs(cout): la production passe de Cloud SQL a Neon"
```
