import React, { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Loader2 } from 'lucide-react';
import { Button } from '../../../components/ui/Button';
import { probeSourceHealth, type SourceHealthState } from './libraryMigrationService';
import { MigrationDialog } from './MigrationDialog';

interface SourceHealthNoticeProps {
  /** Clé composite `suwayomi:<source>:<id>` de l'œuvre ouverte. */
  externalId: string;
  title: string;
  sourceId: string;
  /** L'œuvre a été déplacée : la fiche ouverte ne correspond plus à rien. */
  onMigrated?: () => void;
}

/** Sonde, pour une œuvre SUIVIE dont la fiche ne montre aucun chapitre, si sa
 *  source la sert encore — et propose de la déplacer quand ce n'est plus le cas.
 *
 *  Trois états, jamais fusionnés (voir `library_migration.py`) :
 *  - `empty` : la source a répondu, et ne sert plus cette œuvre → migration ;
 *  - `alive` : la source vient de rendre des chapitres (la sonde force leur
 *    récupération) → il suffit de rouvrir la fiche ;
 *  - `unknown` : on n'a pas pu vérifier (source ou serveur en erreur) → on ne
 *    propose PAS de migrer : déplacer une œuvre sur un hoquet réseau est
 *    exactement l'erreur que le backend a été durci pour empêcher.
 *
 *  Appelée une fois par ouverture, jamais en balayage : la sonde force un
 *  aller-retour réel vers la source (d'où le périmètre « œuvre suivie »). */
export const SourceHealthNotice: React.FC<SourceHealthNoticeProps> = ({
  externalId,
  title,
  sourceId,
  onMigrated,
}) => {
  const { t } = useTranslation();
  const [state, setState] = useState<SourceHealthState | 'loading'>('loading');
  const [migrating, setMigrating] = useState(false);

  useEffect(() => {
    let alive = true;
    probeSourceHealth(externalId)
      .then((res) => alive && setState(res.state))
      .catch(() => alive && setState('unknown'));
    return () => {
      alive = false;
    };
  }, [externalId]);

  if (state === 'loading') {
    return (
      <p className="mt-3 flex items-center justify-center gap-2 text-xs text-surface-muted">
        <Loader2 className="h-3 w-3 animate-spin" />
        {t('library.source_health_checking', 'Vérification de la source…')}
      </p>
    );
  }
  if (state === 'alive') {
    return (
      <p className="mt-3 text-xs text-surface-muted">
        {t(
          'library.source_health_alive',
          'La source vient de rendre des chapitres : rouvrez la fiche pour les voir.',
        )}
      </p>
    );
  }
  if (state === 'unknown') {
    return (
      <p className="mt-3 text-xs text-surface-muted">
        {t('library.source_health_unknown', 'Impossible de vérifier la source pour le moment.')}
      </p>
    );
  }
  return (
    <div className="mt-4 space-y-3">
      <p className="text-xs font-semibold text-surface-text">
        {t('library.source_health_empty', 'Cette source ne sert plus cette œuvre.')}
      </p>
      <Button onClick={() => setMigrating(true)} className="mx-auto">
        {t('library.source_health_migrate', 'Chercher une autre source')}
      </Button>
      {migrating && (
        <MigrationDialog
          work={{ external_id: externalId, title, source_id: sourceId }}
          onClose={() => setMigrating(false)}
          onMigrated={onMigrated}
        />
      )}
    </div>
  );
};
