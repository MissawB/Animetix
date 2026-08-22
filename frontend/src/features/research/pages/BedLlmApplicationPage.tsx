import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, ArrowUpRight } from 'lucide-react';
import { CandidateTable, DeliveredTable, EntropyLedger } from '../components/WorkedTurn';
import {
  SELECTION_COST,
  WORKED_TURN,
  bits,
  deliveredResults,
  applicationMappings,
  candidateQuestions,
  openDecisions,
  questionAxes,
} from '../data/bedLlmApplication';

const SectionLabel: React.FC<{ id: string; children: React.ReactNode }> = ({ id, children }) => (
  <h2 id={id} className="font-mono text-[11px] uppercase tracking-[0.18em] text-surface-muted">
    {children}
  </h2>
);

const Lede: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <p className="mt-4 max-w-2xl text-sm leading-relaxed text-surface-muted">{children}</p>
);

/**
 * Comment BED-LLM est appliqué dans Akinetix.
 *
 * Le registre dit en trois lignes ce qu'un papier fait dans le produit. Cette
 * page répond à la question suivante : *comment*. Elle se lit sans contexte —
 * la règle du jeu, la transformation du papier en formule, un tour réel dont
 * l'arithmétique se refait à la main, et les décisions que le papier laissait
 * ouvertes.
 *
 * Ce n'est pas un rapport de mesure : aucun chiffre de comparaison, aucune
 * politique concurrente. Uniquement l'application.
 */
const BedLlmApplicationPage: React.FC = () => (
  <div className="min-h-screen bg-surface-bg pb-24 pt-28 text-surface-text transition-colors duration-500">
    <div className="mx-auto max-w-5xl px-6 md:px-10">
      <Link
        to="/research/papers/"
        className="group inline-flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-[0.16em] text-surface-muted transition-colors hover:text-accent-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-shu"
      >
        <ArrowLeft
          className="h-3 w-3 transition-transform group-hover:-translate-x-0.5"
          aria-hidden
        />
        Registre des papiers
      </Link>

      {/* ── Entête : la transformation tient lieu de thèse ───────────────── */}
      <header className="animate-register-rise mt-8">
        <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-surface-muted">
          Application · BED-LLM · arXiv:2508.21184
        </p>
        <h1 className="manga-font mt-3 text-4xl font-black uppercase italic leading-[0.95] tracking-tighter md:text-6xl">
          Le papier échantillonne.
          <br />
          <span className="text-accent-ink">Ici, on calcule.</span>
        </h1>
        <p className="mt-6 max-w-2xl text-lg leading-relaxed">
          BED-LLM choisit la prochaine question en estimant, par échantillonnage sur un modèle de
          langue, celle qui rapportera le plus d&apos;information. Akinetix pose le même problème
          sur un espace <strong className="font-semibold">fini</strong> — un catalogue croisé avec
          une matrice d&apos;attributs. La même quantité y admet une{' '}
          <span className="font-semibold text-accent-ink">forme fermée</span>&nbsp;: aucun appel de
          modèle, aucun GPU, un calcul exact à chaque tour.
        </p>

        <dl className="mt-8 flex flex-wrap gap-x-10 gap-y-3 border-t border-surface-text/10 pt-5 font-mono text-[11px] uppercase tracking-[0.14em] text-surface-muted">
          <div className="flex items-baseline gap-2">
            <dt>Œuvres candidates</dt>
            <dd className="tabular-nums text-surface-text">{WORKED_TURN.items}</dd>
          </div>
          <div className="flex items-baseline gap-2">
            <dt>Attributs évalués par tour</dt>
            <dd className="tabular-nums text-surface-text">{WORKED_TURN.attributes}</dd>
          </div>
          <div className="flex items-baseline gap-2">
            <dt>Questions disponibles</dt>
            <dd className="tabular-nums text-surface-text">{WORKED_TURN.maxQuestions}</dd>
          </div>
          <div className="flex items-baseline gap-2">
            <dt>Appels de modèle</dt>
            <dd className="tabular-nums text-accent-ink">0</dd>
          </div>
        </dl>
      </header>

      {/* ── Le jeu, pour qui arrive sans rien savoir ─────────────────────── */}
      <section className="mt-16" aria-labelledby="game-heading">
        <SectionLabel id="game-heading">Le problème posé au moteur</SectionLabel>
        <p className="mt-4 max-w-2xl text-base leading-relaxed">
          Le joueur pense à une œuvre. Le moteur pose des questions fermées —{' '}
          <em>est-ce une comédie ?</em>, <em>est-ce sorti dans les années 2010 ?</em> — et
          redistribue à chaque réponse une probabilité sur les {WORKED_TURN.items} candidates. Il
          dispose de {WORKED_TURN.maxQuestions} questions.
        </p>
        <Lede>
          Reste la décision, répétée à chaque tour : parmi les {WORKED_TURN.attributes} attributs
          disponibles, lequel demander ? Une question à laquelle tout le monde répond pareil
          n&apos;apprend rien. Une question dont personne ne connaît la réponse non plus. C&apos;est
          ce choix que le papier formalise.
        </Lede>
      </section>

      {/* ── La correspondance papier ↔ moteur ───────────────────────────── */}
      <section className="mt-16" aria-labelledby="mapping-heading">
        <SectionLabel id="mapping-heading">Du papier au moteur</SectionLabel>
        <Lede>
          Une seule différence commande toutes les autres : l&apos;espace des réponses possibles est
          connu d&apos;avance et de taille finie.
        </Lede>
        {/* Un SEUL niveau de `<div>` entre le `<dl>` et ses `<dt>`/`<dd>`.
            HTML5 autorise l'enveloppe de groupe, pas son imbrication : les deux
            colonnes étaient auparavant deux `<div>` de plus, ce qui rendait les
            `<dt>`/`<dd>` petits-enfants du `<dl>` et cassait la liste pour les
            lecteurs d'écran — 25 nœuds `dlitem` relevés le 2026-08-22, avec le
            verdict d'axe « dl element has direct children that are not
            allowed: div > div ». Les colonnes sont désormais obtenues par
            placement explicite dans la grille, pas par des conteneurs. */}
        <dl className="mt-8">
          {applicationMappings.map((row) => (
            <div
              key={row.id}
              className="grid gap-x-8 border-t border-surface-text/10 py-6 lg:grid-cols-2"
            >
              <dt className="font-mono text-[10px] uppercase tracking-[0.16em] text-surface-muted lg:col-start-1 lg:row-start-1">
                Dans le papier
              </dt>
              {/* `row-span-2` : sans lui, la rangée 2 est dimensionnée par ce
                  paragraphe et repousse la note encadrée de la colonne de
                  droite d'autant. En couvrant les deux rangées, il laisse
                  celles-ci se dimensionner sur la colonne de droite, et les
                  trois blocs de droite restent collés comme avant. */}
              <dd className="mt-1.5 text-sm leading-relaxed text-surface-muted lg:col-start-1 lg:row-start-2 lg:row-span-2">
                {row.paper}
              </dd>
              <dt className="mt-4 font-mono text-[10px] uppercase tracking-[0.16em] text-accent-ink lg:col-start-2 lg:row-start-1 lg:mt-0">
                Dans le moteur
              </dt>
              <dd className="mt-1.5 text-sm font-semibold leading-relaxed lg:col-start-2 lg:row-start-2">
                {row.engine}
              </dd>
              <dd className="mt-2 border-l-2 border-shu pl-3 text-sm leading-relaxed text-surface-muted lg:col-start-2 lg:row-start-3">
                {row.why}
              </dd>
            </div>
          ))}
        </dl>
      </section>

      {/* ── L'élément central : un tour réel, vérifiable ─────────────────── */}
      <section className="mt-20" aria-labelledby="turn-heading">
        <SectionLabel id="turn-heading">Un tour, en chiffres</SectionLabel>
        <Lede>
          Ce qui suit est le premier tour d&apos;une partie réelle sur le catalogue anime servi en
          production. Les entropies sont en <strong>bits</strong> : le nombre de questions parfaites
          qu&apos;il faudrait encore poser si les réponses étaient sûres. Avec {WORKED_TURN.items}{' '}
          œuvres également probables, il y en a {bits(WORKED_TURN.entropyBefore)} à retirer.
        </Lede>
        <div className="mt-8">
          <EntropyLedger />
        </div>
        <p className="mt-6 max-w-2xl border-l-2 border-shu pl-3.5 text-sm leading-relaxed">
          Une question qui partage le catalogue en deux moitiés exactes rapporterait{' '}
          <strong className="font-semibold">1 bit</strong> si la réponse était certaine. Le moteur
          suppose qu&apos;un joueur se trompe ou hésite une fois sur dix — 0,9 contre 0,1 — et la
          même question n&apos;en rapporte plus que{' '}
          <strong className="font-semibold">{bits(WORKED_TURN.gain)}</strong>. Le doute assumé coûte
          la moitié de l&apos;information, et c&apos;est ce qui justifie un budget de{' '}
          {WORKED_TURN.maxQuestions} questions plutôt que neuf.
        </p>

        <h3 className="mt-12 font-mono text-[11px] uppercase tracking-[0.18em] text-surface-muted">
          Les candidates de ce tour
        </h3>
        <Lede>
          Les quatre meilleures se tiennent en quatre millièmes de bit : à ce stade, plusieurs
          questions valent autant, et le moteur tire au sort parmi elles.
        </Lede>
        <div className="mt-6">
          <CandidateTable rows={candidateQuestions} />
        </div>
        <p className="mt-6 max-w-2xl text-sm leading-relaxed text-surface-muted">
          La dernière ligne montre ce que le calcul écarte : un studio que deux œuvres sur mille
          partagent rapporte cent fois moins qu&apos;une question qui coupe le catalogue en deux.
          C&apos;est le seul critère — la couverture décide, pas la catégorie.
        </p>
      </section>

      {/* ── Les axes disponibles ────────────────────────────────────────── */}
      <section className="mt-20" aria-labelledby="axes-heading">
        <SectionLabel id="axes-heading">Sur quoi le moteur peut interroger</SectionLabel>
        <Lede>
          Dix familles d&apos;attributs, toutes dérivées des fiches du catalogue. Aucune n&apos;est
          écrite à la main : ce sont les colonnes des données, traduites en questions.
        </Lede>
        <dl className="mt-8 grid gap-x-10 gap-y-5 md:grid-cols-2">
          {questionAxes.map((axis) => (
            <div key={axis.id} className="border-t border-surface-text/10 pt-4">
              <dt className="flex items-baseline justify-between gap-3">
                <span className="font-mono text-[11px] uppercase tracking-[0.16em] text-accent-ink">
                  {axis.namespace}
                </span>
                <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-surface-muted">
                  {axis.source}
                </span>
              </dt>
              <dd className="mt-1.5 text-sm leading-relaxed">« {axis.example} »</dd>
            </div>
          ))}
        </dl>
      </section>

      {/* ── Ce que le papier ne tranchait pas ────────────────────────────── */}
      <section className="mt-20" aria-labelledby="decisions-heading">
        <SectionLabel id="decisions-heading">
          Trois décisions que le papier laissait ouvertes
        </SectionLabel>
        <Lede>
          Un critère de sélection ne fait pas un jeu. Ces trois points ont été tranchés ici, et
          n&apos;engagent que ce moteur.
        </Lede>
        <dl className="mt-8">
          {openDecisions.map((decision) => (
            <div
              key={decision.id}
              className="grid gap-x-10 border-t border-surface-text/10 py-6 lg:grid-cols-[16rem_1fr]"
            >
              <dt className="mb-2 font-semibold leading-snug lg:mb-0">{decision.title}</dt>
              <dd className="max-w-2xl text-sm leading-relaxed text-surface-muted">
                {decision.body}
              </dd>
            </div>
          ))}
        </dl>
      </section>

      {/* ── Ce que ça donne, mesuré ─────────────────────────────────────── */}
      <section className="mt-20" aria-labelledby="results-heading">
        <SectionLabel id="results-heading">Ce que ça donne</SectionLabel>
        <Lede>
          Une théorie de l&apos;information donne un plancher : identifier une œuvre parmi{' '}
          <span className="font-mono">N</span> demande au moins{' '}
          <span className="font-mono">log₂(N)</span> questions parfaites. C&apos;est la seule
          référence qui ne dépende d&apos;aucune autre implémentation — et donc la seule mesure de
          qualité que ce moteur puisse revendiquer seul.
        </Lede>
        <div className="mt-8">
          <DeliveredTable rows={deliveredResults} />
        </div>
        <p className="mt-6 max-w-2xl border-l-2 border-shu pl-3.5 text-sm leading-relaxed">
          Le moteur reste{' '}
          <strong className="font-semibold">entre 15 et 17 % au-dessus du plancher</strong>, et cet
          écart ne se dégrade pas quand le catalogue grandit : de 150 à 2000 candidates, il vaut
          toujours la même chose. Contre un joueur qui se trompe une fois sur dix, il identifie
          encore l&apos;œuvre dans {deliveredResults[deliveredResults.length - 1].noisyWinRate} des
          parties sur le catalogue entier.
        </p>

        <h3 className="mt-12 font-mono text-[11px] uppercase tracking-[0.18em] text-surface-muted">
          Ce que coûte une question
        </h3>
        <dl className="mt-6 flex flex-wrap gap-x-12 gap-y-4">
          <div>
            <dt className="font-mono text-[10px] uppercase tracking-[0.14em] text-surface-muted">
              Attributs évalués par tour
            </dt>
            <dd className="mt-1 font-mono text-lg tabular-nums">
              {SELECTION_COST.normalAttributes}
              <span className="ml-2 text-sm text-surface-muted">tous, jamais un échantillon</span>
            </dd>
          </div>
          <div>
            <dt className="font-mono text-[10px] uppercase tracking-[0.14em] text-surface-muted">
              Temps de sélection
            </dt>
            <dd className="mt-1 font-mono text-lg tabular-nums">
              {bits(SELECTION_COST.normalMs, 1)}&nbsp;ms
              <span className="ml-2 text-sm text-surface-muted">
                {bits(SELECTION_COST.impossibleMs, 1)}&nbsp;ms sur 2000 œuvres
              </span>
            </dd>
          </div>
          <div>
            <dt className="font-mono text-[10px] uppercase tracking-[0.14em] text-surface-muted">
              Appels de modèle
            </dt>
            <dd className="mt-1 font-mono text-lg tabular-nums text-accent-ink">
              {SELECTION_COST.modelCalls}
            </dd>
          </div>
        </dl>
        <p className="mt-6 max-w-2xl text-sm leading-relaxed text-surface-muted">
          C&apos;est la conséquence directe de la forme fermée : évaluer un attribut de plus coûte
          deux additions. Le moteur n&apos;a donc jamais à choisir quels attributs examiner, et une
          partie entière tient dans le temps d&apos;un aller-retour réseau.
        </p>
      </section>

      <section className="mt-20 border-t border-surface-text/10 pt-8">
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

export default BedLlmApplicationPage;
