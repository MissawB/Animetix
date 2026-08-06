import React from 'react';
import { useTranslation } from 'react-i18next';
import { X, Sun, Moon, Monitor, CheckCircle2, Megaphone, ShieldCheck } from 'lucide-react';
import { useAdPreferenceStore } from '../../store/adPreferenceStore';

declare global {
  interface Window {
    googlefc?: { showRevocationMessage?: () => void };
  }
}

interface SettingsDrawerProps {
  isSettingsOpen: boolean;
  theme: string;
  currentLang: 'Français' | 'English';
  toggleSettings: (forceClose?: boolean) => void;
  setTheme: (theme: string) => void;
  setCurrentLang: (lang: 'Français' | 'English') => void;
}

const SettingsDrawer: React.FC<SettingsDrawerProps> = ({
  isSettingsOpen,
  theme,
  currentLang,
  toggleSettings,
  setTheme,
  setCurrentLang,
}) => {
  const { t } = useTranslation();
  const adsEnabled = useAdPreferenceStore((s) => s.adsEnabled);
  const setAdsEnabled = useAdPreferenceStore((s) => s.setAdsEnabled);

  return (
    <aside
      id="settings-drawer"
      className={`fixed right-0 top-0 h-screen w-80 bg-surface-card dark:bg-[#1a1a2e] z-[2000] flex flex-col p-8 overflow-y-auto transition-transform duration-300 ease-[cubic-bezier(0.4,0,0.2,1)] shadow-[-20px_0_50px_rgba(0,0,0,0.1)] border-l border-gray-100 dark:border-surface-text/5 ${
        isSettingsOpen ? 'translate-x-0' : 'translate-x-full'
      }`}
    >
      <div className="mb-12 flex items-center justify-between">
        <span className="manga-font text-2xl tracking-tighter text-surface-text">
          ⚙️ {t('nav.settings', 'Paramètres')}
        </span>
        <button
          className="text-3xl hover:rotate-90 transition-transform duration-300 text-surface-text"
          onClick={() => toggleSettings(true)}
          aria-label={t('settings.close_drawer', 'Fermer les paramètres')}
        >
          <X className="w-6 h-6" />
        </button>
      </div>

      <div className="space-y-10">
        <div>
          <p className="text-[10px] font-black uppercase tracking-[0.2em] text-surface-muted mb-6">
            {t('nav.appearance', 'Apparence')}
          </p>
          <div className="grid grid-cols-3 gap-3">
            {(['light', 'dark', 'auto'] as const).map((tName) => {
              const iconMap = {
                light: <Sun className="w-5 h-5 text-yellow-500 fill-current" />,
                dark: <Moon className="w-5 h-5 text-blue-500 fill-current" />,
                auto: <Monitor className="w-5 h-5 text-surface-muted" />,
              };
              const labelMap = {
                light: t('theme.light', 'Clair'),
                dark: t('theme.dark', 'Sombre'),
                auto: t('theme.auto', 'Auto'),
              };
              return (
                <button
                  key={tName}
                  onClick={() => setTheme(tName)}
                  className={`flex flex-col items-center gap-2 p-3 rounded-2xl bg-surface-text/50 dark:bg-black/20 border-2 transition-all ${
                    theme === tName
                      ? 'border-yellow-400 bg-yellow-400/10'
                      : 'border-transparent hover:border-gray-200'
                  }`}
                >
                  {iconMap[tName]}
                  <span className="manga-font text-[9px] text-surface-text">{labelMap[tName]}</span>
                </button>
              );
            })}
          </div>
        </div>

        <div>
          <p className="text-[10px] font-black uppercase tracking-[0.2em] text-surface-muted mb-6">
            {t('nav.lang', 'Langue')}
          </p>
          <div className="space-y-3">
            {(['Français', 'English'] as const).map((lang) => (
              <button
                key={lang}
                onClick={() => setCurrentLang(lang)}
                className="w-full flex items-center justify-between p-4 rounded-2xl text-surface-text hover:bg-surface-text/50 dark:hover:bg-black/20 transition-all text-left"
              >
                <span className="manga-font text-xs">{lang}</span>
                {currentLang === lang && (
                  <CheckCircle2 className="w-4 h-4 text-green-500 fill-current" />
                )}
              </button>
            ))}
          </div>
        </div>

        <div>
          <p className="text-[10px] font-black uppercase tracking-[0.2em] text-surface-muted mb-6">
            {t('settings.ads', 'Publicités')}
          </p>
          <button
            onClick={() => setAdsEnabled(!adsEnabled)}
            aria-label={t('settings.toggle_ads', 'Basculer les publicités')}
            aria-pressed={adsEnabled}
            className="w-full flex items-center justify-between p-4 rounded-2xl text-surface-text hover:bg-surface-text/50 dark:hover:bg-black/20 transition-all text-left"
          >
            <span className="flex items-center gap-3">
              <Megaphone className="w-5 h-5 text-yellow-500" />
              <span className="manga-font text-xs">
                {t('settings.adsToggle', 'Afficher les publicités')}
              </span>
            </span>
            <span
              className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${
                adsEnabled ? 'bg-green-500' : 'bg-gray-400/40'
              }`}
            >
              <span
                className={`inline-block h-4 w-4 transform rounded-full bg-surface-card transition-transform ${
                  adsEnabled ? 'translate-x-6' : 'translate-x-1'
                }`}
              />
            </span>
          </button>
          <p className="mt-3 text-[10px] leading-relaxed text-surface-muted px-1">
            {t(
              'settings.adsHint',
              'Désactiver les pubs met aussi en pause le minage passif de Bx.',
            )}
          </p>
          <button
            onClick={() => window.googlefc?.showRevocationMessage?.()}
            className="mt-3 w-full flex items-center gap-2 p-3 rounded-2xl text-surface-muted hover:bg-surface-text/50 dark:hover:bg-black/20 transition-all text-left"
          >
            <ShieldCheck className="w-4 h-4" />
            <span className="manga-font text-[11px]">
              {t('settings.manageConsent', 'Gérer mon consentement')}
            </span>
          </button>
        </div>
      </div>

      <div className="mt-auto opacity-60 text-center text-surface-text">
        <p className="manga-font text-[8px] tracking-widest">Animetix v6.0.4</p>
      </div>
    </aside>
  );
};

export default React.memo(SettingsDrawer);
