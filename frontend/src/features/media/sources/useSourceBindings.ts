import { useCallback, useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { exploreService } from '../../explore/services/exploreService';
import { groupSourcesByExtension } from '../../../pages/explore/tachidesk/globalSearch/sourceGrouping';
import { sourceBindingsService, type SourceBinding } from './sourceBindingsService';
import type { Source } from '../../../pages/explore/tachidesk/types';

/** Plafond imposé par le SERVEUR : au-delà il répond 400, pas une troncature.
 *  Le relever ici ne ferait que déplacer le refus. */
const MAX_PROBED = 40;

/** Plafond du comptage, imposé par le SERVEUR. Il vise UNE langue de la
 *  fenêtre, pas le catalogue : compter les 61 déclinaisons de MangaDex
 *  coûterait aussi cher qu'une découverte, alors que compter sert à l'éviter. */
const MAX_COUNTED = 20;

export interface SourceBindingsState {
  bindings: SourceBinding[];
  loading: boolean;
  /** La découverte GLOBALE seulement. Déplier une extension ne doit pas
   *  désactiver ce bouton — ni les autres dépliages. */
  discovering: boolean;
  /** L'extension en cours de dépliage, ou `null`. Un seul bouton se grise. */
  expandingPkg: string | null;
  /** La langue dont on compte les chapitres, ou `null`. */
  countingLang: string | null;
  searched: boolean;
  error: string | null;
  /** Ce que l'utilisateur doit savoir sans que ce soit une panne — la
   *  troncature du plafond, par exemple. */
  notice: string | null;
}

const messageOf = (err: unknown, repli: string): string => {
  const message = (err as Error | undefined)?.message;
  return typeof message === 'string' && message.trim() ? message : repli;
};

/**
 * Les liaisons d'une fiche, et les trois gestes qui les changent.
 *
 * `list` est appelée au montage : elle ne touche pas Suwayomi, donc elle
 * n'éveille rien. `discover` et `expand` ne partent QUE sur un clic — c'est là
 * que la VM se réveille et que la recherche coûte.
 */
export function useSourceBindings(mediaId: string, appLang: string) {
  const queryClient = useQueryClient();
  const [state, setState] = useState<SourceBindingsState>({
    bindings: [],
    loading: true,
    discovering: false,
    expandingPkg: null,
    countingLang: null,
    searched: false,
    error: null,
    notice: null,
  });

  // La dernière valeur d'état, lisible sans re-fabriquer les rappels à chaque
  // changement de liaison — un rappel dont l'identité bouge relancerait l'effet
  // qui l'appelle, et donc le comptage.
  const stateRef = useRef(state);
  useEffect(() => {
    stateRef.current = state;
  }, [state]);

  // Les langues DÉJÀ tentées. Une source injoignable reste sans compte : sans
  // cette mémoire, chaque retour sur sa langue la re-sonderait — et réveillerait
  // la VM — pour l'apprendre à nouveau. Un échec réseau, lui, n'est pas
  // enregistré : il doit rester retentable.
  const countedLangsRef = useRef<Set<string>>(new Set());

  const reload = useCallback(async () => {
    try {
      const bindings = await sourceBindingsService.list(mediaId);
      setState((s) => ({ ...s, bindings, loading: false, error: null }));
    } catch {
      setState((s) => ({ ...s, loading: false, error: 'Liaisons illisibles' }));
    }
  }, [mediaId]);

  useEffect(() => {
    // `reload` ne pose son setState qu'après l'await : pas de rendu en
    // cascade ici. La règle `react-hooks/set-state-in-effect` s'applique et ne
    // se plaint pas — pas de `eslint-disable` à porter, donc.
    void reload();
  }, [reload]);

  const discover = useCallback(async () => {
    setState((s) => ({ ...s, discovering: true, error: null, notice: null }));
    try {
      // Les représentants sont calculés ICI, avec la règle du dépôt, et envoyés
      // au serveur : la réimplémenter en Python créerait deux vérités pour une
      // règle qui dépend de la langue de l'utilisateur.
      const sources = (await exploreService.getSuwayomiSources()) as unknown as Source[];
      const representatives = groupSourcesByExtension(sources, appLang);
      const probed = representatives.slice(0, MAX_PROBED);
      await sourceBindingsService.discover(
        mediaId,
        probed.map((s) => ({
          id: s.id,
          name: s.name,
          lang: s.lang,
          pkg: s.pkg ?? undefined,
        })),
      );
      await reload();
      setState((s) => ({
        ...s,
        discovering: false,
        searched: true,
        notice: truncationNotice(probed.length, representatives.length, 'extensions'),
      }));
    } catch (err) {
      setState((s) => ({
        ...s,
        discovering: false,
        searched: true,
        error: messageOf(err, 'La recherche de sources a échoué'),
      }));
    }
  }, [mediaId, appLang, reload]);

  /** Ne sonde que les déclinaisons de langue d'UNE extension.
   *
   *  La découverte initiale n'en rend qu'une par extension, faute de quoi elle
   *  coûterait 106 recherches dont 61 pour MangaDex seul. C'est donc ce geste
   *  qui rend le rangement par langue non vide. */
  const expand = useCallback(
    async (pkg: string) => {
      setState((s) => ({ ...s, expandingPkg: pkg, error: null, notice: null }));
      try {
        const sources = (await exploreService.getSuwayomiSources()) as unknown as Source[];
        const ofExtension = sources.filter((s) => s.pkg === pkg);
        const probed = ofExtension.slice(0, MAX_PROBED);
        await sourceBindingsService.discover(
          mediaId,
          probed.map((s) => ({ id: s.id, name: s.name, lang: s.lang, pkg: s.pkg ?? undefined })),
          pkg,
        );
        await reload();
        setState((s) => ({
          ...s,
          expandingPkg: null,
          // MangaDex a 61 déclinaisons de langue : en sonder 40 et abandonner
          // les 21 autres SANS LE DIRE est exactement la troncature
          // silencieuse que la spec §8 interdit.
          notice: truncationNotice(probed.length, ofExtension.length, 'langues'),
        }));
      } catch (err) {
        setState((s) => ({
          ...s,
          expandingPkg: null,
          error: messageOf(err, 'Le dépliage des langues a échoué'),
        }));
      }
    },
    [mediaId, reload],
  );

  const activate = useCallback(
    async (bindingId: number) => {
      setState((s) => ({ ...s, error: null, notice: null }));
      try {
        await sourceBindingsService.activate(bindingId);
        await reload();
        // Les chapitres vivent sous une AUTRE clé react-query, avec un
        // `staleTime` de 5 min et une persistance IndexedDB de 24 h : sans
        // cette invalidation la liste continue d'afficher les 1196 chapitres
        // de l'ancienne source, rechargement de page compris.
        await queryClient.invalidateQueries({
          queryKey: ['media', 'Manga', mediaId, 'chapters'],
        });
      } catch (err) {
        // Le 409 « source muette » n'atteignait personne : ni toast (les
        // appels passent `skipToast`), ni `catch`. L'utilisateur voyait RIEN.
        setState((s) => ({ ...s, error: messageOf(err, "L'activation a échoué") }));
      }
    },
    [mediaId, reload, queryClient],
  );

  /** Compte les chapitres des sources d'UNE langue dont on ne sait rien.
   *
   *  Sans ce geste, `chapter_count` n'est écrit qu'à l'activation : toute
   *  source non activée affiche « — ch » et la barre de couverture ne compare
   *  rien. On paie au moment où l'utilisateur REGARDE cette langue — jamais à
   *  l'ouverture d'une fiche, qui doit rester sans réveil.
   *
   *  Ne redemande jamais un compte déjà connu ni une langue déjà en cours. */
  const countLang = useCallback(
    async (lang: string) => {
      if (countedLangsRef.current.has(lang) || stateRef.current.countingLang) return;
      const inconnues = stateRef.current.bindings.filter(
        (b) => b.lang === lang && b.chapter_count === null && !b.is_active,
      );
      if (inconnues.length === 0) return;

      const cibles = inconnues.slice(0, MAX_COUNTED).map((b) => b.id);
      setState((s) => ({ ...s, countingLang: lang, error: null, notice: null }));
      try {
        const { counts } = await sourceBindingsService.counts(mediaId, cibles);
        countedLangsRef.current.add(lang);
        setState((s) => ({
          ...s,
          countingLang: null,
          // On recopie les comptes reçus PLUTÔT que de recharger : un `list`
          // écraserait un dépliage arrivé entre-temps.
          bindings: s.bindings.map((b) =>
            counts[b.id] === undefined ? b : { ...b, chapter_count: counts[b.id] },
          ),
          notice: truncationNotice(
            cibles.length,
            inconnues.length,
            'sources comptées',
            MAX_COUNTED,
          ),
        }));
      } catch (err) {
        setState((s) => ({
          ...s,
          countingLang: null,
          error: messageOf(err, 'Comptage des chapitres impossible.'),
        }));
      }
    },
    [mediaId],
  );

  return { ...state, discover, expand, activate, countLang };
}

function truncationNotice(
  probed: number,
  total: number,
  quoi: string,
  plafond: number = MAX_PROBED,
): string | null {
  if (total <= probed) return null;
  return `${probed} ${quoi} sondées sur ${total} : le serveur en refuse plus de ${plafond} à la fois.`;
}
