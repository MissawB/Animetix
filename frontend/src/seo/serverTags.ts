/**
 * Retire les nœuds `[data-seo="server"]` que Django a posés (voir
 * `backend/api/animetix/seo/render.py`), mais UNIQUEMENT ceux dont
 * l'appelant repose l'équivalent client.
 *
 * Pourquoi une liste et pas un balayage total : Django pose bien plus que le
 * titre et la description — `canonical`, `hreflang`, Open Graph, Twitter,
 * JSON-LD. `PageMeta` ne rend que le titre et la description ; effacer le
 * reste ferait disparaître ces balises du DOM final, précisément ce que
 * Googlebot lit après exécution du JavaScript. L'URL n'a pas changé pendant
 * une navigation interne, donc le canonical et les hreflang écrits par le
 * serveur restent corrects — les effacer serait une régression SEO
 * silencieuse (aucune erreur, aucun test cassé si on n'y prend pas garde).
 *
 * React 19 hisse ce qu'il rend dans le `<head>` mais n'efface JAMAIS ce
 * qu'il n'a pas produit : sans ce retrait ciblé, le `<title>` de Django
 * resterait à côté du nôtre, et c'est le PREMIER — le sien — qui compte
 * pour le navigateur comme pour Google. Ne pas « simplifier » en repassant
 * à un retrait sans argument : les tests de PageMeta ne couvrent que le
 * titre et la description, un retrait total resterait vert tout en
 * supprimant canonical/hreflang/OG/Twitter/JSON-LD en prod.
 */
export const removeServerTags = (selectors: string[]): void => {
  selectors.forEach((selector) => {
    document.head
      .querySelectorAll(`${selector}[data-seo="server"]`)
      .forEach((node) => node.remove());
  });
};
