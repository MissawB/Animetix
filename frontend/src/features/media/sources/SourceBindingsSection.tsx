import { useTranslation } from 'react-i18next';
import { useAuthStore } from '../../../store/authStore';
import { groupBindingsByExtension } from './groupBindings';
import { useSourceBindings } from './useSourceBindings';

interface Props {
  mediaId: string;
  mangaTitle?: string;
}

const SHELL = 'rounded-lg border border-surface-text/20 bg-surface-card px-4 py-3 text-sm';

/**
 * Où lire ce manga : les sources connues, rangées par extension puis par langue.
 *
 * Tout ce qui s'affiche vient de la base. La VM Suwayomi n'est réveillée que par
 * le bouton de découverte ou par la lecture — jamais par l'ouverture d'une fiche.
 */
export function SourceBindingsSection({ mediaId, mangaTitle }: Props) {
  const { t, i18n } = useTranslation();
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const appLang = (i18n.language || 'fr').toLowerCase();
  const {
    bindings,
    loading,
    discovering,
    expandingPkg,
    searched,
    error,
    notice,
    discover,
    expand,
    activate,
  } = useSourceBindings(mediaId, appLang);

  if (loading) return null;

  const groups = groupBindingsByExtension(bindings);

  return (
    <section className="space-y-3">
      <h2 className="font-manga text-2xl font-black uppercase italic text-accent-ink">
        {t('manga.sources.title', 'Où lire')}
      </h2>

      {groups.length === 0 && (
        <div role="status" className={SHELL}>
          {searched
            ? t('manga.sources.none_found', 'Cherché sur les sources : aucune ne propose ce titre.')
            : t('manga.sources.never_searched', 'Sources pas encore cherchées pour ce manga.')}
        </div>
      )}

      {groups.map((group) => (
        <div key={group.pkg} className={SHELL}>
          <div className="flex items-center justify-between">
            <span className="font-bold text-surface-text">{group.name}</span>
            {isAuthenticated && (
              <button
                type="button"
                onClick={() => void expand(group.pkg)}
                // CETTE extension seulement : griser tous les dépliages parce
                // qu'un seul est en cours n'apprend rien à l'utilisateur.
                disabled={expandingPkg === group.pkg}
                className="text-xs underline disabled:opacity-40"
              >
                {t('manga.sources.expand', 'Autres langues')}
              </button>
            )}
          </div>
          <ul className="mt-2 space-y-1">
            {group.bindings.map((binding) => (
              <li key={binding.id} className="flex items-center gap-3">
                <span className="text-surface-muted">{binding.lang}</span>
                <span className="text-surface-text">{binding.chapter_count ?? '—'} ch</span>
                {/* Un titre qui diffère de la fiche doit se voir AVANT le clic :
                    « One Piece Digital Colored Comics » n'est pas « One Piece ». */}
                {mangaTitle && binding.matched_title !== mangaTitle && (
                  <span className="text-warning-ink">{binding.matched_title}</span>
                )}
                {binding.is_active ? (
                  <span className="text-accent-ink">{t('manga.sources.active', '● active')}</span>
                ) : (
                  isAuthenticated && (
                    <button
                      type="button"
                      onClick={() => void activate(binding.id)}
                      className="underline"
                    >
                      {t('manga.sources.use', 'Utiliser')}
                    </button>
                  )
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}

      {isAuthenticated && (
        <button
          type="button"
          onClick={() => void discover()}
          disabled={discovering}
          className="rounded-lg border border-surface-text/20 px-3 py-1.5 text-sm disabled:opacity-40"
        >
          {discovering
            ? t('manga.sources.searching', 'Recherche en cours…')
            : t('manga.sources.search', 'Chercher où lire ce manga')}
        </button>
      )}

      {notice && (
        <div role="status" className={SHELL}>
          {notice}
        </div>
      )}

      {error && (
        <div role="alert" className={SHELL}>
          {error}
        </div>
      )}
    </section>
  );
}
