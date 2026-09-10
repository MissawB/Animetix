import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useReaderStore } from '../../stores/useReaderStore';
import {
  translatePage,
  TranslationUnavailableError,
  InsufficientBalanceError,
  AuthenticationRequiredError,
} from '../../translate/translatePage';
import { useAuthStore } from '../../../../store/authStore';

type TranslationStatus =
  'idle' | 'working' | 'unavailable' | 'failed' | 'insufficient_balance' | 'login_required';

// Reflet exact de `FEATURE_BX_COSTS['manga_translate']` (backend/core/domain/
// services/berrix_economy.py) : annoncer le coût AVANT le clic, comme
// `ForgeReactorPanel` le fait déjà pour la fusion.
const TRANSLATE_COST_BX = 20;

/** Mode traduction : remplace le décor « Interactive Overlays (Mock) ».
 *  Le backend traduit une planche entière et rend une image — il ne segmente
 *  aucune case et n'extrait aucun dialogue. Cet écran ne promet donc rien de
 *  plus qu'un bouton qui traduit la page affichée. */
export const TranslateMode = () => {
  const { t } = useTranslation();
  const { pages, currentPageIndex } = useReaderStore();
  const currentPage = pages[currentPageIndex];
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  // Le store démarre à `{ isAuthenticated: false, isLoading: true }` et
  // Firebase tranche en asynchrone (voir LibraryBackupPanel) : une garde sur
  // `isAuthenticated` seul ferait apparaître le bouton APRÈS COUP, une fois
  // la réponse connue, plutôt que de simplement ne jamais l'afficher pour un
  // visiteur dont on sait déjà qu'il est anonyme.
  const isAuthLoading = useAuthStore((s) => s.isLoading);
  const walletBalance = useAuthStore((s) => s.user?.wallet_balance ?? 0);
  // Le solde affiché ci-dessous vient du profil, qui ne se rafraîchit pas tout
  // seul : les chemins qui CRÉDITENT des Bx (`PassiveAdMiner`,
  // `PowerStationPage`, `PricingPage`) appellent tous `refetchUser`, ceux qui
  // en DÉBITENT ne l'appelaient nulle part. Ce composant affiche le solde ET
  // le compare au coût — sans ce rappel, il annonce encore l'ancien montant
  // après un paiement, et peut laisser croire qu'une nouvelle traduction est
  // payable alors qu'elle ne l'est plus.
  const refetchUser = useAuthStore((s) => s.refetchUser);

  const [translated, setTranslated] = useState<string | null>(null);
  const [status, setStatus] = useState<TranslationStatus>('idle');

  // La traduction appartient à UNE page. Changer de page l'abandonne, sinon
  // on afficherait le texte d'une page sur le dessin d'une autre. Ajusté
  // PENDANT le rendu (pattern « valeur précédente en state », déjà utilisé
  // par WebtoonMode) plutôt que dans un effect : un `setState` synchrone
  // dans un effect provoquerait un rendu en cascade superflu.
  const [prevPageUrl, setPrevPageUrl] = useState(currentPage?.url);
  if (currentPage?.url !== prevPageUrl) {
    setPrevPageUrl(currentPage?.url);
    setTranslated(null);
    setStatus('idle');
  }

  if (!currentPage) {
    return (
      <div className="flex items-center justify-center h-64 text-surface-muted italic">
        Aucune page chargée
      </div>
    );
  }

  const runTranslation = async () => {
    const requested = currentPage.url;
    setStatus('working');
    try {
      const dataUrl = await translatePage(requested);
      // La page a pu changer pendant l'appel (asynchrone) : on ne pose
      // l'image reçue que si elle concerne toujours la page affichée, sinon
      // le texte traduit d'une page se retrouverait sur le dessin d'une autre.
      const current = useReaderStore.getState();
      if (current.pages[current.currentPageIndex]?.url !== requested) return;
      setTranslated(dataUrl);
      setStatus('idle');
      // Uniquement sur SUCCÈS : c'est le seul cas où des Bx ont été débités.
      // Rafraîchir aussi sur échec ajouterait une requête pour rien.
      void refetchUser();
    } catch (error) {
      // `TranslationUnavailableError` : le brain GPU qui sert cette capacité
      // n'est pas démarré — état normal en développement, pas une panne.
      // `InsufficientBalanceError` : `ensure_berrix` a refusé faute de solde,
      // avant tout travail — ni une panne ni une indisponibilité. Toute autre
      // erreur reste un vrai échec (page illisible, API en 500…).
      if (error instanceof TranslationUnavailableError) {
        setStatus('unavailable');
      } else if (error instanceof InsufficientBalanceError) {
        setStatus('insufficient_balance');
      } else if (error instanceof AuthenticationRequiredError) {
        // Le bouton reste affiché pendant la résolution Firebase (pour ne pas
        // clignoter chez les connectés) : un clic anonyme dans cette fenêtre,
        // ou après expiration de session, arrive ici. La cause est connue,
        // donc on la dit plutôt que « la traduction a échoué ».
        setStatus('login_required');
      } else {
        setStatus('failed');
      }
    }
  };

  // Anonyme CONFIRMÉ (ni connecté, ni en cours de résolution) : la route est
  // `IsAuthenticated` côté backend, et la conception demande que l'action
  // n'apparaisse pas plutôt que d'exposer un bouton qui échouerait toujours
  // à 403 — même motif que `LibraryBackupPanel`.
  const showTranslateAction = isAuthenticated || isAuthLoading;

  return (
    <div className="flex flex-col items-center">
      <div className="relative max-w-2xl w-full">
        <img
          src={translated ?? currentPage.url}
          alt={`Page ${currentPage.index + 1}`}
          className="w-full h-auto rounded-lg shadow-2xl border-4 border-anime-accent/30"
          loading="lazy"
          decoding="async"
        />
      </div>

      {showTranslateAction ? (
        <>
          <div className="mt-8 flex items-center gap-3">
            <button
              onClick={runTranslation}
              disabled={status === 'working'}
              className="px-6 py-2.5 rounded-xl bg-anime-accent text-surface-text text-xs font-black uppercase tracking-widest transition-all disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {status === 'working'
                ? t('reader.translate_working', 'Traduction en cours…')
                : t('reader.translate_action', 'Traduire cette page')}
            </button>

            {translated && (
              <button
                onClick={() => setTranslated(null)}
                className="px-6 py-2.5 rounded-xl border border-surface-text/20 text-surface-muted text-xs font-black uppercase tracking-widest transition-all hover:text-surface-text hover:bg-surface-text/5"
              >
                {t('reader.translate_original', "Voir l'originale")}
              </button>
            )}
          </div>

          {/* Le coût s'annonce AVANT le clic — jamais découvert après coup.
              Même convention que `ForgeReactorPanel` : coût affiché en
              permanence, solde affiché seulement une fois connu (l'anonyme
              en cours de résolution n'a pas encore de solde à montrer). */}
          <p className="mt-2 text-[10px] uppercase tracking-widest text-surface-muted">
            {t('reader.translate_cost', 'Coût : {{cost}} Bx', { cost: TRANSLATE_COST_BX })}
            {isAuthenticated && (
              <span className={walletBalance < TRANSLATE_COST_BX ? 'text-accent-ink' : ''}>
                {' · '}
                {t('reader.translate_balance', 'Solde : {{balance}} Bx', {
                  balance: walletBalance,
                })}
              </span>
            )}
          </p>
        </>
      ) : (
        <p className="mt-8 text-sm text-surface-muted italic">
          {t('reader.translate_login_required', 'Connexion requise pour traduire cette page.')}
        </p>
      )}

      {status === 'working' && (
        <p className="mt-4 text-sm text-surface-muted italic">
          {t(
            'reader.translate_working_hint',
            'Chaque bulle est traduite séparément : comptez quelques dizaines de secondes.',
          )}
        </p>
      )}

      {status === 'login_required' && (
        <p className="mt-4 text-sm text-surface-muted italic">
          {t('reader.translate_login_required', 'Connexion requise pour traduire cette page.')}
        </p>
      )}

      {status === 'unavailable' && (
        <p className="mt-4 text-sm text-surface-muted italic">
          {t('reader.translate_unavailable', 'La traduction est indisponible pour le moment.')}
        </p>
      )}
      {status === 'insufficient_balance' && (
        <p className="mt-4 text-sm text-warning-ink italic">
          {t('reader.translate_insufficient_balance', {
            defaultValue: 'Solde Berrix insuffisant : la traduction coûte {{cost}} Bx.',
            cost: TRANSLATE_COST_BX,
          })}
        </p>
      )}
      {status === 'failed' && (
        <p className="mt-4 text-sm text-red-400 italic">
          {t('reader.translate_failed', 'La traduction a échoué.')}
        </p>
      )}
    </div>
  );
};
