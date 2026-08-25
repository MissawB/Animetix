import { useEffect, useRef, useState } from 'react';
import { suwayomiWakeState, suwayomiRetryDelayMs } from './suwayomiWake';

/** Huit tentatives à quinze secondes couvrent ~2 min 30, largement au-delà des
 *  40-90 s d'un démarrage à froid. Au-delà, insister masquerait une panne
 *  derrière une roue qui tourne : la page doit dire qu'elle a renoncé. */
const MAX_ATTEMPTS = 8;

/** Décompte rattaché à l'état qui l'a produit. Porter la clé avec le compte
 *  permet de repartir de zéro par CALCUL quand l'état change, au lieu d'écrire
 *  dans un effet — un `setState` synchrone dans un effet déclenche des rendus
 *  en cascade, et ESLint le refuse à juste titre. */
type Tally = { key: string | null; count: number };

/**
 * Relance `reload` tant que le serveur manga annonce qu'il démarre.
 *
 * Ne relance QUE sur `starting`. Sur `asleep`, la machine est éteinte et
 * personne ne l'a demandée : repasser en boucle n'allumerait rien et
 * masquerait l'invitation à se connecter.
 */
export function useSuwayomiWakeRetry(
  error: unknown,
  reload: () => void | Promise<void>,
): { attempts: number; givenUp: boolean } {
  const [tally, setTally] = useState<Tally>({ key: null, count: 0 });

  // `reload` change d'identité à chaque rendu chez la plupart des appelants ;
  // le lire via une ref évite de réarmer la minuterie à chaque rendu, ce qui
  // la repousserait indéfiniment et n'appellerait donc jamais rien. La ref est
  // synchronisée dans un effet, jamais pendant le rendu.
  const reloadRef = useRef(reload);
  useEffect(() => {
    reloadRef.current = reload;
  });

  const state = suwayomiWakeState(error);
  // Remise à zéro DÉRIVÉE : si l'état a changé depuis le dernier décompte, le
  // compteur vaut zéro sans qu'on ait rien écrit.
  const attempts = tally.key === state ? tally.count : 0;

  useEffect(() => {
    if (state !== 'starting') return undefined;
    if (attempts >= MAX_ATTEMPTS) return undefined;

    const timer = setTimeout(() => {
      // Dans un rappel de minuterie, pas dans le corps de l'effet : c'est ce
      // qui rend cette écriture légitime.
      setTally({ key: 'starting', count: attempts + 1 });
      void reloadRef.current();
    }, suwayomiRetryDelayMs(error));

    return () => clearTimeout(timer);
  }, [state, attempts, error]);

  return { attempts, givenUp: state === 'starting' && attempts >= MAX_ATTEMPTS };
}
