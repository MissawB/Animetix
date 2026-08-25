import type { SuwayomiWakeState } from '../hooks/suwayomiWake';

interface Props {
  state: SuwayomiWakeState | null;
  authenticated: boolean;
  givenUp?: boolean;
  onWake?: () => void;
}

const SHELL =
  'rounded-lg border border-surface-text/20 bg-surface-card px-4 py-3 text-sm text-surface-text';

/**
 * Avis unique pour les trois situations du serveur manga.
 *
 * Trois textes distincts, parce qu'ils appellent trois gestes différents :
 * patienter, se connecter, ou revenir plus tard. Un message générique
 * laisserait l'utilisateur sans action possible.
 */
export function SuwayomiWakeNotice({ state, authenticated, givenUp, onWake }: Props) {
  if (!state || state === 'running') return null;

  // L'abandon passe AVANT `starting` : une fois le plafond de reprises atteint,
  // continuer d'afficher « ça démarre » avec une roue qui tourne serait un
  // mensonge — plus rien ne se recharge.
  if (givenUp) {
    return (
      <div role="status" className={SHELL}>
        Le serveur manga met plus de temps que prévu. Recharge la page dans quelques minutes.
      </div>
    );
  }

  if (state === 'starting') {
    return (
      <div role="status" className={SHELL}>
        <span
          aria-hidden="true"
          className="mr-2 inline-block h-2 w-2 animate-pulse rounded-full bg-accent-ink align-middle"
        />
        Le serveur manga démarre, environ une minute. La page se recharge toute seule.
      </div>
    );
  }

  if (state === 'asleep') {
    return (
      <div role="status" className={SHELL}>
        Le serveur manga est en veille.{' '}
        {authenticated ? (
          <button type="button" onClick={onWake} className="underline">
            Le démarrer
          </button>
        ) : (
          <span className="text-surface-muted">Connecte-toi pour le démarrer.</span>
        )}
      </div>
    );
  }

  return (
    <div role="status" className={SHELL}>
      Le serveur manga est indisponible. Réessaie dans quelques minutes.
    </div>
  );
}
