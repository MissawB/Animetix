import { apiClient } from '../../../utils/apiClient';

export type AdEventType = 'impression' | 'click';
export type AdType = 'banner' | 'video';

// Best-effort analytics logging. Routes through apiClient (CSRF + Firebase auth)
// but stays fire-and-forget: it never surfaces a toast and never throws to the
// caller, so a failed log can't break the ad UX.
export const logAdEvent = (eventType: AdEventType, adType: AdType): void => {
  void apiClient('/api/v1/billing/log_ad_event/', {
    method: 'POST',
    body: JSON.stringify({ event_type: eventType, ad_type: adType }),
    skipToast: true,
  }).catch(() => {
    /* analytics is best-effort */
  });
};

export const billingService = {
  // `/api/v1/admin/financials/`, et non `/api/v1/billing/admin/financial-summary/`
  // qui ne resolvait vers AUCUNE route : le tableau de bord financier ne pouvait
  // que rater. `AdminFinancialsAPIView` rend exactement les cinq champs que
  // `FinancialDashboardPage` lit -- `total_ai_cost`, `cost_by_engine`,
  // `ad_stats`, `donation_stats`, `recommendation` -- verifie champ par champ
  // avant de changer l'URL : une cible qui existe ne suffit pas, il faut la
  // bonne FORME, sinon on echange un 404 franc contre un rendu casse.
  getFinancialSummary: async () => apiClient('/api/v1/admin/financials/', { skipToast: true }),
  // Recharge active d'énergie (crédite des Bx). La récompense provient d'un
  // réseau REWARDED dédié (jamais d'AdSense) : `rewardToken` est le jeton signé
  // du réseau, vérifié côté serveur (SSV) avant crédit. null en stub dev.
  activeRecharge: async (rewardToken?: string) =>
    apiClient('/api/v1/billing/wallet/watch-ad/', {
      method: 'POST',
      body: JSON.stringify({ reward_token: rewardToken ?? null }),
    }),
};
