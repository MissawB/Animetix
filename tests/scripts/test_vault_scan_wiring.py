from pathlib import Path

from scripts.vault.model import Consumer
from scripts.vault.scan_wiring import scanner_cablage

INIT = """\
from dependency_injector import containers, providers

from .core_services import CoreServicesContainer
from .inference import InferenceContainer


class Container(containers.DeclarativeContainer):
    inference = providers.Container(InferenceContainer)
    core = providers.Container(CoreServicesContainer, inference=inference)
"""

CORE = """\
from dependency_injector import containers, providers


class CoreServicesContainer(containers.DeclarativeContainer):
    inference = providers.DependenciesContainer()
    game_service = providers.Singleton(GameService, moteur=inference.moteur)
    feed_composer = providers.Factory(FeedComposer)
"""

INFERENCE = """\
from dependency_injector import containers, providers

from .lazy import LazyClass


class InferenceContainer(containers.DeclarativeContainer):
    moteur = providers.Singleton(LazyClass("adapters.inference.unified", "UnifiedAdapter"))
"""

VUE = """\
from dependency_injector.wiring import Provide, inject

from ..containers import Container


class MediaExploreView(views.APIView):
    @inject
    def get(self, request, feed_composer=Provide[Container.core.feed_composer]):
        return feed_composer.compose()
"""


def _depot(tmp_path: Path) -> Path:
    fichiers = {
        "backend/api/animetix/containers/__init__.py": INIT,
        "backend/api/animetix/containers/core_services.py": CORE,
        "backend/api/animetix/containers/inference.py": INFERENCE,
        "backend/api/animetix/api/explore.py": VUE,
    }
    for chemin, contenu in fichiers.items():
        cible = tmp_path / chemin
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(contenu, encoding="utf-8", newline="\n")
    return tmp_path


def test_les_services_sont_prefixes_par_leur_sous_container(tmp_path):
    rapport = scanner_cablage(_depot(tmp_path))
    chemins = {fournisseur.chemin for fournisseur in rapport.providers}
    assert "core.game_service" in chemins
    assert "inference.moteur" in chemins


def test_le_type_de_provider_est_conserve(tmp_path):
    rapport = scanner_cablage(_depot(tmp_path))
    natures = {
        fournisseur.chemin: fournisseur.nature for fournisseur in rapport.providers
    }
    assert natures["core.game_service"] == "Singleton"
    assert natures["core.feed_composer"] == "Factory"


def test_la_cible_est_rendue_lisible(tmp_path):
    rapport = scanner_cablage(_depot(tmp_path))
    cibles = {
        fournisseur.chemin: fournisseur.cible for fournisseur in rapport.providers
    }
    assert cibles["core.game_service"] == "GameService"
    assert "UnifiedAdapter" in cibles["inference.moteur"]


def test_les_declarations_de_dependance_ne_sont_pas_des_services(tmp_path):
    rapport = scanner_cablage(_depot(tmp_path))
    chemins = {fournisseur.chemin for fournisseur in rapport.providers}
    assert "core.inference" not in chemins


def test_les_sites_d_injection_sont_releves(tmp_path):
    rapport = scanner_cablage(_depot(tmp_path))
    assert rapport.consumers == [
        Consumer(
            fichier="backend/api/animetix/api/explore.py", provider="core.feed_composer"
        )
    ]


def test_un_depot_sans_container_ne_plante_pas(tmp_path):
    rapport = scanner_cablage(tmp_path)
    assert rapport.providers == []
    assert rapport.consumers == []
