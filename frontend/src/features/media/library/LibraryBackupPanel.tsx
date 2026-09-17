import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQueryClient } from '@tanstack/react-query';
import { Download, Upload, Loader2 } from 'lucide-react';
import { exportLibrary, importLibrary, type ImportReport } from './libraryBackupService';
import { useToastStore } from '../../../store/toastStore';
import { useAuthStore } from '../../../store/authStore';
import { mangaFavoritesKey } from '../../manga-reader/progress/useMangaProgress';
import { categoriesKey, mangaCategoriesRootKey } from '../categories/useCategories';

const BTN =
  'inline-flex items-center gap-2 rounded-xl border border-surface-text/10 px-4 py-2 text-[10px] font-black uppercase tracking-[0.2em] text-surface-muted transition-colors hover:border-surface-text/30 hover:text-surface-text/90 disabled:cursor-not-allowed disabled:opacity-40';

// Reflet exact de `DATA_UPLOAD_MAX_MEMORY_SIZE` (backend/api/animetix_project/
// settings.py) : un fichier au-delà sera de toute façon rejeté côté serveur,
// inutile de le lire puis le parser en entier côté client avant de le savoir.
const MAX_IMPORT_FILE_BYTES = 52_428_800;

interface ExportPayload {
  portable?: boolean;
}

/** Sauvegarde de la bibliothèque de l'utilisateur — favoris, catégories,
 *  progression et signets. Rien à voir avec la bibliothèque de Suwayomi, qui
 *  reste vide : cette application ne l'alimente jamais, elle s'en sert comme
 *  proxy de sources. */
export const LibraryBackupPanel: React.FC = () => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  // Le store démarre à `{ isAuthenticated: false, isLoading: true }` et
  // Firebase tranche en asynchrone, alors que la page mère peint déjà son
  // contenu depuis le cache React Query persisté 24h — la garde vit ICI
  // (plutôt que dans MangaLibraryPage, qui monte ce panneau sans condition)
  // précisément pour ne dépendre que d'`isAuthenticated` seul le ferait
  // apparaître APRÈS Firebase, une fois la page déjà affichée : même piège
  // que celui déjà documenté sur le bouton catégories des cartes, en pire
  // ici puisque ce panneau est un bloc entier qui pousse le reste du
  // contenu au lieu d'une icône.
  const isAuthLoading = useAuthStore((s) => s.isLoading);

  const [isExporting, setIsExporting] = useState(false);
  const [isImporting, setIsImporting] = useState(false);
  // Distinct de `report` (résultat d'IMPORT) : ceci décrit l'export qui vient
  // de partir, pas ce qui a été restauré.
  const [notPortable, setNotPortable] = useState(false);
  const [report, setReport] = useState<ImportReport | null>(null);

  // Un seul motif est émis aujourd'hui par le backend ("unresolved"), mais on
  // ne le montre jamais tel quel : un code technique n'est pas un message.
  const reasonLabel = (reason: string): string =>
    reason === 'unresolved'
      ? t('library.backup_reason_unresolved', 'introuvable dans le catalogue local')
      : reason;

  const handleExport = async () => {
    setIsExporting(true);
    // Remis à `false` à CHAQUE tentative, pas seulement à la réussite :
    // sinon la bannière d'un export antérieur survivrait à un export suivant
    // qui échoue, et l'utilisateur la lirait comme le résultat du second.
    setNotPortable(false);

    let payload: ExportPayload;
    try {
      payload = (await exportLibrary()) as ExportPayload;
    } catch {
      // apiClient a déjà notifié l'échec réseau par toast.
      setIsExporting(false);
      return;
    }

    // Pas un échec : Suwayomi injoignable ne rend le fichier que non
    // portable, il reste utilisable pour restaurer CETTE instance.
    setNotPortable(payload?.portable === false);
    try {
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }),
      );
      const link = document.createElement('a');
      link.href = url;
      link.download = 'bibliotheque-animetix.json';
      link.click();
      URL.revokeObjectURL(url);
    } catch {
      // Le réseau a réussi : ce qui casse ici (Blob, ancre, révocation) est
      // un échec LOCAL qu'apiClient n'a jamais vu et ne pouvait donc pas
      // toaster — sans ce bloc, l'utilisateur voit la bannière de
      // portabilité s'afficher et ne récupère jamais aucun fichier, sans le
      // moindre signal.
      useToastStore
        .getState()
        .addToast(
          t(
            'library.backup_download_failed',
            "Le fichier a été généré mais n'a pas pu être téléchargé.",
          ),
          'error',
        );
    } finally {
      setIsExporting(false);
    }
  };

  const handleImport = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const input = event.target;
    const chosen = input.files?.[0];
    if (!chosen) return;

    setIsImporting(true);
    // Remis à `null` à CHAQUE tentative : sinon le rapport d'un import
    // réussi précédent reste affiché sous les boutons après un import
    // suivant qui échoue, et se lit comme le résultat de CE dernier.
    setReport(null);
    try {
      if (chosen.size > MAX_IMPORT_FILE_BYTES) {
        // Garde-fou avant même de lire le fichier : sans lui, un fichier de
        // plusieurs centaines de Mo serait entièrement lu puis parsé côté
        // client avant que le backend n'applique ses propres plafonds
        // (`too_many_works`/`too_many_categories`/`too_many_chapters`).
        useToastStore
          .getState()
          .addToast(
            t('library.backup_import_too_large', 'Ce fichier est trop volumineux.'),
            'error',
          );
        return;
      }

      let payload: unknown;
      try {
        payload = JSON.parse(await chosen.text());
      } catch {
        // Échec CÔTÉ CLIENT, avant tout appel réseau : apiClient ne le voit
        // jamais, donc rien ne le signalerait sans ce toast explicite.
        useToastStore
          .getState()
          .addToast(
            t('library.backup_import_unreadable', "Ce fichier n'est pas un JSON valide."),
            'error',
          );
        return;
      }

      let result: ImportReport;
      try {
        result = await importLibrary(payload);
      } catch {
        // apiClient a déjà notifié l'échec par toast — `message` du contrat
        // d'erreur (unknown_format, invalid_payload, unsupported_version,
        // too_many_*), jamais `error` seul.
        return;
      }

      setReport(result);
      // La bibliothèque affichée doit refléter le nouvel état. Hors du try
      // ci-dessus : le réseau a déjà réussi, une défaillance ICI (jamais vue
      // par apiClient) ne doit pas se confondre avec un échec d'import déjà
      // toasté — même défaut que celui corrigé sur `handleExport`, symétrie
      // volontaire.
      queryClient.invalidateQueries({ queryKey: mangaFavoritesKey });
      queryClient.invalidateQueries({ queryKey: categoriesKey });
      queryClient.invalidateQueries({ queryKey: mangaCategoriesRootKey });
    } finally {
      setIsImporting(false);
      // Permet de resélectionner le MÊME fichier (ex. après l'avoir corrigé) :
      // sans remise à vide, `onChange` ne se redéclenche pas sur une valeur
      // inchangée.
      input.value = '';
    }
  };

  // Anonyme CONFIRMÉ (ni connecté, ni en cours de résolution) : les deux
  // routes sont IsAuthenticated côté backend, un visiteur qui ne le sera
  // jamais n'a rien à faire de ce panneau. Pendant la résolution, en
  // revanche, il reste monté (mais inerte, voir `disabled` ci-dessous) :
  // sans quoi il apparaîtrait APRÈS Firebase et pousserait tout le reste du
  // contenu déjà affiché.
  if (!isAuthenticated && !isAuthLoading) return null;

  return (
    <section
      aria-labelledby="library-backup-title"
      className="mb-8 rounded-3xl border border-surface-text/5 bg-surface-text/5 p-6 backdrop-blur-xl"
    >
      <h2
        id="library-backup-title"
        className="mb-1 text-[10px] font-black uppercase tracking-wider text-surface-muted"
      >
        {t('library.backup_title', 'Sauvegarde de la bibliothèque')}
      </h2>
      <p className="mb-4 text-xs text-surface-muted">
        {t(
          'library.backup_subtitle',
          'Favoris, catégories et progression de lecture — pas le contenu des chapitres.',
        )}
      </p>

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          className={BTN}
          onClick={() => void handleExport()}
          disabled={isExporting || isAuthLoading}
        >
          {isExporting ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Download className="h-3.5 w-3.5" />
          )}
          {t('library.backup_export', 'Exporter')}
        </button>

        {/* `peer` sur l'input (invisible, `sr-only`) placé AVANT le span
            visible : c'est ce qui permet à `peer-focus-visible:` de cibler ce
            span, un focus clavier restant sinon totalement invisible sur un
            input hors-écran. `opacity-40` sur le span pendant l'import,
            faute de pouvoir désactiver visuellement un <label> lui-même. */}
        <label className="cursor-pointer">
          <input
            type="file"
            accept="application/json"
            className="peer sr-only"
            aria-label={t('library.backup_import_label', 'Importer une bibliothèque')}
            disabled={isImporting || isAuthLoading}
            onChange={(e) => void handleImport(e)}
          />
          <span
            className={`${BTN} rounded-xl peer-focus-visible:ring-2 peer-focus-visible:ring-yellow-400/60 peer-focus-visible:ring-offset-2 peer-focus-visible:ring-offset-surface-bg ${isImporting || isAuthLoading ? 'opacity-40' : ''}`}
          >
            {isImporting ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Upload className="h-3.5 w-3.5" />
            )}
            {t('library.backup_import', 'Importer')}
          </span>
        </label>
      </div>

      {/* Ne NOMME PAS de cause : `portable: false` remonte de plusieurs
          situations distinctes — Suwayomi injoignable, mais aussi Suwayomi
          répondant très bien à une œuvre dont il n'a pas l'identité, et
          surtout le cas le plus courant, une seule œuvre de la bibliothèque
          sans identifiant Suwayomi du tout. Affirmer « Suwayomi était
          injoignable » serait faux la plupart du temps, sur une
          fonctionnalité dont tout le principe est de ne pas mentir. */}
      {notPortable && (
        <p className="mt-3 text-xs text-warning-ink">
          {t(
            'library.backup_not_portable',
            "Certaines œuvres n'ont pas d'identité portable : ce fichier restaure parfaitement cette installation, mais il peut être incomplet sur une autre.",
          )}
        </p>
      )}

      {report && (
        <div className="mt-3 text-xs text-surface-muted">
          <p>
            {t('library.backup_applied', '{{count}} œuvre(s) restaurée(s).', {
              count: report.applied,
            })}
          </p>
          {report.skipped.length > 0 && (
            <div className="mt-1 text-accent-ink">
              <p>
                {t(
                  'library.backup_skipped_intro',
                  "Ignorées, faute d'avoir pu les rattacher à une œuvre existante :",
                )}
              </p>
              <ul className="mt-1 list-disc pl-4">
                {report.skipped.map((skipped, index) => (
                  <li key={`${skipped.title}-${index}`}>
                    {skipped.title} — {reasonLabel(skipped.reason)}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {/* Distinct de `skipped`, et en avertissement plutôt qu'en erreur :
              la progression par chapitre n'a pas trouvé d'équivalent local.
              Le libellé ne dit PAS « restaurées » : `partial` et `applied` ne
              sont pas emboîtés — une œuvre sans favori dont aucun chapitre ne
              matche est dans `partial` sans être dans `applied`, et l'écran
              afficherait « 0 œuvre(s) restaurée(s) » suivi de « Restaurées… »
              à trois lignes d'écart. La cause est réparable par l'utilisateur
              — les chapitres n'existent en base que si quelqu'un a déjà ouvert
              la liste de l'œuvre — et l'import est rejouable, d'où la consigne
              plutôt qu'un simple constat. */}
          {report.partial && report.partial.length > 0 && (
            <div className="mt-2 text-warning-ink">
              <p>
                {t(
                  'library.backup_partial_intro',
                  "Progression incomplète : ces chapitres n'existent pas encore en base. Ouvre la liste des chapitres de ces œuvres, puis relance l'import :",
                )}
              </p>
              <ul className="mt-1 list-disc pl-4">
                {report.partial.map((entry, index) => (
                  <li key={`${entry.title}-${index}`}>
                    {t('library.backup_partial_entry', '{{title}} — {{count}} chapitre(s)', {
                      title: entry.title,
                      count: entry.missing_chapters,
                    })}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
};
