/** La version `large` d'une affiche AniList : la carte de fin est grande à
 *  l'écran. Fichier à part : l'importer depuis `ResultScene` tirerait three.js
 *  (~590 Ko) dans le paquet de la page au lieu de le charger à l'écran de fin. */
export const largeCover = (url: string) => url.replace('/cover/medium/', '/cover/large/');
