import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { GlobalSearchResults } from '../GlobalSearchResults';
import type { GlobalSearchSection } from '../useGlobalSearch';

const manga = (id: string, title: string) => ({ id, title, thumbnailUrl: '' });

const SECTIONS: GlobalSearchSection[] = [
  {
    source: { id: '2', name: 'MangaDex', lang: 'fr', pkg: 'md' },
    status: 'done',
    mangas: [manga('a', 'Naruto')],
  },
  {
    source: { id: '3', name: 'AnimeSama', lang: 'fr', pkg: 'as' },
    status: 'error',
    mangas: [],
    error: 'Source injoignable',
  },
  { source: { id: '4', name: 'Local', lang: 'xx', pkg: null }, status: 'loading', mangas: [] },
];

const noop = () => {};
const props = { onSelectManga: noop, getProxiedImageUrl: (u: string) => u, onSeeAll: noop };

describe('GlobalSearchResults', () => {
  it('renders one section per source, whatever its state', () => {
    render(<GlobalSearchResults sections={SECTIONS} {...props} />);

    // getByText seul est ambigu pour MangaDex : le libellé du bouton « Tout
    // voir dans MangaDex » matche aussi /MangaDex/. On cible le titre de
    // section (role heading) pour lever l'ambiguïté sans affaiblir la preuve.
    expect(screen.getByRole('heading', { name: /MangaDex/ })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /AnimeSama/ })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /Local/ })).toBeInTheDocument();
  });

  // L'isolement des pannes doit se VOIR : une source en échec ne doit pas
  // empêcher d'afficher les résultats des autres.
  it('shows the results of a healthy source next to a failed one', () => {
    render(<GlobalSearchResults sections={SECTIONS} {...props} />);

    expect(screen.getByText('Naruto')).toBeInTheDocument();
    expect(screen.getByText(/injoignable/i)).toBeInTheDocument();
  });

  it('offers to see everything in a source that returned results', async () => {
    const onSeeAll = vi.fn();
    const user = userEvent.setup();
    render(<GlobalSearchResults sections={SECTIONS} {...props} onSeeAll={onSeeAll} />);

    await user.click(screen.getByRole('button', { name: /tout voir dans mangadex/i }));

    expect(onSeeAll).toHaveBeenCalledWith('2');
  });

  it('says so when every source came back empty', () => {
    const empty: GlobalSearchSection[] = [
      { source: { id: '2', name: 'MangaDex', lang: 'fr', pkg: 'md' }, status: 'done', mangas: [] },
    ];
    render(<GlobalSearchResults sections={empty} {...props} />);

    expect(screen.getByText(/aucun résultat/i)).toBeInTheDocument();
  });
});
