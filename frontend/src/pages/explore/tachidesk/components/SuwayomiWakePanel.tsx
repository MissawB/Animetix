import type { SuwayomiWakeState } from '../hooks/suwayomiWake';

interface Props {
  state: SuwayomiWakeState | null;
  givenUp?: boolean;
  onRetry?: () => void;
}

type Copy = { title: string; body: string };

/**
 * Trois situations terminales, trois textes : la machine a refusé de démarrer,
 * les reprises ont été abandonnées, ou le serveur est debout mais muet. Elles
 * appellent la même patience mais pas la même explication, et un texte unique
 * laisserait l'utilisateur sans rien comprendre.
 *
 * Aucun ne nomme l'hébergeur ni la zone : c'est une information
 * d'infrastructure, dont le visiteur ne peut rien faire.
 */
const COPY: Record<'givenUp' | 'capacity_unavailable' | 'unreachable', Copy> = {
  givenUp: {
    title: 'Le serveur manga met trop de temps',
    body: 'Plus rien ne se recharge automatiquement. Reviens dans quelques minutes.',
  },
  capacity_unavailable: {
    title: "Le serveur manga n'a pas démarré",
    body:
      "Le démarrage a échoué, ce n'est pas un problème de ton côté. " +
      'Réessaie dans une dizaine de minutes.',
  },
  unreachable: {
    title: 'Le serveur manga est indisponible',
    body: 'Réessaie dans quelques minutes.',
  },
};

/**
 * État vide du catalogue, dessiné comme une case de planche : filet d'encre
 * épais et coins NETS, quand tout le reste de l'application est en `rounded-2xl`.
 * C'est ce contraste qui le fait lire comme une case vide plutôt que comme un
 * panneau d'erreur de plus -- l'absence de contenu EST le propos, donc pas
 * d'icône pour la commenter.
 */
export function SuwayomiWakePanel({ state, givenUp, onRetry }: Props) {
  const key = givenUp
    ? ('givenUp' as const)
    : state === 'capacity_unavailable' || state === 'unreachable'
      ? state
      : null;

  if (!key) return null;

  const { title, body } = COPY[key];

  return (
    <div className="flex flex-1 items-start justify-center px-6 py-16 sm:py-24">
      <div
        role="status"
        className="w-full max-w-xl rounded-none border-[3px] border-surface-text/80 bg-surface-card px-8 py-9"
      >
        <h2 className="font-manga text-xl font-black uppercase italic leading-none tracking-tighter text-surface-text md:text-2xl">
          {title}
        </h2>
        <p className="mt-4 max-w-[52ch] text-sm leading-relaxed text-surface-muted">{body}</p>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="mt-7 rounded-none border-2 border-surface-text/80 px-5 py-2 text-xs font-black uppercase italic tracking-wider text-surface-text transition-colors hover:bg-surface-text hover:text-surface-bg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink"
          >
            Réessayer
          </button>
        )}
      </div>
    </div>
  );
}
