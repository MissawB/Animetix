import React from 'react';
import { Link } from 'react-router-dom';
import { useUIStore } from '../store/uiStore';
import { useAuthStore } from '../store/authStore';
import {
  Menu,
  Shield,
  Sparkles,
  Sliders,
  User,
  LogOut,
  LogIn,
  UserPlus,
  Bell,
  HelpCircle,
  Zap,
  ChevronDown,
  X,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { usePersonalizationStore } from '../store/personalizationStore';
import { useNotificationStore } from '../store/notificationStore';
import { PersonalizationPanel } from './shared/PersonalizationPanel';
import { Avatar } from './ui/Avatar';
import { BrandLogo } from './ui/BrandLogo';
import { QueueBadge } from '../features/manga-reader/offline/QueueBadge';
import { useDownloadQueueRunner } from '../features/manga-reader/offline/useDownloadQueue';

const Navbar: React.FC = () => {
  const { t } = useTranslation();
  const toggleSidebar = useUIStore((state) => state.toggleSidebar);
  const { user, logout } = useAuthStore();
  const { isPersonalizationEnabled, setPersonalizationEnabled } = usePersonalizationStore();
  const { unreadCount } = useNotificationStore();
  const [showMenu, setShowMenu] = React.useState(false);
  const [showPersonalizationPanel, setShowPersonalizationPanel] = React.useState(false);

  // UNE seule fois pour toute l'app : reprend la file au montage. La Navbar
  // étant présente sur toutes les pages, c'est l'unique endroit où monter
  // l'exécutant — deux montages créeraient deux exécutants concurrents.
  useDownloadQueueRunner();

  const closeMenu = () => setShowMenu(false);

  const menuItem =
    'flex items-center gap-3 w-full px-3 py-2.5 rounded-xl no-underline text-sm font-medium text-surface-muted hover:bg-surface-text/[0.06] hover:text-surface-text transition-colors text-left';

  return (
    <nav className="sticky top-0 z-[1000] flex items-center justify-between border-b border-surface-text/10 bg-surface-bg/90 px-6 py-3.5 text-surface-text backdrop-blur-md md:px-10">
      {/* Filet éditorial shu, signature de l'édition de nuit */}
      <span
        className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-[#E8442B] via-[#E8442B]/20 to-transparent"
        aria-hidden
      />

      {/* Left: menu + brand */}
      <div className="flex items-center gap-4">
        <button
          className="grid h-11 w-11 place-items-center rounded-xl border border-surface-text/10 bg-surface-card text-surface-text transition-all hover:border-shu hover:text-accent-ink active:scale-95"
          onClick={() => toggleSidebar()}
          aria-label={t('nav.toggle_sidebar', 'Ouvrir le menu')}
        >
          <Menu className="h-5 w-5" />
        </button>
        <Link to="/" className="group flex items-center gap-2.5 no-underline">
          <BrandLogo className="h-7" />
          <span className="font-manga hidden text-lg font-black uppercase italic tracking-tighter text-surface-text sm:block">
            ANIME<span className="text-accent-ink">TIX</span>
          </span>
        </Link>
      </div>

      {/* Right: essentials + account menu */}
      <div className="flex shrink-0 items-center gap-2.5">
        {/* File de téléchargement hors-ligne : ne rend rien si elle est vide */}
        <QueueBadge />

        {user ? (
          <>
            {/* Solde Berrix — voix données (or) */}
            <Link
              to="/power-station/"
              className="group flex items-center gap-2 rounded-xl border border-warning-ink/20 bg-[#FDB913]/10 px-3 py-2 no-underline transition-all hover:border-warning-ink/40"
            >
              <Zap className="h-3.5 w-3.5 fill-current text-warning-ink transition-transform group-hover:scale-110" />
              <span className="font-manga text-[11px] font-black italic text-warning-ink">
                {user.wallet_balance?.toLocaleString() || 0}{' '}
                <span className="text-[8px] opacity-70">Bx</span>
              </span>
            </Link>

            {/* Notifications */}
            <Link
              to="/notifications/"
              className="relative grid h-10 w-10 place-items-center rounded-xl text-surface-muted transition-colors hover:bg-surface-text/[0.06] hover:text-surface-text"
              aria-label={t('nav.notifications', 'Notifications')}
            >
              <Bell className="h-5 w-5" />
              {unreadCount > 0 && (
                <span className="absolute right-1.5 top-1.5 flex h-4 w-4 items-center justify-center rounded-full bg-shu text-[9px] font-black text-on-accent">
                  {unreadCount > 99 ? '99+' : unreadCount}
                </span>
              )}
            </Link>

            {/* Account menu */}
            <div className="relative">
              <button
                onClick={() => setShowMenu((v) => !v)}
                className="flex items-center gap-2 rounded-xl border border-surface-text/10 bg-surface-card py-1.5 pl-1.5 pr-2.5 transition-all hover:border-warning-ink/50"
                aria-haspopup="menu"
                aria-expanded={showMenu}
                aria-label={t('nav.account_menu', 'Menu du compte')}
              >
                <Avatar
                  src={user.avatar}
                  name={user.username ?? '?'}
                  className="h-7 w-7 shrink-0 rounded-lg text-sm font-black italic"
                  fallbackClassName="bg-[#FDB913] text-on-accent"
                />
                <span className="font-manga hidden max-w-[100px] truncate text-xs font-black italic text-surface-text sm:block">
                  {user.username}
                </span>
                <ChevronDown
                  className={`h-4 w-4 text-surface-muted transition-transform ${showMenu ? 'rotate-180' : ''}`}
                />
              </button>

              {showMenu && (
                <>
                  <div
                    className="fixed inset-0 z-40"
                    onClick={closeMenu}
                    onKeyDown={(e) => {
                      if (e.key === 'Escape') closeMenu();
                    }}
                    role="button"
                    tabIndex={-1}
                    aria-label={t('nav.close_menu', 'Fermer le menu')}
                  />
                  <div
                    className="absolute right-0 top-full z-50 mt-3 w-64 animate-in fade-in slide-in-from-top-2 rounded-2xl border border-surface-text/10 bg-surface-card p-2 shadow-2xl duration-200"
                    role="menu"
                  >
                    <div className="mb-1 border-b border-surface-text/10 px-3 pb-3 pt-2">
                      <p className="font-manga m-0 truncate text-sm font-black italic text-surface-text">
                        {user.username}
                      </p>
                      <p className="m-0 text-[10px] font-black uppercase tracking-widest text-warning-ink">
                        {user.tier === 'premium'
                          ? t('nav.tier_boosted', 'Boosté')
                          : t('nav.tier_standard', 'Standard')}
                      </p>
                    </div>

                    <Link
                      to={`/profile/${user.username}/`}
                      onClick={closeMenu}
                      className={menuItem}
                      role="menuitem"
                    >
                      <User className="h-4 w-4" /> {t('nav.my_profile', 'Mon profil')}
                    </Link>

                    <button
                      onClick={() => setPersonalizationEnabled(!isPersonalizationEnabled)}
                      className={menuItem}
                      role="menuitemcheckbox"
                      aria-checked={isPersonalizationEnabled}
                    >
                      <Sparkles
                        className={`h-4 w-4 ${isPersonalizationEnabled ? 'text-warning-ink' : 'text-surface-muted'}`}
                      />
                      <span className="flex-1">
                        {t('nav.hyper_perso', 'Hyper-personnalisation')}
                      </span>
                      <span
                        className={`rounded px-1.5 py-0.5 text-[9px] font-black uppercase ${
                          isPersonalizationEnabled
                            ? 'bg-[#FDB913]/15 text-warning-ink'
                            : 'bg-surface-text/10 text-surface-muted'
                        }`}
                      >
                        {isPersonalizationEnabled ? 'ON' : 'OFF'}
                      </span>
                    </button>

                    <button
                      onClick={() => {
                        closeMenu();
                        setShowPersonalizationPanel(true);
                      }}
                      className={menuItem}
                      role="menuitem"
                    >
                      <Sliders className="h-4 w-4" />{' '}
                      {t('nav.perso_settings', 'Personnalisation avancée')}
                    </button>

                    <Link to="/support/" onClick={closeMenu} className={menuItem} role="menuitem">
                      <HelpCircle className="h-4 w-4" /> {t('nav.support', 'Support technique')}
                    </Link>

                    {user?.is_staff && (
                      <Link
                        to="/admin/dashboard/"
                        onClick={closeMenu}
                        className={menuItem}
                        role="menuitem"
                      >
                        <Shield className="h-4 w-4 text-accent-ink" />{' '}
                        {t('nav.admin', 'Administration')}
                      </Link>
                    )}

                    <div className="my-1 border-t border-surface-text/10" />
                    <button
                      onClick={() => {
                        closeMenu();
                        logout();
                      }}
                      className={`${menuItem} !text-accent-ink hover:!bg-shu/10`}
                      role="menuitem"
                    >
                      <LogOut className="h-4 w-4" /> {t('auth.logout', 'Déconnexion')}
                    </button>
                  </div>
                </>
              )}
            </div>
          </>
        ) : (
          <>
            <Link
              to="/auth/login/"
              className="flex items-center gap-2 px-3 py-2 text-xs font-black uppercase italic tracking-widest text-surface-muted no-underline transition-colors hover:text-surface-text"
            >
              <LogIn className="h-4 w-4" />{' '}
              <span className="hidden sm:inline">{t('auth.login.link', 'Connexion')}</span>
            </Link>
            <Link
              to="/auth/register/"
              className="flex items-center gap-2 rounded-xl border-none bg-shu px-4 py-2.5 text-xs font-black uppercase italic tracking-widest text-on-accent no-underline transition-all hover:scale-105 hover:bg-[#c93a24] active:scale-95"
            >
              <UserPlus className="h-4 w-4" />{' '}
              <span className="hidden sm:inline">{t('auth.register.link', "S'inscrire")}</span>
            </Link>
          </>
        )}
      </div>

      {/* Advanced personalization panel */}
      {showPersonalizationPanel && (
        <>
          <div
            className="fixed inset-0 z-[1090] bg-black/60 backdrop-blur-sm"
            onClick={() => setShowPersonalizationPanel(false)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setShowPersonalizationPanel(false);
            }}
            role="button"
            tabIndex={-1}
            aria-label={t('nav.close_panel', 'Fermer le panneau')}
          />
          {/* Conteneur centré (flex) : évite le conflit transform/animation et
              permet une entrée qui glisse depuis le haut de l'écran. */}
          <div className="pointer-events-none fixed inset-0 z-[1100] flex items-center justify-center p-4">
            <div className="pointer-events-auto max-h-[85vh] w-full max-w-md overflow-y-auto animate-in fade-in slide-in-from-top-16 rounded-2xl border border-surface-text/10 bg-surface-card p-6 shadow-2xl duration-300 ease-out">
              <div className="mb-6 flex items-center justify-between">
                <h4 className="font-manga text-sm font-black uppercase italic tracking-widest text-surface-text">
                  {t('personalization.title', 'Personnalisation')}
                </h4>
                <button
                  onClick={() => setShowPersonalizationPanel(false)}
                  className="grid h-8 w-8 place-items-center rounded-lg text-surface-muted transition-colors hover:bg-surface-text/10 hover:text-surface-text"
                  aria-label={t('nav.close', 'Fermer')}
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <PersonalizationPanel />
            </div>
          </div>
        </>
      )}
    </nav>
  );
};

export default Navbar;
