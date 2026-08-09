import React, { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { AlertTriangle } from 'lucide-react';
import { fetchOrphans, type Orphan } from './libraryMigrationService';
import { useAuthStore } from '../../../store/authStore';
import { MigrationDialog } from './MigrationDialog';

/** Signale les œuvres de la bibliothèque dont la source Suwayomi n'est plus
 *  installée. Se monte comme `LibraryBackupPanel` : lit son propre état, la
 *  page ne lui passe aucune condition. */
export const OrphanedSourcesBanner: React.FC = () => {
  const { t } = useTranslation();
  const [orphans, setOrphans] = useState<Orphan[]>([]);
  // L'orpheline sur laquelle le dialogue de migration (Task 6) est ouvert.
  // `null` = fermé : évite un second booléen à garder synchrone avec elle.
  const [target, setTarget] = useState<Orphan | null>(null);

  // `/library/orphans/` est `IsAuthenticated` côté backend, et — contrairement
  // aux routes de `LibraryBackupPanel`, qui ne partent que sur clic —
  // `fetchOrphans()` part AUTOMATIQUEMENT au montage : sans ce garde, un
  // visiteur anonyme déclenche un 401 garanti à chaque chargement de la page
  // Bibliothèque. `skipToast` (côté service) supprime le bruit du toast, pas
  // la requête elle-même — inutile de la lancer pour un visiteur dont on sait
  // déjà qu'elle échouera.
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  // Le store démarre à `{ isAuthenticated: false, isLoading: true }` et
  // Firebase tranche en asynchrone : une garde sur `isAuthenticated` seul
  // ferait apparaître le bandeau APRÈS coup, au-dessus d'une page déjà
  // peinte — même piège que documenté dans `LibraryBackupPanel`. Pendant la
  // résolution, on reste monté (mais on ne fetch pas encore, voir la
  // condition de l'effet ci-dessous).
  const isAuthLoading = useAuthStore((s) => s.isLoading);

  // Extrait de l'effet pour être réutilisable après une migration réussie
  // (I2, revue) : sans un second appelant, l'œuvre migrée resterait listée
  // comme orpheline jusqu'au rechargement complet de la page, et la
  // recliquer relancerait une migration sur un favori déjà supprimé côté
  // serveur — voir `MigrationDialog.onMigrated`.
  const loadOrphans = useCallback(() => {
    // Le rapport distingue `status: 'ok'` (zéro orpheline) de
    // `status: 'unknown'` (Suwayomi injoignable ou en erreur) — cette
    // distinction existe côté backend précisément pour éviter qu'un Suwayomi
    // en panne fasse passer TOUTE la bibliothèque pour orpheline. Ici, les
    // DEUX cas laissent `orphans` vide et rendent donc le MÊME `null` : le
    // bandeau reste muet aussi bien quand tout va bien que quand on ne peut
    // pas vérifier — annoncer « impossible de vérifier vos sources » sur une
    // page qui fonctionne très bien sans Suwayomi répondrait à une question
    // que personne n'a posée. Ne PAS fusionner ces deux états côté API pour
    // autant : c'est cette même distinction que `source-health` et `migrate`
    // s'appuient dessus ailleurs, et que le backend a été durci deux fois
    // pour préserver.
    fetchOrphans()
      .then((report) => setOrphans(report.status === 'ok' ? report.orphans : []))
      .catch(() => setOrphans([]));
  }, []);

  useEffect(() => {
    // Anonyme CONFIRMÉ (ni connecté, ni en cours de résolution) : rien à
    // vérifier, la route rendrait systématiquement 401. Pendant la
    // résolution (isAuthLoading), on attend plutôt que de tirer une requête
    // vouée à l'échec la moitié du temps. Pas de `setOrphans([])` ici : un
    // `setState` synchrone dans le corps de l'effet déclenche un rendu en
    // cascade (règle `react-hooks/set-state-in-effect`) pour une valeur
    // qu'on peut dériver directement au rendu — voir `visibleOrphans`
    // ci-dessous, qui masque `orphans` dès que l'auth n'est plus favorable,
    // sans jamais avoir besoin de vider l'état lui-même.
    if (!isAuthenticated || isAuthLoading) return;
    loadOrphans();
    // Dépend de l'auth : la résolution Firebase peut trancher APRÈS le
    // premier rendu (isAuthLoading true -> false), et c'est ce changement de
    // valeur qui doit déclencher le premier fetch réel — pas seulement le
    // montage.
  }, [isAuthenticated, isAuthLoading, loadOrphans]);

  // Dérivé, pas stocké : si l'auth bascule vers « anonyme confirmé » (ex.
  // déconnexion pendant que la page est ouverte) APRÈS qu'un fetch a rempli
  // `orphans`, le bandeau doit disparaître sans attendre un second cycle
  // d'effet — un `MediaItem` orphelin appartient à UN utilisateur, afficher
  // la liste du précédent à un visiteur qui vient de se déconnecter serait
  // une fuite d'information, aussi mineure que le cas soit.
  const visibleOrphans = isAuthenticated && !isAuthLoading ? orphans : [];

  // `&& !target` : une migration réussie rafraîchit la liste TOUT DE SUITE
  // (`onMigrated`), ce qui peut la vider avant que l'utilisateur n'ait fermé
  // le dialogue — sans cette clause, la section entière (dialogue de rapport
  // compris) disparaîtrait sous ses yeux au moment précis où il lit le
  // nombre de chapitres rattachés.
  if (visibleOrphans.length === 0 && !target) return null;

  return (
    <section className="mb-6 rounded-3xl border border-warning-ink/30 bg-warning-ink/5 p-5">
      <p className="mb-2 flex items-center gap-2 text-[10px] font-black uppercase tracking-wider text-warning-ink">
        <AlertTriangle className="h-3.5 w-3.5" />
        {t('library.orphans_title', 'Sources indisponibles')}
      </p>
      <p className="mb-3 text-xs text-surface-muted">
        {t(
          'library.orphans_intro',
          "La source de ces œuvres n'est plus installée. Vous pouvez les rattacher à une autre source sans perdre votre progression.",
        )}
      </p>
      <ul className="space-y-1 text-xs text-surface-text/70">
        {visibleOrphans.map((orphan) => (
          <li key={orphan.external_id}>
            {/* `orphan` capturé par la fermeture de CE bouton : c'est cette
                œuvre précise, pas une quelconque « orpheline sélectionnée »,
                que `MigrationDialog` reçoit ci-dessous. */}
            <button
              type="button"
              onClick={() => setTarget(orphan)}
              className="underline decoration-dotted underline-offset-2 hover:text-warning-ink"
            >
              {orphan.title}
            </button>
          </li>
        ))}
      </ul>

      {target && (
        <MigrationDialog work={target} onClose={() => setTarget(null)} onMigrated={loadOrphans} />
      )}
    </section>
  );
};
