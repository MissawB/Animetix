import { describe, it, expect, beforeEach, vi } from 'vitest';

/**
 * Le SENS LECTURE de la persistance : le lecteur redémarre-t-il sur les
 * réglages de la session précédente ?
 *
 * C'est la fonctionnalité-titre, et rien ne la gardait. `readerPreferences`
 * était testé en isolation (lire/écrire la clé), et `useReaderStore` vérifiait
 * que ses setters écrivent — mais le **chaînage** entre les deux, qui est tout
 * l'intérêt, ne l'était pas.
 *
 * Il demande `vi.resetModules()` et un `import()` dynamique : `useReaderStore`
 * appelle `readPreferences()` **au niveau module** (`const prefs = ...`), donc
 * une seule fois, à la première importation du fichier de test. Écrire dans
 * `localStorage` après cet import n'a plus aucun effet — un test naïf verrait
 * les valeurs par défaut et conclurait, à tort, que la restauration ne marche
 * pas ; ou pire, poserait ses attentes sur ces défauts et passerait toujours.
 */
const CLE = 'manga_reader_prefs';

const SESSION_PRECEDENTE = {
  mode: 'webtoon',
  readingDirection: 'ltr',
  pageLayout: 'double',
  splitWidePages: false,
  imageWidth: 'scale-full',
  gapSize: 'medium',
  brightness: 45,
};

const chargerLeStore = async () => {
  const { useReaderStore } = await import('./useReaderStore');
  return useReaderStore.getState();
};

describe('le lecteur redémarre sur les préférences de la session précédente', () => {
  beforeEach(() => {
    // L'ordre compte : purger les modules AVANT d'écrire, pour que l'import
    // dynamique du test relise `localStorage` au montage.
    vi.resetModules();
    localStorage.clear();
  });

  it('restaure les sept préférences', async () => {
    localStorage.setItem(CLE, JSON.stringify(SESSION_PRECEDENTE));

    const store = await chargerLeStore();

    expect(store.mode).toBe('webtoon');
    expect(store.readingDirection).toBe('ltr');
    expect(store.pageLayout).toBe('double');
    expect(store.splitWidePages).toBe(false);
    expect(store.imageWidth).toBe('scale-full');
    expect(store.gapSize).toBe('medium');
    expect(store.brightness).toBe(45);
  });

  it('repart sur les défauts quand rien n’a été stocké', async () => {
    const store = await chargerLeStore();

    expect(store.mode).toBe('traditional');
    expect(store.readingDirection).toBe('rtl');
    expect(store.brightness).toBe(100);
  });

  it('ignore un stockage corrompu plutôt que de refuser de monter', async () => {
    // Le lecteur doit s'ouvrir dans tous les cas : un JSON illisible ne doit
    // pas empêcher le module de se charger.
    localStorage.setItem(CLE, '{ ceci n est pas du JSON');

    const store = await chargerLeStore();

    expect(store.mode).toBe('traditional');
    expect(store.brightness).toBe(100);
  });

  it('écarte une valeur hors du domaine sans emporter les autres', async () => {
    // Une préférence invalide (mode inventé, luminosité hors bornes) retombe
    // sur SON défaut ; celles qui sont valides autour d'elle survivent.
    localStorage.setItem(
      CLE,
      JSON.stringify({ ...SESSION_PRECEDENTE, mode: 'mode_inconnu', brightness: 999 }),
    );

    const store = await chargerLeStore();

    expect(store.mode).toBe('traditional');
    expect(store.brightness).toBe(100);
    expect(store.readingDirection).toBe('ltr');
    expect(store.gapSize).toBe('medium');
  });
});
