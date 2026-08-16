import { useEffect, useState, type FC } from 'react';
import { useTranslation } from 'react-i18next';
import { removeServerTags } from './serverTags';
import type { MediaDetail } from '../types';

/**
 * Les cinq noeuds serveur que `MediaMeta` sait reposer sur une fiche
 * d'oeuvre — et donc les seuls qu'il retire.
 *
 * Volontairement borne a ceci : le canonical, les hreflang et le JSON-LD
 * que Django pose (voir `backend/api/animetix/seo/render.py`) restent en
 * place. Le JSON-LD serveur est plus riche que ce qu'un composant client
 * pourrait reconstruire ici — `datePublished`, `genre`, un
 * `BreadcrumbList` — et son URL est prefixee de la langue courante ; une
 * version composee cote client l'ecrirait sans ce prefixe, donc fausse.
 * Un robot recupere chaque URL independamment et ne navigue jamais dans
 * l'application : le JSON-LD (et le canonical, et les hreflang) que Django
 * a poses pour CETTE URL restent donc toujours exacts pour lui. Leur
 * peremption apres une navigation cote client n'est visible que par un
 * humain, pour qui ce balisage n'existe pas — le remplacer n'apporterait
 * rien et couterait une URL fausse.
 */
const OWNED_SERVER_SELECTORS = [
  'title',
  'meta[name="description"]',
  'meta[property="og:title"]',
  'meta[property="og:description"]',
  'meta[property="og:image"]',
];

interface Props {
  item?: MediaDetail;
  /**
   * Echec DEFINITIF de la resolution (identifiant invalide, lien perime
   * dans un carrousel/une fiche personnage) -- a distinguer d'un simple
   * chargement transitoire (`item` undefined pendant un refetch, voir
   * `lastKnown` ci-dessous). Sur un echec transitoire, on retient la
   * derniere oeuvre connue ; sur un echec definitif, on ne le fait
   * surtout PAS : la page affiche durablement « Œuvre introuvable », et
   * continuer d'y porter le titre/l'OG d'une autre oeuvre serait un
   * mensonge permanent (pire que l'absence qu'on vient de corriger) --
   * partager ce lien afficherait la vignette d'une œuvre qui n'est pas
   * celle demandee.
   */
  notFound?: boolean;
}

export const MediaMeta: FC<Props> = ({ item, notFound = false }) => {
  const { t } = useTranslation();

  // Retient la derniere oeuvre effectivement rendue. `useMediaDetail`
  // indexe sa requete sur `[mediaType, itemId]` sans `placeholderData` ni
  // `keepPreviousData` (et le QueryClient global n'en pose pas non plus) :
  // une navigation fiche -> fiche (ex. carrousel d'oeuvres liees) fait donc
  // repasser `item` par `undefined` le temps du refetch, alors meme que ce
  // composant reste monte en continu (il est hisse au-dessus des retours
  // anticipes de `MediaDetailPage`, precisement pour eviter le demontage).
  // Sans cette retention, `item` undefined ferait rendre `null` ici, et
  // React 19 retirerait du DOM les balises hissees pour l'oeuvre precedente
  // -- alors que rien de nouveau n'est encore la pour les remplacer. C'est
  // l'invariant de ce module applique au remplacement qui arrive plus tard :
  // perime pendant une seconde vaut mieux qu'absent -- SAUF en echec
  // definitif (`notFound`), ou perime devient carrement faux : `effective`
  // ignore alors `lastKnown` (voir plus bas).
  //
  // `useState` + mise a jour conditionnelle pendant le rendu plutot qu'un
  // `useRef` mute en render : c'est le motif documente par React pour
  // « retenir une valeur precedente » (Video/prevSrc dans la doc React) ;
  // lire/ecrire un ref pendant le rendu est interdit par la regle
  // `react-hooks/refs` de ce depot (regles du compilateur React).
  const [lastKnown, setLastKnown] = useState<MediaDetail | undefined>(item);
  if (item && item !== lastKnown) setLastKnown(item);
  const effective = notFound ? undefined : (item ?? lastKnown);

  const notFoundTitle = `${t('media.detail.not_found', 'Œuvre introuvable')} — Animetix`;
  const title = effective ? `${effective.title} — Animetix` : '';
  const description = effective
    ? (effective.description ?? '')
        .replace(/<[^>]+>/g, ' ')
        .replace(/\s+/g, ' ')
        .trim()
    : '';
  const hasDescription = description.length > 0;
  const truncatedDescription = description.slice(0, 155);
  const hasImage = Boolean(effective?.image);

  useEffect(() => {
    if (notFound) {
      // Un seul fait etabli : l'oeuvre est introuvable. On peut donc
      // remplacer le titre, mais rien d'autre -- on ne sait rien de vrai a
      // dire sur la description ou l'Open Graph, donc on n'efface pas non
      // plus ce qu'on ne remplace pas (meme invariant que partout ailleurs
      // dans ce module).
      removeServerTags(['title']);
      return;
    }
    // Tant qu'aucune oeuvre (ni la courante, ni une precedente retenue)
    // n'est disponible, les balises de Django sont les seules correctes :
    // on ne retire que ce qu'on est en mesure de reposer immediatement.
    if (!effective) return;
    const selectors = OWNED_SERVER_SELECTORS.filter((selector) => {
      // Une description vide n'est jamais une sortie legitime (meme defaut
      // corrige sur PageMeta) : si l'oeuvre n'en fournit pas, on ne pose ni
      // <meta name="description"> ni og:description, donc on n'efface pas
      // non plus celles — perimees mais non vides — du serveur.
      if (
        selector === 'meta[name="description"]' ||
        selector === 'meta[property="og:description"]'
      ) {
        return hasDescription;
      }
      if (selector === 'meta[property="og:image"]') {
        return hasImage;
      }
      return true;
    });
    removeServerTags(selectors);
  }, [notFound, effective, hasDescription, hasImage]);

  if (notFound) return <title>{notFoundTitle}</title>;

  if (!effective) return null;

  return (
    <>
      <title>{title}</title>
      {hasDescription ? <meta name="description" content={truncatedDescription} /> : null}
      <meta property="og:title" content={title} />
      {hasDescription ? <meta property="og:description" content={truncatedDescription} /> : null}
      {hasImage ? <meta property="og:image" content={effective.image} /> : null}
    </>
  );
};
