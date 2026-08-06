import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { MigrationDialog } from '../MigrationDialog';
import { migrateWork } from '../libraryMigrationService';
import { apiClient } from '../../../../utils/apiClient';

vi.mock('../libraryMigrationService', () => ({ migrateWork: vi.fn() }));
vi.mock('../../../../utils/apiClient', () => ({ apiClient: vi.fn() }));

const WORK = { external_id: 'suwayomi:999:70', title: 'Berserk', source_id: '999' };

// DEUX sections, et le candidat cherché vit dans la SECONDE (source 111,
// MangaDex), pas la première (source 222, AnimeSama). Une seule section
// suffirait à faire passer un bug réel : un code qui capturerait
// `sections[0].source.id` au lieu de la section du bouton cliqué produirait
// la MÊME cible que le bon code dès lors qu'il n'y a qu'une section. C'est
// exactement le défaut que le test "identity" prétend démasquer — il ne le
// démasque que si la section piochée n'est PAS la première.
const sections = [
  {
    source: { id: '222', name: 'AnimeSama', lang: 'fr' },
    status: 'done' as const,
    mangas: [{ id: '10', title: 'Naruto', thumbnailUrl: '/n.png' }],
  },
  {
    source: { id: '111', name: 'MangaDex', lang: 'en' },
    status: 'done' as const,
    mangas: [{ id: '80', title: 'Berserk', thumbnailUrl: '/t.png' }],
  },
];

vi.mock('../../../../pages/explore/tachidesk/globalSearch/useGlobalSearch', () => ({
  useGlobalSearch: () => ({ sections, run: vi.fn(), reset: vi.fn() }),
}));

describe('MigrationDialog', () => {
  beforeEach(() => vi.clearAllMocks());

  it('never migrates on a single click — confirmation is explicit', async () => {
    const user = userEvent.setup();
    render(<MigrationDialog work={WORK} onClose={vi.fn()} />);

    await user.click(await screen.findByRole('button', { name: /Berserk/ }));

    expect(migrateWork).not.toHaveBeenCalled();
  });

  it('carries the identity of the candidate own section, not a global selector', async () => {
    /* Le défaut trouvé sur la recherche multi-sources : un résultat cliqué
       portait la source du sélecteur. Ici il déplacerait une progression vers
       la mauvaise œuvre. Berserk vit dans la SECONDE section (MangaDex,
       111) : si le code capturait la première section (AnimeSama, 222) au
       lieu de celle du bouton cliqué, la cible serait 'suwayomi:222:80' et
       cette assertion rougirait. */
    vi.mocked(apiClient).mockResolvedValue({});
    vi.mocked(migrateWork).mockResolvedValue({
      matched: 2,
      unmatched: [3],
      target_external_id: 'suwayomi:111:80',
    });
    const user = userEvent.setup();
    render(<MigrationDialog work={WORK} onClose={vi.fn()} />);

    await user.click(await screen.findByRole('button', { name: /Berserk/ }));
    await user.click(screen.getByRole('button', { name: /migrer/i }));

    expect(migrateWork).toHaveBeenCalledWith('suwayomi:999:70', 'suwayomi:111:80');
  });

  it('reports what could not be carried, and says where the offline files went', async () => {
    vi.mocked(apiClient).mockResolvedValue({});
    vi.mocked(migrateWork).mockResolvedValue({
      matched: 2,
      unmatched: [3],
      target_external_id: 'suwayomi:111:80',
    });
    const user = userEvent.setup();
    render(<MigrationDialog work={WORK} onClose={vi.fn()} />);

    await user.click(await screen.findByRole('button', { name: /Berserk/ }));
    await user.click(screen.getByRole('button', { name: /migrer/i }));

    expect(await screen.findByText(/3/)).toBeInTheDocument();
    expect(screen.getByText(/hors-ligne/i)).toBeInTheDocument();
  });

  it('freezes the dialog while a migration is in flight (I1) — closing early would hide a result the user never saw', async () => {
    /* Sans ce verrou : fermer pendant l'appel laisse `confirm()` continuer en
       tâche de fond ; si elle réussit, le favori d'origine est supprimé côté
       serveur SANS QUE PERSONNE NE LE VOIE, et un second essai reçoit
       `not_in_library`, affiché comme un échec alors que la migration avait
       réussi. On garde l'import "en vol" avec une promesse qu'on ne résout
       que nous-mêmes, pour observer l'état pendant que `migrating` est vrai. */
    let resolveImport: (value: unknown) => void = () => {};
    vi.mocked(apiClient).mockReturnValue(
      new Promise((resolve) => {
        resolveImport = resolve;
      }),
    );
    vi.mocked(migrateWork).mockResolvedValue({
      matched: 1,
      unmatched: [],
      target_external_id: 'suwayomi:111:80',
    });
    const onClose = vi.fn();
    const user = userEvent.setup();
    render(<MigrationDialog work={WORK} onClose={onClose} />);

    await user.click(await screen.findByRole('button', { name: /Berserk/ }));
    await user.click(screen.getByRole('button', { name: /migrer/i }));

    // L'import est en vol (la promesse n'est pas encore résolue) : Annuler
    // est désactivé, Échap ne ferme rien, et le bouton X du dialogue — le
    // SEUL des trois chemins de fermeture qui ne passe PAS par les props
    // `closeOnEscape`/`closeOnBackdropClick` de `Modal`, uniquement par notre
    // propre `guardedClose` — non plus.
    expect(screen.getByRole('button', { name: /annuler/i })).toBeDisabled();
    await user.keyboard('{Escape}');
    expect(onClose).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: /fermer/i }));
    expect(onClose).not.toHaveBeenCalled();

    // Débloque l'appel : la migration va au bout, et le dialogue redevient
    // fermable — mais seulement maintenant que le résultat est affiché.
    resolveImport({});
    expect(await screen.findByText(/rattaché/i)).toBeInTheDocument();
  });

  it('always mentions the offline files, even when nothing was left unmatched', async () => {
    /* Trou débusqué en revue : rien ne verrouillait le fait que la phrase sur
       les chapitres hors-ligne s'affiche même quand `unmatched` est vide —
       c'est justement le cas le plus fréquent (une migration qui n'a RIEN
       perdu), et celui où l'utilisateur a le plus besoin de savoir que ses
       fichiers déjà téléchargés ne sont pas partis avec le reste. */
    vi.mocked(apiClient).mockResolvedValue({});
    vi.mocked(migrateWork).mockResolvedValue({
      matched: 5,
      unmatched: [],
      target_external_id: 'suwayomi:111:80',
    });
    const user = userEvent.setup();
    render(<MigrationDialog work={WORK} onClose={vi.fn()} />);

    await user.click(await screen.findByRole('button', { name: /Berserk/ }));
    await user.click(screen.getByRole('button', { name: /migrer/i }));

    expect(await screen.findByText(/hors-ligne/i)).toBeInTheDocument();
    // Rien à lister : la section "sans équivalent" ne doit pas apparaître à
    // côté d'une phrase qui, elle, reste permanente.
    expect(screen.queryByText(/équivalent/i)).not.toBeInTheDocument();
  });
});
