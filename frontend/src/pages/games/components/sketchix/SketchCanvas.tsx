import React, {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from 'react';
import { useTranslation } from 'react-i18next';
import { Eraser, PaintBucket, Pencil, RotateCcw, Trash2 } from 'lucide-react';
import {
  INK,
  PALETTE,
  PEN_WIDTHS,
  SketchEngine,
  type Ink,
  type SketchContext,
  type Tool,
} from './sketchEngine';

export const CANVAS_SIZE = 512;

export interface SketchCanvasHandle {
  toPngDataUrl(): string;
  toThumbnailDataUrl(size?: number): string;
  clear(): void;
}

interface Props {
  locked: boolean;
  className?: string;
}

const toolBtn = (active: boolean) =>
  `px-3 py-2 rounded-lg border text-[11px] font-black uppercase tracking-widest transition-colors ${
    active
      ? 'bg-surface-text text-surface-card border-surface-text'
      : 'border-surface-text/15 text-surface-muted hover:text-surface-text'
  } disabled:opacity-40 disabled:cursor-not-allowed`;

/**
 * Le papier. Canvas 512×512 logique, mis à l'échelle par CSS seule ; un seul
 * pointeur actif à la fois (le second doigt d'un tactile ne trace pas). Le
 * moteur (sketchEngine.ts) porte toute la logique.
 */
export const SketchCanvas = forwardRef<SketchCanvasHandle, Props>(
  ({ locked, className = '' }, ref) => {
    const { t } = useTranslation();
    const canvasRef = useRef<HTMLCanvasElement>(null);
    const engineRef = useRef<SketchEngine | null>(null);
    const pointerRef = useRef<number | null>(null);
    const [tool, setTool] = useState<Tool>('pen');
    const [width, setWidth] = useState<number>(PEN_WIDTHS[1]);
    const [ink, setInk] = useState<Ink>(INK);
    const [canUndo, setCanUndo] = useState(false);

    useEffect(() => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      // Pas de devicePixelRatio ici : le modèle et le serveur de notation
      // reçoivent exactement ce bitmap 512×512 (le serveur refuse tout envoi
      // plus grand) ; les instantanés d'annulation (getImageData/putImageData,
      // sketchEngine.ts) doivent porter sur la même grille que le canevas.
      canvas.width = CANVAS_SIZE;
      canvas.height = CANVAS_SIZE;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      // CanvasRenderingContext2D.strokeStyle/fillStyle acceptent aussi
      // CanvasGradient | CanvasPattern ; SketchContext ne retient que le
      // sous-ensemble string dont le moteur a besoin (voir sketchEngine.ts).
      engineRef.current = new SketchEngine(ctx as unknown as SketchContext, CANVAS_SIZE);
    }, []);

    useEffect(() => {
      if (engineRef.current) {
        engineRef.current.tool = tool;
        engineRef.current.width = width;
        engineRef.current.ink = ink;
      }
    }, [tool, width, ink]);

    const toLocal = useCallback((e: React.PointerEvent<HTMLCanvasElement>) => {
      const rect = e.currentTarget.getBoundingClientRect();
      return {
        x: ((e.clientX - rect.left) / rect.width) * CANVAS_SIZE,
        y: ((e.clientY - rect.top) / rect.height) * CANVAS_SIZE,
      };
    }, []);

    const onDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
      if (locked || !engineRef.current || pointerRef.current !== null) return;
      pointerRef.current = e.pointerId;
      e.currentTarget.setPointerCapture?.(e.pointerId);
      const { x, y } = toLocal(e);
      if (tool === 'fill') {
        // Le seau est un clic, pas un trait : rien à suivre au pointeur.
        engineRef.current.fill(x, y);
        pointerRef.current = null;
        setCanUndo(!!engineRef.current.canUndo);
        return;
      }
      engineRef.current.beginStroke(x, y);
      setCanUndo(true);
    };
    const onMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
      if (!engineRef.current || pointerRef.current !== e.pointerId) return;
      const { x, y } = toLocal(e);
      engineRef.current.extendStroke(x, y);
    };
    const onUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
      if (pointerRef.current !== e.pointerId) return;
      pointerRef.current = null;
      engineRef.current?.endStroke();
    };

    // Les refs fermées sur (canvasRef, engineRef) sont stables : pas besoin de
    // recréer le handle à chaque rendu.
    useImperativeHandle(
      ref,
      () => ({
        toPngDataUrl: () => canvasRef.current?.toDataURL('image/png') ?? '',
        toThumbnailDataUrl: (size = 128) => {
          const src = canvasRef.current;
          if (!src) return '';
          const off = document.createElement('canvas');
          off.width = size;
          off.height = size;
          const ctx = off.getContext('2d');
          if (!ctx) return '';
          ctx.drawImage(src, 0, 0, size, size);
          return off.toDataURL('image/jpeg', 0.6);
        },
        clear: () => {
          engineRef.current?.clear();
          setCanUndo(true);
        },
      }),
      [],
    );

    return (
      <div className={`flex flex-col gap-3 ${className}`}>
        <canvas
          ref={canvasRef}
          role="img"
          aria-label={t('games.sketchix.canvas.label', 'Zone de dessin')}
          className={`w-full max-w-[512px] aspect-square rounded-xl border-2 border-surface-text/20 touch-none select-none ${locked ? 'cursor-not-allowed opacity-80' : 'cursor-crosshair'}`}
          onPointerDown={onDown}
          onPointerMove={onMove}
          onPointerUp={onUp}
          onPointerCancel={onUp}
          onPointerLeave={onUp}
        />
        <div
          className="flex flex-wrap gap-2"
          role="toolbar"
          aria-label={t('games.sketchix.canvas.tools', 'Outils')}
        >
          <button
            type="button"
            className={toolBtn(tool === 'pen')}
            aria-pressed={tool === 'pen'}
            disabled={locked}
            onClick={() => setTool('pen')}
          >
            <Pencil className="w-4 h-4 inline mr-1" /> {t('games.sketchix.canvas.pen', 'Crayon')}
          </button>
          <button
            type="button"
            className={toolBtn(tool === 'eraser')}
            aria-pressed={tool === 'eraser'}
            disabled={locked}
            onClick={() => setTool('eraser')}
          >
            <Eraser className="w-4 h-4 inline mr-1" /> {t('games.sketchix.canvas.eraser', 'Gomme')}
          </button>
          <button
            type="button"
            className={toolBtn(tool === 'fill')}
            aria-pressed={tool === 'fill'}
            disabled={locked}
            onClick={() => setTool('fill')}
          >
            <PaintBucket className="w-4 h-4 inline mr-1" />{' '}
            {t('games.sketchix.canvas.fill', 'Seau')}
          </button>
          {PEN_WIDTHS.map((w, i) => (
            <button
              key={w}
              type="button"
              className={toolBtn(width === w)}
              aria-pressed={width === w}
              disabled={locked}
              onClick={() => setWidth(w)}
              aria-label={
                [
                  t('games.sketchix.canvas.thin', 'Trait fin'),
                  t('games.sketchix.canvas.medium', 'Trait moyen'),
                  t('games.sketchix.canvas.thick', 'Trait épais'),
                ][i]
              }
            >
              <span
                className="inline-block rounded-full bg-current"
                style={{ width: w + 2, height: w + 2 }}
                aria-hidden
              />
            </button>
          ))}
          <button
            type="button"
            className={toolBtn(false)}
            disabled={locked || !canUndo}
            onClick={() => {
              engineRef.current?.undo();
              setCanUndo(!!engineRef.current?.canUndo);
            }}
          >
            <RotateCcw className="w-4 h-4 inline mr-1" />{' '}
            {t('games.sketchix.canvas.undo', 'Annuler')}
          </button>
          <button
            type="button"
            className={toolBtn(false)}
            disabled={locked}
            onClick={() => {
              engineRef.current?.clear();
              setCanUndo(true);
            }}
          >
            <Trash2 className="w-4 h-4 inline mr-1" /> {t('games.sketchix.canvas.clear', 'Effacer')}
          </button>
        </div>
        <div
          className="flex flex-wrap gap-2"
          role="radiogroup"
          aria-label={t('games.sketchix.canvas.inks', 'Encres')}
        >
          {PALETTE.map((c) => (
            <button
              key={c}
              type="button"
              role="radio"
              aria-checked={ink === c}
              aria-label={t('games.sketchix.canvas.ink', 'Encre {{color}}', { color: c })}
              disabled={locked}
              onClick={() => {
                setInk(c);
                if (tool === 'eraser') setTool('pen');
              }}
              className={`w-7 h-7 rounded-full border-2 transition-transform ${
                ink === c ? 'border-surface-text scale-110' : 'border-surface-text/20'
              } disabled:opacity-40 disabled:cursor-not-allowed`}
              style={{ backgroundColor: c }}
            />
          ))}
        </div>
      </div>
    );
  },
);
SketchCanvas.displayName = 'SketchCanvas';
