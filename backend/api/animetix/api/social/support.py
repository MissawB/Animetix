"""Tickets de support : le backend que l'ecran appelait sans qu'il existe.

Mesure du 2026-09-10 : `SupportDashboardPage` liste, cree et note des tickets,
et le routeur Django n'avait pas UNE SEULE route contenant « tickets ». Le
MODELE `SupportTicket` existait pourtant en base depuis longtemps -- seuls le
serialiseur, la vue et les routes manquaient.

Deux decisions prises sur des faits du depot, pas par preference :

- LA CREATION N'APPELLE PAS LE LLM. La page rend le bloc de reponse
  conditionnellement (`{selectedTicket.ai_response && ...}`), donc un ticket
  sans reponse s'affiche correctement. Repondre synchroniquement reveillerait le
  brain GPU a chaque envoi de formulaire -- le mecanisme mesure a ~35 demarrages
  L4 par jour -- et la facturation en Bx d'une reponse de support n'a pas ete
  tranchee. Qui repond, et a quel prix, reste une decision produit.

- LES SCORES SONT {0, 1}. Verifie dans l'interface : les deux boutons envoient
  `score: 1` (pouce haut) et `score: 0` (pouce bas), ce que le commentaire du
  modele disait deja. Attention, `0` est FAUX en Python : une validation ecrite
  en `if not score` refuserait le pouce bas, c'est-a-dire le seul signal qui
  apprenne quelque chose.
"""

from rest_framework import decorators, mixins, permissions, response, status, viewsets

from ...models import SupportTicket
from ...serializers import SupportTicketSerializer

# Ce que l'interface envoie. `0` compris, et c'est le piege : voir le docstring.
SCORES_ADMIS = (0, 1)


class SupportTicketViewSet(
    mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet
):
    """Lister ses tickets, en creer, noter la reponse recue.

    Pas de `update` ni de `destroy` : rien dans l'ecran ne les demande, et un
    ticket d'assistance modifiable apres coup rendrait l'historique du staff
    inexploitable.
    """

    serializer_class = SupportTicketSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        """Chacun ne voit que les siens ; le staff voit tout.

        Un ticket contient ce que l'utilisateur a bien voulu ecrire a
        l'assistance : il ne fuit pas chez le voisin. Mais sans la vue globale,
        l'assistance ne peut pas assister.
        """
        base = SupportTicket.objects.all()
        if self.request.user.is_staff:
            return base
        return base.filter(user=self.request.user)

    def perform_create(self, serializer):
        # `user` n'est pas dans les champs du serialiseur : il vient de la
        # session, jamais de la charge utile.
        serializer.save(user=self.request.user)

    @decorators.action(detail=True, methods=["patch"])
    def rate(self, request, pk=None):
        """Note la reponse recue. Le score juge une reponse, donc elle doit exister.

        `get_object()` s'appuie sur `get_queryset()` : noter le ticket d'un autre
        rend donc 404, et non 403 -- on ne confirme meme pas son existence.
        """
        ticket = self.get_object()

        if not ticket.ai_response:
            return response.Response(
                {
                    "error": (
                        "Ce ticket n'a pas encore de réponse : il n'y a rien à noter."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        score = request.data.get("score")
        # `score in SCORES_ADMIS` et non `if not score` : le pouce bas vaut 0.
        # Le test d'appartenance a un type explicite ecarte aussi `True`, que
        # Python juge egal a 1.
        if (
            not isinstance(score, int)
            or isinstance(score, bool)
            or score not in SCORES_ADMIS
        ):
            return response.Response(
                {
                    "error": f"Le score doit valoir {SCORES_ADMIS[0]} ou {SCORES_ADMIS[1]}."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        ticket.feedback_score = score
        ticket.save(update_fields=["feedback_score"])
        return response.Response(self.get_serializer(ticket).data)
