import { describe, it, expect, beforeEach, vi } from 'vitest';

/** Le store lit `localStorage` À L'INITIALISATION du module. Sans
 *  `resetModules`, tous les tests partageraient la valeur lue par le premier
 *  import et ceux qui pré-remplissent la clé passeraient sans rien prouver. */
async function loadStore() {
  vi.resetModules();
  return (await import('../useDownloadQualityStore')).useDownloadQualityStore;
}

describe('useDownloadQualityStore', () => {
  beforeEach(() => localStorage.clear());

  it('defaults to original when nothing is stored', async () => {
    const store = await loadStore();
    expect(store.getState().quality).toBe('original');
  });

  it('reads back what a previous session stored', async () => {
    localStorage.setItem('offline_download_quality', 'balanced');
    const store = await loadStore();
    expect(store.getState().quality).toBe('balanced');
  });

  it('falls back to original for a value that is not a preset', async () => {
    localStorage.setItem('offline_download_quality', 'ultra');
    const store = await loadStore();
    expect(store.getState().quality).toBe('original');
  });

  // Piège concret : `'toString' in QUALITY_PRESETS` est VRAI (chaîne de
  // prototypes). Une validation écrite avec `in` accepterait cette valeur, et
  // `recompressPage` recevrait un preset qui n'existe pas.
  it('falls back to original for an Object.prototype key', async () => {
    localStorage.setItem('offline_download_quality', 'toString');
    const store = await loadStore();
    expect(store.getState().quality).toBe('original');
  });

  it('persists the choice and updates state', async () => {
    const store = await loadStore();
    store.getState().setQuality('compact');
    expect(store.getState().quality).toBe('compact');
    expect(localStorage.getItem('offline_download_quality')).toBe('compact');
  });
});
