import React, { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { AlertTriangle } from 'lucide-react';
import { fetchOrphans, type Orphan } from './libraryMigrationService';

/** Signale les œuvres de la bibliothèque dont la source Suwayomi n'est plus
 *  installée. Se monte comme `LibraryBackupPanel` : lit son propre état, la
 *  page ne lui passe aucune condition. */
export const OrphanedSourcesBanner: React.FC = () => {
  const { t } = useTranslation();
  const [orphans, setOrphans] = useState<Orphan[]>([]);

  useEffect(() => {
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

  if (orphans.length === 0) return null;

  return (
    <section className="mb-6 rounded-3xl border border-[#FDB913]/30 bg-[#FDB913]/5 p-5">
      <p className="mb-2 flex items-center gap-2 text-[10px] font-black uppercase tracking-wider text-[#FDB913]">
        <AlertTriangle className="h-3.5 w-3.5" />
        {t('library.orphans_title', 'Sources indisponibles')}
      </p>
      <p className="mb-3 text-xs text-white/50">
        {t(
          'library.orphans_intro',
          "La source de ces œuvres n'est plus installée. Vous pouvez les rattacher à une autre source sans perdre votre progression.",
        )}
      </p>
      <ul className="list-disc pl-4 text-xs text-white/70">
        {orphans.map((orphan) => (
          <li key={orphan.external_id}>{orphan.title}</li>
        ))}
      </ul>
    </section>
  );
};
