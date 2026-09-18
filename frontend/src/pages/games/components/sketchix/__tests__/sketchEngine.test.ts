import { describe, it, expect } from 'vitest';
import { INK, PALETTE, SketchEngine, type SketchContext } from '../sketchEngine';

/** Faux contexte : enregistre les opérations, simule getImageData par un jeton. */
function fakeCtx() {
  const ops: string[] = [];
  let snapshot = 0;
  const ctx = {
    lineWidth: 1,
    strokeStyle: '',
    fillStyle: '',
    lineCap: 'butt',
    lineJoin: 'miter',
    fillRect: (...a: number[]) => ops.push(`fillRect(${a.join(',')}) ${ctx.fillStyle}`),
    beginPath: () => ops.push('beginPath'),
    moveTo: (x: number, y: number) => ops.push(`moveTo(${x},${y})`),
    lineTo: (x: number, y: number) => ops.push(`lineTo(${x},${y})`),
    stroke: () => ops.push(`stroke w=${ctx.lineWidth} ${ctx.strokeStyle}`),
    getImageData: () =>
      ({ data: new Uint8ClampedArray([++snapshot]), width: 1, height: 1 }) as unknown as ImageData,
    putImageData: (d: ImageData) => ops.push(`put#${d.data[0]}`),
  } as unknown as SketchContext & { fillStyle: string; strokeStyle: string; lineWidth: number };
  return { ctx, ops };
}

describe('SketchEngine', () => {
  it('démarre sur un papier blanc 512×512', () => {
    const { ctx, ops } = fakeCtx();
    new SketchEngine(ctx, 512);
    expect(ops[0]).toBe('fillRect(0,0,512,512) #ffffff');
  });

  it('trace un trait noir de la largeur courante', () => {
    const { ctx, ops } = fakeCtx();
    const e = new SketchEngine(ctx, 512);
    e.width = 6;
    e.beginStroke(10, 10);
    e.extendStroke(20, 25);
    e.endStroke();
    expect(ops).toContain('moveTo(10,10)');
    expect(ops).toContain('lineTo(20,25)');
    expect(ops.some((o) => o === 'stroke w=6 #000000')).toBe(true);
    expect(e.isDrawing).toBe(false);
  });

  it('la gomme trace en blanc, plus large', () => {
    const { ctx, ops } = fakeCtx();
    const e = new SketchEngine(ctx, 512);
    e.tool = 'eraser';
    e.width = 6;
    e.beginStroke(0, 0);
    e.extendStroke(1, 1);
    e.endStroke();
    expect(ops.some((o) => o === 'stroke w=12 #ffffff')).toBe(true);
  });

  it('extendStroke sans beginStroke ne dessine rien', () => {
    const { ctx, ops } = fakeCtx();
    const e = new SketchEngine(ctx, 512);
    const before = ops.length;
    e.extendStroke(5, 5);
    expect(ops.length).toBe(before);
  });

  it('annuler restaure le dernier instantané, borné à maxUndo', () => {
    const { ctx, ops } = fakeCtx();
    const e = new SketchEngine(ctx, 512, 2);
    expect(e.canUndo).toBe(false);
    for (let i = 0; i < 3; i++) {
      e.beginStroke(i, i);
      e.endStroke();
    }
    expect(e.undo()).toBe(true);
    expect(e.undo()).toBe(true);
    expect(e.undo()).toBe(false);
    // 3 instantanés pris (#1,#2,#3), pile bornée à 2 → on restaure #3 puis #2, jamais #1
    expect(ops.filter((o) => o.startsWith('put#'))).toEqual(['put#3', 'put#2']);
  });

  it('clear prend un instantané puis blanchit', () => {
    const { ctx, ops } = fakeCtx();
    const e = new SketchEngine(ctx, 512);
    e.clear();
    expect(ops.filter((o) => o.startsWith('fillRect')).length).toBe(2);
    expect(e.canUndo).toBe(true);
  });

  // ── Couleur (2026-09-18) ──────────────────────────────────────────────────
  // Mesure 3 de la calibration : sur du trait noir CCIP ne lit pas l'identité
  // (bon personnage 0,61, autre 0,57) ; avec des aplats colorés il la lit
  // (0,93 contre 0,35). La palette est fixe, le noir en premier.

  it('la palette est fixe, douze encres, le noir en premier', () => {
    expect(PALETTE.length).toBe(12);
    expect(PALETTE[0]).toBe(INK);
    expect(new Set(PALETTE).size).toBe(12);
    for (const c of PALETTE) expect(c).toMatch(/^#[0-9a-f]{6}$/);
  });

  it("le crayon trace avec l'encre choisie, la gomme reste blanche", () => {
    const { ctx, ops } = fakeCtx();
    const e = new SketchEngine(ctx, 512);
    e.ink = '#e53935';
    e.width = 3;
    e.beginStroke(0, 0);
    e.endStroke();
    expect(ops.some((o) => o === 'stroke w=3 #e53935')).toBe(true);
    e.tool = 'eraser';
    e.beginStroke(1, 1);
    e.endStroke();
    expect(ops.some((o) => o === 'stroke w=6 #ffffff')).toBe(true);
  });

  it("le seau remplit la zone contiguë avec l'encre, sans franchir un trait", () => {
    // Papier 4×4 : une ligne noire verticale en x=2 sépare gauche et droite.
    const px = new Uint8ClampedArray(4 * 4 * 4).fill(255);
    for (let y = 0; y < 4; y++) {
      const i = (y * 4 + 2) * 4;
      px[i] = px[i + 1] = px[i + 2] = 0;
    }
    const putCalls: ImageData[] = [];
    const ctx = {
      lineWidth: 1,
      strokeStyle: '',
      fillStyle: '',
      lineCap: 'butt',
      lineJoin: 'miter',
      fillRect: () => undefined,
      beginPath: () => undefined,
      moveTo: () => undefined,
      lineTo: () => undefined,
      stroke: () => undefined,
      getImageData: () => ({ data: px, width: 4, height: 4 }) as unknown as ImageData,
      putImageData: (d: ImageData) => putCalls.push(d),
    } as unknown as SketchContext;
    const e = new SketchEngine(ctx, 4);
    e.ink = '#1e88e5';
    e.tool = 'fill';
    e.fill(0, 0);
    const out = putCalls.at(-1)!.data;
    const rgb = (x: number, y: number) =>
      Array.from(out.slice((y * 4 + x) * 4, (y * 4 + x) * 4 + 3));
    expect(rgb(0, 0)).toEqual([0x1e, 0x88, 0xe5]);
    expect(rgb(1, 3)).toEqual([0x1e, 0x88, 0xe5]);
    expect(rgb(2, 1)).toEqual([0, 0, 0]); // le trait tient
    expect(rgb(3, 3)).toEqual([255, 255, 255]); // l'autre côté est intact
    expect(e.canUndo).toBe(true);
  });

  it('le seau ne fait rien sur un pixel déjà de cette encre', () => {
    const px = new Uint8ClampedArray(2 * 2 * 4).fill(255);
    let puts = 0;
    const ctx = {
      lineWidth: 1,
      strokeStyle: '',
      fillStyle: '',
      lineCap: 'butt',
      lineJoin: 'miter',
      fillRect: () => undefined,
      beginPath: () => undefined,
      moveTo: () => undefined,
      lineTo: () => undefined,
      stroke: () => undefined,
      getImageData: () => ({ data: px, width: 2, height: 2 }) as unknown as ImageData,
      putImageData: () => puts++,
    } as unknown as SketchContext;
    const e = new SketchEngine(ctx, 2);
    e.ink = '#ffffff';
    e.fill(1, 1);
    expect(puts).toBe(0);
    expect(e.canUndo).toBe(false);
  });
});
