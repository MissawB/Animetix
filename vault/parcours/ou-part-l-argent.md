# Où part l'argent

> Ce parcours **n'introduit aucun fait**. Il enchaîne les notes de domaine. Les montants réels et
> l'inventaire des ressources GCP ne sont pas publiables dans un dépôt public : ils vivent dans
> [[ops/couts-gcp]], hors du dépôt.

Il y a deux économies sur ce projet, et elles ne se rencontrent presque jamais : ce que
l'infrastructure coûte en euros, et ce que l'utilisateur dépense en Berrix. La seconde est censée
plafonner la première. Elle ne le fait pas.

## Les coûts fixes

Une base relationnelle, un cache, un stockage : ils tournent que quelqu'un visite le site ou non.
L'inventaire chiffré est dans [[ops/couts-gcp]] ; la structure des services et ce qui est réellement
déployé sont dans [[infra-gcp-deploiement]].

Un point de méthode y est établi et vaut pour tout ce parcours : **le manifeste n'est pas la
mesure**. Une configuration peut être correcte et la facture élevée quand même.

## Le coût variable, et l'histoire qui l'illustre

Le poste dominant est le service GPU. Sa configuration dit qu'il descend à zéro instance au repos —
donc qu'il ne coûte rien quand personne ne l'utilise. Un document d'audit l'a affirmé pendant six
semaines.

Les logs disaient autre chose : le service n'était **jamais laissé au repos**. Trois causes, toutes
documentées dans [[infra-gcp-deploiement]] et [[inference]] :

1. **des sondes de santé réveillaient le GPU** — le point de contrôle est servi par le service GPU
   lui-même, donc chaque sonde démarre une instance et charge deux modèles ;
2. **une surveillance horaire** envoyait une vraie requête de génération, 24 fois par jour ;
3. **un travail nocturne occupait le GPU quatre heures par nuit sans jamais rien produire** — il
   échouait 50 secondes après son démarrage sur un répertoire inexistant, l'exception était avalée,
   et la plateforme relançait trois fois ([[pipeline-de-donnees]]).

Les trois sont corrigées au dépôt. **Aucune n'est déployée** — et ne peut pas l'être tant que la
facturation n'est pas rétablie.

## L'autre monnaie : les Berrix

Les fonctionnalités qui appellent un modèle coûtent des Bx. Le barème est une table de constantes,
pas une estimation, et le prix d'une fonctionnalité se lit **dans cette table** — jamais dans le
commentaire du site de débit, qui a déjà été périmé deux fois. Détail dans [[economie-bx]], prix par
mode dans [[jeux]], sites de débit des laboratoires dans [[ghost-labs]].

Deux contrats de facturation coexistent, et la différence se paie quand l'infrastructure tombe :
débiter **avant** le travail facture les pannes, débiter **après** le succès ne les facture pas.
Les deux existent dans le dépôt, l'un d'eux est testé.

## Le trou

Le plafonnement par les Berrix est ce qui empêche un utilisateur de consommer du GPU sans limite.
Or **deux endpoints créditent de la monnaie sans cooldown ni limitation propre** — l'un rend 1000 Bx
par requête, l'autre 41. Les seules bornes sont des limitations de débit génériques qui n'ont jamais
été conçues comme une limite économique.

Autrement dit : le frein au coût variable est contournable par n'importe quel compte enregistré. Le
détail chiffré est dans [[economie-bx]], et l'entrée d'action correspondante est en tête du
[TODO](../../TODO.md), à traiter **avant** la remise en ligne — puisque aujourd'hui c'est la
coupure de facturation, et rien d'autre, qui empêche l'exploitation.

## Ce qui ne coûte rien

Il vaut la peine de le dire, parce que la lecture qui précède donne une impression fausse. La
majorité des modes de jeu ne fait aucun appel de modèle : ce sont des comparaisons d'attributs sur
le catalogue, jouables sans compte et sans Bx ([[jeux]]). Le cœur ludique du projet est gratuit à
servir.

## Pour agir

L'ordre des opérations est imposé et documenté : rouvrir le compte de facturation, **sauvegarder
immédiatement** la base, vérifier, et seulement ensuite reprendre le reste. Le
[runbook](../../docs/RUNBOOK_BILLING_RESTORE.md) le détaille, [[par-quoi-reprendre]] le replace
dans l'ordre général.
