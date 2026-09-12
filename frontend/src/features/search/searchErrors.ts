/**
 * Classe une erreur de recherche visuelle par son STATUT HTTP, jamais par le
 * texte du message renvoyé par le serveur. La copie appartient au frontend :
 * si la formulation du backend dérive, l'honnêteté de l'interface ne bouge pas.
 *
 * Le 503 (« l'index de cette cible n'est pas encore construit ») ne doit
 * JAMAIS pouvoir se lire comme « aucun résultat » : ce n'est pas une recherche
 * qui n'a rien trouvé, c'est une recherche qui n'a pas eu lieu (et qui n'est
 * pas facturée). Une absence de statut = pas de réponse du tout (réseau) ; on
 * ne recrache jamais la chaîne brute d'une exception à l'utilisateur.
 *
 * Partagé par la barre globale (`components/SearchBar`) et la page Recherche.
 */
export const classifySearchError = (err: unknown): { key: string; fallback: string } => {
  const status = (err as { status?: number } | undefined)?.status;

  if (status === 503) {
    return {
      key: 'search.error_index_missing',
      fallback:
        "Cet index n'a pas encore été construit : la recherche n'a pas eu lieu (et ne vous a rien coûté).",
    };
  }
  if (status === 401 || status === 403) {
    return {
      key: 'search.error_auth',
      fallback: 'Connectez-vous : la recherche par image demande un compte et des Berrix.',
    };
  }
  if (status === 402) {
    return {
      key: 'search.error_berrix',
      fallback: 'Pas assez de Berrix pour cette recherche.',
    };
  }
  if (status === 400) {
    return {
      key: 'search.error_bad_request',
      fallback: "Requête invalide : cette image ou cette cible n'a pas pu être traitée.",
    };
  }
  if (typeof status === 'number') {
    // 500 et tout autre code : la recherche a échoué. On ne prétend surtout
    // pas qu'elle a tourné et n'a rien trouvé.
    return {
      key: 'search.error_failed',
      fallback: 'La recherche a échoué. Réessayez plus tard.',
    };
  }
  // Aucune réponse : erreur réseau, serveur injoignable.
  return {
    key: 'search.error_network',
    fallback: 'Serveur injoignable. Vérifiez votre connexion.',
  };
};
