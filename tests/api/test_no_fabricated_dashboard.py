"""Le « Singularity Command Center » a été retiré le 2026-09-11.

C'était un écran de supervision entièrement inventé : ``random.randint`` pour
les charges, ``"status": "online"`` en dur, trois événements littéraux
horodatés en relatif, « AES-768-Q », « 99.998 % » — et un bandeau « aucune
anomalie critique » qu'aucune mesure ne soutenait. Aucun hub n'y menait ; seul
le sitemap le déclarait, aux moteurs de recherche. Contrairement au Visual
Nexus (index vide, un jour peuplé), il n'y avait pas de vrai chemin derrière
à rebrancher : les quatre « nœuds » sont des simulations sans santé.

Ce test verrouille le retrait des deux côtés — la route API et l'entrée
sitemap — pour qu'une restauration partielle ne réintroduise pas l'écran.
"""

from __future__ import annotations

import pytest
from animetix.sitemaps import STATIC_PATHS
from django.urls import NoReverseMatch, reverse


def test_command_center_api_route_is_gone():
    with pytest.raises(NoReverseMatch):
        reverse("api_singularity_command_center")


def test_command_center_page_is_not_in_sitemap():
    assert "/lab/singularity/command-center/" not in STATIC_PATHS
