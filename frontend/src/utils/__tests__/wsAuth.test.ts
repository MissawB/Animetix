import { describe, it, expect, vi, beforeEach } from 'vitest';

const state: { user: { getIdToken: () => Promise<string> } | null } = { user: null };
vi.mock('../firebase', () => ({
  auth: {
    get currentUser() {
      return state.user;
    },
  },
}));

import { wsSubprotocols } from '../wsAuth';

describe('wsSubprotocols', () => {
  beforeEach(() => {
    state.user = null;
  });

  it('sans utilisateur Firebase : aucun sous-protocole (connexion anonyme)', async () => {
    await expect(wsSubprotocols()).resolves.toBeUndefined();
  });

  it("avec un utilisateur : ['bearer', <jeton>] — le jeton voyage hors de l'URL", async () => {
    state.user = { getIdToken: () => Promise.resolve('id-token') };
    await expect(wsSubprotocols()).resolves.toEqual(['bearer', 'id-token']);
  });

  it('un jeton impossible à obtenir retombe sur une connexion anonyme', async () => {
    state.user = { getIdToken: () => Promise.reject(new Error('offline')) };
    await expect(wsSubprotocols()).resolves.toBeUndefined();
  });
});
