/**
 * Le moteur de dessin de Sketchix, sans DOM : il reçoit un contexte 2D (ou un
 * faux en test) et ne connaît ni React ni les pointer events. Papier blanc,
 * encre noire — ce n'est pas un choix de thème : CCIP est calibré sur des
 * images à fond blanc (voir adapters/inference/ccip_vision.py).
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

export type Tool = 'pen' | 'eraser';
export const PEN_WIDTHS = [3, 6, 12] as const;
export const PAPER = '#ffffff';
export const INK = '#000000';

export class SketchEngine {
  tool: Tool = 'pen';
  width: number = PEN_WIDTHS[1];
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
    this.ctx.strokeStyle = this.tool === 'eraser' ? PAPER : INK;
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
