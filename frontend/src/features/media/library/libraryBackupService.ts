import { apiClient } from '../../../utils/apiClient';

export interface ImportReport {
  /** Seulement les œuvres où QUELQUE CHOSE a été écrit — un favori et/ou au
   *  moins un chapitre retrouvé. Une œuvre résolue mais sans aucune écriture
   *  n'est pas comptée ici : elle serait un succès annoncé pour rien. */
  applied: number;
  /** Rien n'a pu être restauré pour ces œuvres : le backend refuse toute
   *  résolution approximative par titre et préfère annoncer la perte. */
  skipped: { title: string; reason: string }[];
  /** Œuvre restaurée, mais dont une partie de la progression par chapitre
   *  n'a pas trouvé son équivalent local. Optionnel : un backend antérieur à
   *  ce champ n'en renvoie pas. */
  partial?: { title: string; missing_chapters: number }[];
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
