import { renderHook, act } from '@testing-library/react';
import { describe, it, expect, afterEach } from 'vitest';
import { useThemeInk } from '../useThemeInk';

/** Monte un hôte portant des variables inline : jsdom ne charge pas index.css,
 *  donc les tokens doivent être posés à la main pour tester la résolution. */
function mountHost(vars: Record<string, string>): HTMLDivElement {
  const el = document.createElement('div');
  for (const [k, v] of Object.entries(vars)) el.style.setProperty(k, v);
  document.body.appendChild(el);
  return el;
}

afterEach(() => {
  document.body.innerHTML = '';
  document.documentElement.removeAttribute('data-bs-theme');
  document.documentElement.removeAttribute('style');
});

describe('useThemeInk', () => {
  it("résout un token depuis l'élément référencé, pas depuis <html>", () => {
    // <html> annonce l'édition du matin, le sous-arbre force la nuit.
    document.documentElement.style.setProperty('--color-bg', '231 231 225');
    const host = mountHost({ '--color-bg': '11 12 16' });
    const ref = { current: host };

    const { result } = renderHook(() => useThemeInk(ref));

    expect(result.current.bg).toBe('rgb(11 12 16)');
  });

  it('a() rend la forme rgba classique acceptée par canvas', () => {
    const host = mountHost({ '--color-text': '244 241 232' });
    const { result } = renderHook(() => useThemeInk({ current: host }));

    expect(result.current.a('text', 0.08)).toBe('rgba(244, 241, 232, 0.08)');
  });

  it('channels() rend le triplet en nombres pour les interpolations canal par canal', () => {
    const host = mountHost({ '--color-warning-ink': '122 83 0' });
    const { result } = renderHook(() => useThemeInk({ current: host }));

    expect(result.current.channels('warningInk')).toEqual([122, 83, 0]);
  });

  it('channels() retombe aussi sur la table de nuit quand la variable est absente', () => {
    const host = mountHost({});
    const { result } = renderHook(() => useThemeInk({ current: host }));

    expect(result.current.channels('text')).toEqual([244, 241, 232]);
  });

  it('retombe sur la table de nuit quand la variable est absente', () => {
    // jsdom sans index.css : getPropertyValue rend ''. Sans repli, les
    // consommateurs canvas/Plotly recevraient une couleur vide.
    const host = mountHost({});
    const { result } = renderHook(() => useThemeInk({ current: host }));

    expect(result.current.warningInk).toBe('rgb(253 185 19)');
    expect(result.current.bg).toBe('rgb(11 12 16)');
  });

  it('se re-résout quand data-bs-theme change sur <html>', async () => {
    const host = mountHost({ '--color-text': '244 241 232' });
    const { result } = renderHook(() => useThemeInk({ current: host }));
    expect(result.current.text).toBe('rgb(244 241 232)');

    await act(async () => {
      host.style.setProperty('--color-text', '22 21 15');
      document.documentElement.setAttribute('data-bs-theme', 'light');
    });

    expect(result.current.text).toBe('rgb(22 21 15)');
  });

  it('se résout même quand ref.current est encore null au premier rendu (montage différé)', () => {
    // Séquence réelle d'`ArchetypeNexusPage`/`AIUsagePage`/`StrategyLabPage` :
    // le ref est déclaré avant que l'élément porteur existe (early return
    // isLoading/isError, `{result && <div ref={...}>}` avec `result` encore
    // null). Un effet gardé par `[ref]` (stable via useRef) ne se
    // redéclencherait jamais après ce premier commit à `ref.current === null`.
    const ref: { current: HTMLDivElement | null } = { current: null };
    const { result, rerender } = renderHook(() => useThemeInk(ref));

    // Premier rendu : rien à lire sur l'élément, repli de nuit attendu.
    expect(result.current.warningInk).toBe('rgb(253 185 19)');

    // L'élément monte ensuite (le graphique apparaît), avec les valeurs du
    // thème réellement actif.
    const host = mountHost({ '--color-warning-ink': '10 20 30' });
    ref.current = host;
    rerender();

    expect(result.current.warningInk).toBe('rgb(10 20 30)');
  });

  it("garde la même identité d'objet tant que le thème ne change pas", () => {
    const host = mountHost({ '--color-bg': '11 12 16' });
    const { result, rerender } = renderHook(() => useThemeInk({ current: host }));
    const first = result.current;

    rerender();

    // Les peintres force-graph sont mémoïsés sur cet objet : une identité
    // neuve à chaque rendu ferait repeindre le canvas à chaque frame.
    expect(result.current).toBe(first);
  });
});
