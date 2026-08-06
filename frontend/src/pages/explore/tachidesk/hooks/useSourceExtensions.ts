import { useState, useCallback, useEffect, useMemo } from 'react';
import type { Extension, ExtensionAction } from '../types';
import { apiClient } from '../../../../utils/apiClient';
import { useAuthStore } from '../../../../store/authStore';
import { exploreService } from '../../../../features/explore/services/exploreService';
import { suwayomiErrorMessage } from './suwayomiErrorMessage';

/** Extensions Suwayomi (état, chargement, action d'installation, listes
 *  dérivées), composées à part pour garder `useTachideskExplorer` sous le
 *  plafond de lignes du repo (voir `eslint.config.js`) — même motif que
 *  `useCatalogFilters`. `activeTab` déclenche le chargement à l'ouverture de
 *  l'onglet ; `setError` et `refreshSources` viennent de l'appelant car ils
 *  sont partagés avec le reste de l'explorateur (message d'erreur commun, et
 *  une installation d'extension peut faire apparaître de nouvelles sources). */
export function useSourceExtensions(
  activeTab: 'catalog' | 'extensions',
  setError: (message: string | null) => void,
  refreshSources: () => Promise<void>,
) {
  const [extensions, setExtensions] = useState<Extension[]>([]);
  const [extensionSearchQuery, setExtensionSearchQuery] = useState<string>('');
  const [loadingExtensions, setLoadingExtensions] = useState<boolean>(false);
  const [actionProgress, setActionProgress] = useState<Record<string, boolean>>({});

  const fetchExtensions = useCallback(async () => {
    setLoadingExtensions(true);
    setError(null);
    try {
      const data = await exploreService.getSuwayomiExtensions();
      setExtensions(data as unknown as Extension[]);
    } catch (err) {
      setError(suwayomiErrorMessage(err, 'Impossible de charger les extensions Suwayomi'));
    } finally {
      setLoadingExtensions(false);
    }
  }, [setError]);

  // Fetch extensions when tab changes
  useEffect(() => {
    if (activeTab === 'extensions') {
      queueMicrotask(() => {
        void fetchExtensions();
      });
    }
  }, [activeTab, fetchExtensions]);

  const handleExtensionAction = useCallback(
    async (pkgName: string, action: ExtensionAction) => {
      // Installer/mettre à jour/désinstaller mute le serveur Suwayomi → login requis.
      // On tranche en amont pour un message clair au lieu d'un 401 opaque (la liste,
      // elle, reste consultable en anonyme).
      if (!useAuthStore.getState().isAuthenticated) {
        setError('Connecte-toi pour installer ou mettre à jour des extensions.');
        return;
      }
      setActionProgress((prev) => ({ ...prev, [pkgName]: true }));
      setError(null);
      try {
        await apiClient('/api/v1/explore/suwayomi/extensions/action/', {
          method: 'POST',
          body: JSON.stringify({ ids: [pkgName], action }),
          skipToast: true,
        });

        // Refresh both list of extensions and sources list to sync
        await fetchExtensions();
        await refreshSources();
      } catch {
        setError(`L'action ${action} a échoué`);
      } finally {
        setActionProgress((prev) => ({ ...prev, [pkgName]: false }));
      }
    },
    [fetchExtensions, refreshSources, setError],
  );

  // Extensions filtering
  const filteredExtensions = useMemo(
    () =>
      extensions.filter(
        (ext) =>
          ext.name.toLowerCase().includes(extensionSearchQuery.toLowerCase()) ||
          ext.pkgName.toLowerCase().includes(extensionSearchQuery.toLowerCase()) ||
          ext.lang.toLowerCase().includes(extensionSearchQuery.toLowerCase()),
      ),
    [extensions, extensionSearchQuery],
  );

  const updateExtensions = useMemo(
    () => filteredExtensions.filter((ext) => ext.hasUpdate),
    [filteredExtensions],
  );
  const installedExtensions = useMemo(
    () => filteredExtensions.filter((ext) => ext.isInstalled && !ext.hasUpdate),
    [filteredExtensions],
  );
  const availableExtensions = useMemo(
    () => filteredExtensions.filter((ext) => !ext.isInstalled),
    [filteredExtensions],
  );

  return {
    extensions,
    extensionSearchQuery,
    setExtensionSearchQuery,
    loadingExtensions,
    actionProgress,
    fetchExtensions,
    handleExtensionAction,
    filteredExtensions,
    updateExtensions,
    installedExtensions,
    availableExtensions,
  };
}
