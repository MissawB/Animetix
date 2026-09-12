import React from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { AnimatedPage } from '../../components/ui/AnimatedPage';

/**
 * « Comment marchent les jeux » — la page 遊び方 du site : une fiche par jeu
 * qui fait appel à l'IA, avec ce que vous faites, ce que la machine fait, sur
 * quoi ça tourne et ce que ça coûte.
 *
 * L'ancienne page (« L'intelligence neuro-symbolique ») décrivait un système
 * qui n'existe pas : « Akinetix (RL PPO) » alors que le mode RL sert le moteur
 * classique (`api/games/akinetix_rl.py`), « Z3 Solver » alors que z3 n'est
 * dans aucune dépendance (le solveur retombe sur une comparaison simple),
 * « Stable Diffusion XL » pour FLUX.1-schnell, « CORE: DEEPSEEK-R1 » pour
 * otaku-qwen3.8:27b, « Graphes Neo4j » pour une instance disparue. Ici chaque
 * ligne vient du code, et ce qui n'est pas branché est dit tel quel.
 */

const sectionTitle =
  'font-manga font-black italic uppercase tracking-tight text-xl md:text-2xl text-surface-text';
const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';

interface Sheet {
  key: 'akinetix' | 'paradox' | 'forge';
  stamp: string;
  name: string;
  to: string;
  lede: string;
  rows: { term: string; detail: string }[];
}

const ArchetypeGuidePage: React.FC = () => {
  const { t } = useTranslation();

  const terms = {
    you: t('guide.games.terms.you', 'Vous'),
    machine: t('guide.games.terms.machine', 'La machine'),
    runs: t('guide.games.terms.runs', 'Tourne sur'),
    costs: t('guide.games.terms.costs', 'Coûte'),
  };

  const sheets: Sheet[] = [
    {
      key: 'akinetix',
      stamp: '問',
      name: 'Akinetix',
      to: '/akinetix/',
      lede: t(
        'guide.games.akinetix.lede',
        'Vous pensez à une œuvre ou à un personnage ; la machine pose une question à la fois et finit par le nommer. Il n’y a pas de modèle de langage là-dedans : à chaque tour, elle choisit, parmi les attributs du catalogue, la question qui réduit le plus l’incertitude sur les candidats restants — le gain d’information. Le mode Expert sert le même moteur.',
      ),
      rows: [
        {
          term: terms.you,
          detail: t('guide.games.akinetix.you', 'répondez oui, non ou je ne sais pas'),
        },
        {
          term: terms.machine,
          detail: t(
            'guide.games.akinetix.machine',
            'élimine des candidats et choisit la question qui tranche le mieux',
          ),
        },
        {
          term: terms.runs,
          detail: t(
            'guide.games.akinetix.runs',
            'le processeur du serveur, sans modèle de langage',
          ),
        },
        { term: terms.costs, detail: t('guide.games.akinetix.costs', 'rien, sans compte') },
      ],
    },
    {
      key: 'paradox',
      stamp: '証',
      name: t('guide.games.paradox.name', 'Le Paradoxe'),
      to: '/paradox/',
      lede: t(
        'guide.games.paradox.lede',
        'Trois œuvres, un intrus à trouver. Le modèle de langage extrait d’abord des propriétés vrai / faux pour chacune ; une étape de logique cherche celle qui diffère des deux autres sur une propriété ; le modèle rédige ensuite l’explication. Quand le solveur formel Z3 est installé, c’est lui qui fait la preuve ; sinon une comparaison simple, qui suffit pour trois œuvres.',
      ),
      rows: [
        {
          term: terms.you,
          detail: t('guide.games.paradox.you', 'désignez l’intrus, puis lisez la preuve'),
        },
        {
          term: terms.machine,
          detail: t(
            'guide.games.paradox.machine',
            'extrait des faits, isole la différence, l’explique',
          ),
        },
        {
          term: terms.runs,
          detail: t('guide.games.paradox.runs', 'le modèle du site sur son GPU, plus la logique'),
        },
        { term: terms.costs, detail: t('guide.games.paradox.costs', 'un compte et des Berrix') },
      ],
    },
    {
      key: 'forge',
      stamp: '鍛',
      name: t('guide.games.forge.name', 'La Forge'),
      to: '/forge/',
      lede: t(
        'guide.games.forge.lede',
        'Vous choisissez deux univers ; la Forge en tire un visual novel. Le modèle de langage écrit le scénario, FLUX.1-schnell dessine les images, XTTS-v2 prête les voix. Les fusions que vous publiez vont dans le Théâtre, visible par tout le monde.',
      ),
      rows: [
        {
          term: terms.you,
          detail: t('guide.games.forge.you', 'choisissez deux œuvres, puis publiez ou non'),
        },
        {
          term: terms.machine,
          detail: t('guide.games.forge.machine', 'écrit, dessine, fait parler'),
        },
        {
          term: terms.runs,
          detail: t('guide.games.forge.runs', 'le GPU du site : langage, image et voix'),
        },
        { term: terms.costs, detail: t('guide.games.forge.costs', 'un compte et des Berrix') },
      ],
    },
  ];

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <header className="mb-14">
            <div className="flex items-start gap-4">
              <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
                型
              </span>
              <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
                {t('guide.games.title', 'Comment marchent les jeux, sans jargon.')}
              </h1>
            </div>
            <p
              className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
            >
              {t(
                'guide.games.intro',
                'Trois jeux font appel à l’IA du site. Voici ce qu’ils font vraiment, ce que ça coûte, et ce qui n’est pas encore branché.',
              )}
            </p>
          </header>

          <div className="space-y-16">
            {sheets.map((sheet) => (
              <section key={sheet.key} aria-labelledby={`game-${sheet.key}`}>
                <div className="flex items-start gap-3">
                  <span className="explore-stamp -rotate-2 mt-1 shrink-0" aria-hidden>
                    {sheet.stamp}
                  </span>
                  <h2 id={`game-${sheet.key}`} className={sectionTitle}>
                    <Link to={sheet.to} className="no-underline hover:text-accent-ink">
                      {sheet.name}
                    </Link>
                  </h2>
                </div>
                <p className={`mt-4 ${prose}`}>{sheet.lede}</p>
                <dl className="mt-5 max-w-3xl border-t-2 border-surface-text text-[15px] leading-snug">
                  {sheet.rows.map((row) => (
                    <div
                      key={row.term}
                      className="flex items-baseline justify-between gap-6 border-b border-dotted border-surface-text/40 py-2.5"
                    >
                      <dt className="shrink-0 text-surface-muted">{row.term}</dt>
                      <dd className="text-right text-surface-text">{row.detail}</dd>
                    </div>
                  ))}
                </dl>
              </section>
            ))}

            <section aria-labelledby="game-others">
              <h2 id="game-others" className={sectionTitle}>
                {t('guide.games.others.heading', 'Les autres jeux')}
              </h2>
              <p className={`mt-4 ${prose}`}>
                {t(
                  'guide.games.others.body',
                  'Blindtest, emojis, duels, défi du jour, Code Manga, Undercover : de la logique et le catalogue, sans IA. Ils sont gratuits, et la plupart se jouent sans compte.',
                )}
              </p>
            </section>

            <section aria-labelledby="game-unwired">
              <h2 id="game-unwired" className={sectionTitle}>
                {t('guide.games.unwired.heading', 'Ce qui n’est pas encore branché')}
              </h2>
              <ul className={`mt-4 ${prose} list-disc space-y-3 pl-5`}>
                <li>
                  {t(
                    'guide.games.unwired.rl',
                    'Un agent par apprentissage par renforcement pour Akinetix existe dans le code, mais il n’est relié à rien : le mode « Expert » joue avec le moteur classique.',
                  )}
                </li>
                <li>
                  {t(
                    'guide.games.unwired.z3',
                    'Le solveur Z3 n’est pas installé sur le serveur : le Paradoxe se prouve par comparaison simple.',
                  )}
                </li>
                <li>
                  {t(
                    'guide.games.unwired.index',
                    'La recherche sémantique sur les textes n’a pas d’index en production ; seules les images et les couvertures en ont un.',
                  )}
                </li>
              </ul>
            </section>

            <p className={`${prose} text-[15px] text-surface-muted`}>
              {t('guide.games.links.lead', 'Pour jouer :')}{' '}
              <Link to="/games/hub/" className={inlineLink}>
                {t('guide.games.links.hub', 'le hub des jeux')}
              </Link>
              {t('guide.games.links.mid', ' ; pour ce que l’IA mesure d’elle-même :')}{' '}
              <Link to="/social/transparency/" className={inlineLink}>
                {t('guide.games.links.transparency', 'la page Transparence')}
              </Link>
              .
            </p>
          </div>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default ArchetypeGuidePage;
