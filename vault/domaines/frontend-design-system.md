---
domaine: frontend-design-system
statut: vivant
maj: 2026-08-13
---

# Frontend & design system

## En une phrase

Une application React sous Tailwind v4 dont les couleurs passent par des variables CSS écrites en
triplets, et dont les pièges viennent presque tous de la distance entre la classe qu'on écrit et le
pixel qui s'affiche.

## Pourquoi c'est comme ça

**Les couleurs sont des triplets, pas des couleurs.** `frontend/src/index.css` déclare
`--color-primary: 37 99 235;` ([`:7`](../../frontend/src/index.css)) — trois nombres séparés par
des **espaces**, pas une valeur `rgb()`. C'est la forme qu'exige la substitution `<alpha-value>` de
Tailwind : elle permet à `bg-primary/50` de composer l'opacité en injectant l'alpha dans le
triplet. Un triplet écrit avec des virgules, ou converti en `rgb(var(--x))`, casse silencieusement
toutes les utilitaires d'opacité.

**Aucun alias de chemin.** Ni `paths` dans `tsconfig.json`, ni `resolve.alias` dans
`vite.config.ts` : tous les imports internes sont relatifs. C'est ce qui rend le scanner de la
carte générée simple et fiable (voir [[index]] et [[frontend-src]]).

**Une liste blanche de classes existe, et elle est nécessaire.**
[`frontend/tailwind.config.js:10`](../../frontend/tailwind.config.js) déclare un `safelist`
contenant des dégradés (`from-blue-600`, `to-indigo-900`, `from-rose-500`…). Le commentaire
juste au-dessus dit pourquoi ([`:9`](../../frontend/tailwind.config.js)) : « *sans ce safelist, les
cards perdent leur fond dégradé et s'affichent vides* ». La cause est que ces classes viennent de
l'**API**, pas du code source — le scanner de Tailwind ne les voit donc jamais et les élague.

## Où ça vit

- [`frontend/src/index.css`](../../frontend/src/index.css) — les jetons de couleur, en triplets.
- [`frontend/tailwind.config.js`](../../frontend/tailwind.config.js) — la liste blanche et la
  configuration.
- [`frontend/package.json:95`](../../frontend/package.json) — `"tailwindcss": "^4.0.0"`, ce qui
  détermine plusieurs des pièges ci-dessous.
- [`frontend/src/features/`](../../frontend/src/features/) — le code par domaine fonctionnel ;
  [`frontend/src/pages/`](../../frontend/src/pages/) — les pages ;
  [`frontend/src/components/`](../../frontend/src/components/) — le partagé.

Cartes : [[frontend-src]], [[frontend-src-components-ui]], [[frontend-src-components-shared]].

## Ce qui marche vraiment

### Tailwind v4 compile les opacités en `oklab()`

C'est le piège le plus coûteux du domaine, parce qu'il invalide une méthode de vérification
entière. Sous Tailwind v4, les utilitaires d'opacité ne produisent pas du `rgba()` mais du
`oklab()`. Toute vérification de contraste qui lit la couleur calculée d'un élément et la parse
par expression régulière **perd silencieusement les couches** : elle croit lire une couleur unie
là où il y a une composition.

Conséquence méthodologique : **un `grep` n'est pas un audit de contraste**. La seule mesure valable
compose les couches sur un canvas et lit le pixel obtenu.

### Les jetons ont déjà été cassés une fois, et le symptôme était nul

L'histoire vaut d'être connue parce qu'elle se reproduira. Convertir une couleur en
`rgb(var(--x))` casse **sans aucun symptôme visible** trois choses à la fois : le suffixe d'alpha
concaténé (`bg-primary/50`), les attributs SVG (`fill`, `stroke`), et tout ce qui lit la variable
en JavaScript — Plotly, Recharts, un canvas, framer-motion. Rien ne lève, rien ne s'affiche en
rouge : les couleurs deviennent simplement fausses ou transparentes.

L'état actuel est correct : les triplets d'`index.css` sont séparés par des espaces
([`:7-12`](../../frontend/src/index.css)). **Tout nouveau jeton doit suivre la même forme.**

### Un import dynamique de module CommonJS double l'enveloppe `.default`

`React.lazy(() => import('react-plotly.js'))` a fait planter toutes les pages Plotly : Vite
enveloppe deux fois le `.default` d'un module CommonJS importé dynamiquement. Il faut déballer le
`.default` imbriqué. Le point qui compte pour la méthode : **vitest ne le voit pas** — le bug
n'existe qu'au chargement réel dans le navigateur. Une suite verte ne dit rien ici.

### Le cache client survit à la session

Le cache de React Query est persisté 24 h en IndexedDB. Au remontage, il restaure `dataUpdateCount`
— donc `isFetched` est **vrai au premier rendu**, avec des données de la veille. Un composant qui
distingue « chargé » de « pas encore chargé » par `isFetched` se trompe. La bonne mesure est
`dataUpdatedAt` comparé à l'instant du montage, et toute écriture doit invalider explicitement.

### Les avertissements `exhaustive-deps` ne sont pas mécaniques

Retirer une dépendance signalée par la règle React peut masquer un vrai bug. Faire tourner les
tests du composant avant d'appliquer.

**Non vérifié :** je n'ai pas exécuté le frontend ni relu les deux plans de refonte visuelle
(`hex-hors-tailwind`, `surfaces-sombres`) en entier pour cette note. Ce qui précède décrit des
pièges établis et vérifiables dans le dépôt, pas un état visuel constaté.

## Pièges

**Un jeton de couleur s'écrit en triplet séparé par des espaces.** `37 99 235`, jamais
`rgb(37, 99, 235)` ni `37, 99, 235`.

**`bg-surface-card` l'emporte sur un `bg-*` personnalisé** sur les composants `Card` et `Button`.
Une page sombre a besoin d'un conteneur `data-bs-theme="dark"`, ou d'un `!bg-*`.

**Une classe Tailwind fournie par l'API sera élaguée** si elle n'est pas dans le `safelist`. Le
symptôme est un élément qui s'affiche sans style, pas une erreur.

**Ne pas parser une couleur calculée pour juger un contraste.** Voir `oklab()` ci-dessus.

**Le hook `pre-commit` boucle sur les fins de ligne.** Le message « files were modified by this
hook » est déterministe sur le frontend ; committer avec `git -c core.autocrlf=false commit` — le
hook passe, et ce n'est pas un contournement (`--no-verify` en serait un).

**Pas de police manuscrite dans l'interface.** Décision prise et tenue : accentuer par la couleur
et la graisse dans Montserrat/Inter.

## Voir aussi

- [Design : sortir les hexadécimaux de Tailwind](../../docs/plans/2026-08-08-hex-hors-tailwind-design.md)
  et son [plan](../../docs/plans/2026-08-08-hex-hors-tailwind-plan.md).
- [Design : surfaces sombres](../../docs/plans/2026-08-09-surfaces-sombres-design.md) et son
  [plan](../../docs/plans/2026-08-09-surfaces-sombres-plan.md).
- Internationalisation du frontend :
  [spec](../../docs/plans/2026-07-06-frontend-i18n-design.md) et
  [plan](../../docs/plans/2026-07-06-frontend-i18n-plan.md).
- Découpage des composants trop gros :
  [design](../../docs/specs/2026-07-06-refactor-god-components-design.md) et
  [plan](../../docs/plans/2026-07-06-refactor-god-components-plan.md).
- [`frontend/README.md`](../../frontend/README.md) — la porte d'entrée du SPA : scripts npm,
  structure, conventions locales.
- [[tests-qualite]] — pourquoi une suite verte ne couvre pas le chargement réel.
- [[explore-recommandations]] et [[jeux]] — les surfaces qui consomment ce système.
