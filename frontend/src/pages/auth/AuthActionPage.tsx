import React, { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { ArrowLeft, Lock, Eye, EyeOff, Check, Loader2 } from 'lucide-react';
import { verifyPasswordResetCode, confirmPasswordReset, applyActionCode } from 'firebase/auth';
import { auth } from '../../utils/firebase';
import { authErrorMessage } from '../../utils/authErrors';
import { BrandLogo } from '../../components/ui/BrandLogo';
import { LAB_CTA } from '../labs/components/shared/LabKit';

/** Firebase accepte 6 caractères ; on en demande 8, c'est le plancher qui
 *  vaut quelque chose. */
const MIN_PASSWORD_LENGTH = 8;

const KNOWN_MODES = new Set(['resetPassword', 'verifyEmail', 'recoverEmail']);

type Phase =
  | { kind: 'checking' }
  | { kind: 'dead' }
  | { kind: 'reset'; email: string }
  | { kind: 'reset-done' }
  | { kind: 'applied'; mode: string };

/** Page d'atterrissage des liens envoyés par Firebase Auth (réinitialisation
 *  de mot de passe, vérification d'e-mail…). Remplace la page générique de
 *  Firebase à condition de l'avoir déclarée dans la console du projet. */
const AuthActionPage: React.FC = () => {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const mode = params.get('mode') ?? '';
  const code = params.get('oobCode') ?? '';

  // Sans code ou avec un mode inconnu, rien à vérifier : le lien est mort
  // d'emblée, sans passer par l'état de vérification.
  const [phase, setPhase] = useState<Phase>(() =>
    code && KNOWN_MODES.has(mode) ? { kind: 'checking' } : { kind: 'dead' },
  );
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [reveal, setReveal] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!code || !KNOWN_MODES.has(mode)) return;
    let cancelled = false;
    const run = async () => {
      try {
        if (mode === 'resetPassword') {
          const email = await verifyPasswordResetCode(auth, code);
          if (!cancelled) setPhase({ kind: 'reset', email });
        } else {
          await applyActionCode(auth, code);
          if (!cancelled) setPhase({ kind: 'applied', mode });
        }
      } catch {
        if (!cancelled) setPhase({ kind: 'dead' });
      }
    };
    void run();
    return () => {
      cancelled = true;
    };
  }, [mode, code]);

  const email = phase.kind === 'reset' ? phase.email : '';
  const rules = useMemo(
    () => [
      {
        ok: password.length >= MIN_PASSWORD_LENGTH,
        label: t('auth.action.rule_length', '{{n}} caractères ou plus', {
          n: MIN_PASSWORD_LENGTH,
        }),
      },
      {
        ok: password.length > 0 && password.toLowerCase() !== email.toLowerCase(),
        label: t('auth.action.rule_not_email', 'différent de votre adresse e-mail'),
      },
    ],
    [password, email, t],
  );
  const rulesPass = rules.every((r) => r.ok);
  const matches = confirmation.length > 0 && confirmation === password;
  const canSubmit = rulesPass && matches && !saving;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    setSaving(true);
    setError(null);
    try {
      await confirmPasswordReset(auth, code, password);
      setPhase({ kind: 'reset-done' });
    } catch (err) {
      setError(authErrorMessage(err, t));
    } finally {
      setSaving(false);
    }
  };

  const inputClass =
    'w-full pl-12 pr-12 py-3.5 rounded-xl border border-surface-text/15 bg-surface-card text-sm font-medium text-surface-text outline-none transition-colors placeholder:text-surface-muted focus:border-warning-ink';
  const iconClass =
    'absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-surface-muted pointer-events-none';
  const labelClass = 'block text-[10px] font-black uppercase tracking-[0.2em] text-surface-muted';

  const brandCopy =
    phase.kind === 'reset' || phase.kind === 'checking'
      ? t(
          'auth.action.brand_reset',
          'Nouveau départ. Choisis un mot de passe que tu n’utilises nulle part ailleurs.',
        )
      : t('auth.action.brand_default', 'Ton aventure reprend là où tu l’as laissée.');

  return (
    <div className="min-h-[calc(100vh-64px)] flex bg-surface-bg text-surface-text">
      {/* ── Brand panel ───────────────────────────────────────── */}
      <aside className="hidden lg:flex lg:w-[45%] xl:w-1/2 relative overflow-hidden bg-surface-card flex-col items-center justify-center text-center p-12 xl:p-16 border-r border-surface-text/10">
        <div className="explore-halftone pointer-events-none absolute inset-0" aria-hidden />
        <span className="explore-stamp -rotate-2 absolute top-10 left-10" aria-hidden>
          鍵
        </span>
        <div className="relative z-10 flex flex-col items-center w-full max-w-sm">
          <BrandLogo alt="Animetix" className="w-40 xl:w-48 select-none" />
          <span className="font-manga text-surface-text text-4xl tracking-tighter mt-6">
            ANIME<span className="text-accent-ink">TIX</span>
          </span>
          <p className="mt-8 text-surface-muted text-base font-medium leading-snug">{brandCopy}</p>
        </div>
      </aside>

      {/* ── Form panel ────────────────────────────────────────── */}
      <main className="flex-1 flex items-center justify-center p-6 sm:p-10">
        <div className="w-full max-w-md">
          <Link
            to="/"
            className="inline-flex items-center gap-2 text-xs font-black uppercase tracking-widest text-surface-muted hover:text-surface-text mb-10 no-underline transition-colors"
          >
            <ArrowLeft className="w-4 h-4" /> {t('auth.back_home', "Retour à l'accueil")}
          </Link>

          {phase.kind === 'checking' && (
            <div aria-busy="true" className="space-y-4">
              <div className="h-12 w-3/4 animate-pulse rounded-lg bg-surface-text/10" />
              <div className="h-4 w-1/2 animate-pulse rounded bg-surface-text/10" />
              <div className="mt-10 h-12 animate-pulse rounded-xl bg-surface-text/10" />
              <div className="h-12 animate-pulse rounded-xl bg-surface-text/10" />
            </div>
          )}

          {phase.kind === 'dead' && (
            <>
              <h1 className="text-4xl md:text-5xl font-black italic font-manga tracking-tighter uppercase text-surface-text leading-none">
                {t('auth.action.dead_title', 'Ce lien ne fonctionne plus')}
              </h1>
              <p className="mt-4 text-base font-medium text-surface-muted">
                {t(
                  'auth.action.dead_hint',
                  'Il a déjà servi, ou plus d’une heure s’est écoulée depuis l’envoi du mail. Un nouveau lien remplace celui-ci.',
                )}
              </p>
              <Link to="/auth/login/" className={`${LAB_CTA} mt-10 no-underline`}>
                {t('auth.action.dead_cta', 'Recevoir un nouveau lien')}
              </Link>
              <p className="mt-4 text-xs text-surface-muted">
                {t(
                  'auth.action.dead_how',
                  'Sur la page de connexion, saisissez votre e-mail puis « Mot de passe oublié ? ».',
                )}
              </p>
            </>
          )}

          {phase.kind === 'reset' && (
            <>
              <h1 className="text-4xl md:text-5xl font-black italic font-manga tracking-tighter uppercase text-surface-text leading-none">
                {t('auth.action.reset_title', 'Nouveau mot de passe')}
              </h1>
              <p className="mt-4 mb-10 text-base font-medium text-surface-muted">
                {t('auth.action.reset_for', 'pour')}{' '}
                <span className="font-semibold text-surface-text">{phase.email}</span>
              </p>

              <form onSubmit={handleSubmit} className="space-y-5" noValidate>
                {error && (
                  <div
                    role="alert"
                    className="bg-shu/10 border border-shu/50 text-accent-ink p-4 rounded-xl text-sm font-bold text-center"
                  >
                    {error}
                  </div>
                )}

                <div className="space-y-2">
                  <label htmlFor="new-password" className={labelClass}>
                    {t('auth.action.new_password', 'Nouveau mot de passe')}
                  </label>
                  <div className="relative">
                    <Lock className={iconClass} />
                    <input
                      id="new-password"
                      aria-label={t('auth.action.new_password', 'Nouveau mot de passe')}
                      type={reveal ? 'text' : 'password'}
                      autoComplete="new-password"
                      autoFocus
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className={inputClass}
                      placeholder="••••••••"
                    />
                    <button
                      type="button"
                      onClick={() => setReveal((v) => !v)}
                      aria-label={
                        reveal
                          ? t('auth.action.hide_password', 'Masquer le mot de passe')
                          : t('auth.action.show_password', 'Afficher le mot de passe')
                      }
                      aria-pressed={reveal}
                      className="absolute right-3 top-1/2 -translate-y-1/2 grid h-8 w-8 place-items-center rounded-lg text-surface-muted hover:text-surface-text"
                    >
                      {reveal ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                  <ul className="space-y-1 pt-1 text-xs" aria-live="polite">
                    {rules.map((rule) => (
                      <li
                        key={rule.label}
                        className={`flex items-center gap-2 ${
                          rule.ok ? 'text-surface-text' : 'text-surface-muted'
                        }`}
                      >
                        <span
                          className={`grid h-4 w-4 place-items-center rounded-full border ${
                            rule.ok
                              ? 'border-warning-ink bg-warning-ink text-on-accent'
                              : 'border-surface-text/20'
                          }`}
                          aria-hidden
                        >
                          {rule.ok && <Check className="h-3 w-3" />}
                        </span>
                        {rule.label}
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="space-y-2">
                  <label htmlFor="confirm-password" className={labelClass}>
                    {t('auth.action.confirm_password', 'Confirmation')}
                  </label>
                  <div className="relative">
                    <Lock className={iconClass} />
                    <input
                      id="confirm-password"
                      aria-label={t('auth.action.confirm_password', 'Confirmation')}
                      type={reveal ? 'text' : 'password'}
                      autoComplete="new-password"
                      value={confirmation}
                      onChange={(e) => setConfirmation(e.target.value)}
                      aria-invalid={confirmation.length > 0 && !matches ? true : undefined}
                      className={inputClass}
                      placeholder="••••••••"
                    />
                  </div>
                  {confirmation.length > 0 && !matches && (
                    <p className="text-xs text-accent-ink">
                      {t('auth.action.mismatch', 'Les deux saisies ne sont pas identiques.')}
                    </p>
                  )}
                </div>

                <button type="submit" disabled={!canSubmit} className={`${LAB_CTA} mt-2`}>
                  {saving ? (
                    <Loader2 className="h-5 w-5 animate-spin" />
                  ) : (
                    t('auth.action.submit', 'Enregistrer le nouveau mot de passe')
                  )}
                </button>
              </form>
            </>
          )}

          {phase.kind === 'reset-done' && (
            <>
              <h1 className="text-4xl md:text-5xl font-black italic font-manga tracking-tighter uppercase text-surface-text leading-none">
                {t('auth.action.done_title', 'Mot de passe enregistré')}
              </h1>
              <p className="mt-4 text-base font-medium text-surface-muted">
                {t(
                  'auth.action.done_hint',
                  'Vos autres sessions ont été déconnectées. Connectez-vous avec le nouveau mot de passe.',
                )}
              </p>
              <Link to="/auth/login/" className={`${LAB_CTA} mt-10 no-underline`}>
                {t('auth.action.done_cta', 'Se connecter')}
              </Link>
            </>
          )}

          {phase.kind === 'applied' && (
            <>
              <h1 className="text-4xl md:text-5xl font-black italic font-manga tracking-tighter uppercase text-surface-text leading-none">
                {phase.mode === 'verifyEmail'
                  ? t('auth.action.verified_title', 'Adresse e-mail confirmée')
                  : t('auth.action.recovered_title', 'Adresse e-mail rétablie')}
              </h1>
              <Link to="/auth/login/" className={`${LAB_CTA} mt-10 no-underline`}>
                {t('auth.action.done_cta', 'Se connecter')}
              </Link>
            </>
          )}
        </div>
      </main>
    </div>
  );
};

export default AuthActionPage;
