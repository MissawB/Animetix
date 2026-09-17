import React, { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Loader2 } from 'lucide-react';
import { Modal } from '../../../components/ui/Modal';
import { Button } from '../../../components/ui/Button';
import { apiClient } from '../../../utils/apiClient';
import { exploreService } from '../../explore/services/exploreService';
import { useGlobalSearch } from '../../../pages/explore/tachidesk/globalSearch/useGlobalSearch';
import type { Source } from '../../../pages/explore/tachidesk/types';
import { migrateWork, type MigrationReport, type Orphan } from './libraryMigrationService';
import { MigrationCandidateList, type PickedCandidate } from './MigrationCandidateList';

export interface MigrationDialogProps {
  work: Orphan;
  onClose: () => void;
  /** Appelé quand la migration a RÉUSSI, avant même que l'utilisateur ne
   *  ferme le dialogue — pas un simple relais de `onClose`. Le bandeau s'en
   *  sert pour rafraîchir sa liste d'orphelines (I2, revue) : sans lui,
   *  l'œuvre migrée y resterait affichée jusqu'au rechargement complet de la
   *  page, et la recliquer relancerait une migration sur une œuvre dont le
   *  favori d'origine n'existe déjà plus côté serveur. */
  onMigrated?: () => void;
}

/** Dialogue de migration d'une œuvre orpheline (Task 6). Deux règles tiennent
 *  tout le fichier :
 *
 *  1. Un candidat cliqué porte l'id de SA section (voir `MigrationCandidateList`),
 *     jamais celui d'un sélecteur global — c'est le défaut qui, ailleurs,
 *     aurait enregistré une œuvre AnimeSama comme venant de MangaDex.
 *  2. Cliquer un candidat le SÉLECTIONNE seulement ; un second bouton migre.
 *     Aucune migration sur la seule foi du titre.
 *
 *  La cible doit exister au catalogue AVANT que `/library/migrate/` ne
 *  l'accepte : `confirm()` importe donc d'abord (même route que
 *  l'explorateur), et ne migre qu'ensuite — jamais l'inverse.
 *
 *  Troisième règle, ajoutée en revue (I1) : le dialogue ne se ferme JAMAIS
 *  pendant un appel en cours. Sans ce verrou, fermer pendant `migrating`
 *  laisse `confirm()` continuer en tâche de fond — si elle réussit, le favori
 *  d'origine est supprimé côté serveur SANS QUE PERSONNE NE LE VOIE, et un
 *  second essai sur la même œuvre reçoit `not_in_library`, affiché comme un
 *  échec alors que la migration avait réussi. Un mensonge, sur une fonction
 *  dont tout le principe est de dire la vérité. */
export const MigrationDialog: React.FC<MigrationDialogProps> = ({ work, onClose, onMigrated }) => {
  const { t, i18n } = useTranslation();
  const [sources, setSources] = useState<Source[]>([]);
  // Distinct de `sources.length === 0` seul : sans ce drapeau, l'état initial
  // (rien encore chargé) et l'état final « Suwayomi ne connaît aucune source »
  // sont IDENTIQUES pour le rendu — voir plus bas, c'est ce qui empêchait de
  // sortir du spinner permanent (I1, revue).
  const [sourcesLoaded, setSourcesLoaded] = useState(false);
  const { sections, run } = useGlobalSearch(sources, i18n.language);
  const [picked, setPicked] = useState<PickedCandidate | null>(null);
  const [report, setReport] = useState<MigrationReport | null>(null);
  const [migrating, setMigrating] = useState(false);
  const [migrateError, setMigrateError] = useState<string | null>(null);

  // Drapeau de montage, même motif que l'effet de chargement des sources
  // ci-dessous : le verrou de fermeture (I1) couvre le chemin normal, mais
  // rien n'empêche un DÉMONTAGE externe pendant l'appel (le parent qui
  // disparaît pour une autre raison, ex. déconnexion) — sans ce garde, les
  // `setState` d'après-await de `confirm()` s'appliqueraient à un composant
  // déjà démonté.
  const mountedRef = useRef(true);
  useEffect(
    () => () => {
      mountedRef.current = false;
    },
    [],
  );

  // Les sources installées ne sont connues qu'ici : `useGlobalSearch` les
  // reçoit en argument, il ne les charge pas lui-même (voir TachideskExplorerPage,
  // qui les tient déjà pour l'explorateur — mais ce dialogue n'a pas accès à
  // ce hook géant, et n'a besoin que de la liste).
  useEffect(() => {
    let cancelled = false;
    exploreService
      .getSuwayomiSources()
      .then((data) => {
        if (!cancelled) setSources(Array.isArray(data) ? (data as unknown as Source[]) : []);
      })
      .catch(() => {
        if (!cancelled) setSources([]);
      })
      .finally(() => {
        // Se déclenche dans les DEUX cas (succès à vide OU rejet) : c'est
        // justement l'état que le bandeau orphelines est le plus susceptible
        // de coexister avec, puisqu'il apparaît précisément quand Suwayomi se
        // comporte mal.
        if (!cancelled) setSourcesLoaded(true);
      });
    return () => {
      cancelled = true;
    };
    // Montage unique : `exploreService` est un import stable, pas une valeur
    // de rendu — rien d'autre à mettre dans ce tableau de dépendances.
  }, []);

  // Lance la recherche multi-source sur le titre de l'orpheline dès que les
  // sources sont connues : l'utilisateur n'a rien à taper, le titre est déjà
  // connu de la bibliothèque.
  useEffect(() => {
    if (sources.length > 0) run(work.title);
  }, [sources, run, work.title]);

  // Aucune source connue APRÈS résolution (rejet ou succès à vide) : sans ce
  // drapeau, `sections` reste `[]` pour toujours (rien ne peut jamais appeler
  // `run`), et `MigrationCandidateList` rend un spinner qui ne s'arrête
  // jamais — ni erreur, ni « aucun candidat », rien. Seule sortie : Annuler.
  const noSourcesKnown = sourcesLoaded && sources.length === 0;

  const confirm = async () => {
    if (!picked) return;
    setMigrating(true);
    setMigrateError(null);
    try {
      // La route de migration exige que la cible existe déjà au catalogue :
      // on emprunte le MÊME chemin d'import que l'explorateur (voir
      // MangaDetailModal / useTachideskExplorer) plutôt que d'en maintenir un
      // second qui dupliquerait la création du MediaItem.
      await apiClient('/api/v1/explore/suwayomi/import/', {
        method: 'POST',
        body: JSON.stringify({
          source_id: picked.sourceId,
          suwayomi_manga_id: picked.manga.id,
        }),
      });
      const result = await migrateWork(
        work.external_id,
        `suwayomi:${picked.sourceId}:${picked.manga.id}`,
      );
      if (!mountedRef.current) return;
      setReport(result);
      // Le favori d'origine vient d'être supprimé côté serveur : le bandeau
      // doit le savoir MAINTENANT, pas au prochain rechargement de page.
      onMigrated?.();
    } catch {
      if (!mountedRef.current) return;
      // apiClient a déjà notifié l'échec réseau (import ou migration) par
      // toast — ce message local explique seulement qu'aucun rapport n'est
      // arrivé, sans dupliquer ce que le toast vient de dire.
      setMigrateError(t('library.migration_failed', 'La migration a échoué.'));
    } finally {
      if (mountedRef.current) setMigrating(false);
    }
  };

  // Fermeture verrouillée tant qu'un appel est en vol (voir la note de tête,
  // I1) : couvre à la fois le bouton X et la touche Échap de `Modal`, qui
  // appellent tous deux ce SEUL callback — pas besoin de dupliquer le garde.
  const guardedClose = () => {
    if (!migrating) onClose();
  };

  return (
    <Modal
      isOpen
      onClose={guardedClose}
      closeOnBackdropClick={!migrating}
      closeOnEscape={!migrating}
      title={work.title}
      size="lg"
    >
      <div className="space-y-5">
        {report ? (
          <div className="space-y-3 text-xs text-white/70">
            <p>
              {t('library.migration_matched', '{{count}} chapitre(s) rattaché(s).', {
                count: report.matched,
              })}
            </p>

            {report.unmatched.length > 0 && (
              <div>
                <p className="text-warning-ink">
                  {t('library.migration_unmatched', 'Sans équivalent chez la nouvelle source :')}
                </p>
                <ul className="mt-1 list-disc pl-4">
                  {report.unmatched.map((number) => (
                    <li key={number}>{number}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Toujours affichée : c'est le SEUL endroit où l'utilisateur
                apprend que ses chapitres hors-ligne restent sous l'ancienne
                clé (indexés sur un identifiant qui contient la source), donc
                lisibles mais plus rattachés à l'œuvre migrée. */}
            <p className="text-white/40">
              {t(
                'library.migration_offline_note',
                "Vos chapitres déjà téléchargés restent lisibles depuis la page Hors-ligne, sous l'ancien titre.",
              )}
            </p>
          </div>
        ) : (
          <>
            {noSourcesKnown ? (
              <p className="text-xs italic text-white/40">
                {t(
                  'library.migration_no_sources',
                  'Aucune source Suwayomi connue : impossible de chercher un candidat.',
                )}
              </p>
            ) : (
              <MigrationCandidateList sections={sections} picked={picked} onPick={setPicked} />
            )}

            {migrateError && <p className="text-xs text-red-400">{migrateError}</p>}

            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={guardedClose} disabled={migrating}>
                {t('common.cancel', 'Annuler')}
              </Button>
              <Button onClick={() => void confirm()} disabled={!picked || migrating}>
                {migrating ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  t('library.migration_confirm', 'Migrer vers cette œuvre')
                )}
              </Button>
            </div>
          </>
        )}
      </div>
    </Modal>
  );
};
