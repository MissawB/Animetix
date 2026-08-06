import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQueryClient } from '@tanstack/react-query';
import { Download, Upload, Loader2 } from 'lucide-react';
import { exportLibrary, importLibrary, type ImportReport } from './libraryBackupService';
import { useToastStore } from '../../../store/toastStore';
import { mangaFavoritesKey } from '../../manga-reader/progress/useMangaProgress';
import { categoriesKey, mangaCategoriesRootKey } from '../categories/useCategories';

const BTN =
  'inline-flex items-center gap-2 rounded-xl border border-white/10 px-4 py-2 text-[10px] font-black uppercase tracking-[0.2em] text-white/60 transition-colors hover:border-white/30 hover:text-white/90 disabled:cursor-not-allowed disabled:opacity-40';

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
    try {
      const payload = (await exportLibrary()) as ExportPayload;
      // Pas un échec : Suwayomi injoignable ne rend le fichier que non
      // portable, il reste utilisable pour restaurer CETTE instance.
      setNotPortable(payload?.portable === false);
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }),
      );
      const link = document.createElement('a');
      link.href = url;
      link.download = 'bibliotheque-animetix.json';
      link.click();
      URL.revokeObjectURL(url);
    } catch {
      // apiClient a déjà notifié l'échec par toast.
    } finally {
      setIsExporting(false);
    }
  };

  const handleImport = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const input = event.target;
    const chosen = input.files?.[0];
    if (!chosen) return;

    setIsImporting(true);
    try {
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

      setReport(await importLibrary(payload));
      // La bibliothèque affichée doit refléter le nouvel état : sans ces
      // invalidations, l'utilisateur resterait devant les compteurs et
      // catégories d'avant l'import.
      queryClient.invalidateQueries({ queryKey: mangaFavoritesKey });
      queryClient.invalidateQueries({ queryKey: categoriesKey });
      queryClient.invalidateQueries({ queryKey: mangaCategoriesRootKey });
    } catch {
      // apiClient a déjà notifié l'échec par toast — `message` du contrat
      // d'erreur (unknown_format, invalid_payload, unsupported_version,
      // too_many_*), jamais `error` seul.
    } finally {
      setIsImporting(false);
      // Permet de resélectionner le MÊME fichier (ex. après l'avoir corrigé) :
      // sans remise à vide, `onChange` ne se redéclenche pas sur une valeur
      // inchangée.
      input.value = '';
    }
  };

  return (
    <section className="mb-8 rounded-3xl border border-white/5 bg-white/5 p-6 backdrop-blur-xl">
      <p className="mb-1 text-[10px] font-black uppercase tracking-wider text-white/40">
        {t('library.backup_title', 'Sauvegarde de la bibliothèque')}
      </p>
      <p className="mb-4 text-xs text-white/40">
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
          disabled={isExporting}
        >
          {isExporting ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Download className="h-3.5 w-3.5" />
          )}
          {t('library.backup_export', 'Exporter')}
        </button>

        <label className={`${BTN} cursor-pointer`}>
          {isImporting ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Upload className="h-3.5 w-3.5" />
          )}
          {t('library.backup_import', 'Importer')}
          <input
            type="file"
            accept="application/json"
            className="sr-only"
            aria-label={t('library.backup_import_label', 'Importer une bibliothèque')}
            disabled={isImporting}
            onChange={(e) => void handleImport(e)}
          />
        </label>
      </div>

      {notPortable && (
        <p className="mt-3 text-xs text-[#FDB913]">
          {t(
            'library.backup_not_portable',
            "Suwayomi était injoignable au moment de l'export : ce fichier n'est pas portable vers une autre installation. Il restaure parfaitement celle-ci.",
          )}
        </p>
      )}

      {report && (
        <div className="mt-3 text-xs text-white/60">
          <p>
            {t('library.backup_applied', '{{count}} œuvre(s) restaurée(s).', {
              count: report.applied,
            })}
          </p>
          {report.skipped.length > 0 && (
            <div className="mt-1 text-[#E8442B]">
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
        </div>
      )}
    </section>
  );
};
