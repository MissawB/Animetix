import { describe, it, expect } from 'vitest';
import { SketchEngine, type SketchContext } from '../sketchEngine';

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
});
