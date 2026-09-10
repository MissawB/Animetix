"""Les tickets de support n'avaient AUCUN backend.

Mesure du 2026-09-10 : `SupportDashboardPage` liste, cree et note des tickets,
et le routeur Django n'avait pas UNE SEULE route contenant « tickets ». Ni
modele, ni vue, ni serialiseur. L'ecran promettait une fonctionnalite que le
serveur n'a jamais eue -- meme famille que le Video-RAG et les collections
textuelles vides.

Le contrat est celui que la page consomme deja (`SupportTicket` dans
`types/admin.ts`), pas un que j'inventerais :

    { id, subject, query, ai_response?, status, feedback_score?, created_at }

DEUX DECISIONS, prises sur des faits du depot :

1. LA CREATION N'APPELLE PAS LE LLM. La page rend le bloc de reponse
   conditionnellement (`{selectedTicket.ai_response && ...}`), donc un ticket
   sans reponse s'affiche correctement. Repondre synchroniquement appellerait le
   brain GPU depuis un formulaire de support -- reveil du L4 a chaque envoi, plus
   une question de facturation en Bx que personne n'a tranchee. Le ticket est
   donc cree ouvert et sans reponse ; qui repond, et a quel prix, reste a
   decider.

2. LES SCORES SONT {0, 1}, pas {-1, 1}. Verifie dans l'interface avant
   d'ecrire la validation : les deux boutons envoient `score: 1` (pouce haut)
   et `score: 0` (pouce bas), ce que le commentaire du modele disait deja. Le
   serialiseur doit aussi rendre `feedback_score` MEME nul, et non l'omettre :
   la page teste `feedback_score !== null`, donc un champ absent (`undefined`)
   afficherait « SIGNAL NEGATIF » sur un ticket jamais note.

3. ON NE NOTE PAS UNE REPONSE QUI N'EXISTE PAS. La page ne montre les boutons
   que si `feedback_score` est nul, mais l'API ne peut pas s'appuyer sur
   l'ecran : un `PATCH` direct sur un ticket sans `ai_response` noterait le
   vide, et ce score entrerait dans les moyennes.
"""

import pytest
from django.urls import reverse


@pytest.fixture
def alice(django_user_model):
    return django_user_model.objects.create_user("alice", password="x")


@pytest.fixture
def bob(django_user_model):
    return django_user_model.objects.create_user("bob", password="x")


@pytest.fixture
def staff(django_user_model):
    return django_user_model.objects.create_user("chef", password="x", is_staff=True)


def _creer(api_client, utilisateur, sujet="Mon solde est faux"):
    api_client.force_authenticate(user=utilisateur)
    return api_client.post(
        reverse("api_support_tickets"),
        {"subject": sujet, "query": "J'ai payé 200 Bx et rien reçu."},
        format="json",
    )


def _lister(api_client, utilisateur):
    api_client.force_authenticate(user=utilisateur)
    return api_client.get(reverse("api_support_tickets"))


def _sujets(reponse):
    """Lit la liste comme le front le fait, pagination ou pas.

    `settings.REST_FRAMEWORK` active `PageNumberPagination` globalement, donc la
    reponse est `{count, next, previous, results}`. La convention du depot est
    de tolerer les deux formes cote client -- `ClubDiscoveryPage` le fait avec
    le commentaire « L'endpoint est pagine DRF : la liste est dans `results` ».
    Ce helper la reproduit pour que le test mesure ce que la page verra.
    """
    corps = reponse.data
    lignes = corps if isinstance(corps, list) else corps.get("results", [])
    return [t["subject"] for t in lignes]


@pytest.mark.django_db
def test_creer_un_ticket_rend_la_forme_que_la_page_lit(api_client, alice):
    reponse = _creer(api_client, alice)

    assert reponse.status_code == 201
    for cle in (
        "id",
        "subject",
        "query",
        "ai_response",
        "status",
        "feedback_score",
        "created_at",
    ):
        assert cle in reponse.data, f"{cle} manque : la page ne saurait pas l'afficher"
    assert reponse.data["status"] == "open"
    assert reponse.data["ai_response"] is None
    assert reponse.data["feedback_score"] is None


@pytest.mark.django_db
def test_la_creation_n_appelle_pas_le_LLM(api_client, alice, monkeypatch):
    """Repondre synchroniquement reveillerait le brain GPU a chaque envoi de
    formulaire -- et personne n'a tranche la facturation d'une reponse IA de
    support. Aucune requete sortante ne doit partir d'une creation."""
    import requests

    appels = []
    monkeypatch.setattr(requests, "post", lambda *a, **k: appels.append(a))
    monkeypatch.setattr(requests, "get", lambda *a, **k: appels.append(a))

    _creer(api_client, alice)

    assert not appels, f"la creation a emis {len(appels)} requete(s) HTTP"


@pytest.mark.django_db
def test_chacun_ne_voit_que_ses_propres_tickets(api_client, alice, bob):
    """Un ticket de support contient ce que l'utilisateur a bien voulu ecrire a
    l'assistance : il ne fuit pas chez le voisin."""
    _creer(api_client, alice, sujet="Le mien")
    _creer(api_client, bob, sujet="Celui de Bob")

    sujets = _sujets(_lister(api_client, alice))

    assert sujets == ["Le mien"]


@pytest.mark.django_db
def test_le_staff_voit_tous_les_tickets(api_client, alice, bob, staff):
    """Sinon l'assistance ne peut pas assister."""
    _creer(api_client, alice, sujet="Le mien")
    _creer(api_client, bob, sujet="Celui de Bob")

    sujets = sorted(_sujets(_lister(api_client, staff)))

    assert sujets == ["Celui de Bob", "Le mien"]


@pytest.mark.django_db
def test_un_visiteur_anonyme_n_a_pas_acces(api_client):
    api_client.force_authenticate(user=None)
    assert api_client.get(reverse("api_support_tickets")).status_code in (401, 403)


@pytest.mark.django_db
def test_noter_une_reponse_enregistre_le_score(api_client, alice):
    from animetix.models import SupportTicket

    ticket_id = _creer(api_client, alice).data["id"]
    # Une reponse existe : c'est la condition pour pouvoir la juger.
    SupportTicket.objects.filter(id=ticket_id).update(
        ai_response="Votre solde a été recrédité."
    )

    reponse = api_client.patch(
        reverse("api_support_ticket_rate", args=[ticket_id]),
        {"score": 1},
        format="json",
    )

    assert reponse.status_code == 200
    assert reponse.data["feedback_score"] == 1


@pytest.mark.django_db
def test_on_ne_note_pas_une_reponse_qui_n_existe_pas(api_client, alice):
    """La page ne montre les boutons que quand il y a une reponse, mais l'API ne
    peut pas s'appuyer sur l'ecran : un `PATCH` direct noterait le vide, et ce
    score entrerait dans les moyennes."""
    ticket_id = _creer(api_client, alice).data["id"]

    reponse = api_client.patch(
        reverse("api_support_ticket_rate", args=[ticket_id]),
        {"score": 1},
        format="json",
    )

    assert reponse.status_code == 400


@pytest.mark.django_db
def test_un_score_hors_bornes_est_refuse(api_client, alice):
    """L'interface envoie 1 (pouce haut) ou 0 (pouce bas) -- verifie dans
    `SupportDashboardPage`. Accepter 42 laisserait entrer une valeur que rien ne
    sait lire ensuite."""
    from animetix.models import SupportTicket

    ticket_id = _creer(api_client, alice).data["id"]
    SupportTicket.objects.filter(id=ticket_id).update(ai_response="Réponse.")

    reponse = api_client.patch(
        reverse("api_support_ticket_rate", args=[ticket_id]),
        {"score": 42},
        format="json",
    )

    assert reponse.status_code == 400


@pytest.mark.django_db
def test_on_ne_note_pas_le_ticket_d_un_autre(api_client, alice, bob):
    """Le score juge la reponse recue par SON destinataire."""
    from animetix.models import SupportTicket

    ticket_id = _creer(api_client, alice).data["id"]
    SupportTicket.objects.filter(id=ticket_id).update(ai_response="Réponse.")

    api_client.force_authenticate(user=bob)
    reponse = api_client.patch(
        reverse("api_support_ticket_rate", args=[ticket_id]),
        {"score": 0},
        format="json",
    )

    assert reponse.status_code == 404
    assert SupportTicket.objects.get(id=ticket_id).feedback_score is None


@pytest.mark.django_db
def test_un_pouce_bas_vaut_zero_et_doit_etre_accepte(api_client, alice):
    """Le piege : `0` est faux en Python comme en JavaScript.

    Une validation ecrite en `if not score` refuserait le pouce bas, et le
    signal negatif -- le seul qui apprend quelque chose -- ne remonterait
    jamais.
    """
    from animetix.models import SupportTicket

    ticket_id = _creer(api_client, alice).data["id"]
    SupportTicket.objects.filter(id=ticket_id).update(ai_response="Réponse.")

    reponse = api_client.patch(
        reverse("api_support_ticket_rate", args=[ticket_id]),
        {"score": 0},
        format="json",
    )

    assert reponse.status_code == 200
    assert reponse.data["feedback_score"] == 0
