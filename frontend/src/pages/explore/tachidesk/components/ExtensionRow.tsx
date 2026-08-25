import React from 'react';
import { Loader2, Download, Trash2, ArrowUpCircle } from 'lucide-react';
import type { Extension, ExtensionAction } from '../types';
import { useAuthStore } from '../../../../store/authStore';

interface ExtensionRowProps {
  ext: Extension;
  onAction: (pkgName: string, action: ExtensionAction) => void;
  inProgress: boolean;
  getProxiedImageUrl: (url: string) => string;
}

const ExtensionRowComponent: React.FC<ExtensionRowProps> = ({
  ext,
  onAction,
  inProgress,
  getProxiedImageUrl,
}) => {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  // Suwayomi est MONO-utilisateur : installer ou retirer une extension le fait
  // pour tout le site, pas pour son propre compte. Depuis le passage en ligne
  // c'est donc réservé au propriétaire, et le backend le refuse (403
  // `owner_required`). On désactive avec un motif plutôt que de masquer : un
  // bouton absent ne dit pas pourquoi, et c'est le motif déjà retenu ici pour
  // les visiteurs anonymes.
  const isStaff = useAuthStore((s) => Boolean(s.user?.is_staff));
  const disabled = inProgress || !isAuthenticated || !isStaff;
  const lockTitle = !isAuthenticated
    ? 'Connexion requise pour gérer les extensions'
    : !isStaff
      ? 'Les extensions sont partagées par tout le site : réservé à un compte administrateur'
      : undefined;

  // Bouton d'action, coloré selon l'action (palette édition de nuit) :
  // installer = or (kin), MàJ = indigo (ai), désinstaller = vermillon (shu).
  const actionBtn = (tone: 'gold' | 'indigo' | 'shu') => {
    const tones = {
      gold: 'border-warning-ink/25 bg-[#FDB913]/10 text-warning-ink hover:bg-[#FDB913] hover:text-on-accent',
      indigo: 'border-kon/25 bg-kon/10 text-info-ink hover:bg-kon hover:text-on-accent',
      shu: 'border-shu/25 bg-shu/10 text-accent-ink hover:bg-shu hover:text-on-accent',
    } as const;
    return `flex items-center gap-1.5 rounded-xl border px-2.5 py-2.5 text-xs font-bold transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${tones[tone]}`;
  };

  return (
    <div className="group flex items-center gap-4 rounded-2xl border border-surface-text/5 bg-surface-card p-4 transition-colors hover:border-surface-text/15">
      {/* Icône */}
      {/* onError est un repli d'image (événement média), pas une interaction utilisateur. */}
      {/* eslint-disable-next-line jsx-a11y/no-noninteractive-element-interactions */}
      <img
        src={getProxiedImageUrl(ext.iconUrl)}
        alt={ext.name}
        className="h-10 w-10 flex-shrink-0 rounded-xl border border-surface-text/5 bg-surface-text/5 object-contain p-1"
        onError={(e) => {
          e.currentTarget.src = 'https://via.placeholder.com/150?text=Manga';
        }}
        loading="lazy"
        decoding="async"
      />

      {/* Infos */}
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <h4 className="line-clamp-1 text-sm font-bold text-surface-text/90 transition-colors group-hover:text-warning-ink">
            {ext.name}
          </h4>
          <span className="rounded-full bg-surface-text/5 px-2 py-0.5 text-[8px] font-black uppercase tracking-wider text-surface-muted">
            {ext.lang}
          </span>
        </div>
        <p className="mt-0.5 truncate text-[10px] font-medium tabular-nums text-surface-muted">
          v{ext.versionName}
        </p>

        <div className="mt-1.5 flex gap-1.5">
          {ext.isNsfw && (
            <span className="rounded border border-shu/20 bg-shu/10 px-1.5 py-0.5 text-[7px] font-black uppercase tracking-widest text-accent-ink">
              18+
            </span>
          )}
          {ext.isObsolete && (
            <span className="rounded border border-warning-ink/20 bg-[#FDB913]/10 px-1.5 py-0.5 text-[7px] font-black uppercase tracking-widest text-warning-ink">
              Obsolète
            </span>
          )}
        </div>
      </div>

      {/* Action */}
      <div className="flex-shrink-0">
        {ext.hasUpdate ? (
          <button
            type="button"
            onClick={() => onAction(ext.pkgName, 'update')}
            disabled={disabled}
            className={actionBtn('indigo')}
            title={lockTitle ?? "Mettre à jour l'extension"}
          >
            {inProgress ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <>
                <ArrowUpCircle className="h-4 w-4" />
                <span className="hidden text-[9px] font-black uppercase tracking-wider sm:inline">
                  MàJ
                </span>
              </>
            )}
          </button>
        ) : ext.isInstalled ? (
          <button
            type="button"
            onClick={() => onAction(ext.pkgName, 'uninstall')}
            disabled={disabled}
            className={actionBtn('shu')}
            title={lockTitle ?? "Désinstaller l'extension"}
          >
            {inProgress ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <>
                <Trash2 className="h-4 w-4" />
                <span className="hidden text-[9px] font-black uppercase tracking-wider sm:inline">
                  Suppr.
                </span>
              </>
            )}
          </button>
        ) : (
          <button
            type="button"
            onClick={() => onAction(ext.pkgName, 'install')}
            disabled={disabled}
            className={actionBtn('gold')}
            title={lockTitle ?? "Installer l'extension"}
          >
            {inProgress ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <>
                <Download className="h-4 w-4" />
                <span className="hidden text-[9px] font-black uppercase tracking-wider sm:inline">
                  Instal.
                </span>
              </>
            )}
          </button>
        )}
      </div>
    </div>
  );
};

export const ExtensionRow = React.memo(ExtensionRowComponent);
