/* Régression : `paintLink` interpolait `rgba(244 + 9h, 241 - 56h, 232 - 213h, …)`
 * en dur — des canaux qui « ressemblaient » aux triplets de nuit de
 * `useThemeInk` sans jamais s'écrire comme une couleur, donc invisibles au
 * grep. Ce test capture le vrai `strokeStyle` produit par le `paintLink` réel
 * de `CharacterGraph.tsx` (pas une réimplémentation) pour les deux thèmes, et
 * prouve qu'il varie désormais avec le thème plutôt que de rester figé sur
 * les valeurs de nuit. */
import React from 'react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, act } from '@testing-library/react';

vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (_key: string, fallback?: string) => fallback ?? _key }),
}));
vi.mock('react-router-dom', () => ({
  useNavigate: () => vi.fn(),
}));
vi.mock('../../../../features/media/hooks/useCharacterGraph', () => ({
  useCharacterGraph: () => ({
    data: {
      nodes: [
        { id: 'a', name: 'A', popularity: 10 },
        { id: 'b', name: 'B', popularity: 5 },
      ],
      links: [{ source: 'a', target: 'b' }],
    },
    isLoading: false,
    isError: false,
  }),
}));

let capturedLinkCanvasObject: ((link: unknown, ctx: unknown) => void) | undefined;
vi.mock('../../../../components/LazyForceGraph2D', () => ({
  default: (props: Record<string, unknown>) => {
    capturedLinkCanvasObject = props.linkCanvasObject as typeof capturedLinkCanvasObject;
    return null;
  },
}));

import { CharacterGraph } from '../CharacterGraph';

// jsdom n'implémente pas ResizeObserver
class StubResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
(globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver = StubResizeObserver;

function makeCtx() {
  return {
    beginPath: vi.fn(),
    moveTo: vi.fn(),
    lineTo: vi.fn(),
    stroke: vi.fn(),
    strokeStyle: '',
    lineWidth: 0,
  } as unknown as CanvasRenderingContext2D;
}

afterEach(() => {
  document.documentElement.removeAttribute('data-bs-theme');
});

describe('CharacterGraph paintLink — preuve par mutation', () => {
  it('produit des triplets DIFFERENTS entre theme nuit et theme matin, a h fige', async () => {
    const { container } = render(<CharacterGraph mediaType="Anime" itemId="1" />);
    const host = container.firstElementChild as HTMLDivElement;

    // -- thème nuit --
    await act(async () => {
      host.style.setProperty('--color-text', '244 241 232');
      host.style.setProperty('--color-warning-ink', '253 185 19');
      document.documentElement.setAttribute('data-bs-theme', 'dark');
    });
    const linkDark = { source: { id: 'a', x: 0, y: 0 }, target: { id: 'b', x: 10, y: 10 }, __h: 1 };
    const ctxDark = makeCtx();
    capturedLinkCanvasObject?.(linkDark, ctxDark);
    const dark = (ctxDark as unknown as { strokeStyle: string }).strokeStyle;

    // -- thème matin --
    await act(async () => {
      host.style.setProperty('--color-text', '22 21 15');
      host.style.setProperty('--color-warning-ink', '122 83 0');
      document.documentElement.setAttribute('data-bs-theme', 'light');
    });
    const linkLight = {
      source: { id: 'a', x: 0, y: 0 },
      target: { id: 'b', x: 10, y: 10 },
      __h: 1,
    };
    const ctxLight = makeCtx();
    capturedLinkCanvasObject?.(linkLight, ctxLight);
    const light = (ctxLight as unknown as { strokeStyle: string }).strokeStyle;

    // valeurs figées et vérifiées manuellement (r0 + (r1-r0)*0.75 par canal) :
    // nuit  text(244,241,232) -> warningInk(253,185,19)
    // matin text(22,21,15)    -> warningInk(122,83,0)
    expect(dark).toBe('rgba(250.75, 199, 72.25, 0.5725)');
    expect(light).toBe('rgba(97, 67.5, 3.75, 0.5725)');
    expect(dark).not.toBe(light);
    expect(light).not.toContain('244');
    expect(light).not.toContain('241');
    expect(light).not.toContain('232');
    expect(light).not.toContain('253');
    expect(light).not.toContain('185');
  });
});
