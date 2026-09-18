"""Le chemin de génération de texte de la chaîne de repli.

Mixin de `FallbackInferenceAdapter`. Ces trois méthodes — `generate`,
`stream_generate`, `astream_generate` — sont la SECONDE mécanique de repli du
fichier, et non des usages de la première. Toutes les autres capacités passent
par `_fallback_call`/`_fallback_outcome`/`_attempt`, qui jugent un RETOUR avec
`Outcome` et la table de `result_policy`. Celles-ci n'y touchent jamais : leur
verdict est la sentinelle typée `InferenceResponse.is_error`, et pour les deux
formes en flux il tombe sur le PREMIER CHUNK, avant qu'une seule ligne ne soit
rendue à l'appelant — un générateur déjà commencé ne se rejoue pas.

Ce qu'elles empruntent à l'hôte se compte : `_route` (l'ordre des moteurs et
l'état dégradé), `_report_failure` (l'invalidation du cache de santé et
l'alerte), `obs_service`, et le cache de logprobs que `generate` écrit puis que
`calculate_uncertainty` relit depuis l'autre mixin.

Les deux formes en flux se replient l'une comme l'autre sur `generate` en
dernier ressort : voir la conception à deux étages documentée dans
`InferencePort.astream_generate`.
"""

import logging
import time
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from adapters.inference.call_conventions import optional_kwargs
from core.domain.entities.ai_schemas import InferenceResponse, TokenLogProb
from core.domain.entities.exceptions import (
    EngineWarmingUpError,
    RequestBudgetExceededError,
)
from core.ports.inference_port import InferenceNotImplementedError, InferencePort
from core.utils.request_budget import check_budget

# Même logger que l'adaptateur : un `patch(".../fallback_adapter.logger...")`
# mute un attribut sur cet objet partagé, il continue donc de mordre ici.
logger = logging.getLogger("animetix.inference.fallback")


class FallbackTextGenerationMixin:

    # Fournis par `FallbackInferenceAdapter`, dont ce mixin est une part.
    # Déclarés pour que mypy voie le contrat. Même motif que
    # `FallbackCapabilityDelegationMixin`.
    if TYPE_CHECKING:
        obs_service: Optional[Any]
        _last_completion: Optional[str]
        _last_logprobs: Optional[List[TokenLogProb]]

        def _route(self, method_name: str) -> tuple[List[InferencePort], bool]: ...

        def _report_failure(
            self,
            adapter: InferencePort,
            method: str,
            error: str,
            latency: float,
            prompt: str = "",
        ) -> None: ...

        async def agenerate(
            self,
            prompt: str,
            system_prompt: str = "",
            thinking_budget: int = 0,
            thinking_mode: bool = False,
            include_logprobs: bool = False,
            **kwargs: Any,
        ) -> InferenceResponse: ...

    def generate(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ) -> InferenceResponse:
        last_error = ""
        ordered_adapters, degraded = self._route("generate")
        for adapter in ordered_adapters:
            if not hasattr(adapter, "generate") or not callable(
                getattr(adapter, "generate")
            ):
                continue
            adapter_name = adapter.__class__.__name__
            # Même règle que `_attempt` : budget épuisé ou moteur en cours de
            # chargement remontent typés, ils ne sont pas « un CRASH de plus ».
            check_budget("generate")
            start_time = time.time()
            try:
                logger.info(f"🔄 [Fallback] Trying {adapter_name}...")

                call_kwargs: Dict[str, Any] = {
                    "thinking_budget": thinking_budget,
                    "thinking_mode": thinking_mode,
                }
                call_kwargs.update(
                    optional_kwargs(
                        adapter, "generate", include_logprobs=include_logprobs
                    )
                )
                call_kwargs.update(kwargs)

                result = adapter.generate(prompt, system_prompt, **call_kwargs)
                latency = time.time() - start_time

                # Échec doux : résultat nul ou réponse marquée via la sentinelle is_error.
                if not result or result.is_error:
                    last_error = result.text if result else "Résultat vide"
                    self._report_failure(
                        adapter, "generate", last_error, latency, prompt
                    )
                    continue  # On passe au suivant

                # Si on est ici, on a un succès !
                logger.info(f"✅ [Fallback] {adapter_name} success in {latency:.2f}s!")
                self._last_completion = result.text
                self._last_logprobs = (
                    result.metadata.logprobs if result.metadata else None
                )
                if self.obs_service:
                    total_tokens = (
                        result.metadata.usage.get("total_tokens", 0)
                        if result.metadata.usage
                        else len(result.text) // 4
                    )
                    self.obs_service.log_inference(
                        model_id=adapter_name, latency=latency, tokens=total_tokens
                    )
                if degraded:
                    result = result.model_copy(
                        update={
                            "metadata": result.metadata.model_copy(
                                update={"degraded": True}
                            )
                        }
                    )
                return result

            except (InferenceNotImplementedError, NotImplementedError) as e:
                # Capacité absente : moteur suivant, sans alerte de panne.
                logger.debug(
                    "⚙️ [Fallback] %s.generate n'implémente pas cette capacité : %s",
                    adapter_name,
                    e,
                )
                last_error = str(e)
                continue

            except (EngineWarmingUpError, RequestBudgetExceededError):
                raise

            except Exception as e:
                latency = time.time() - start_time
                last_error = str(e)
                self._report_failure(
                    adapter, "generate", f"CRASH: {last_error}", latency, prompt
                )
                continue

        return InferenceResponse.failure(
            f"Échec critique : Tous les moteurs LLM ont échoué. Dernière erreur: {last_error}"
        )

    def stream_generate(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ):
        """Streaming avec repli intelligent."""
        ordered_adapters, degraded = self._route("stream_generate")
        for adapter in ordered_adapters:
            if not hasattr(adapter, "stream_generate") or not callable(
                getattr(adapter, "stream_generate")
            ):
                continue
            start_time = time.time()
            try:
                call_kwargs: Dict[str, Any] = {
                    "thinking_budget": thinking_budget,
                    "thinking_mode": thinking_mode,
                }
                call_kwargs.update(
                    optional_kwargs(
                        adapter, "stream_generate", include_logprobs=include_logprobs
                    )
                )
                call_kwargs.update(kwargs)

                # Tentative de premier token pour valider l'adaptateur
                gen = adapter.stream_generate(prompt, system_prompt, **call_kwargs)
                first_chunk = next(gen)
                latency = time.time() - start_time

                # Validation du premier chunk (InferenceResponse)
                if first_chunk and not first_chunk.is_error:
                    if degraded:
                        first_chunk = first_chunk.model_copy(
                            update={
                                "metadata": first_chunk.metadata.model_copy(
                                    update={"degraded": True}
                                )
                            }
                        )

                    # Les deux valeurs sont figées par défaut : ce générateur est
                    # RENDU au lieu d'être consommé ici, donc il survit à la
                    # boucle. Le `return` juste dessous garantit aujourd'hui
                    # qu'aucune itération suivante ne les réécrit — la liaison
                    # explicite fait que ça reste vrai si ce `return` bouge.
                    def success_gen(first_chunk=first_chunk, gen=gen):
                        yield first_chunk
                        yield from gen

                    logger.info(
                        f"✅ [Stream Fallback] {adapter.__class__.__name__} success in {latency:.2f}s"
                    )
                    return success_gen()

                error_hint = first_chunk.text if first_chunk else "Premier chunk vide"
                self._report_failure(
                    adapter, "stream_generate", error_hint, latency, prompt
                )
            except StopIteration:
                self._report_failure(
                    adapter,
                    "stream_generate",
                    "StopIteration (Pas de réponse)",
                    time.time() - start_time,
                    prompt,
                )
                continue
            except (InferenceNotImplementedError, NotImplementedError) as e:
                # Capacité absente : moteur suivant, sans alerte de panne.
                logger.debug(
                    "⚙️ [Fallback] %s.stream_generate n'implémente pas cette "
                    "capacité : %s",
                    adapter.__class__.__name__,
                    e,
                )
                continue
            except Exception as e:
                self._report_failure(
                    adapter,
                    "stream_generate",
                    f"CRASH: {str(e)}",
                    time.time() - start_time,
                    prompt,
                )
                continue

        # Fallback final vers generate standard (qui a sa propre logique de repli)
        def error_gen():
            yield self.generate(
                prompt, system_prompt, thinking_budget, thinking_mode, include_logprobs
            )

        return error_gen()

    async def astream_generate(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ):
        """Streaming async avec repli intelligent (miroir async de stream_generate)."""
        import asyncio  # noqa: E402

        ordered_adapters, degraded = await asyncio.to_thread(
            self._route, "stream_generate"
        )
        for adapter in ordered_adapters:
            if not hasattr(adapter, "astream_generate") or not callable(
                getattr(adapter, "astream_generate")
            ):
                continue
            start_time = time.time()
            try:
                call_kwargs: Dict[str, Any] = {
                    "thinking_budget": thinking_budget,
                    "thinking_mode": thinking_mode,
                }
                call_kwargs.update(
                    optional_kwargs(
                        adapter, "astream_generate", include_logprobs=include_logprobs
                    )
                )
                call_kwargs.update(kwargs)

                agen = adapter.astream_generate(prompt, system_prompt, **call_kwargs)
                first_chunk = await agen.__anext__()
                latency = time.time() - start_time

                if first_chunk and not first_chunk.is_error:
                    logger.info(
                        f"✅ [Async Stream Fallback] {adapter.__class__.__name__} "
                        f"success in {latency:.2f}s"
                    )
                    if degraded:
                        first_chunk = first_chunk.model_copy(
                            update={
                                "metadata": first_chunk.metadata.model_copy(
                                    update={"degraded": True}
                                )
                            }
                        )
                    yield first_chunk
                    try:
                        async for chunk in agen:
                            yield chunk
                    finally:
                        await agen.aclose()
                    return

                error_hint = first_chunk.text if first_chunk else "Premier chunk vide"
                # Comme `_route` ci-dessus : `_report_failure` prend
                # `_health_lock`, que `_refresh_health_if_stale` garde pendant
                # TOUTES les sondes — dont un `httpx.get(timeout=5.0)`. Appelé
                # tel quel ici, il gèlerait la boucle d'événements (donc tous
                # les WebSocket/SSE du worker) le temps qu'un thread
                # concurrent finisse sa sonde. On le sort du thread de boucle.
                await asyncio.to_thread(
                    self._report_failure,
                    adapter,
                    "astream_generate",
                    error_hint,
                    latency,
                    prompt,
                )
            except StopAsyncIteration:
                # Même raison que ci-dessus : `_health_lock` peut être tenu
                # pendant une sonde réseau.
                await asyncio.to_thread(
                    self._report_failure,
                    adapter,
                    "astream_generate",
                    "StopAsyncIteration (Pas de réponse)",
                    time.time() - start_time,
                    prompt,
                )
                continue
            except (InferenceNotImplementedError, NotImplementedError) as e:
                # Capacité absente : moteur suivant, sans alerte de panne.
                logger.debug(
                    "⚙️ [Fallback] %s.astream_generate n'implémente pas cette "
                    "capacité : %s",
                    adapter.__class__.__name__,
                    e,
                )
                continue
            except Exception as e:
                # Même raison que ci-dessus : `_health_lock` peut être tenu
                # pendant une sonde réseau.
                await asyncio.to_thread(
                    self._report_failure,
                    adapter,
                    "astream_generate",
                    f"CRASH: {str(e)}",
                    time.time() - start_time,
                    prompt,
                )
                continue

        # Final fallback to agenerate (delegates to the sync generate + its own fallback logic).
        yield await self.agenerate(
            prompt, system_prompt, thinking_budget, thinking_mode, include_logprobs
        )
