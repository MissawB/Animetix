/**
 * Le moteur de dessin de Sketchix, sans DOM : il reçoit un contexte 2D (ou un
 * faux en test) et ne connaît ni React ni les pointer events. Papier blanc —
 * ce n'est pas un choix de thème : CCIP est calibré sur des images à fond
 * blanc (voir adapters/inference/ccip_vision.py).
 *
 * Encres (2026-09-18) : douze couleurs fixes, le noir en premier, et un seau
 * de remplissage. Mesure 3 de la calibration (spec v2 §9) : sur du trait
 * noir seul, CCIP ne lit pas l'identité d'un personnage (bon personnage 0,61,
 * autre personnage 0,57, gribouillis 0,55) ; avec des aplats colorés, il la
 * lit (0,93 contre 0,35). La palette est bornée pour rester mesurable.
 */
export interface SketchContext {
  lineWidth: number;
  strokeStyle: string;
  fillStyle: string;
  lineCap: CanvasLineCap;
  lineJoin: CanvasLineJoin;
  fillRect(x: number, y: number, w: number, h: number): void;
  beginPath(): void;
  moveTo(x: number, y: number): void;
  lineTo(x: number, y: number): void;
  stroke(): void;
  getImageData(x: number, y: number, w: number, h: number): ImageData;
  putImageData(d: ImageData, x: number, y: number): void;
}

export type Tool = 'pen' | 'eraser' | 'fill';
export const PEN_WIDTHS = [3, 6, 12] as const;
export const PAPER = '#ffffff';
export const INK = '#000000';
/** Ce que CCIP lit dans un personnage : cheveux, yeux, vêtement. */
export const PALETTE = [
  INK,
  '#f5f0e6', // cheveux clairs / peau
  '#8d8d8d',
  '#e53935',
  '#fb8c00',
  '#fdd835',
  '#43a047',
  '#1e88e5',
  '#283593',
  '#8e24aa',
  '#ec407a',
  '#6d4c41',
] as const;
export type Ink = (typeof PALETTE)[number] | string;
/** Tolérance du seau (distance de Manhattan RGB) : absorbe l'anticrénelage
 *  d'un trait sans sauter par-dessus. */
const FILL_TOLERANCE = 48;

function hexToRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export class SketchEngine {
  tool: Tool = 'pen';
  width: number = PEN_WIDTHS[1];
  ink: Ink = INK;
  private undoStack: ImageData[] = [];
  private drawing = false;
  private last: { x: number; y: number } | null = null;

  constructor(
    private readonly ctx: SketchContext,
    readonly size = 512,
    private readonly maxUndo = 30,
  ) {
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    this.paint();
  }

  get canUndo(): boolean {
    return this.undoStack.length > 0;
  }
  get isDrawing(): boolean {
    return this.drawing;
  }

  private paint(): void {
    this.ctx.fillStyle = PAPER;
    this.ctx.fillRect(0, 0, this.size, this.size);
  }

  private snapshot(): void {
    this.undoStack.push(this.ctx.getImageData(0, 0, this.size, this.size));
    if (this.undoStack.length > this.maxUndo) this.undoStack.shift();
  }

  clear(): void {
    this.snapshot();
    this.paint();
  }

  beginStroke(x: number, y: number): void {
    this.snapshot();
    this.drawing = true;
    this.last = { x, y };
    this.ctx.strokeStyle = this.tool === 'eraser' ? PAPER : this.ink;
    this.ctx.lineWidth = this.tool === 'eraser' ? this.width * 2 : this.width;
    // Un point isolé doit laisser une trace : segment de longueur nulle.
    this.segment(x, y, x, y);
  }

  extendStroke(x: number, y: number): void {
    if (!this.drawing || !this.last) return;
    this.segment(this.last.x, this.last.y, x, y);
    this.last = { x, y };
  }

  endStroke(): void {
    this.drawing = false;
    this.last = null;
  }

  /**
   * Seau : remplit la zone contiguë au point (x, y) avec l'encre courante.
   * Diffusion à 4 voisins sur les pixels du contexte, bornée par la tolérance ;
   * un trait noir tient. Ne fait rien si le point est déjà de cette encre.
   */
  fill(x: number, y: number): void {
    const img = this.ctx.getImageData(0, 0, this.size, this.size);
    const { data, width, height } = img;
    const sx = Math.max(0, Math.min(width - 1, Math.floor(x)));
    const sy = Math.max(0, Math.min(height - 1, Math.floor(y)));
    const target = hexToRgb(this.ink);
    const at = (px: number, py: number) => (py * width + px) * 4;
    const seed = at(sx, sy);
    const from: [number, number, number] = [data[seed], data[seed + 1], data[seed + 2]];
    const same = (a: [number, number, number], b: [number, number, number]) =>
      Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]) <= FILL_TOLERANCE;
    if (same(from, target)) return;
    this.snapshot();
    const seen = new Uint8Array(width * height);
    const stack = [sy * width + sx];
    while (stack.length) {
      const idx = stack.pop() as number;
      if (seen[idx]) continue;
      seen[idx] = 1;
      const i = idx * 4;
      if (!same([data[i], data[i + 1], data[i + 2]], from)) continue;
      data[i] = target[0];
      data[i + 1] = target[1];
      data[i + 2] = target[2];
      data[i + 3] = 255;
      const px = idx % width;
      const py = (idx - px) / width;
      if (px > 0) stack.push(idx - 1);
      if (px < width - 1) stack.push(idx + 1);
      if (py > 0) stack.push(idx - width);
      if (py < height - 1) stack.push(idx + width);
    }
    this.ctx.putImageData(img, 0, 0);
  }

  undo(): boolean {
    const prev = this.undoStack.pop();
    if (!prev) return false;
    this.ctx.putImageData(prev, 0, 0);
    return true;
  }

  private segment(x0: number, y0: number, x1: number, y1: number): void {
    this.ctx.beginPath();
    this.ctx.moveTo(x0, y0);
    this.ctx.lineTo(x1, y1);
    this.ctx.stroke();
  }
}
