import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Modal } from '../../../components/ui/Modal';
import { ExtensionIcon } from './ExtensionIcon';
import { groupBindingsByLang, type LangGroup } from './groupBindings';
import type { SourceBinding } from './sourceBindingsService';

interface Props {
  isOpen: boolean;
  onClose: () => void;
  bindings: SourceBinding[];
  mangaTitle?: string;
  isAuthenticated: boolean;
  onActivate: (bindingId: number) => void;
  onExpand: (pkg: string) => void;
  expandingPkg: string | null;
  /** Compte les chapitres des sources d'une langue. Réveille la VM. */
  onCountLang: (lang: string) => void;
  countingLang: string | null;
  /** La langue de l'utilisateur : celle comptée à l'ouverture. */
  appLang: string;
}

const FOCUS =
  'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink';

const TOUTES = '*';

const LIEN =
  `flex-none rounded font-manga text-[10px] font-black uppercase tracking-[0.12em] ` +
  `text-surface-muted underline underline-offset-4 transition-colors hover:text-accent-ink ${FOCUS}`;

/** La couverture d'une source, rapportée à la mieux fournie de SA langue.
 *
 *  C'est la comparaison qui compte : « 146 » ne dit rien seul, « 146 contre 232
 *  chez la voisine » décide. L'échelle est celle du groupe affiché, pas un
 *  absolu qui n'existe pas. */
function CoverageBar({ count, max }: { count: number | null; max: number }) {
  if (count === null || max <= 0) return null;
  return (
    <span
      className="hidden h-1 w-16 flex-none overflow-hidden rounded-full bg-surface-text/10 sm:block"
      aria-hidden="true"
    >
      <span
        className="block h-full rounded-full bg-surface-text/35"
        style={{ width: `${Math.max(3, Math.round((count / max) * 100))}%` }}
      />
    </span>
  );
}

/** Un filtre de langue, à l'encre kon comme les étiquettes qu'il commande. */
function LangFilter({
  code,
  count,
  active,
  onClick,
}: {
  code: string;
  count: number;
  active: boolean;
  onClick: () => void;
}) {
  const { t } = useTranslation();
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`flex-none rounded border px-2 py-1 font-manga text-[10px] font-black uppercase tracking-[0.1em] transition-colors ${FOCUS} ${
        active
          ? 'border-info-ink bg-info-ink/20 text-info-ink'
          : 'border-surface-text/15 text-surface-muted hover:border-info-ink/50 hover:text-info-ink'
      }`}
    >
      {code === TOUTES ? t('manga.sources.all_langs', 'Toutes') : code}
      <span className="ml-1.5 tabular-nums opacity-60">{count}</span>
    </button>
  );
}

/**
 * Les sources que la fiche ne montre pas, rangées par langue.
 *
 * La fiche ne garde en vue que la source en cours de lecture : douze lignes
 * équivalentes ne se comparent pas, et onze d'entre elles ne servent qu'au
 * moment où l'on veut changer. Ici, la langue devient l'axe de rangement —
 * c'est par elle qu'on choisit une autre source, pas par le nom de l'extension.
 */
export function OtherSourcesDialog({
  isOpen,
  onClose,
  bindings,
  mangaTitle,
  isAuthenticated,
  onActivate,
  onExpand,
  expandingPkg,
  onCountLang,
  countingLang,
  appLang,
}: Props) {
  const { t } = useTranslation();
  const [lang, setLang] = useState<string>(TOUTES);

  const groups: LangGroup[] = useMemo(() => groupBindingsByLang(bindings), [bindings]);
  const visibles = lang === TOUTES ? groups : groups.filter((g) => g.lang === lang);

  // On paie le comptage quand l'utilisateur REGARDE une langue, jamais à
  // l'ouverture d'une fiche. « Toutes » compte la langue de l'utilisateur et
  // elle seule : compter les seize d'un coup coûterait une découverte entière,
  // ce que ce geste sert précisément à éviter.
  const aCompter = lang === TOUTES ? appLang.split('-')[0] : lang;
  useEffect(() => {
    if (!isOpen) return;
    onCountLang(aCompter);
  }, [isOpen, aCompter, onCountLang]);

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      size="lg"
      title={t('manga.sources.other_title', 'Les autres sources')}
    >
      {groups.length > 1 && (
        <div className="mb-4 flex flex-wrap gap-1.5" role="group" aria-label="Filtrer par langue">
          <LangFilter
            code={TOUTES}
            count={bindings.length}
            active={lang === TOUTES}
            onClick={() => setLang(TOUTES)}
          />
          {groups.map((g) => (
            <LangFilter
              key={g.lang}
              code={g.lang}
              count={g.bindings.length}
              active={lang === g.lang}
              onClick={() => setLang(g.lang)}
            />
          ))}
        </div>
      )}

      <div className="max-h-[60vh] space-y-4 overflow-y-auto pr-1">
        {visibles.map((group) => (
          <div key={group.lang}>
            {/* La bande de langue ne s'affiche que si plusieurs langues sont
                à l'écran : filtrée sur une seule, elle répéterait le filtre. */}
            {lang === TOUTES && groups.length > 1 && (
              <h3 className="mb-1 flex items-center gap-3 font-manga text-[10px] font-black uppercase tracking-[0.14em] text-info-ink">
                {group.lang}
                <span className="h-px flex-1 bg-info-ink/20" aria-hidden="true" />
              </h3>
            )}
            <ul className="divide-y divide-surface-text/10">
              {group.bindings.map((binding) => (
                <li key={binding.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
                  <ExtensionIcon pkg={binding.extension_pkg} name={binding.source_name} />
                  <span className="min-w-0 flex-1 truncate font-manga text-sm font-black uppercase italic tracking-wide text-surface-text">
                    {binding.source_name}
                  </span>
                  <span className="flex-none tabular-nums text-sm font-bold text-surface-text">
                    {/* Un compte en cours n'est pas une absence : le dire évite
                        de lire « — » comme « cette source n'a rien ». */}
                    {binding.chapter_count ??
                      (countingLang === binding.lang ? (
                        <span className="italic opacity-60" aria-live="polite">
                          …
                        </span>
                      ) : (
                        '—'
                      ))}
                    <span className="ml-1 text-[10px] font-medium uppercase tracking-wider text-surface-muted">
                      ch
                    </span>
                  </span>
                  <CoverageBar
                    count={binding.chapter_count}
                    max={Math.max(...group.bindings.map((b) => b.chapter_count ?? 0))}
                  />

                  {/* Un titre qui diffère de la fiche doit se voir AVANT le clic :
                      « One Piece Digital Colored Comics » n'est pas « One Piece ». */}
                  {mangaTitle && binding.matched_title !== mangaTitle && (
                    <span className="min-w-0 basis-full truncate text-xs text-warning-ink">
                      {binding.matched_title}
                    </span>
                  )}

                  {isAuthenticated && (
                    <>
                      {/* Sonder les déclinaisons de langue d'une extension a sa
                          place ICI : c'est la fenêtre où l'on cherche une autre
                          langue, et le résultat s'y ajoute sous nos yeux. */}
                      <button
                        type="button"
                        onClick={() => onExpand(binding.extension_pkg)}
                        disabled={expandingPkg === binding.extension_pkg}
                        className={`${LIEN} disabled:no-underline disabled:opacity-40`}
                      >
                        {t('manga.sources.expand', 'Autres langues')}
                      </button>
                      <button type="button" onClick={() => onActivate(binding.id)} className={LIEN}>
                        {t('manga.sources.use', 'Lire cette source')}
                      </button>
                    </>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </Modal>
  );
}
