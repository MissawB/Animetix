import { describe, it, expect } from 'vitest';
import { suwayomiWakeState, suwayomiRetryDelayMs, isTerminalWakeState } from '../suwayomiWake';

// L'erreur levée par `apiClient` est un `Error` enrichi de champs : c'est la
// forme réelle, pas un objet nu. Un test qui doublerait un objet nu passerait
// alors que le code de production reçoit un Error.
const wakeError = (state?: string, retryAfter?: number) => {
  const err = new Error('peu importe') as Error & {
    status?: number;
    state?: string;
    retryAfter?: number;
  };
  err.status = 503;
  err.state = state;
  err.retryAfter = retryAfter;
  return err;
};

describe('suwayomiWakeState', () => {
  it('extrait l état d un 503 enrichi', () => {
    expect(suwayomiWakeState(wakeError('starting'))).toBe('starting');
    expect(suwayomiWakeState(wakeError('asleep'))).toBe('asleep');
  });

  it('rend null pour une erreur qui n est pas un 503 Suwayomi', () => {
    const err = new Error('boom') as Error & { status?: number };
    err.status = 500;
    expect(suwayomiWakeState(err)).toBeNull();
  });

  it('rend null quand le backend ne porte pas encore le champ state', () => {
    // Pendant le déploiement, l'ancien backend renvoie un 503 sans `state`.
    // Inventer `unreachable` ici afficherait une panne là où l'ancien message
    // suffisait.
    expect(suwayomiWakeState(wakeError(undefined))).toBeNull();
  });

  it('ignore un état inconnu plutôt que de le propager', () => {
    expect(suwayomiWakeState(wakeError('hibernating'))).toBeNull();
  });

  it('rend null pour null et undefined', () => {
    expect(suwayomiWakeState(null)).toBeNull();
    expect(suwayomiWakeState(undefined)).toBeNull();
  });
});

describe('suwayomiRetryDelayMs', () => {
  it('convertit le Retry-After en millisecondes', () => {
    expect(suwayomiRetryDelayMs(wakeError('starting', 15))).toBe(15000);
  });

  it('retombe sur 15 s quand l en-tête manque', () => {
    expect(suwayomiRetryDelayMs(wakeError('starting'))).toBe(15000);
  });

  it('plafonne une valeur absurde plutôt que de figer la page', () => {
    // Un `Retry-After: 86400` renvoyé par un intermédiaire bloquerait la
    // reprise pendant une journée entière.
    expect(suwayomiRetryDelayMs(wakeError('starting', 86400))).toBe(60000);
  });
});

describe('capacity_unavailable', () => {
  it('reconnaît la pénurie de capacité', () => {
    // Sans cette entrée l'état tombe dans `null`, et l'utilisateur reçoit le
    // message générique à la place de la vraie raison.
    expect(suwayomiWakeState(wakeError('capacity_unavailable'))).toBe('capacity_unavailable');
  });
});

describe('isTerminalWakeState', () => {
  it('range le démarrage et la veille dans le transitoire', () => {
    // Ces deux-là bougent tout seuls : un bandeau suffit, la page garde son
    // contenu.
    expect(isTerminalWakeState('starting')).toBe(false);
    expect(isTerminalWakeState('asleep')).toBe(false);
    expect(isTerminalWakeState('running')).toBe(false);
    expect(isTerminalWakeState(null)).toBe(false);
  });

  it('range la pénurie et la panne dans le terminal', () => {
    // Rien ne se rechargera tout seul et la grille reste vide : c'est un état
    // vide, pas un avis au-dessus d'un contenu.
    expect(isTerminalWakeState('capacity_unavailable')).toBe(true);
    expect(isTerminalWakeState('unreachable')).toBe(true);
  });

  it('traite l abandon des reprises comme terminal', () => {
    // `givenUp` arrive sur `starting` : l'état dit « ça monte » alors que plus
    // rien ne sonde. C'est la seule chose qui le distingue.
    expect(isTerminalWakeState('starting', true)).toBe(true);
  });
});
