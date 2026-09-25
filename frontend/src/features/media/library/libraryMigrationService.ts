import { apiClient } from '../../../utils/apiClient';

export interface Orphan {
  external_id: string;
  title: string;
  source_id: string;
}

export interface OrphansReport {
  /** `unknown` = Suwayomi injoignable OU joignable mais en erreur. DISTINCT de
   *  `ok` avec zéro orpheline : confondre les deux ferait annoncer toute la
   *  bibliothèque comme morte (voir `library_migration.py`, `_sources()`) —
   *  c'est exactement le mensonge que le backend a été durci deux fois pour
   *  empêcher. Le front doit préserver cette distinction, pas la refondre. */
  status: 'ok' | 'unknown';
  orphans: Orphan[];
}

export interface MigrationReport {
  matched: number;
  /** Numéros de chapitre sans équivalent chez la cible. */
  unmatched: number[];
  target_external_id: string;
}

// `skipToast`: cette requête part automatiquement au montage de la page
// Bibliothèque (voir OrphanedSourcesBanner), y compris pour un visiteur
// anonyme — exactement comme le fait déjà `/media/favorites/` sur la même
// page. La route est `IsAuthenticated` : sans ce garde, chaque visite
// anonyme produirait un toast d'erreur 401 sur une page qui fonctionne très
// bien sans session. Un échec ici doit rester silencieux, pas remonter par
// un canal séparé — c'est tout le sens de la distinction `unknown`/`ok`.
export const fetchOrphans = (): Promise<OrphansReport> =>
  apiClient('/api/v1/library/orphans/', { skipToast: true });

/** `alive` : la source rend des chapitres ; `empty` : elle a répondu sans
 *  aucun ; `unknown` : pas pu vérifier. Voir `SourceHealthNotice`. */
export type SourceHealthState = 'alive' | 'empty' | 'unknown';

// `skipToast` : une œuvre hors bibliothèque rend 404, une source en panne un
// `unknown` — ni l'un ni l'autre n'est une erreur à crier à l'utilisateur.
export const probeSourceHealth = (externalId: string): Promise<{ state: SourceHealthState }> =>
  apiClient(`/api/v1/library/source-health/?external_id=${encodeURIComponent(externalId)}`, {
    skipToast: true,
  });

export const migrateWork = (from: string, to: string): Promise<MigrationReport> =>
  apiClient('/api/v1/library/migrate/', {
    method: 'POST',
    body: JSON.stringify({ from_external_id: from, to_external_id: to }),
  });
