import React from 'react';
import { Shield, Sparkles, Camera, Loader2, Pencil, Check, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Avatar } from '../../../components/ui/Avatar';

/** Miroir de `Profile.level` côté backend (models/social.py) : un niveau
 *  tous les 500 XP. Sert uniquement à dire combien il reste avant le suivant. */
const XP_PER_LEVEL = 500;

interface ProfileHeaderCardProps {
  username: string | undefined;
  avatar?: string | null;
  rank?: string;
  rankedPoints?: number;
  level?: number;
  levelTitle?: string;
  /** 0-100, part du niveau courant déjà accomplie. */
  levelProgress?: number;
  xp?: number;
  customUsernameColor?: string | null;
  unlockedBadges?: string[];
  isOwnProfile?: boolean;
  isUploadingAvatar?: boolean;
  onAvatarSelected?: (e: React.ChangeEvent<HTMLInputElement>) => void;
  /** Renommage du pseudo (profil personnel uniquement). Doit rejeter en cas
   *  d'échec serveur : l'éditeur reste alors ouvert avec la saisie. */
  onUsernameSubmit?: (username: string) => Promise<void>;
}

export const ProfileHeaderCard: React.FC<ProfileHeaderCardProps> = ({
  username,
  avatar,
  rank,
  rankedPoints,
  level,
  levelTitle,
  levelProgress,
  xp = 0,
  customUsernameColor,
  unlockedBadges,
  isOwnProfile,
  isUploadingAvatar,
  onAvatarSelected,
  onUsernameSubmit,
}) => {
  const { t, i18n } = useTranslation();
  const [isEditingUsername, setIsEditingUsername] = React.useState(false);
  const [draftUsername, setDraftUsername] = React.useState(username ?? '');
  const [isSavingUsername, setIsSavingUsername] = React.useState(false);

  // La barre d'XP est le seul mouvement de la page : elle se remplit une fois,
  // à l'arrivée, de 0 jusqu'à la valeur réelle.
  const [barMounted, setBarMounted] = React.useState(false);
  React.useEffect(() => {
    const id = window.requestAnimationFrame(() => setBarMounted(true));
    return () => window.cancelAnimationFrame(id);
  }, []);

  const openUsernameEditor = () => {
    setDraftUsername(username ?? '');
    setIsEditingUsername(true);
  };

  const closeUsernameEditor = () => {
    if (isSavingUsername) return;
    setIsEditingUsername(false);
  };

  const submitUsername = async () => {
    if (!onUsernameSubmit || isSavingUsername) return;
    const next = draftUsername.trim();
    if (!next || next === username) {
      setIsEditingUsername(false);
      return;
    }
    setIsSavingUsername(true);
    try {
      await onUsernameSubmit(next);
      setIsEditingUsername(false);
    } catch {
      // apiClient a déjà toasté le message serveur ; on garde la saisie.
    } finally {
      setIsSavingUsername(false);
    }
  };

  const canEditUsername = Boolean(isOwnProfile && onUsernameSubmit);
  const progress = Math.max(0, Math.min(100, Math.round(levelProgress ?? 0)));
  const xpToNext = XP_PER_LEVEL - (xp % XP_PER_LEVEL);
  const fmt = (n: number) => n.toLocaleString(i18n.language);

  const avatarNode = (
    <Avatar
      src={avatar}
      name={username ?? '?'}
      className="h-32 w-32 rounded-[2rem] border border-surface-text/10 text-5xl font-black italic shadow-2xl"
      fallbackClassName="bg-[#FDB913] text-on-accent"
    />
  );

  return (
    <div className="relative overflow-hidden bg-surface-card px-8 py-12 md:px-12">
      {/* Trame demi-teinte + filet éditorial shu, signature de l'édition de nuit */}
      <div
        className="explore-halftone pointer-events-none absolute inset-0 opacity-[0.05]"
        aria-hidden
      />
      <span
        className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-[#E8442B] via-[#E8442B]/20 to-transparent"
        aria-hidden
      />
      {/* Sceau kanji « dossier » en filigrane */}
      <span
        className="font-manga pointer-events-none absolute -right-4 top-1/2 -translate-y-1/2 text-[11rem] font-black italic leading-none text-surface-text/[0.03] select-none"
        aria-hidden
      >
        録
      </span>

      <div className="relative z-10 flex flex-col items-center gap-8 md:flex-row md:items-start">
        {/* Avatar — avec upload en overlay sur son propre profil */}
        {isOwnProfile && onAvatarSelected ? (
          <label className="group/av relative shrink-0 cursor-pointer rounded-[2rem]">
            {avatarNode}
            <span className="absolute inset-0 flex flex-col items-center justify-center gap-1 rounded-[2rem] bg-surface-bg/75 opacity-0 backdrop-blur-sm transition-opacity group-hover/av:opacity-100">
              {isUploadingAvatar ? (
                <Loader2 className="h-6 w-6 animate-spin text-warning-ink" />
              ) : (
                <Camera className="h-6 w-6 text-warning-ink" />
              )}
              <span className="text-[9px] font-black uppercase tracking-widest text-surface-text">
                {isUploadingAvatar
                  ? t('auth.settings.avatar_uploading', 'Envoi…')
                  : t('auth.settings.avatar_change', 'Changer')}
              </span>
            </span>
            <span className="absolute -bottom-1.5 -right-1.5 grid h-8 w-8 place-items-center rounded-xl border border-surface-card bg-shu text-on-accent shadow-lg transition-transform group-hover/av:scale-110">
              <Camera className="h-4 w-4" />
            </span>
            <input
              type="file"
              accept="image/*"
              className="hidden"
              onChange={onAvatarSelected}
              disabled={isUploadingAvatar}
              aria-label={t('auth.settings.avatar_label', 'Photo de profil')}
            />
          </label>
        ) : (
          <div className="shrink-0">{avatarNode}</div>
        )}

        <div className="w-full min-w-0 text-center md:text-left">
          <p className="mb-2 text-[10px] font-black uppercase tracking-[0.3em] text-surface-muted">
            {t('social.profile.eyebrow', 'Dossier · 探索者')}
          </p>

          {isEditingUsername ? (
            <form
              className="mb-3 flex flex-wrap items-center justify-center gap-2 md:justify-start"
              onSubmit={(e) => {
                e.preventDefault();
                void submitUsername();
              }}
            >
              <input
                type="text"
                autoFocus
                value={draftUsername}
                onChange={(e) => setDraftUsername(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault();
                    void submitUsername();
                  } else if (e.key === 'Escape') {
                    e.preventDefault();
                    closeUsernameEditor();
                  }
                }}
                disabled={isSavingUsername}
                minLength={3}
                maxLength={30}
                aria-label={t('social.profile.username_new', 'Nouveau pseudo')}
                className="font-manga w-full max-w-xs rounded-xl border border-surface-text/20 bg-surface-bg px-4 py-2 text-3xl font-black uppercase italic tracking-tighter text-surface-text outline-none transition-colors focus:border-shu"
                style={{ color: customUsernameColor || undefined }}
              />
              <button
                type="submit"
                disabled={isSavingUsername}
                aria-label={t('social.profile.username_save', 'Enregistrer le pseudo')}
                className="grid h-10 w-10 place-items-center rounded-xl bg-shu text-on-accent transition-colors hover:bg-shu-bright disabled:opacity-60"
              >
                {isSavingUsername ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Check className="h-4 w-4" />
                )}
              </button>
              <button
                type="button"
                onClick={closeUsernameEditor}
                disabled={isSavingUsername}
                aria-label={t('social.profile.username_cancel', 'Annuler')}
                className="grid h-10 w-10 place-items-center rounded-xl border border-surface-text/15 text-surface-muted transition-colors hover:text-surface-text disabled:opacity-60"
              >
                <X className="h-4 w-4" />
              </button>
            </form>
          ) : (
            <div className="mb-3 flex flex-wrap items-center justify-center gap-3 md:justify-start">
              <h1
                className="font-manga break-words text-4xl font-black uppercase italic tracking-tighter text-surface-text drop-shadow-sm sm:text-5xl"
                style={{ color: customUsernameColor || undefined }}
              >
                {username}
              </h1>
              {canEditUsername && (
                <button
                  type="button"
                  onClick={openUsernameEditor}
                  aria-label={t('social.profile.username_edit', 'Modifier le pseudo')}
                  title={t('social.profile.username_edit', 'Modifier le pseudo')}
                  className="grid h-9 w-9 place-items-center rounded-xl border border-surface-text/15 text-surface-muted transition-colors hover:border-warning-ink hover:text-warning-ink"
                >
                  <Pencil className="h-4 w-4" />
                </button>
              )}
            </div>
          )}

          {/* Palier narratif + niveau : la ligne que l'on lit après le nom */}
          <p className="mb-5 text-base font-semibold text-surface-text">
            {levelTitle && <span>{levelTitle}</span>}
            {levelTitle && typeof level === 'number' && (
              <span className="text-surface-muted"> · </span>
            )}
            {typeof level === 'number' && (
              <span className="text-surface-muted">
                {t('social.profile.level_line', 'niveau {{level}}', { level })}
              </span>
            )}
          </p>

          {/* Progression vers le niveau suivant — le fil narratif d'un profil */}
          <div className="mx-auto mb-5 max-w-md md:mx-0">
            <div
              role="progressbar"
              aria-label={t(
                'social.profile.xp_progress_label',
                'Progression vers le niveau suivant',
              )}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={progress}
              className="h-1.5 w-full overflow-hidden rounded-full bg-surface-text/10"
            >
              <div
                className="h-full rounded-full bg-warning-ink transition-[width] duration-1000 ease-out motion-reduce:transition-none"
                style={{ width: `${barMounted ? progress : 0}%` }}
              />
            </div>
            <p className="mt-2 text-xs text-surface-muted">
              <span className="font-semibold text-surface-text">{fmt(xp)} XP</span>
              {typeof level === 'number' && (
                <>
                  <span> · </span>
                  {t('social.profile.xp_to_next', '{{xp}} XP avant le niveau {{next}}', {
                    xp: fmt(xpToNext),
                    next: level + 1,
                  })}
                </>
              )}
            </p>
          </div>

          <div className="flex flex-wrap items-center justify-center gap-3 md:justify-start">
            <span className="inline-flex items-center gap-1.5 rounded-lg border border-shu/25 bg-shu/10 px-3 py-1.5 text-xs font-bold text-accent-ink">
              <Shield className="h-3.5 w-3.5" />
              {rank || t('social.profile.rank_default', 'Explorateur')}
              {typeof rankedPoints === 'number' && (
                <span className="font-medium opacity-80">
                  {' · '}
                  {t('social.profile.ranked_points', '{{points}} pts', {
                    points: fmt(rankedPoints),
                  })}
                </span>
              )}
            </span>
            {unlockedBadges?.includes('Sponsor Or') && (
              <span className="inline-flex items-center gap-1.5 rounded-lg border-none bg-gradient-to-r from-[#FDB913] to-[#E8442B] px-3 py-1.5 text-[10px] font-black uppercase tracking-widest text-on-accent shadow-lg">
                <Sparkles className="h-3 w-3" />
                Sponsor Or
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
