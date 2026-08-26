import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useAuthStore } from '../../../store/authStore';
import { SectionHeader } from '../../../pages/media/components/SectionHeader';
import { ExtensionIcon } from './ExtensionIcon';
import { OtherSourcesDialog } from './OtherSourcesDialog';
import { useSourceBindings } from './useSourceBindings';
import type { SourceBinding } from './sourceBindingsService';

interface Props {
  mediaId: string;
  mangaTitle?: string;
}

const MESSAGE =
  'rounded-xl border border-surface-text/10 bg-surface-card px-4 py-3 text-sm text-surface-muted';

const FOCUS =
  'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink';

const BOUTON =
  `rounded-xl border border-surface-text/15 px-4 py-2 font-manga text-[11px] font-black uppercase ` +
  `tracking-[0.12em] text-surface-muted transition-colors hover:border-accent-ink/50 ` +
  `hover:text-accent-ink disabled:opacity-40 disabled:hover:border-surface-text/15 ` +
  `disabled:hover:text-surface-muted ${FOCUS}`;

/** L'étiquette de langue, à l'encre kon.
 *
 *  Le shu reste RÉSERVÉ à la source active — deux encres, deux sens. */
function LangChip({ lang }: { lang: string }) {
  return (
    <span className="flex-none rounded border border-info-ink/30 bg-info-ink/10 px-1.5 py-0.5 font-manga text-[10px] font-black uppercase tracking-[0.1em] text-info-ink">
      {lang}
    </span>
  );
}

/**
 * Où lire ce manga.
 *
 * La fiche ne montre QUE la source en cours de lecture : c'est elle qui décide
 * du contenu de la liste de chapitres juste en dessous, et elle seule agit sur
 * ce que le lecteur voit. Les autres n'existent qu'au moment où l'on veut
 * changer — elles vivent derrière un bouton, rangées par langue.
 *
 * Tout ce qui s'affiche vient de la base, logos compris. La VM Suwayomi n'est
 * réveillée que par le bouton de découverte ou par la lecture — jamais par
 * l'ouverture d'une fiche.
 */
export function SourceBindingsSection({ mediaId, mangaTitle }: Props) {
  const { t, i18n } = useTranslation();
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const appLang = (i18n.language || 'fr').toLowerCase();
  const [dialogOuvert, setDialogOuvert] = useState(false);
  const {
    bindings,
    loading,
    discovering,
    expandingPkg,
    searched,
    error,
    notice,
    countingLang,
    discover,
    expand,
    activate,
    countLang,
  } = useSourceBindings(mediaId, appLang);

  if (loading) return null;

  const active = bindings.find((b: SourceBinding) => b.is_active) ?? null;
  const autres = bindings.filter((b: SourceBinding) => !b.is_active);
  const apercu = autres
    .filter(
      (b: SourceBinding, i: number) =>
        autres.findIndex((x: SourceBinding) => x.extension_pkg === b.extension_pkg) === i,
    )
    .slice(0, 3);

  return (
    <section>
      <SectionHeader title={t('manga.sources.title', 'Où lire')} />

      {bindings.length === 0 && (
        <div role="status" className={MESSAGE}>
          {searched
            ? t('manga.sources.none_found', 'Cherché sur les sources : aucune ne propose ce titre.')
            : t('manga.sources.never_searched', 'Sources pas encore cherchées pour ce manga.')}
        </div>
      )}

      {active && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl border border-accent-ink/40 border-l-[3px] border-l-accent-ink bg-accent-ink/[0.06] px-3 py-3">
          <ExtensionIcon pkg={active.extension_pkg} name={active.source_name} size="md" />
          <span className="min-w-0 flex-1 truncate font-manga text-sm font-black uppercase italic tracking-wide text-surface-text">
            {active.source_name}
          </span>
          <LangChip lang={active.lang} />
          <span className="flex-none tabular-nums text-sm font-bold text-surface-text">
            {active.chapter_count ?? '—'}
            <span className="ml-1 text-[10px] font-medium uppercase tracking-wider text-surface-muted">
              ch
            </span>
          </span>
          <span className="inline-flex flex-none items-center gap-1.5 font-manga text-[10px] font-black uppercase tracking-[0.12em] text-accent-ink">
            <span className="h-1.5 w-1.5 rounded-full bg-accent-ink" aria-hidden="true" />
            {t('manga.sources.active', 'En lecture')}
          </span>

          {/* Un titre qui diffère de la fiche doit se voir AVANT le clic :
              « One Piece Digital Colored Comics » n'est pas « One Piece ». */}
          {mangaTitle && active.matched_title !== mangaTitle && (
            <span className="min-w-0 basis-full truncate text-xs text-warning-ink">
              {active.matched_title}
            </span>
          )}
        </div>
      )}

      {/* Aucune source active alors que la fiche en connaît : la liste de
          chapitres est donc vide. Le dire, plutôt que de laisser deviner. */}
      {!active && bindings.length > 0 && (
        <div role="status" className={MESSAGE}>
          {t(
            'manga.sources.none_active',
            'Aucune source choisie : ouvrez la liste pour en désigner une.',
          )}
        </div>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        {autres.length > 0 && (
          <button type="button" onClick={() => setDialogOuvert(true)} className={BOUTON}>
            {/* Les logos annoncent CE QU'IL Y A derrière le bouton : trois
                marques valent mieux qu'un nombre seul. Dédoublonnés par
                EXTENSION — six déclinaisons de langue de MangaDex donneraient
                sinon trois fois le même logo, qui n'annonce rien. */}
            <span className="mr-2 inline-flex -space-x-1 align-middle">
              {apercu.map((b: SourceBinding) => (
                <ExtensionIcon key={b.extension_pkg} pkg={b.extension_pkg} name={b.source_name} />
              ))}
            </span>
            {t('manga.sources.others', '{{count}} autres sources', { count: autres.length })}
          </button>
        )}

        {isAuthenticated && (
          <button
            type="button"
            onClick={() => void discover()}
            disabled={discovering}
            className={BOUTON}
          >
            {discovering
              ? t('manga.sources.searching', 'Recherche en cours…')
              : t('manga.sources.search', 'Chercher où lire ce manga')}
          </button>
        )}
      </div>

      {notice && (
        <div role="status" className={`mt-3 ${MESSAGE}`}>
          {notice}
        </div>
      )}

      {error && (
        <div role="alert" className={`mt-3 ${MESSAGE} border-warning-ink/30 text-warning-ink`}>
          {error}
        </div>
      )}

      <OtherSourcesDialog
        isOpen={dialogOuvert}
        onClose={() => setDialogOuvert(false)}
        bindings={autres}
        mangaTitle={mangaTitle}
        isAuthenticated={isAuthenticated}
        onActivate={(id) => {
          setDialogOuvert(false);
          void activate(id);
        }}
        // La fenêtre RESTE ouverte : le dépliage ajoute des langues à la liste
        // qu'on est en train de parcourir, la refermer cacherait son résultat.
        onExpand={(pkg) => void expand(pkg)}
        expandingPkg={expandingPkg}
        onCountLang={countLang}
        countingLang={countingLang}
        appLang={appLang}
      />
    </section>
  );
}
