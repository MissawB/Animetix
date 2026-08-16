import { describe, expect, it, beforeEach } from 'vitest';
import { render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PageMeta } from '../PageMeta';
import { resolvePageMetadata } from '../resolve';

const TABLE = {
  _fallback: { default: 'Description generique du site.', lab: 'Un laboratoire ouvert.' },
  '/explore/': {
    title: 'Explorer le catalogue — Animetix',
    description: 'Parcourez le catalogue.',
  },
};

const serverTitle = () => {
  const node = document.createElement('title');
  node.setAttribute('data-seo', 'server');
  node.textContent = 'Titre pose par Django';
  document.head.appendChild(node);
};

const serverDescription = () => {
  const node = document.createElement('meta');
  node.setAttribute('data-seo', 'server');
  node.setAttribute('name', 'description');
  node.setAttribute('content', 'Description posee par Django.');
  document.head.appendChild(node);
};

// Django pose aussi le canonical, les hreflang, l'Open Graph, le Twitter et le
// JSON-LD (voir backend/api/animetix/seo/render.py) — `PageMeta` ne repose que
// le titre et la description, donc ce noeud doit survivre au montage.
const serverCanonical = () => {
  const node = document.createElement('link');
  node.setAttribute('data-seo', 'server');
  node.setAttribute('rel', 'canonical');
  node.setAttribute('href', 'https://animetix.xyz/fr/explore/');
  document.head.appendChild(node);
};

describe('resolvePageMetadata', () => {
  it('rend la copie ecrite quand la cle existe', () => {
    expect(resolvePageMetadata('/explore/', 'fr', TABLE)?.title).toBe(
      'Explorer le catalogue — Animetix',
    );
  });

  it('compose le titre depuis le dernier segment sinon', () => {
    expect(resolvePageMetadata('/lab/liquid-neural-networks/', 'fr', TABLE)?.title).toBe(
      'Liquid Neural Networks — Animetix',
    );
  });

  it('rend null sur une fiche : la page possede ses propres balises', () => {
    expect(resolvePageMetadata('/media/Anime/21/', 'fr', TABLE)).toBeNull();
    expect(resolvePageMetadata('/character/7/', 'fr', TABLE)).toBeNull();
    expect(resolvePageMetadata('/staff/9/', 'fr', TABLE)).toBeNull();
  });

  it('rend null quand rien n est charge : une description vide n est jamais une sortie legitime', () => {
    // Table vide : ni entree exacte, ni `_fallback` — le cas du bundle
    // i18next pas encore arrive. `composeDescription` renverrait '', ce qui
    // ferait de `PageMeta` un composant qui efface une description juste au
    // profit d'un `content=""`. Il doit s'effacer lui-meme a la place.
    expect(resolvePageMetadata('/explore/', 'fr', {})).toBeNull();
  });
});

describe('PageMeta', () => {
  beforeEach(() => {
    document.head.querySelectorAll('title, meta, link').forEach((n) => n.remove());
  });

  it('retire titre et description serveur mais laisse le canonical, qu il ne repose pas', async () => {
    serverTitle();
    serverDescription();
    serverCanonical();
    render(
      <MemoryRouter initialEntries={['/explore/']}>
        <PageMeta table={TABLE} />
      </MemoryRouter>,
    );
    await waitFor(() => expect(document.head.querySelectorAll('title')).toHaveLength(1));
    // La verification qui compte : une seule <title>, et c'est celle du client.
    expect(document.head.querySelector('title')?.textContent).toBe(
      'Explorer le catalogue — Animetix',
    );
    // La description serveur doit avoir disparu : c'est le second volet du
    // meme garde que le titre (`OWNED_SERVER_SELECTORS` porte les deux). Un
    // garde qui ne retirerait que le titre laisserait ce noeud en place.
    expect(document.head.querySelector('meta[name="description"][data-seo="server"]')).toBeNull();
    const descriptions = document.head.querySelectorAll('meta[name="description"]');
    expect(descriptions).toHaveLength(1);
    expect(descriptions[0].getAttribute('content')).toBe('Parcourez le catalogue.');
    // Effacer ce canonical le ferait disparaitre du DOM que Googlebot rend :
    // l'URL n'a pas change, donc le canonical serveur decrit toujours la bonne page.
    expect(document.head.querySelector('link[rel="canonical"][data-seo="server"]')).not.toBeNull();
  });

  it('ne touche pas aux balises serveur sur une fiche, dont elle ne sait rien', async () => {
    serverTitle();
    serverDescription();
    serverCanonical();
    render(
      <MemoryRouter initialEntries={['/media/Anime/21/']}>
        <PageMeta table={TABLE} />
      </MemoryRouter>,
    );
    await waitFor(() => {
      expect(document.head.querySelectorAll('[data-seo="server"]')).toHaveLength(3);
    });
  });

  it('ne remplace jamais une description serveur par du vide quand le bundle n est pas encore charge', async () => {
    // Aucune prop `table` : PageMeta retombe sur `i18n.getResourceBundle`, qui
    // sous le mock global de react-i18next (src/test/setup.ts) n'existe pas —
    // exactement le cas ou le bundle i18next n'est pas encore arrive par HTTP.
    serverTitle();
    serverDescription();
    render(
      <MemoryRouter initialEntries={['/explore/']}>
        <PageMeta />
      </MemoryRouter>,
    );
    // Rien a attendre : PageMeta doit s'effacer des le premier rendu, donc il
    // n'y a pas de transition asynchrone a observer ici. On verifie l'etat
    // stable directement.
    expect(document.head.querySelector('title[data-seo="server"]')).not.toBeNull();
    expect(
      document.head.querySelector('meta[name="description"][data-seo="server"]'),
    ).not.toBeNull();
    // Le vrai bug corrige ici : sans le garde, une <meta content=""> viendrait
    // s'ajouter (PageMeta rendrait quand meme, avec une description composee
    // vide) avant meme de retirer celle du serveur.
    expect(document.head.querySelectorAll('meta[name="description"]')).toHaveLength(1);
  });
});
