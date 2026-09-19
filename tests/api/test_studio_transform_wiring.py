"""FateZero (transfert de style vidéo) doit passer par la chaîne de repli,
donc par le brain GPU. Mesuré en prod les 18 et 19 septembre 2026 : le service
recevait `inference.diffusers_adapter`, la diffusion LOCALE du conteneur web,
et rendait « CUDA GPU is not available for local diffusion » en 7 s sans
jamais appeler le brain. Un test d'identité, pas un mock du service entier
(voir la mémoire « mocker tout un provider DI cache les bugs de câblage »)."""

from animetix.containers import get_container


def test_studio_transform_uses_the_fallback_chain_not_the_local_diffusers():
    container = get_container()
    service = container.core.studio_transform_service()
    assert service.inference_engine is container.inference.inference_engine()
    assert type(service.inference_engine).__name__ == "FallbackInferenceAdapter"
