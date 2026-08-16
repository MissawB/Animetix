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
});

describe('PageMeta', () => {
  beforeEach(() => {
    document.head.querySelectorAll('title, meta, link').forEach((n) => n.remove());
  });

  it('retire le titre serveur mais laisse le canonical, qu il ne repose pas', async () => {
    serverTitle();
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
    // Effacer ce canonical le ferait disparaitre du DOM que Googlebot rend :
    // l'URL n'a pas change, donc le canonical serveur decrit toujours la bonne page.
    expect(document.head.querySelector('link[rel="canonical"][data-seo="server"]')).not.toBeNull();
  });

  it('ne touche pas aux balises serveur sur une fiche, dont elle ne sait rien', async () => {
    serverTitle();
    serverCanonical();
    render(
      <MemoryRouter initialEntries={['/media/Anime/21/']}>
        <PageMeta table={TABLE} />
      </MemoryRouter>,
    );
    await waitFor(() => {
      expect(document.head.querySelectorAll('[data-seo="server"]')).toHaveLength(2);
    });
  });
});
