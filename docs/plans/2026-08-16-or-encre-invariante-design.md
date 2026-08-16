# `or` : l'encre invariante qui manquait à la palette — design

_2026-08-16 — branche `worktree-tailwind-arbitrary-hex-debt`_

Objet : l'item TODO « 314 classes Tailwind arbitraires `-[#hex]` sur 121
fichiers ». Ce document dit pourquoi ces 314 sites n'ont jamais été convertis,
pourquoi ce n'est pas 314 décisions de contraste, et ce qu'on fait.

---

## 1. Périmètre

**Dans le périmètre.** Les 314 classes Tailwind arbitraires portant l'une des
sept encres de l'édition de nuit, dans `frontend/src/**/*.tsx`.

**Hors périmètre, explicitement.**

- Les autres classes arbitraires (178 au 2026-08-16, toutes couleurs
  confondues). Elles sont désormais tenues par `arbitraryHex.guard`, qui ne
  connaît aucune valeur mais la forme `-[#hex]`.
- `MigrationDialog.tsx:177` — le **seul** `text-[#FDB913]` du dépôt. Mesuré à
  **9,85:1** dans `Modal`, déclarée `data-bs-theme="dark"` ; le tokeniser le
  ferait tomber à **2,49**. Le laisser est la décision, elle est déjà prise et
  déjà écrite dans `TODO.md`.
- La suppression des encres invariantes `shu` / `kon` posées en fond ou en
  lueur : elles sont légitimes et le resteront.

---

## 2. État des lieux vérifié

Mesures faites sur le dépôt le 2026-08-16, qui conditionnent tout le reste.

**La répartition des 314 dément la difficulté annoncée.**

| encre | occurrences |
| --- | --- |
| `#FDB913` (or) | **243** |
| `#E8442B` (shu) | 40 |
| `#0B0C10` (encre) | 23 |
| `#F4F1E8` (papier) | 4 |
| `#0F1016` (panneau) | 3 |
| `#8F94A5` (graphite) | 1 |

**Et la répartition par utilitaire encore davantage.** `bg` 196, dégradés
(`from` 34, `via` 17, `to` 14) 65, `hover:bg` 21, `accent` 10 — soit environ
**90 % de SURFACES**. Le `text-` n'apparaît **qu'une fois** dans tout le lot.

L'item mettait en garde : « l'or mesure 1,40:1 sur papier ». C'est vrai de l'or
**en texte**, et ce cas existe exactement une fois — celui qui est déjà exclu
au §1. La difficulté réelle n'est pas là.

**La palette a deux familles, et la config le dit déjà.**
`tailwind.config.js` distingue :

- les **tokens thématisés** (`warning-ink`, `accent-ink`, `info-ink`,
  `on-accent`, `surface-*`) — `rgb(var(--color-X) / <alpha-value>)`, valeur
  différente par édition, **pour le TEXTE** ;
- les **encres invariantes** (`shu: '#E8442B'`, `shu-bright`, `kon: '#5D7FD3'`)
  — hex brut, identique dans les deux éditions, et le commentaire du fichier
  précise « pour les **FONDS**, à associer à un texte ink ».

La raison y est écrite : « un seul rouge ne peut pas atteindre 4,5:1 à la fois
en TEXTE sur fond sombre et en FOND sous texte crème ».

**L'or manque à la seconde famille.** Il n'existe que comme valeur _nuit_ de
`--color-warning-ink`. C'est pour cela que 243 fonds sont restés littéraux
pendant que `text-warning-ink` compte déjà **460** usages : le cas texte avait
un nom, le cas fond n'en avait pas.

**Le pattern est établi, pas hypothétique** : `bg-shu` 254 usages,
`border-shu` 140, `bg-kon` 23. Et il supporte l'alpha —
`bg-shu/10` (42 usages) compile en `oklab(62.239% .174262 .107169/.1)`,
vérifié dans le CSS bâti.

**`brand-accent` existe et n'est pas la réponse.** `--color-accent` vaut
`253 185 19` (#FDB913) et n'est **pas** redéfini dans le bloc sombre : le token
est donc bien or dans les deux éditions. Mais il compte **zéro** usage en
`.tsx`, et surtout `.theme-naruto` le repasse à **noir** (`index.css:80`).
Convertir 243 fonds à travers lui rendrait ces surfaces noires pour qui active
ce préréglage — exactement la neutralité de rendu qu'on cherche à garantir.
`shu` et `kon` y échappent parce qu'ils sont du hex brut dans la config, hors
d'atteinte des préréglages.

---

## 3. Décision

**L'or devient une encre INVARIANTE, `or: '#FDB913'`**, déclarée dans
`tailwind.config.js` à côté de `shu` et `kon`, avec le même commentaire de
règle : `or` pour les **fonds**, `warning-ink` pour le **texte**.

_Arbitrage humain du 2026-08-16._ L'alternative — tokeniser vers
`bg-warning-ink`, donc ambre imprimé `#7A5300` en édition claire — a été
écartée : elle change le rendu de 243 sites, casse les appariements du type
`bg-[#FDB913] text-on-accent` (`SidebarDrawer.tsx:167`) en encre sombre sur
fond sombre, et inverse la règle que la config énonce elle-même.

---

## 4. Les trois lots

| lot | volume | geste | rendu |
| --- | --- | --- | --- |
| **A** — `#FDB913` en surface | 242 | `-[#FDB913]` → `-or` | **inchangé**, même hex |
| **B** — `#E8442B` | 40 | `-[#E8442B]` → `-shu` | **inchangé**, token existant |
| **C** — le reste | 31 | décision par site, sur mesure | peut changer |
| _(exclu)_ — `MigrationDialog:177` | 1 | aucun, §1 | — |

242 + 40 + 31 + 1 = 314. Le lot A vaut **242** et non 243 : la 243ᵉ occurrence
de `#FDB913` est l'unique `text-`, exclue au §1.

**A et B ne peuvent pas régresser le contraste** : un renommage vers un nom lié
au même hex produit le même octet de CSS. C'est ce qui fait tomber la charge de
mesure de 314 sites à **31**.

Le lot **C** (`#0B0C10` 23, `#F4F1E8` 4, `#0F1016` 3, `#8F94A5` 1) est le seul
qui relève du critère établi le 2026-08-09 : **ce n'est pas le rôle du texte
qui tranche, c'est la surface qui le porte**. Chaque site s'y mesure sur son
conteneur réel, dans les deux éditions, avant conversion.

---

## 5. Vérification

- **Le CSS bâti, pas seulement les tests.** `vitest` ne compile pas Tailwind :
  une classe morte y passerait inaperçue. Chaque nouvel utilitaire (`bg-or`,
  `from-or`, `via-or`, `to-or`, `hover:bg-or`, `accent-or`, et les suffixes
  alpha) doit être constaté dans `dist/assets/*.css`.
- **Neutralité des lots A et B, prouvée et non affirmée.** Bâtir avant et
  après, et comparer les déclarations concernées : les couleurs émises doivent
  être identiques. Un `diff` de CSS bâti est la seule preuve qui vaut ici.
- `arbitraryHex.guard` : baisser les comptes figés, jamais les monter. Le test
  « entrée périmée » échoue si un fichier est nettoyé sans que son chiffre
  descende, donc le garde suit la conversion pas à pas.
- Les gardes voisins (`nightInks`, `darkSurfaces`, `darkSurfaces.accentClash`)
  et la suite unité complète restent verts.

---

## 6. Ce que ce document ne prétend pas

- **Le lot C n'est pas conçu ici.** 31 sites, chacun dépendant de son
  conteneur ; les concevoir à l'avance sans les avoir mesurés reproduirait
  l'erreur que le 2026-08-09 a corrigée — désigner des sites comme fautifs sans
  regarder leur fond.
- **Aucune promesse sur les 178 classes arbitraires hors encres de nuit.**
  Elles sont gelées, pas converties.
- L'or reste sensible aux **préréglages de thème** uniquement s'il passe par
  `brand-accent`, ce que ce design refuse. `or` en hex brut est insensible aux
  préréglages — c'est voulu, et c'est le prix : un préréglage ne pourra plus
  redéfinir l'or de marque. Aucun ne le fait aujourd'hui hors `.theme-naruto`,
  qui ne compte aucun usage `brand-accent` à repeindre.

---

## 7. Définition de fini

1. `or` déclaré dans `tailwind.config.js`, commenté avec la règle fond/texte ;
2. lots A et B convertis, **neutralité prouvée par un diff du CSS bâti** ;
3. comptes de `arbitraryHex.guard` abaissés en conséquence ;
4. lot C traité site par site, chaque conversion accompagnée de sa mesure, ou
   explicitement laissée en l'état avec sa raison ;
5. `TODO.md` mis à jour avec ce qui reste.

Corollaire honnête : le lot C **a le droit de conclure que rien ne se
convertit**. Un littéral posé sur une surface déclarée sombre, correct dans les
deux éditions, n'est pas une dette — c'est le cas `MigrationDialog` déjà tranché.
