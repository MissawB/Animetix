import { describe, expect, it, beforeEach } from 'vitest';
import { render, waitFor } from '@testing-library/react';
import { MediaMeta } from '../MediaMeta';
import type { MediaDetail } from '../../types';

const ITEM = {
  id: '21',
  title: 'One Piece',
  description: 'Gol D. Roger etait connu comme le Roi des Pirates.',
  image: 'https://cdn.example.org/onepiece.jpg',
  year: '1999',
  media_type: 'Anime',
};

const asMediaDetail = (value: object) => value as unknown as MediaDetail;

const serverNode = (tag: string, attrs: Record<string, string>) => {
  const node = document.createElement(tag);
  node.setAttribute('data-seo', 'server');
  Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
  document.head.appendChild(node);
  return node;
};

// Les cinq noeuds que MediaMeta possede, plus les trois qu'il ne possede pas
// (canonical, hreflang, JSON-LD) : Django les pose pour CHAQUE requete
// (voir backend/api/animetix/seo/render.py), donc ils sont toujours presents
// avant que React ne s'hydrate.
const seedServerHead = () => {
  serverNode('title', {});
  serverNode('meta', { name: 'description', content: 'Description posee par Django.' });
  serverNode('meta', { property: 'og:title', content: 'Titre pose par Django' });
  serverNode('meta', { property: 'og:description', content: 'Description OG posee par Django.' });
  serverNode('meta', { property: 'og:image', content: 'https://cdn.example.org/server.jpg' });
  serverNode('link', { rel: 'canonical', href: 'https://animetix.xyz/fr/media/Anime/21/' });
  serverNode('link', {
    rel: 'alternate',
    hreflang: 'en',
    href: 'https://animetix.xyz/en/media/Anime/21/',
  });
  const jsonLd = serverNode('script', { type: 'application/ld+json' });
  jsonLd.textContent = JSON.stringify({
    '@context': 'https://schema.org',
    '@type': 'TVSeries',
    name: 'One Piece',
    datePublished: '1999',
    genre: ['Action'],
  });
};

describe('MediaMeta', () => {
  beforeEach(() => {
    document.head.querySelectorAll('title, meta, script, link').forEach((n) => n.remove());
  });

  it('annonce le titre de l oeuvre', async () => {
    render(<MediaMeta item={asMediaDetail(ITEM)} />);
    await waitFor(() => expect(document.title).toBe('One Piece — Animetix'));
  });

  it('ne rend ni JSON-LD, ni canonical, ni hreflang : le serveur les possede deja', async () => {
    render(<MediaMeta item={asMediaDetail(ITEM)} />);
    await waitFor(() => expect(document.title).toBe('One Piece — Animetix'));
    expect(document.head.querySelector('script[type="application/ld+json"]')).toBeNull();
    expect(document.head.querySelector('link[rel="canonical"]')).toBeNull();
    expect(document.head.querySelector('link[rel="alternate"]')).toBeNull();
  });

  it('ne retire les balises serveur qu une fois l oeuvre chargee', async () => {
    seedServerHead();
    expect(document.head.querySelectorAll('[data-seo="server"]')).toHaveLength(8);

    const { rerender } = render(<MediaMeta item={undefined} />);
    // Rien charge : les huit noeuds serveur doivent tous survivre.
    expect(document.head.querySelectorAll('[data-seo="server"]')).toHaveLength(8);

    rerender(<MediaMeta item={asMediaDetail(ITEM)} />);
    await waitFor(() =>
      expect(document.head.querySelectorAll('[data-seo="server"]')).toHaveLength(3),
    );
    // Les trois survivants sont exactement canonical, hreflang, JSON-LD —
    // rien que MediaMeta ne repose lui-meme.
    expect(document.head.querySelector('link[rel="canonical"][data-seo="server"]')).not.toBeNull();
    expect(document.head.querySelector('link[rel="alternate"][data-seo="server"]')).not.toBeNull();
    expect(
      document.head.querySelector('script[type="application/ld+json"][data-seo="server"]'),
    ).not.toBeNull();
    // Les cinq noeuds possedes ont bien disparu.
    expect(document.head.querySelector('title[data-seo="server"]')).toBeNull();
    expect(document.head.querySelector('meta[name="description"][data-seo="server"]')).toBeNull();
    expect(document.head.querySelector('meta[property="og:title"][data-seo="server"]')).toBeNull();
    expect(
      document.head.querySelector('meta[property="og:description"][data-seo="server"]'),
    ).toBeNull();
    expect(document.head.querySelector('meta[property="og:image"][data-seo="server"]')).toBeNull();
  });

  it('un canonical serveur et un JSON-LD serveur survivent au rendu de MediaMeta', async () => {
    seedServerHead();
    render(<MediaMeta item={asMediaDetail(ITEM)} />);
    await waitFor(() => expect(document.title).toBe('One Piece — Animetix'));
    const canonical = document.head.querySelector('link[rel="canonical"]');
    expect(canonical).not.toBeNull();
    expect(canonical?.getAttribute('href')).toBe('https://animetix.xyz/fr/media/Anime/21/');
    const jsonLd = document.head.querySelector('script[type="application/ld+json"]');
    expect(jsonLd).not.toBeNull();
    const payload = JSON.parse(jsonLd!.textContent ?? '{}');
    expect(payload.datePublished).toBe('1999');
    expect(payload.genre).toEqual(['Action']);
  });

  it('ne pose ni n efface la description quand celle de l oeuvre est vide', async () => {
    seedServerHead();
    render(<MediaMeta item={asMediaDetail({ ...ITEM, description: '' })} />);
    await waitFor(() => expect(document.title).toBe('One Piece — Animetix'));
    // Aucune balise description vide n'est ajoutee...
    expect(document.head.querySelectorAll('meta[name="description"]')).toHaveLength(1);
    expect(document.head.querySelectorAll('meta[property="og:description"]')).toHaveLength(1);
    // ...et celle du serveur (perimee mais non vide) reste en place, plutot
    // que d etre effacee au profit de rien.
    expect(
      document.head.querySelector('meta[name="description"][data-seo="server"]'),
    ).not.toBeNull();
    expect(
      document.head.querySelector('meta[property="og:description"][data-seo="server"]'),
    ).not.toBeNull();
    // Le titre, lui, est toujours remplace : item.title n est jamais vide.
    expect(document.head.querySelector('title[data-seo="server"]')).toBeNull();
  });

  it('ne pose ni n efface og:image quand l oeuvre n a pas d image', async () => {
    seedServerHead();
    const { image: _image, ...withoutImage } = ITEM;
    render(<MediaMeta item={asMediaDetail(withoutImage)} />);
    await waitFor(() => expect(document.title).toBe('One Piece — Animetix'));
    expect(document.head.querySelectorAll('meta[property="og:image"]')).toHaveLength(1);
    expect(
      document.head.querySelector('meta[property="og:image"][data-seo="server"]'),
    ).not.toBeNull();
  });

  it('retient les dernieres metadonnees connues pendant une navigation fiche vers fiche', async () => {
    // Sequence, pas etat : useMediaDetail indexe sa requete sur
    // [mediaType, itemId] sans placeholderData ni keepPreviousData -- passer
    // de la fiche A a la fiche B fait donc repasser `item` par `undefined`
    // le temps du refetch, alors que MediaMeta reste monte en continu (il
    // est hisse au-dessus des retours anticipes de MediaDetailPage).
    const { rerender } = render(<MediaMeta item={asMediaDetail(ITEM)} />);
    await waitFor(() => expect(document.title).toBe('One Piece — Animetix'));

    rerender(<MediaMeta item={undefined} />);
    // L'etat exact du chargement de B : a aucun moment la tete ne doit se
    // retrouver sans titre ni sans description -- perime vaut mieux qu'absent.
    expect(document.title).toBe('One Piece — Animetix');
    expect(document.head.querySelector('meta[name="description"]')?.getAttribute('content')).toBe(
      'Gol D. Roger etait connu comme le Roi des Pirates.',
    );
    expect(document.head.querySelector('meta[property="og:title"]')?.getAttribute('content')).toBe(
      'One Piece — Animetix',
    );

    const ITEM_B = asMediaDetail({
      ...ITEM,
      id: '22',
      title: 'Naruto',
      description: 'Un ninja nomme Naruto qui reve de devenir Hokage.',
      image: 'https://cdn.example.org/naruto.jpg',
    });
    rerender(<MediaMeta item={ITEM_B} />);
    await waitFor(() => expect(document.title).toBe('Naruto — Animetix'));
    expect(document.head.querySelector('meta[name="description"]')?.getAttribute('content')).toBe(
      'Un ninja nomme Naruto qui reve de devenir Hokage.',
    );
    // Une seule balise de chaque : celle de A a bien ete remplacee, pas
    // simplement completee par une seconde.
    expect(document.head.querySelectorAll('title')).toHaveLength(1);
    expect(document.head.querySelectorAll('meta[name="description"]')).toHaveLength(1);
  });

  it('sur echec definitif, annonce "introuvable" et abandonne la derniere oeuvre connue', async () => {
    // A la difference du chargement transitoire (test precedent), un echec
    // definitif (identifiant invalide, lien perime dans un carrousel) ne
    // doit PAS continuer d'afficher la derniere oeuvre connue -- ce serait
    // « faux et durable » : la fiche resterait sur « Œuvre introuvable »
    // tout en portant indefiniment le titre/l'OG d'une autre oeuvre.
    const { rerender } = render(<MediaMeta item={asMediaDetail(ITEM)} />);
    await waitFor(() => expect(document.title).toBe('One Piece — Animetix'));

    rerender(<MediaMeta item={undefined} notFound />);
    await waitFor(() => expect(document.title).toBe('Œuvre introuvable — Animetix'));
    // Aucune trace d'A : ni description, ni Open Graph -- on n'a rien de
    // vrai a en dire, donc on ne rend rien de plus que le titre.
    expect(document.head.querySelector('meta[name="description"]')).toBeNull();
    expect(document.head.querySelector('meta[property="og:title"]')).toBeNull();
    expect(document.head.querySelector('meta[property="og:description"]')).toBeNull();
    expect(document.head.querySelector('meta[property="og:image"]')).toBeNull();
    expect(document.head.querySelectorAll('title')).toHaveLength(1);
  });
});
