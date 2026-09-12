import React from 'react';

/** Le skyline de Tokyo : types, constantes, l'arrière-plan et une silhouette par repère. */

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

interface Inks {
  ink: string;
  paper: string;
  shu: string;
}

/** Fenêtres : la trame fine est toujours là (opacité réglée en CSS selon
 *  l'édition), la trame allumée n'apparaît que sur la tour choisie. */
const Windows: React.FC<{ d: string; lit: boolean }> = ({ d, lit }) => (
  <>
    <path d={d} fill="url(#guide-grid)" className="guide-grid" />
    <path
      d={d}
      fill="url(#guide-windows)"
      className={lit ? 'guide-win guide-win-lit' : 'guide-win'}
    />
  </>
);

const rectPath = (x: number, y: number, w: number, h: number) =>
  `M ${x},${y} h ${w} v ${h} h ${-w} Z`;

/** Un fond de ville : beaucoup de petits immeubles, plus pâles, derrière les repères. */
export const Backdrop: React.FC<{ ink: string; paper: string }> = ({ ink, paper }) => {
  const blocks: { x: number; w: number; h: number }[] = [];
  let x = -10;
  let i = 0;
  while (x < SKY_W + 20) {
    const w = 26 + ((i * 37) % 34);
    const h = 60 + ((i * 53) % 110);
    blocks.push({ x, w, h });
    x += w + 6 + ((i * 11) % 9);
    i += 1;
  }
  return (
    <g aria-hidden style={{ opacity: 0.32 }}>
      {blocks.map((b, idx) => (
        <g key={idx}>
          <rect
            x={b.x}
            y={GROUND - b.h}
            width={b.w}
            height={b.h}
            fill={paper}
            stroke={ink}
            strokeWidth="1.2"
          />
          <path
            d={rectPath(b.x + 3, GROUND - b.h + 4, b.w - 6, b.h - 8)}
            fill="url(#guide-grid)"
            className="guide-grid"
          />
          {idx % 4 === 0 && (
            <line
              x1={b.x + b.w / 2}
              y1={GROUND - b.h}
              x2={b.x + b.w / 2}
              y2={GROUND - b.h - 14}
              stroke={ink}
              strokeWidth="1"
            />
          )}
        </g>
      ))}
    </g>
  );
};

/** Une silhouette de Tokyo par jeu. `lit` allume les fenêtres. */
export const Silhouette: React.FC<{ tower: Tower; lit: boolean } & Inks> = ({
  tower,
  lit,
  ink,
  paper,
  shu,
}) => {
  const { x, w, h, landmark } = tower;
  const top = GROUND - h;
  const cx = x + w / 2;
  const body = { fill: paper, stroke: ink, strokeWidth: 2 } as const;
  const thin = { fill: 'none', stroke: ink, strokeWidth: 1 } as const;
  const red = { fill: paper, stroke: shu, strokeWidth: 2.5 } as const;
  const redThin = { fill: 'none', stroke: shu, strokeWidth: 1.1 } as const;

  switch (landmark) {
    case 'skytree': {
      // Un fût qui s'affine, des croisillons, deux ponts d'observation, l'antenne.
      const shaft = `M ${cx - 24},${GROUND} L ${cx - 9},${top + 70} L ${cx + 9},${top + 70} L ${cx + 24},${GROUND} Z`;
      const braces = [0, 1, 2, 3, 4, 5].map((k) => {
        const y0 = GROUND - k * 42;
        const y1 = y0 - 42;
        const half0 = 24 - (k * 15) / 8;
        const half1 = 24 - ((k + 1) * 15) / 8;
        return `M ${cx - half0},${y0} L ${cx + half1},${y1} M ${cx + half0},${y0} L ${cx - half1},${y1}`;
      });
      return (
        <>
          <path d={shaft} {...body} />
          <Windows d={shaft} lit={lit} />
          {braces.map((d, k) => (
            <path key={k} d={d} {...thin} />
          ))}
          <ellipse cx={cx} cy={top + 165} rx="34" ry="10" {...body} />
          <ellipse cx={cx} cy={top + 165} rx="34" ry="4" {...thin} />
          <ellipse cx={cx} cy={top + 110} rx="22" ry="7" {...body} />
          <line x1={cx} y1={top + 70} x2={cx} y2={top + 8} stroke={ink} strokeWidth="3" />
          <line x1={cx - 6} y1={top + 40} x2={cx + 6} y2={top + 40} stroke={ink} strokeWidth="2" />
          <circle cx={cx} cy={top + 4} r="4" fill={lit ? 'rgb(var(--color-warning-ink))' : ink} />
        </>
      );
    }
    case 'tokyoTower': {
      // Pieds évasés, cinq niveaux de treillis, l'observatoire à deux étages, la flèche.
      const legs = `M ${x},${GROUND} Q ${x + 18},${GROUND - 70} ${cx - 20},${top + 130} L ${cx + 20},${top + 130} Q ${x + w - 18},${GROUND - 70} ${x + w},${GROUND} Z`;
      const upper = `M ${cx - 20},${top + 130} L ${cx - 7},${top + 42} L ${cx + 7},${top + 42} L ${cx + 20},${top + 130} Z`;
      const levels = [GROUND - 28, GROUND - 62, GROUND - 100, top + 130, top + 100, top + 70];
      return (
        <>
          <path d={legs} {...red} />
          <path d={upper} {...red} />
          <Windows d={`${legs} ${upper}`} lit={lit} />
          {levels.map((y, k) => {
            const spread = k < 3 ? 40 - k * 9 : 20 - (k - 3) * 5;
            return (
              <g key={y}>
                <line x1={cx - spread} y1={y} x2={cx + spread} y2={y} {...redThin} />
                {k > 0 && (
                  <>
                    <line
                      x1={cx - spread}
                      y1={y}
                      x2={cx + spread}
                      y2={levels[k - 1]}
                      {...redThin}
                    />
                    <line
                      x1={cx + spread}
                      y1={y}
                      x2={cx - spread}
                      y2={levels[k - 1]}
                      {...redThin}
                    />
                  </>
                )}
              </g>
            );
          })}
          <rect x={cx - 36} y={top + 178} width="72" height="20" {...red} />
          <line x1={cx - 36} y1={top + 188} x2={cx + 36} y2={top + 188} {...redThin} />
          <rect x={cx - 16} y={top + 84} width="32" height="14" {...red} />
          <line x1={cx} y1={top + 42} x2={cx} y2={top} stroke={shu} strokeWidth="3" />
          <line x1={cx - 5} y1={top + 20} x2={cx + 5} y2={top + 20} stroke={shu} strokeWidth="2" />
        </>
      );
    }
    case 'cocoon': {
      // Le cocon : une amande, et un treillis en losanges qui l'enveloppe.
      const shape = `M ${x + 16},${GROUND} C ${x - 12},${top + 170} ${x - 12},${top + 60} ${cx},${top} C ${x + w + 12},${top + 60} ${x + w + 12},${top + 170} ${x + w - 16},${GROUND} Z`;
      return (
        <>
          <rect x={x - 6} y={GROUND - 26} width={w + 12} height="26" {...body} />
          <path d={shape} {...body} />
          <Windows d={shape} lit={lit} />
          {[30, 80, 130, 180, 230].map((dy) => (
            <g key={dy}>
              <path
                d={`M ${x + 6},${top + dy + 50} Q ${cx},${top + dy} ${x + w - 6},${top + dy + 50}`}
                {...thin}
              />
              <path
                d={`M ${x + 6},${top + dy} Q ${cx},${top + dy + 50} ${x + w - 6},${top + dy}`}
                {...thin}
              />
            </g>
          ))}
        </>
      );
    }
    case 'twin': {
      // Le Tochō : un socle, deux tours dont le sommet se dédouble.
      const tw = w / 2 - 12;
      const towerAt = (tx: number) => (
        <g key={tx}>
          <rect x={tx} y={top + 40} width={tw} height={h - 40} {...body} />
          <Windows d={rectPath(tx + 3, top + 46, tw - 6, h - 52)} lit={lit} />
          <rect x={tx + 2} y={top} width={tw / 2 - 5} height="40" {...body} />
          <rect x={tx + tw / 2 + 3} y={top} width={tw / 2 - 5} height="40" {...body} />
          {[60, 120, 180].map((dy) => (
            <line key={dy} x1={tx} y1={top + dy} x2={tx + tw} y2={top + dy} {...thin} />
          ))}
        </g>
      );
      return (
        <>
          <rect x={x - 10} y={top + 120} width={w + 20} height={h - 120} {...body} />
          <Windows d={rectPath(x - 7, top + 126, w + 14, h - 132)} lit={lit} />
          {towerAt(x + 6)}
          {towerAt(x + w / 2 + 6)}
        </>
      );
    }
    case 'mori': {
      // Mori Tower : un fût aux épaules arrondies sur un large podium.
      const shape = `M ${x},${GROUND} L ${x},${top + 30} Q ${x},${top} ${x + 30},${top} L ${x + w - 30},${top} Q ${x + w},${top} ${x + w},${top + 30} L ${x + w},${GROUND} Z`;
      return (
        <>
          <rect x={x - 22} y={GROUND - 40} width={w + 44} height="40" {...body} />
          <path d={shape} {...body} />
          <Windows d={shape} lit={lit} />
          {[50, 90, 130, 170].map((dy) => (
            <line key={dy} x1={x} y1={top + dy} x2={x + w} y2={top + dy} {...thin} />
          ))}
          <line x1={cx} y1={top} x2={cx} y2={top - 22} stroke={ink} strokeWidth="2" />
        </>
      );
    }
    case 'scramble': {
      // Shibuya Scramble Square : élancée, l'esplanade « Sky » en porte-à-faux.
      return (
        <>
          <rect x={x} y={top + 34} width={w} height={h - 34} {...body} />
          <Windows d={rectPath(x + 3, top + 40, w - 6, h - 46)} lit={lit} />
          <line x1={x + 8} y1={GROUND} x2={x + w - 8} y2={top + 40} {...thin} />
          <rect x={x - 16} y={top} width={w + 32} height="34" {...body} />
          <line x1={x - 16} y1={top + 8} x2={x + w + 16} y2={top + 8} {...thin} />
        </>
      );
    }
    case 'docomo': {
      // La tour Docomo de Yoyogi : trois gradins, l'horloge, la flèche.
      return (
        <>
          <rect x={x - 12} y={top + 150} width={w + 24} height={h - 150} {...body} />
          <Windows d={rectPath(x - 9, top + 156, w + 18, h - 162)} lit={lit} />
          <rect x={x} y={top + 90} width={w} height="60" {...body} />
          <Windows d={rectPath(x + 3, top + 96, w - 6, 48)} lit={lit} />
          <rect x={x + 12} y={top + 40} width={w - 24} height="50" {...body} />
          <rect x={x + 22} y={top} width={w - 44} height="40" {...body} />
          <circle cx={cx} cy={top + 120} r="17" fill={paper} stroke={ink} strokeWidth="2" />
          <circle cx={cx} cy={top + 120} r="2" fill={ink} />
          <line x1={cx} y1={top + 120} x2={cx} y2={top + 108} stroke={ink} strokeWidth="2" />
          <line x1={cx} y1={top + 120} x2={cx + 9} y2={top + 125} stroke={ink} strokeWidth="2" />
          <line x1={cx} y1={top} x2={cx} y2={top - 36} stroke={ink} strokeWidth="2" />
          <line
            x1={cx - 5}
            y1={top - 20}
            x2={cx + 5}
            y2={top - 20}
            stroke={ink}
            strokeWidth="1.5"
          />
        </>
      );
    }
    case 'sunshine': {
      // Sunshine 60 : une dalle nette, deux antennes.
      return (
        <>
          <rect x={x} y={top} width={w} height={h} {...body} />
          <Windows d={rectPath(x + 3, top + 6, w - 6, h - 12)} lit={lit} />
          <line
            x1={x + w / 3}
            y1={top}
            x2={x + w / 3}
            y2={top - 18}
            stroke={ink}
            strokeWidth="1.5"
          />
          <line
            x1={x + (2 * w) / 3}
            y1={top}
            x2={x + (2 * w) / 3}
            y2={top - 26}
            stroke={ink}
            strokeWidth="1.5"
          />
          <line x1={x} y1={top + 12} x2={x + w} y2={top + 12} {...thin} />
        </>
      );
    }
    case 'nakagin': {
      // Nakagin : deux noyaux, des capsules à hublot empilées de part et d'autre.
      const cap = 24;
      const cols = [x, x + cap + 4, x + w - 2 * cap - 4, x + w - cap];
      return (
        <>
          <rect x={x + cap + 6} y={top} width={w - 2 * cap - 12} height={h} {...body} />
          {Array.from({ length: 6 }).map((_, row) =>
            cols.map((cxp, c) => {
              const y = top + 6 + row * 32 + (c % 2 === 0 ? 0 : 12);
              if (y + cap > GROUND) return null;
              return (
                <g key={`${row}-${c}`}>
                  <rect x={cxp} y={y} width={cap} height={cap} {...body} />
                  <circle
                    cx={cxp + cap / 2}
                    cy={y + cap / 2}
                    r="5"
                    fill={lit ? 'rgb(var(--color-warning-ink))' : paper}
                    stroke={ink}
                    strokeWidth="1.5"
                  />
                </g>
              );
            }),
          )}
        </>
      );
    }
    case 'station': {
      // La gare de Tokyo : la longue façade de brique, ses deux dômes, le fronton.
      const arch = (ax: number) => `M ${ax},${GROUND - 20} v -18 a 6,6 0 0 1 12,0 v 18`;
      return (
        <>
          <rect x={x} y={top + 44} width={w} height={h - 44} {...body} />
          <Windows d={rectPath(x + 4, top + 50, w - 8, h - 54)} lit={lit} />
          {[0, 1, 2, 3, 4, 5, 6].map((k) => (
            <path key={k} d={arch(x + 12 + k * ((w - 36) / 6))} {...thin} />
          ))}
          <line x1={x} y1={top + 62} x2={x + w} y2={top + 62} {...thin} />
          <path d={`M ${x + 6},${top + 44} A 24,24 0 0 1 ${x + 54},${top + 44} Z`} {...body} />
          <path
            d={`M ${x + w - 54},${top + 44} A 24,24 0 0 1 ${x + w - 6},${top + 44} Z`}
            {...body}
          />
          <line x1={x + 30} y1={top + 20} x2={x + 30} y2={top + 8} stroke={ink} strokeWidth="2" />
          <line
            x1={x + w - 30}
            y1={top + 20}
            x2={x + w - 30}
            y2={top + 8}
            stroke={ink}
            strokeWidth="2"
          />
          <path
            d={`M ${cx - 28},${top + 44} L ${cx},${top + 26} L ${cx + 28},${top + 44} Z`}
            {...body}
          />
        </>
      );
    }
    case 'bigSight': {
      // Tokyo Big Sight : quatre pieds, deux pyramides inversées reliées.
      const left = `M ${x},${top} L ${x + w / 2 - 4},${top} L ${x + w / 4 + 8},${top + 78} L ${x + w / 4 - 8},${top + 78} Z`;
      const right = `M ${x + w / 2 + 4},${top} L ${x + w},${top} L ${x + (3 * w) / 4 + 8},${top + 78} L ${x + (3 * w) / 4 - 8},${top + 78} Z`;
      return (
        <>
          {[x + 8, x + w / 4 + 14, x + (3 * w) / 4 - 22, x + w - 16].map((lx) => (
            <rect key={lx} x={lx} y={top + 70} width="8" height={h - 70} {...body} />
          ))}
          <rect x={x + w / 2 - 6} y={top + 30} width="12" height={h - 30} {...body} />
          <path d={left} {...body} />
          <path d={right} {...body} />
          <Windows d={`${left} ${right}`} lit={lit} />
          <line x1={x} y1={top + 14} x2={x + w} y2={top + 14} {...thin} />
        </>
      );
    }
    case 'bridge': {
      // La Rainbow Bridge : deux pylônes en H, les câbles, les suspentes, le tablier.
      const deck = GROUND - 46;
      const p1 = x + 70;
      const p2 = x + w - 70;
      return (
        <>
          {[p1, p2].map((px) => (
            <g key={px}>
              <rect x={px - 9} y={top} width="6" height={GROUND - top} {...body} />
              <rect x={px + 3} y={top} width="6" height={GROUND - top} {...body} />
              <line
                x1={px - 9}
                y1={top + 24}
                x2={px + 9}
                y2={top + 24}
                stroke={ink}
                strokeWidth="3"
              />
              <line
                x1={px - 9}
                y1={deck - 14}
                x2={px + 9}
                y2={deck - 14}
                stroke={ink}
                strokeWidth="3"
              />
            </g>
          ))}
          <path
            d={`M ${x},${deck - 4} Q ${p1},${top + 8} ${(p1 + p2) / 2},${deck - 40} Q ${p2},${top + 8} ${x + w},${deck - 4}`}
            {...thin}
          />
          <path d={`M ${x},${deck - 4} Q ${p1 - 20},${top + 30} ${p1},${top + 4}`} {...thin} />
          <path d={`M ${x + w},${deck - 4} Q ${p2 + 20},${top + 30} ${p2},${top + 4}`} {...thin} />
          {Array.from({ length: 17 }).map((_, k) => {
            const hx = x + 20 + k * ((w - 40) / 16);
            const tIn = Math.abs((hx - (p1 + p2) / 2) / ((p2 - p1) / 2));
            const sag = tIn < 1 ? deck - 40 + (1 - tIn * tIn) * 0 - tIn * tIn * 0 : deck - 4;
            const y2 =
              tIn < 1 ? top + 8 + (deck - 40 - (top + 8)) * (1 - Math.pow(1 - tIn, 2)) : sag;
            return (
              <line
                key={k}
                x1={hx}
                y1={deck - 4}
                x2={hx}
                y2={Math.min(deck - 8, y2)}
                stroke={lit ? 'rgb(var(--color-warning-ink))' : ink}
                strokeWidth="1"
              />
            );
          })}
          <rect x={x} y={deck - 4} width={w} height="8" {...body} />
        </>
      );
    }
    default:
      return null;
  }
};
