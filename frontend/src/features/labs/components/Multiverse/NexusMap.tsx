import React, { useRef, useCallback } from 'react';
import ForceGraph2D, { type NodeObject } from '../../../../components/LazyForceGraph2D';
import { useThemeInk } from '../../../../hooks/useThemeInk';

/**
 * La carte des univers conservés : un nœud par genre, un par univers, une
 * arête univers → genre. Les couleurs sont les encres du thème résolues sur
 * canvas (`useThemeInk`), pas des hex ; les libellés se lisent sur `name`,
 * la clé que le présentateur émet — l'ancienne carte lisait
 * `properties.name` et affichait « Unknown Universe » pour tout.
 */

export interface MapNode {
  id: string;
  name: string;
  type: 'genre' | 'universe';
  val?: number;
  metadata?: {
    description?: string;
    cosmology?: string;
    characters?: string[];
  };
  x?: number;
  y?: number;
}

export interface MapLink {
  source: string | MapNode;
  target: string | MapNode;
}

export interface MapData {
  nodes: MapNode[];
  links: MapLink[];
}

interface NexusMapProps {
  data: MapData;
  onNodeClick: (node: MapNode) => void;
  height?: number;
}

export const NexusMap: React.FC<NexusMapProps> = ({ data, onNodeClick, height = 420 }) => {
  const frame = useRef<HTMLDivElement>(null);
  const ink = useThemeInk(frame);

  const paint = useCallback(
    (node: MapNode, ctx: CanvasRenderingContext2D, globalScale: number) => {
      if (node.x === undefined || node.y === undefined) return;
      const isGenre = node.type === 'genre';
      const radius = isGenre ? 7 : 5;
      ctx.beginPath();
      ctx.arc(node.x, node.y, radius, 0, 2 * Math.PI, false);
      ctx.fillStyle = isGenre ? ink.accentInk : ink.warningInk;
      ctx.fill();
      const fontSize = 12 / globalScale;
      ctx.font = `${isGenre ? 700 : 500} ${fontSize}px Inter, system-ui, sans-serif`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';
      ctx.fillStyle = ink.text;
      ctx.fillText(node.name, node.x, node.y + radius + 3 / globalScale);
    },
    [ink],
  );

  return (
    <div
      ref={frame}
      className="w-full overflow-hidden border-[3px] border-double border-surface-text bg-surface-card"
      style={{ height }}
      data-testid="nexus-map"
    >
      <ForceGraph2D
        graphData={data}
        height={height}
        nodeLabel="name"
        nodeRelSize={6}
        linkColor={() => ink.a('text', 0.35)}
        backgroundColor="rgba(0,0,0,0)"
        onNodeClick={(node: NodeObject) => onNodeClick(node as unknown as MapNode)}
        nodeCanvasObject={(node: NodeObject, ctx: CanvasRenderingContext2D, scale: number) =>
          paint(node as unknown as MapNode, ctx, scale)
        }
      />
    </div>
  );
};
