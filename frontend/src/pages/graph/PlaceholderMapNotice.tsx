import React from 'react';

/**
 * Avertit que la carte affichée est le repli d'exemple, pas une analyse du
 * catalogue.
 *
 * Mesuré en production les 5 et 6 septembre 2026 : le graphe Neo4j n'étant pas
 * peuplé, Louvain rendait zéro communauté chaque nuit et le repli codé en dur
 * du partitionneur atteignait le cache servi. La page présentait donc sept
 * communautés inventées — noms et résumés littéraux du code — sous un titre
 * annonçant une « vue macroscopique du Knowledge Graph », sans rien signaler.
 *
 * Le backend marque désormais ces communautés (`is_placeholder`) ; ce bandeau
 * est la moitié visible du correctif. Sans lui, le marquage ne change rien pour
 * le visiteur.
 */
const PlaceholderMapNotice: React.FC = () => (
  <p
    role="status"
    aria-label="Carte d'exemple"
    className="mt-6 rounded-md border border-accent-ink/30 bg-accent-ink/5 px-4 py-3 text-sm leading-relaxed text-surface-text"
  >
    <strong className="font-black uppercase tracking-wide">Carte d&apos;exemple.</strong> Le graphe
    de connaissances n&apos;est pas encore peuplé : les territoires ci-dessous sont une
    illustration, pas une analyse du catalogue.
  </p>
);

export default PlaceholderMapNotice;
