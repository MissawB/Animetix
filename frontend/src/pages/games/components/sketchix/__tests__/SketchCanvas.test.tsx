import '@testing-library/jest-dom';
import React, { createRef } from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { SketchCanvas, type SketchCanvasHandle } from '../SketchCanvas';

const ops: string[] = [];
const fake = {
  lineWidth: 1,
  strokeStyle: '',
  fillStyle: '',
  lineCap: 'butt',
  lineJoin: 'miter',
  fillRect: () => ops.push('fillRect'),
  beginPath: () => ops.push('beginPath'),
  moveTo: (x: number, y: number) => ops.push(`moveTo(${x},${y})`),
  lineTo: (x: number, y: number) => ops.push(`lineTo(${x},${y})`),
  stroke: () => ops.push(`stroke ${fake.strokeStyle}`),
  getImageData: () => ({ data: new Uint8ClampedArray(1), width: 1, height: 1 }),
  putImageData: () => ops.push('put'),
  drawImage: () => ops.push('drawImage'),
  scale: () => ops.push('scale'),
};

describe('SketchCanvas', () => {
  beforeEach(() => {
    ops.length = 0;
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(
      fake as unknown as CanvasRenderingContext2D,
    );
    vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockImplementation(
      (type?: string) => `data:${type ?? 'image/png'};base64,QQ==`,
    );
    vi.spyOn(HTMLCanvasElement.prototype, 'getBoundingClientRect').mockReturnValue({
      left: 0,
      top: 0,
      width: 256,
      height: 256,
    } as DOMRect);
  });
  afterEach(() => vi.restoreAllMocks());

  it('convertit les pointer events en traits dans le repère 512', () => {
    render(<SketchCanvas locked={false} />);
    const canvas = screen.getByRole('img', { name: /zone de dessin/i });
    fireEvent.pointerDown(canvas, { pointerId: 1, clientX: 64, clientY: 64, buttons: 1 });
    fireEvent.pointerMove(canvas, { pointerId: 1, clientX: 128, clientY: 128, buttons: 1 });
    fireEvent.pointerUp(canvas, { pointerId: 1 });
    expect(ops).toContain('moveTo(128,128)');
    expect(ops).toContain('lineTo(256,256)');
  });

  it('ignore un second pointeur pendant un trait', () => {
    render(<SketchCanvas locked={false} />);
    const canvas = screen.getByRole('img', { name: /zone de dessin/i });
    fireEvent.pointerDown(canvas, { pointerId: 1, clientX: 0, clientY: 0, buttons: 1 });
    fireEvent.pointerMove(canvas, { pointerId: 2, clientX: 50, clientY: 50, buttons: 1 });
    expect(ops).not.toContain('lineTo(100,100)');
  });

  it('verrouillé : aucun trait, outils désactivés', () => {
    render(<SketchCanvas locked />);
    const canvas = screen.getByRole('img', { name: /zone de dessin/i });
    const before = ops.length;
    fireEvent.pointerDown(canvas, { pointerId: 1, clientX: 10, clientY: 10, buttons: 1 });
    expect(ops.length).toBe(before);
    expect(screen.getByRole('button', { name: /annuler/i })).toBeDisabled();
  });

  it('expose toPngDataUrl et une vignette JPEG', () => {
    const ref = createRef<SketchCanvasHandle>();
    render(<SketchCanvas ref={ref} locked={false} />);
    expect(ref.current!.toPngDataUrl()).toBe('data:image/png;base64,QQ==');
    expect(ref.current!.toThumbnailDataUrl(128)).toBe('data:image/jpeg;base64,QQ==');
  });

  it('la barre d’outils change l’outil et la largeur', () => {
    render(<SketchCanvas locked={false} />);
    fireEvent.click(screen.getByRole('button', { name: /gomme/i }));
    expect(screen.getByRole('button', { name: /gomme/i })).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(screen.getByRole('button', { name: /trait épais/i }));
    expect(screen.getByRole('button', { name: /trait épais/i })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  it('ignore devicePixelRatio : le canevas reste 512×512 sans mise à l’échelle du contexte', () => {
    const original = window.devicePixelRatio;
    Object.defineProperty(window, 'devicePixelRatio', { value: 2, configurable: true });
    try {
      render(<SketchCanvas locked={false} />);
      const canvas = screen.getByRole('img', { name: /zone de dessin/i }) as HTMLCanvasElement;
      expect(canvas.width).toBe(512);
      expect(canvas.height).toBe(512);
      expect(ops).not.toContain('scale');
    } finally {
      Object.defineProperty(window, 'devicePixelRatio', { value: original, configurable: true });
    }
  });

  // ── Couleur (2026-09-18) ──────────────────────────────────────────────────

  it('propose douze encres, le noir sélectionné par défaut', () => {
    render(<SketchCanvas locked={false} />);
    const inks = screen.getAllByRole('radio', { name: /encre/i });
    expect(inks).toHaveLength(12);
    expect(inks[0]).toHaveAttribute('aria-checked', 'true');
  });

  it('choisir une encre change la couleur du trait suivant', () => {
    render(<SketchCanvas locked={false} />);
    fireEvent.click(screen.getAllByRole('radio', { name: /encre/i })[3]);
    const canvas = screen.getByRole('img', { name: /zone de dessin/i });
    fireEvent.pointerDown(canvas, { pointerId: 1, clientX: 10, clientY: 10 });
    fireEvent.pointerUp(canvas, { pointerId: 1 });
    expect(ops.some((o) => o === 'stroke #e53935')).toBe(true);
  });

  it('le seau remplit au clic au lieu de tracer', () => {
    render(<SketchCanvas locked={false} />);
    fireEvent.click(screen.getByRole('button', { name: /seau/i }));
    expect(screen.getByRole('button', { name: /seau/i })).toHaveAttribute('aria-pressed', 'true');
    const canvas = screen.getByRole('img', { name: /zone de dessin/i });
    fireEvent.pointerDown(canvas, { pointerId: 1, clientX: 10, clientY: 10 });
    fireEvent.pointerUp(canvas, { pointerId: 1 });
    expect(ops.filter((o) => o.startsWith('moveTo')).length).toBe(0);
    expect(ops.filter((o) => o === 'put').length).toBe(1);
  });

  it('verrouillé : les encres sont désactivées', () => {
    render(<SketchCanvas locked />);
    for (const r of screen.getAllByRole('radio', { name: /encre/i })) expect(r).toBeDisabled();
  });
});
