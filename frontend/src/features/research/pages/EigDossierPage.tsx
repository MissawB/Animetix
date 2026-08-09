import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, ArrowUpRight } from 'lucide-react';
import { ClaimLedger } from '../components/ClaimLedger';
import { DiscordanceBars } from '../components/DiscordanceBars';
import { CeilingTable, ResultsTable } from '../components/DossierTables';
import {
  DOSSIER_CONTROL_COMPARISONS,
  DOSSIER_GAMES_PER_CELL,
  DOSSIER_ROWS,
  dossierCeilings,
  dossierClaims,
  dossierCriteria,
  dossierDiscordances,
  dossierLimits,
  dossierMethods,
  dossierResults,
  dossierTerms,
} from '../data/eigDossier';

/** Micro-titre de section : le même repère typographique que le registre. */
const SectionLabel: React.FC<{ id: string; children: React.ReactNode }> = ({ id, children }) => (
  <h2
    id={id}
    className="font-mono text-[11px] uppercase tracking-[0.18em] text-[#6B7280] dark:text-[#767C8C]"
  >
    {children}
  </h2>
);

const Lede: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <p className="mt-4 max-w-2xl text-sm leading-relaxed text-[#6B7280] dark:text-[#767C8C]">
    {children}
  </p>
);

/**
 * Dossier EIG — la page longue derrière l'entrée BED-LLM du registre.
 *
 * Elle doit se lire SANS contexte : ni connaître le jeu, ni avoir ouvert le
 * dépôt. Tout ce qui est nécessaire pour juger les chiffres — la règle du jeu,
 * les deux critères en concurrence, le vocabulaire statistique, les tableaux
 * complets — est sur la page. Renvoyer à un fichier du dépôt pour la moitié de
 * l'argument reviendrait à demander de croire l'autre moitié.
 *
 * Elle est bâtie autour des affirmations RÉFUTÉES plutôt qu'autour des
 * résultats : c'est la seule structure qui rende le chiffre final vérifiable.
 */
const EigDossierPage: React.FC = () => {
  const refutedCount = dossierClaims.filter((claim) => claim.verdict === 'refuted').length;

  return (
    <div className="min-h-screen bg-surface-bg pb-24 pt-28 text-surface-text transition-colors duration-500">
      <div className="mx-auto max-w-5xl px-6 md:px-10">
        <Link
          to="/research/papers/"
          className="group inline-flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-[0.16em] text-[#6B7280] transition-colors hover:text-accent-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-shu dark:text-[#767C8C]"
        >
          <ArrowLeft
            className="h-3 w-3 transition-transform group-hover:-translate-x-0.5"
            aria-hidden
          />
          Registre des papiers
        </Link>

        {/* ── Entête : la thèse tient lieu de hero ───────────────────────── */}
        <header className="animate-register-rise mt-8">
          <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-[#6B7280] dark:text-[#767C8C]">
            Dossier · BED-LLM · arXiv:2508.21184
          </p>
          <h1 className="manga-font mt-3 text-4xl font-black uppercase italic leading-[0.95] tracking-tighter md:text-6xl">
            Ce qu&apos;on a cru
            <br />
            <span className="text-accent-ink">avant de mesurer</span>
          </h1>
          <p className="mt-6 max-w-2xl text-lg leading-relaxed">
            Trois affirmations ont été publiées sur la façon dont Akinetix choisit ses questions.
            Toutes trois venaient d&apos;ici, et toutes trois étaient{' '}
            <span className="font-semibold text-accent-ink">fausses</span>. Voici ce qui les a
            renversées, et ce qui a tenu.
          </p>

          <dl className="mt-8 flex flex-wrap gap-x-10 gap-y-3 border-t border-surface-text/10 pt-5 font-mono text-[11px] uppercase tracking-[0.14em] text-[#6B7280] dark:text-[#767C8C]">
            <div className="flex items-baseline gap-2">
              <dt>Parties par cellule</dt>
              <dd className="tabular-nums text-surface-text">{DOSSIER_GAMES_PER_CELL}</dd>
            </div>
            <div className="flex items-baseline gap-2">
              <dt>Cellules mesurées</dt>
              <dd className="tabular-nums text-surface-text">{DOSSIER_ROWS}</dd>
            </div>
            <div className="flex items-baseline gap-2">
              <dt>Comparaisons témoins</dt>
              <dd className="tabular-nums text-surface-text">{DOSSIER_CONTROL_COMPARISONS}</dd>
            </div>
            <div className="flex items-baseline gap-2">
              <dt>Affirmations réfutées</dt>
              <dd className="tabular-nums text-accent-ink">{refutedCount}</dd>
            </div>
          </dl>
        </header>

        {/* ── Le jeu, pour qui arrive sans rien savoir ───────────────────── */}
        <section className="mt-16" aria-labelledby="game-heading">
          <SectionLabel id="game-heading">De quoi on parle</SectionLabel>
          <p className="mt-4 max-w-2xl text-base leading-relaxed">
            Akinetix est un jeu de devinette. Le joueur pense à une œuvre — un anime, un manga, un
            film, un jeu — et le moteur pose des questions fermées pour la retrouver :{' '}
            <em>est-ce une œuvre d&apos;action ?</em>, <em>est-ce sorti dans les années 2010 ?</em>{' '}
            Chaque réponse redistribue une probabilité sur les candidats restants. Le moteur dispose
            de 25 questions et peut proposer un titre jusqu&apos;à trois fois.
          </p>
          <Lede>
            Toute la difficulté tient dans une décision répétée 25 fois : parmi les centaines
            d&apos;attributs disponibles — genres, tags, studios, décennies — lequel demander ? Une
            question à laquelle presque tout le monde répond pareil ne coûte rien à personne et
            n&apos;apprend rien. C&apos;est ce choix-là que le papier BED-LLM propose de faire par
            le gain d&apos;information attendu, et c&apos;est ce changement que ce dossier mesure.
          </Lede>
        </section>

        {/* ── Les deux critères, avec leurs formules ─────────────────────── */}
        <section className="mt-16" aria-labelledby="criteria-heading">
          <SectionLabel id="criteria-heading">Les deux façons de choisir la question</SectionLabel>
          <Lede>
            L&apos;ancien moteur et le nouveau se distinguent sur deux points, et c&apos;est de ne
            pas les avoir séparés que vient toute l&apos;erreur de ce dossier : ils n&apos;ont pas
            le même critère, et ils ne regardent pas le même nombre d&apos;attributs.
          </Lede>
          <dl className="mt-8">
            {dossierCriteria.map((criterion) => (
              <div
                key={criterion.id}
                className="grid gap-x-10 border-t border-surface-text/10 py-6 lg:grid-cols-[14rem_1fr]"
              >
                <dt className="mb-2 lg:mb-0">
                  <p className="font-semibold leading-snug">{criterion.name}</p>
                  <p className="mt-1 font-mono text-[13px] tabular-nums text-accent-ink">
                    {criterion.formula}
                  </p>
                </dt>
                <dd className="max-w-2xl">
                  <p className="text-sm leading-relaxed text-[#6B7280] dark:text-[#767C8C]">
                    {criterion.detail}
                  </p>
                  <p className="mt-2 font-mono text-[11px] uppercase tracking-[0.14em] text-[#6B7280] dark:text-[#767C8C]">
                    examine : {criterion.scope}
                  </p>
                </dd>
              </div>
            ))}
          </dl>
          <p className="mt-6 max-w-2xl border-l-2 border-shu pl-3.5 text-sm leading-relaxed">
            La deuxième ligne de chaque bloc est celle qui compte. L&apos;ancien code
            s&apos;arrêtait aux <strong className="font-semibold">200 premiers attributs</strong> de
            sa liste — une limite d&apos;implémentation, sans rapport avec le critère. Sur un
            catalogue qui en compte 2672, il en ignorait 93 %. Comparer les deux moteurs,
            c&apos;était donc comparer deux choses à la fois.
          </p>
        </section>

        {/* ── Le registre des affirmations ───────────────────────────────── */}
        <section className="mt-20" aria-labelledby="claims-heading">
          <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
            <SectionLabel id="claims-heading">Ce qui a été affirmé, et ce qui a tenu</SectionLabel>
            <p className="font-mono text-[11px] text-[#6B7280] dark:text-[#767C8C]">
              les lignes barrées restent lisibles
            </p>
          </div>
          <Lede>
            Une affirmation réfutée est rayée, pas retirée. L&apos;effacer laisserait croire
            qu&apos;elle n&apos;a jamais été faite, alors que c&apos;est justement l&apos;écart
            entre ce qu&apos;on a publié et ce qui était vrai qui dit quelque chose de la méthode.
          </Lede>
          <div className="mt-8">
            <ClaimLedger claims={dossierClaims} />
          </div>
        </section>

        {/* ── Le vocabulaire, juste avant d'en avoir besoin ──────────────── */}
        <section className="mt-20" aria-labelledby="terms-heading">
          <SectionLabel id="terms-heading">Comment lire les chiffres qui suivent</SectionLabel>
          <dl className="mt-6 grid gap-x-10 gap-y-5 md:grid-cols-2">
            {dossierTerms.map((term) => (
              <div key={term.id}>
                <dt className="font-mono text-[11px] uppercase tracking-[0.16em] text-accent-ink">
                  {term.term}
                </dt>
                <dd className="mt-1.5 text-sm leading-relaxed text-[#6B7280] dark:text-[#767C8C]">
                  {term.definition}
                </dd>
              </div>
            ))}
          </dl>
        </section>

        {/* ── L'élément signature : les paires discordantes ──────────────── */}
        <section className="mt-20" aria-labelledby="discordance-heading">
          <SectionLabel id="discordance-heading">
            Les seules parties qui portent de l&apos;information
          </SectionLabel>
          <Lede>
            Comparer deux moteurs par leurs taux de réussite noie l&apos;écart dans les parties que
            les deux gagnent. On ne regarde donc que les paires discordantes, en effectif brut, de
            part et d&apos;autre d&apos;un axe — ce qui compte est le sens dans lequel elles
            tombent.
          </Lede>
          {/* Les deux encres de la page valent partout la même chose : à gauche
              ce qui a été remplacé ou réfuté, à droite ce qui a tenu. Sans cette
              règle, deux rouges voudraient dire deux choses. */}
          <p className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-2 font-mono text-[11px] uppercase tracking-[0.16em] text-[#6B7280] dark:text-[#767C8C]">
            <span className="flex items-center gap-2">
              <span className="h-2.5 w-4 shrink-0 bg-shu" aria-hidden />à gauche, ce qui a été
              remplacé
            </span>
            <span className="flex items-center gap-2">
              <span className="h-2.5 w-4 shrink-0 bg-kon" aria-hidden />à droite, ce qui a tenu
            </span>
          </p>
          <div className="mt-8">
            <DiscordanceBars items={dossierDiscordances} />
          </div>
          <p className="mt-6 max-w-2xl border-l-2 border-surface-text/20 pl-3.5 text-sm leading-relaxed">
            La comparaison à l&apos;axe nu — équilibre du partage contre gain d&apos;information —
            est le résultat principal de ce dossier. À pool égal, les deux critères gagnent et
            perdent exactement les mêmes parties.
          </p>
        </section>

        {/* ── Le tableau complet ─────────────────────────────────────────── */}
        <section className="mt-20" aria-labelledby="results-heading">
          <SectionLabel id="results-heading">
            Les quatre catalogues, du plus pauvre au plus riche
          </SectionLabel>
          <Lede>
            Un joueur véridique, {DOSSIER_GAMES_PER_CELL} parties par ligne, les mêmes cibles pour
            les trois moteurs. Les catalogues sont rangés par taille de pool d&apos;attributs :
            l&apos;écart apparaît exactement quand le pool dépasse la limite de 200, et grandit avec
            la part que cette limite masquait.
          </Lede>
          <div className="mt-8">
            <ResultsTable rows={dossierResults} />
          </div>
          <p className="mt-6 max-w-2xl border-l-2 border-shu pl-3.5 text-sm leading-relaxed">
            Sur <strong className="font-semibold">Game</strong>, dont les 37 attributs tiennent sous
            la limite, les trois moteurs rendent le même chiffre à la décimale : là où la troncature
            n&apos;opère pas, le critère ne change rien. Sur{' '}
            <strong className="font-semibold">Movie</strong>, où elle masquait 93 % du pool, elle
            coûte 25 points de réussite et 7,7 questions. Entre les deux, la colonne « pool entier »
            et la colonne « gain d&apos;information » ne se distinguent jamais.
          </p>
        </section>

        {/* ── Le plafond, qui ne doit rien à l'algorithme ────────────────── */}
        <section className="mt-20" aria-labelledby="ceiling-heading">
          <SectionLabel id="ceiling-heading">Ce qu&apos;aucun moteur ne peut dépasser</SectionLabel>
          <Lede>
            Des œuvres décrites par exactement les mêmes attributs sont indiscernables : aucune
            suite de questions ne les sépare. Face à un groupe de dix œuvres identiques, le moteur
            en nomme une et a une chance sur dix. Le taux de réussite est donc borné par la part
            d&apos;œuvres ayant une description unique — ce n&apos;est pas une estimation,
            c&apos;est une propriété du catalogue.
          </Lede>
          <div className="mt-8">
            <CeilingTable rows={dossierCeilings} />
          </div>
          <p className="mt-6 max-w-2xl border-l-2 border-shu pl-3.5 text-sm leading-relaxed">
            Le catalogue de jeux vidéo ne décrit ses entrées que par deux ou trois attributs :
            quatorze jeux y partagent la même description exacte. Son plafond est de 47,6 %, et le
            moteur y mesurait 47,0 % contre un joueur qui ne se trompe jamais — il était déjà à la
            borne. Aucun travail sur le choix des questions n&apos;y aurait rien changé ; c&apos;est
            un problème de données.
          </p>
        </section>

        {/* ── La règle d'arrêt : ce qui restait à corriger ───────────────── */}
        <section className="mt-20" aria-labelledby="stopping-heading">
          <SectionLabel id="stopping-heading">
            Une fois le choix des questions écarté, ce qui restait
          </SectionLabel>
          <Lede>
            Puisque le critère n&apos;était pas le facteur limitant, les défaites venaient
            d&apos;ailleurs. Décomposées, elles se répartissaient en deux modes — un nom faux
            prononcé trop tôt, ou un budget de questions épuisé — qui relèvent tous deux de la règle
            d&apos;arrêt.
          </Lede>
          <dl className="mt-8">
            <div className="grid gap-x-10 border-t border-surface-text/10 py-6 lg:grid-cols-[14rem_1fr]">
              <dt className="mb-2 font-semibold lg:mb-0">Une erreur ne finit plus la partie</dt>
              <dd className="max-w-2xl text-sm leading-relaxed text-[#6B7280] dark:text-[#767C8C]">
                Le moteur proposait un titre dès qu&apos;il dépassait 80 % de confiance, et se
                trompait dans 8 à 10 % des parties — en gardant vingt questions inutilisées. Refuser
                un titre l&apos;écarte désormais des candidats et relance le questionnement.
                Réussite{' '}
                <strong className="font-semibold text-surface-text">87,0 % → 93,7 %</strong> en
                difficulté normale,{' '}
                <strong className="font-semibold text-surface-text">73,3 % → 80,0 %</strong> au
                maximum, sans perdre une seule partie que l&apos;ancien comportement gagnait. Le
                mode « nom faux » disparaît entièrement.
              </dd>
            </div>
            <div className="grid gap-x-10 border-t border-surface-text/10 py-6 lg:grid-cols-[14rem_1fr]">
              <dt className="mb-2 font-semibold lg:mb-0">Le seuil datait d&apos;avant</dt>
              <dd className="max-w-2xl text-sm leading-relaxed text-[#6B7280] dark:text-[#767C8C]">
                Ce seuil de 80 % avait été choisi quand une erreur coûtait la partie entière ; elle
                ne coûte plus qu&apos;une proposition sur trois. Abaissé à{' '}
                <strong className="font-semibold text-surface-text">60 %</strong>, le moteur devine{' '}
                <strong className="font-semibold text-surface-text">
                  0,7 à 0,8 question plus tôt
                </strong>{' '}
                sur les douze cellules testées, sans exception, à taux de réussite inchangé. Le
                plancher de cinq questions avant toute proposition, lui, s&apos;est révélé sans
                effet : le descendre à trois ne déplace rien.
              </dd>
            </div>
          </dl>
        </section>

        {/* ── Méthode ────────────────────────────────────────────────────── */}
        <section className="mt-20" aria-labelledby="method-heading">
          <SectionLabel id="method-heading">Comment la mesure est faite</SectionLabel>
          <dl className="mt-8">
            {dossierMethods.map((method) => (
              <div
                key={method.id}
                className="grid gap-x-10 border-t border-surface-text/10 py-6 lg:grid-cols-[9rem_1fr]"
              >
                <dt className="mb-2 font-mono text-[11px] uppercase tracking-[0.16em] text-accent-ink lg:mb-0">
                  {method.label}
                </dt>
                <dd className="max-w-2xl text-sm leading-relaxed text-[#6B7280] dark:text-[#767C8C]">
                  {method.detail}
                </dd>
              </div>
            ))}
          </dl>
        </section>

        {/* ── Réserves ───────────────────────────────────────────────────── */}
        <section className="mt-20" aria-labelledby="limits-heading">
          <SectionLabel id="limits-heading">Ce que cette mesure ne dit pas</SectionLabel>
          <Lede>
            Ces quatre réserves ne sont pas des précautions de style : trois d&apos;entre elles sont
            hors de portée de la simulation, quelle que soit sa taille.
          </Lede>
          <ul className="mt-8 space-y-5">
            {dossierLimits.map((limit) => (
              <li
                key={limit.id}
                className="max-w-2xl border-l-2 border-surface-text/20 pl-3.5 text-sm leading-relaxed text-[#6B7280] dark:text-[#767C8C]"
              >
                {limit.text}
              </li>
            ))}
          </ul>
        </section>

        {/* ── Colophon ───────────────────────────────────────────────────── */}
        <section className="mt-20 border-t border-surface-text/10 pt-8">
          <SectionLabel id="sources-heading">Où vérifier</SectionLabel>
          <Lede>
            Le banc, le rapport et les {DOSSIER_ROWS} lignes de résultats bruts vivent au dépôt,
            sous{' '}
            <code className="font-mono text-[13px] text-surface-text">
              scripts/benchmark/akinetix_eig/
            </code>
            . Le banc est stochastique et reste hors intégration continue ; ses fonctions pures sont
            testées, dont une preuve que l&apos;optimisation qui rend la grille tenable ne déplace
            aucune question.
          </Lede>
          <a
            href="https://arxiv.org/abs/2508.21184"
            target="_blank"
            rel="noopener noreferrer"
            className="group mt-6 inline-flex items-baseline gap-1.5 border-b border-shu pb-0.5 text-sm font-semibold text-accent-ink transition-opacity hover:opacity-70 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-shu"
          >
            Lire BED-LLM sur arXiv
            <ArrowUpRight
              className="h-3.5 w-3.5 shrink-0 transition-transform group-hover:-translate-y-0.5"
              aria-hidden
            />
            <span className="sr-only">(nouvel onglet)</span>
          </a>
        </section>
      </div>
    </div>
  );
};

export default EigDossierPage;
