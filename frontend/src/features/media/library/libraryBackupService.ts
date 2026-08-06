import { apiClient } from '../../../utils/apiClient';

export interface ImportReport {
  applied: number;
  skipped: { title: string; reason: string }[];
}

// Le fichier n'a pas de forme figée côté frontend : il est réémis tel quel
// pour le téléchargement (voir LibraryBackupPanel), jamais parsé champ par
// champ ici — seule `portable` est lue par le composant.
export const exportLibrary = (): Promise<unknown> => apiClient('/api/v1/library/export/');

// apiClient affiche déjà `message` en toast sur un 400 (unknown_format,
// invalid_payload, unsupported_version, too_many_*) : rien à faire ici pour
// respecter le contrat d'erreur, juste laisser l'exception remonter.
export const importLibrary = (payload: unknown): Promise<ImportReport> =>
  apiClient('/api/v1/library/import/', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
