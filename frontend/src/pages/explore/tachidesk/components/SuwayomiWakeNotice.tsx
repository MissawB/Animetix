import { isTerminalWakeState, type SuwayomiWakeState } from '../hooks/suwayomiWake';

interface Props {
  state: SuwayomiWakeState | null;
  authenticated: boolean;
  givenUp?: boolean;
  onWake?: () => void;
}

const SHELL =
  'rounded-lg border border-surface-text/20 bg-surface-card px-4 py-3 text-sm text-surface-text';

/**
 * Bandeau du registre TRANSITOIRE : le serveur démarre, ou il dort et un
 * connecté peut l'allumer. Dans les deux cas la page garde son contenu, donc
 * un fil au-dessus suffit.
 *
 * Deux textes distincts, parce qu'ils appellent deux gestes différents :
 * patienter, ou se connecter. Les situations TERMINALES (panne, pénurie de
 * capacité, abandon des reprises) sont rendues par `SuwayomiWakePanel`, au
 * centre de la zone vide.
 */
export function SuwayomiWakeNotice({ state, authenticated, givenUp, onWake }: Props) {
  if (!state || state === 'running') return null;

  // Les états TERMINAUX (panne, pénurie de capacité, abandon des reprises) sont
  // rendus par `SuwayomiWakePanel`, au centre de la zone vide. Les rendre ici
  // aussi afficherait le message en double. Le bandeau ne garde que le
  // transitoire, où la page a encore du contenu à ne pas voler.
  if (isTerminalWakeState(state, givenUp)) return null;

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

  return null;
}
