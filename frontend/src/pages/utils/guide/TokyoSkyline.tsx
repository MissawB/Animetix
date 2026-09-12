import React from 'react';

/** Le skyline de Tokyo : types, constantes et une silhouette par repère. */

export type Landmark =
  | 'skytree'
  | 'tokyoTower'
  | 'cocoon'
  | 'twin'
  | 'mori'
  | 'scramble'
  | 'docomo'
  | 'sunshine'
  | 'nakagin'
  | 'station'
  | 'bigSight'
  | 'bridge';

export interface Tower {
  key: string;
  landmark: Landmark;
  x: number;
  w: number;
  h: number;
  stamp: string;
  name: string;
  to: string;
  lede: string;
  rows: { term: string; detail: string }[];
}

export const SKY_W = 1400;
export const GROUND = 400;

/** Une silhouette de Tokyo par jeu, en formes simples. `lit` allume les fenêtres. */
export const Silhouette: React.FC<{
  tower: Tower;
  lit: boolean;
  ink: string;
  paper: string;
  glow: string;
}> = ({ tower, lit, ink, paper, glow }) => {
  const { x, w, h, landmark } = tower;
  const top = GROUND - h;
  const cx = x + w / 2;
  const shu = 'rgb(var(--color-accent-ink))';
  const body = { fill: paper, stroke: ink, strokeWidth: 2 } as const;
  const red = { fill: paper, stroke: shu, strokeWidth: 2.5 } as const;
  const litFill = { fill: 'url(#guide-windows)', opacity: lit ? 0.9 : 0 } as const;

  switch (landmark) {
    case 'skytree': {
      const shaft = `${cx - 22},${GROUND} ${cx + 22},${GROUND} ${cx + 8},${top + 60} ${cx - 8},${top + 60}`;
      return (
        <>
          <polygon points={shaft} {...body} />
          <polygon points={shaft} {...litFill} />
          <line
            x1={cx - 16}
            y1={GROUND - 40}
            x2={cx + 12}
            y2={top + 120}
            stroke={ink}
            strokeWidth="1"
          />
          <line
            x1={cx + 16}
            y1={GROUND - 40}
            x2={cx - 12}
            y2={top + 120}
            stroke={ink}
            strokeWidth="1"
          />
          <ellipse cx={cx} cy={top + 150} rx="30" ry="9" {...body} />
          <ellipse cx={cx} cy={top + 95} rx="20" ry="7" {...body} />
          <line x1={cx} y1={top + 60} x2={cx} y2={top} stroke={ink} strokeWidth="3" />
          <circle cx={cx} cy={top} r="3" fill={lit ? glow : ink} />
        </>
      );
    }
    case 'tokyoTower': {
      const pyramid = `${x},${GROUND} ${x + w},${GROUND} ${cx + 10},${top + 40} ${cx - 10},${top + 40}`;
      return (
        <>
          <polygon points={pyramid} {...red} />
          <polygon points={pyramid} {...litFill} />
          <line
            x1={x + 10}
            y1={GROUND - 20}
            x2={x + w - 10}
            y2={top + 110}
            stroke={shu}
            strokeWidth="1.2"
          />
          <line
            x1={x + w - 10}
            y1={GROUND - 20}
            x2={x + 10}
            y2={top + 110}
            stroke={shu}
            strokeWidth="1.2"
          />
          <rect x={cx - 34} y={top + 190} width="68" height="14" {...red} />
          <rect x={cx - 18} y={top + 90} width="36" height="12" {...red} />
          <line x1={cx} y1={top + 40} x2={cx} y2={top} stroke={shu} strokeWidth="3" />
        </>
      );
    }
    case 'cocoon': {
      const shape = `M ${x + 15},${GROUND} C ${x - 10},${top + 160} ${x - 10},${top + 60} ${cx},${top} C ${x + w + 10},${top + 60} ${x + w + 10},${top + 160} ${x + w - 15},${GROUND} Z`;
      return (
        <>
          <path d={shape} {...body} />
          <path d={shape} {...litFill} />
          {[40, 100, 160, 220].map((dy) => (
            <path
              key={dy}
              d={`M ${x + 4},${top + dy + 40} Q ${cx},${top + dy} ${x + w - 4},${top + dy + 40}`}
              fill="none"
              stroke={ink}
              strokeWidth="1"
            />
          ))}
        </>
      );
    }
    case 'twin':
      return (
        <>
          <rect x={x} y={top + 80} width={w} height={h - 80} {...body} />
          <rect x={x + 6} y={top} width={w / 2 - 12} height={h} {...body} />
          <rect x={x + w / 2 + 6} y={top} width={w / 2 - 12} height={h} {...body} />
          <rect x={x + 6} y={top} width={w / 2 - 12} height={h} {...litFill} />
          <rect x={x + w / 2 + 6} y={top} width={w / 2 - 12} height={h} {...litFill} />
          <rect x={x + 14} y={top - 14} width={w / 2 - 28} height="14" {...body} />
          <rect x={x + w / 2 + 14} y={top - 14} width={w / 2 - 28} height="14" {...body} />
        </>
      );
    case 'mori': {
      const shape = `M ${x},${GROUND} L ${x},${top + 24} Q ${x},${top} ${x + 24},${top} L ${x + w - 24},${top} Q ${x + w},${top} ${x + w},${top + 24} L ${x + w},${GROUND} Z`;
      return (
        <>
          <path d={shape} {...body} />
          <path d={shape} {...litFill} />
          <line x1={x} y1={top + 60} x2={x + w} y2={top + 60} stroke={ink} strokeWidth="1" />
        </>
      );
    }
    case 'scramble':
      return (
        <>
          <rect x={x} y={top + 30} width={w} height={h - 30} {...body} />
          <rect x={x} y={top + 30} width={w} height={h - 30} {...litFill} />
          <rect x={x - 14} y={top} width={w + 28} height="30" {...body} />
        </>
      );
    case 'docomo':
      return (
        <>
          <rect x={x} y={top + 90} width={w} height={h - 90} {...body} />
          <rect x={x + 12} y={top + 40} width={w - 24} height="50" {...body} />
          <rect x={x + 22} y={top} width={w - 44} height="40" {...body} />
          <rect x={x} y={top + 90} width={w} height={h - 90} {...litFill} />
          <circle cx={cx} cy={top + 120} r="16" fill={paper} stroke={ink} strokeWidth="2" />
          <line x1={cx} y1={top + 120} x2={cx} y2={top + 110} stroke={ink} strokeWidth="2" />
          <line x1={cx} y1={top + 120} x2={cx + 8} y2={top + 124} stroke={ink} strokeWidth="2" />
          <line x1={cx} y1={top} x2={cx} y2={top - 30} stroke={ink} strokeWidth="2" />
        </>
      );
    case 'sunshine':
      return (
        <>
          <rect x={x} y={top} width={w} height={h} {...body} />
          <rect x={x} y={top} width={w} height={h} {...litFill} />
        </>
      );
    case 'nakagin':
      return (
        <>
          <rect x={x + 26} y={top} width={w - 52} height={h} {...body} />
          {Array.from({ length: 5 }).map((_, row) =>
            [0, 1].map((col) => (
              <g key={`${row}-${col}`}>
                <rect
                  x={x + col * (w - 26)}
                  y={top + 10 + row * 38}
                  width="26"
                  height="26"
                  {...body}
                />
                <circle
                  cx={x + col * (w - 26) + 13}
                  cy={top + 23 + row * 38}
                  r="5"
                  fill={lit ? glow : paper}
                  stroke={ink}
                  strokeWidth="1.5"
                />
              </g>
            )),
          )}
        </>
      );
    case 'station':
      return (
        <>
          <rect x={x} y={top + 40} width={w} height={h - 40} {...body} />
          <rect x={x} y={top + 40} width={w} height={h - 40} {...litFill} />
          <path d={`M ${x + 8},${top + 40} A 22,22 0 0 1 ${x + 52},${top + 40} Z`} {...body} />
          <path
            d={`M ${x + w - 52},${top + 40} A 22,22 0 0 1 ${x + w - 8},${top + 40} Z`}
            {...body}
          />
          <rect x={x + 60} y={top + 25} width={w - 120} height="15" {...body} />
        </>
      );
    case 'bigSight': {
      const left = `${x},${top} ${x + w / 2},${top} ${x + w / 4 + 10},${top + 80} ${x + w / 4 - 10},${top + 80}`;
      const right = `${x + w / 2},${top} ${x + w},${top} ${x + (3 * w) / 4 + 10},${top + 80} ${x + (3 * w) / 4 - 10},${top + 80}`;
      return (
        <>
          <rect x={x + 10} y={top + 80} width="16" height={h - 80} {...body} />
          <rect x={x + w - 26} y={top + 80} width="16" height={h - 80} {...body} />
          <polygon points={left} {...body} />
          <polygon points={right} {...body} />
          <polygon points={left} {...litFill} />
          <polygon points={right} {...litFill} />
        </>
      );
    }
    case 'bridge':
      return (
        <>
          <rect x={x + 60} y={top} width="10" height={h} {...body} />
          <rect x={x + w - 70} y={top} width="10" height={h} {...body} />
          <path
            d={`M ${x},${GROUND - 40} Q ${x + 65},${top} ${x + w / 2},${GROUND - 40} Q ${x + w - 65},${top} ${x + w},${GROUND - 40}`}
            fill="none"
            stroke={ink}
            strokeWidth="1.5"
          />
          <line x1={x} y1={GROUND - 40} x2={x + w} y2={GROUND - 40} stroke={ink} strokeWidth="3" />
          {[0.1, 0.2, 0.3, 0.4, 0.6, 0.7, 0.8, 0.9].map((f) => (
            <line
              key={f}
              x1={x + w * f}
              y1={GROUND - 40}
              x2={x + w * f}
              y2={GROUND - 40 - 60 * Math.abs(Math.sin(f * Math.PI * 2)) - 8}
              stroke={lit ? glow : ink}
              strokeWidth="1"
            />
          ))}
        </>
      );
    default:
      return null;
  }
};
