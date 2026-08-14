import logging
import os
import threading
import time
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Set

from adapters.inference.call_conventions import optional_kwargs
from adapters.inference.capability_registry import CapabilityRegistry
from adapters.inference.result_policy import (
    EMPTY_IS_FAILURE,
    FAILURE_HINT,
    default_for,
    is_empty,
)
from core.domain.entities.ai_schemas import InferenceResponse, TokenLogProb
from core.domain.exceptions import InferenceError
from core.ports.inference_port import InferenceNotImplementedError, InferencePort

logger = logging.getLogger("animetix.inference.fallback")


class Outcome(NamedTuple):
    """Issue d'un appel à UN adaptateur : servi, ou pas — et pourquoi."""

    ok: bool
    value: Any = None
    error: str = ""


class FallbackInferenceAdapter(InferencePort):
    """
    Orchestre une liste d'adaptateurs d'inférence.
    Passe au suivant si l'un d'eux lève une exception ou retourne une réponse
    marquée comme échec via la sentinelle typée ``InferenceResponse.is_error``.
    Inclut un mécanisme de monitoring via ObservabilityService.
    """

    def __init__(
        self,
        adapters: List[InferencePort],
        obs_service: Optional[Any] = None,
        health_ttl: Optional[float] = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.adapters = [a for a in adapters if a is not None]
        self.obs_service = obs_service
        self._online_adapters: set[InferencePort] = set()

        # Cache for diagnostics & advanced uncertainty
        self._last_completion: Optional[str] = None
        self._last_logprobs: Optional[List[TokenLogProb]] = None

        # Short-TTL health cache (shared by routing and public health_check).
        self._clock = clock
        self._health_ttl = (
            float(os.getenv("FALLBACK_HEALTH_TTL_SECONDS", "10.0"))
            if health_ttl is None
            else float(health_ttl)
        )
        self._last_health_ts: Optional[float] = None
        self._cached_statuses: List[Dict[str, Any]] = []
        self._health_lock = threading.Lock()

        # Méthodes dont l'état dégradé a déjà été signalé. L'état dégradé est
        # PERMANENT dans tout environnement où aucun moteur ne se déclare sain
        # (dev local, CI, credentials absents) : sans cette mémoire, `_route`
        # écrivait une ligne d'erreur par appel d'inférence. On signale la
        # TRANSITION ; le retour à un moteur sain réarme le signal.
        self._degraded_reported: Set[str] = set()

        # PAS de sondage ici : `_route` et `health_check` sondent au premier
        # usage réel. Sonder à la construction réveillait le service GPU
        # `animetix-brain` ~35 fois par jour (mesure du 2026-08-11), y compris
        # depuis des jobs planifiés qui ne faisaient ensuite aucune inférence :
        # chaque réveil chargeait deux modèles sur un L4 pour ~5 min 30 s
        # facturées. Voir docs/RUNBOOK_BILLING_RESTORE.md.
        self._capabilities = CapabilityRegistry(self.adapters)

    def _refresh_health_if_stale(self) -> None:
        """Re-probe every adapter at most once per TTL window.

        Rebuilds ``_online_adapters`` (routing) and ``_cached_statuses``
        (public health_check). Lock-guarded with a double-check so concurrent
        callers on the shared Singleton don't stampede the probes.
        """
        if (
            self._last_health_ts is not None
            and self._clock() - self._last_health_ts < self._health_ttl
        ):
            return
        with self._health_lock:
            if (
                self._last_health_ts is not None
                and self._clock() - self._last_health_ts < self._health_ttl
            ):
                return
            online: set[InferencePort] = set()
            statuses: List[Dict[str, Any]] = []
            for adapter in self.adapters:
                name = adapter.__class__.__name__
                try:
                    if hasattr(adapter, "health_check"):
                        status = adapter.health_check()
                        statuses.append(status)
                        if status.get("status") == "online":
                            online.add(adapter)
                    else:
                        online.add(adapter)
                        statuses.append({"status": "online", "engine": name})
                except Exception as e:
                    logger.warning(f"Health check failed for adapter {name}: {e}")
                    statuses.append(
                        {"status": "offline", "engine": name, "error": str(e)}
                    )
            # Si tous sont offline (ex: tests hors ligne), on les autorise tous.
            if not online:
                online.update(self.adapters)
            self._online_adapters = online
            self._cached_statuses = statuses
            self._last_health_ts = self._clock()

    def _route(self, method_name: str) -> tuple[List[InferencePort], bool]:
        """Adaptateurs à essayer pour `method_name`, et si on sert en dégradé.

        Un moteur qui s'est déclaré `degraded` ou `offline` ne reçoit plus de
        trafic tant qu'un moteur SAIN sert la même méthode. C'est ce que le
        docstring de `UnifiedInferenceAdapter._downgrade_if_model_unserved`
        affirmait déjà, et que le tri `online + offline` d'avant ne faisait
        pas : il mettait le moteur malade en dernier, donc lui donnait tout le
        trafic dès qu'il était seul.

        Le filtrage est PAR APPEL : un moteur sain qui n'implémente pas la
        méthode demandée ne doit pas faire disparaître le seul qui
        l'implémente. Si plus rien de sain ne reste, on sert quand même — mais
        en le disant.

        `_refresh_health_if_stale` a son propre filet : si AUCUN moteur ne
        s'est déclaré sain, il admet tout le monde dans `_online_adapters`
        (`:89-91`) pour ne jamais laisser la liste de routage vide. Ce filet
        est correct pour lui-même, mais s'y fier ici masquerait justement le
        cas qu'on veut détecter : `_online_adapters` contiendrait alors tout
        le monde, et on ne verrait jamais le dégradé total. `_cached_statuses`
        n'est pas repeint par ce filet : on s'en sert pour savoir si un moteur
        est *réellement* en ligne avant de faire confiance à
        `_online_adapters`.

        L'exclusion est STRICTE, délibérément : un moteur `degraded` ne
        reprend pas de trafic tant qu'un autre se déclare sain — même si ce
        sain vient d'échouer À CET APPEL. Le prix, c'est une fenêtre
        d'aveuglement : la santé est en cache `_health_ttl` secondes (10s par
        défaut), donc entre deux sondes, un moteur qui répond "online" mais
        échoue en réalité à chaque appel (le cas même que
        `UnifiedInferenceAdapter._downgrade_if_model_unserved` documente :
        sonde "online", génération 404) absorbe tout le trafic sans repli
        possible sur le dégradé. `_report_failure` réduit cette fenêtre : un
        échec à l'appel invalide le cache de santé (`_last_health_ts = None`),
        donc le `_route` suivant resonde immédiatement au lieu d'attendre la
        fin du TTL.
        """
        candidates = self._capabilities.for_method(method_name) or self.adapters
        self._refresh_health_if_stale()
        genuinely_online = any(
            s.get("status") == "online" for s in self._cached_statuses
        )
        healthy = (
            [a for a in candidates if a in self._online_adapters]
            if genuinely_online
            else []
        )
        if healthy:
            # Retour à la normale : réarme le signal pour que la prochaine
            # dégradation soit de nouveau annoncée.
            self._degraded_reported.discard(method_name)
            return healthy, False
        if (
            candidates
            and self.obs_service
            and method_name not in self._degraded_reported
        ):
            self._degraded_reported.add(method_name)
            self.obs_service.log_error(
                error_type="DegradedRouting",
                message=(
                    f"Aucun moteur sain pour {method_name} : "
                    "service assuré depuis l'ensemble dégradé. "
                    "Ce message ne sera pas répété tant que l'état ne change pas."
                ),
            )
        return list(candidates), True

    def _report_failure(
        self,
        adapter: InferencePort,
        method: str,
        error: str,
        latency: float,
        prompt_hint: str = "",
    ):
        """Helper centralisé pour le logging et le monitoring des échecs.

        Un moteur qui échoue ICI — à l'appel, pas à la sonde — vient de
        contredire sa propre santé en cache : `_route` l'a laissé passer
        parce que sa dernière sonde disait "online", et l'appel prouve que ce
        verdict n'est plus une information, c'est une supposition périmée.
        On invalide donc le cache (`_last_health_ts = None`) pour que le
        prochain `_refresh_health_if_stale` resonde immédiatement au lieu
        d'attendre la fin du TTL — sinon `_route` continuerait, jusqu'à
        `FALLBACK_HEALTH_TTL_SECONDS`, à exclure le moteur dégradé qui aurait
        pu servir pendant que le moteur "sain" échoue à chaque appel. C'est
        exactement le scénario que le docstring de
        `UnifiedInferenceAdapter._downgrade_if_model_unserved` décrit : une
        sonde qui dit "online" alors que chaque génération part en 404.

        Coût assumé : pendant une panne franche, chaque appel raté déclenche
        un cycle de sonde au suivant. C'est voulu — la sonde est ce qui met
        fin à l'aveuglement — et le double-verrou de `_refresh_health_if_stale`
        empêche la ruée concurrente sur des appels simultanés.
        """
        adapter_name = adapter.__class__.__name__
        error_msg = f"❌ [Fallback] {adapter_name}.{method} failed after {latency:.2f}s: {error}"
        if prompt_hint:
            error_msg += f" | Prompt hint: {prompt_hint[:50]}..."

        logger.error(error_msg)

        with self._health_lock:
            self._last_health_ts = None

        if self.obs_service:
            self.obs_service.log_error(
                error_type="InferenceAdapterFailure",
                message=f"{adapter_name}.{method}: {error}",
            )
            # On log aussi les métriques d'échec
            self.obs_service.log_inference(
                model_id=adapter_name,
                latency=latency,
                tokens=0,
                metadata={"status": "failed", "method": method, "error": error[:100]},
            )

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

    def generate_image(self, prompt: str, style: str = "") -> str:
        """Génère une image avec repli."""
        from django.core.cache import cache

        budget_exceeded = cache.get("paid_api_budget_exceeded", False)

        if budget_exceeded:
            logger.info(
                "💸 Paid API budget exceeded! Routing image generation to self-hosted worker."
            )
            return self._generate_image_via_worker(prompt, style)

        # Otherwise, try the standard fallback orchestrator chain (paid APIs first)
        try:
            res = self._fallback_call("generate_image", prompt, style)
            if res:
                return res
            logger.warning(
                "Paid API returned empty result. Triggering failover to self-hosted worker."
            )
        except Exception as e:
            logger.warning(
                f"Paid API failed: {e}. Triggering failover to self-hosted worker."
            )
            cache.set("paid_api_failover_active", True, timeout=60)

        return self._generate_image_via_worker(prompt, style)

    def _generate_image_via_worker(self, prompt: str, style: str = "") -> str:
        from animetix.tasks_client import enqueue_task
        from django.core.cache import cache

        # Increment queue length
        try:
            queue_len = cache.get("self_hosted_image_worker:queue_length", 0)
            cache.set("self_hosted_image_worker:queue_length", queue_len + 1)
        except Exception as e:
            logger.debug(f"Could not increment worker queue length: {e}")

        try:
            logger.info("Enqueuing image generation task to self-hosted worker queue.")
            task_id = enqueue_task(
                "self_hosted_image_generation_task", prompt=prompt, style=style
            )

            # Synchronously poll the cache for task completion (up to 30s)
            start_time = time.time()
            timeout = 30.0
            poll_interval = 0.2

            while time.time() - start_time < timeout:
                task_data = cache.get(f"task_result:{task_id}")
                if task_data and isinstance(task_data, dict):
                    if task_data.get("ready") or task_data.get("state") in [
                        "SUCCESS",
                        "FAILURE",
                    ]:
                        state = task_data.get("state") or task_data.get("status")
                        if state in ["SUCCESS", "success"]:
                            result = task_data.get("result")
                            if isinstance(result, dict) and "error" in result:
                                raise Exception(result["error"])
                            return str(result) if result else ""
                        else:
                            error_info = (
                                task_data.get("result", {}).get("error")
                                if isinstance(task_data.get("result"), dict)
                                else task_data.get("error", "Unknown error")
                            )
                            raise Exception(f"Worker task failed: {error_info}")
                time.sleep(poll_interval)

            raise TimeoutError(
                "Timeout waiting for self-hosted image generation worker task."
            )
        except Exception as e:
            logger.error(f"Failed to generate image via self-hosted worker: {e}")
            # Decrement queue length on failure (since the finally block of the task might not run if it never started)
            try:
                queue_len = cache.get("self_hosted_image_worker:queue_length", 0)
                cache.set(
                    "self_hosted_image_worker:queue_length", max(0, queue_len - 1)
                )
                if max(0, queue_len - 1) <= 0:
                    cache.set("self_hosted_image_worker:status", "idle")
            except Exception as cache_err:
                logger.debug(f"Could not decrement worker queue length: {cache_err}")
            raise e

    def _attempt(
        self,
        adapter: InferencePort,
        method_name: str,
        args: tuple,
        kwargs: dict,
        *,
        empty_is_failure: bool,
        validate: Optional[Callable[[Any], bool]] = None,
    ) -> Outcome:
        """Appelle UN adaptateur et classe l'issue, une fois pour toutes.

        C'est le seul endroit où l'on décide si une exception est une panne ou
        une capacité absente, et si un résultat vide est une réponse. Les six
        boucles d'avant en décidaient chacune à sa façon : `_fallback_call`
        traitait `InferenceNotImplementedError` en `debug`, tandis que
        `generate`, `rerank_documents` et `generate_structured` la recevaient
        dans un `except Exception` nu et la remontaient en `❌ CRASH` avec une
        alerte d'observabilité.
        """
        method = getattr(adapter, method_name, None)
        if method is None or not callable(method):
            return Outcome(False)

        start_time = time.time()
        try:
            value = method(*args, **kwargs)
        except (InferenceNotImplementedError, NotImplementedError) as e:
            # Capacité absente : ce n'est pas une panne de ce moteur.
            logger.debug(
                "⚙️ [Fallback] %s.%s n'implémente pas cette capacité : %s",
                adapter.__class__.__name__,
                method_name,
                e,
            )
            return Outcome(False, error=str(e))
        except Exception as e:  # noqa: BLE001 - on reporte puis on passe au suivant
            self._report_failure(
                adapter, method_name, f"CRASH: {e}", time.time() - start_time
            )
            return Outcome(False, error=str(e))

        latency = time.time() - start_time

        # `None` a toujours été un échec, pour toute méthode.
        if value is None:
            self._report_failure(adapter, method_name, "Résultat None", latency)
            return Outcome(False, error="Résultat None")

        # Un vide de TAILLE nulle n'est une panne que là où la table le déclare.
        if empty_is_failure and is_empty(value):
            self._report_failure(adapter, method_name, "Résultat vide", latency)
            return Outcome(False, error="Résultat vide")

        if validate is not None and not validate(value):
            self._report_failure(adapter, method_name, "Résultat invalide", latency)
            return Outcome(False, error="Résultat invalide")

        logger.info(
            "✅ [Fallback] %s.%s success in %.2fs",
            adapter.__class__.__name__,
            method_name,
            latency,
        )
        return Outcome(True, value)

    def _fallback_outcome(
        self,
        method_name: str,
        *args,
        validate: Optional[Callable[[Any], bool]] = None,
        **kwargs,
    ) -> Outcome:
        """Essaie les moteurs dans l'ordre et rend l'`Outcome` final.

        Mécanique pure, sans politique : `ok=True` avec la valeur dès qu'un
        moteur sert, sinon `ok=False` avec la DERNIÈRE erreur rencontrée dans
        la chaîne. Décider quoi faire de cet échec — lever, ou combler avec
        un défaut — appartient à l'appelant (`_fallback_call` pour la
        majorité des méthodes, `generate_structured` et `rerank_documents`
        directement pour composer leur propre message avec la cause).
        """
        adapters, _degraded = self._route(method_name)
        empty_is_failure = method_name in EMPTY_IS_FAILURE
        last_error = ""
        for adapter in adapters:
            outcome = self._attempt(
                adapter,
                method_name,
                args,
                kwargs,
                empty_is_failure=empty_is_failure,
                validate=validate,
            )
            if outcome.ok:
                if last_error:
                    logger.warning(
                        "⚠️ [Fallback] %s a pris le relais pour %s après un échec. "
                        "Dernière raison : %s",
                        adapter.__class__.__name__,
                        method_name,
                        last_error,
                    )
                return outcome
            if outcome.error:
                last_error = outcome.error

        return Outcome(False, error=last_error)

    def _fallback_call(
        self,
        method_name: str,
        *args,
        validate: Optional[Callable[[Any], bool]] = None,
        **kwargs,
    ):
        """Essaie les moteurs dans l'ordre, et rend le premier qui SERT.

        Habillage de politique, mince, par-dessus `_fallback_outcome` : «
        sert » se lit dans `result_policy` : pour dix-sept méthodes, un
        résultat vide est une panne déguisée et la chaîne continue ; pour les
        autres, un vide est une réponse et la chaîne s'arrête. À
        l'épuisement, on lève `InferenceError` (avec indice + dernière
        erreur) pour les premières, on rend le défaut déclaré pour les
        secondes.
        """
        outcome = self._fallback_outcome(
            method_name, *args, validate=validate, **kwargs
        )
        if outcome.ok:
            return outcome.value

        if method_name in EMPTY_IS_FAILURE:
            hint = FAILURE_HINT.get(method_name)
            raise InferenceError(
                f"Aucun moteur d'inférence n'a servi {method_name}"
                + (f" : {hint}" if hint else "")
                + f". Dernière erreur : {outcome.error or 'aucune'}."
            )
        return default_for(method_name)

    # --- Text Modality ---
    def get_text_embedding(self, text: str) -> List[float]:
        return self._fallback_call("get_text_embedding", text)

    def moderate_content(self, text: str, categories: List[str]) -> Dict[str, Any]:
        return self._fallback_call("moderate_content", text, categories)

    def get_diagnostics(self, prompt: str, completion: str) -> Dict[str, Any]:
        return self._fallback_call("get_diagnostics", prompt, completion)

    def calculate_uncertainty(self, prompt: str, completion: str) -> Dict[str, float]:
        if self._last_completion == completion and self._last_logprobs:
            logprobs = [
                lp.logprob for lp in self._last_logprobs if lp.logprob is not None
            ]
            if logprobs:
                import numpy as np  # noqa: E402

                avg_entropy = -sum(logprobs) / len(logprobs)
                confidence = max(0.0, min(1.0, 1.0 - (avg_entropy / 10.8)))
                perplexity = float(np.exp(avg_entropy))
                logger.info(
                    "📊 FallbackInferenceAdapter: Using real logprobs from cache."
                )
                return {
                    "entropy": round(avg_entropy, 4),
                    "perplexity": round(perplexity, 4),
                    "confidence": round(confidence, 4),
                }
        return self._fallback_call("calculate_uncertainty", prompt, completion)

    # --- Vision Modality ---
    def calculate_visual_similarity(
        self, query: str, item_id: str, media_type: str
    ) -> float:
        res = self._fallback_call(
            "calculate_visual_similarity", query, item_id, media_type
        )
        return float(res)

    def get_image_embedding(
        self, image_data: bytes, model_id: Optional[str] = None
    ) -> List[float]:
        """Embedding image. Même règle que ses deux jumelles ci-dessous : une
        panne se lève, elle ne se déguise pas en `[]` — et le repli a lieu
        AVANT la levée : voir `result_policy.EMPTY_IS_FAILURE`.
        """
        return self._fallback_call("get_image_embedding", image_data, model_id)

    def get_text_embedding_clip(self, text: str, model_id: str) -> List[float]:
        """Tour TEXTE du modèle CLIP demandé. Échoue fort, jamais `[]` — et le
        repli a lieu AVANT la levée : voir `result_policy.EMPTY_IS_FAILURE`."""
        return self._fallback_call("get_text_embedding_clip", text, model_id)

    def get_character_embedding(self, image_data: bytes) -> List[float]:
        """Embedding CCIP. Même règle : une panne se lève, elle ne se déguise
        pas — et le repli a lieu AVANT la levée : voir
        `result_policy.EMPTY_IS_FAILURE`."""
        return self._fallback_call("get_character_embedding", image_data)

    def classify_image(
        self,
        image_data: bytes,
        candidate_labels: List[str],
        model_id: Optional[str] = None,
    ) -> Dict[str, float]:
        return self._fallback_call(
            "classify_image", image_data, candidate_labels, model_id
        )

    def detect_objects(
        self,
        image_data: bytes,
        candidate_queries: List[str],
        model_id: Optional[str] = None,
    ) -> List[Dict]:
        return self._fallback_call(
            "detect_objects", image_data, candidate_queries, model_id
        )

    def get_video_temporal_embeddings(self, video_data: bytes) -> List[Dict[str, Any]]:
        return self._fallback_call("get_video_temporal_embeddings", video_data)

    def localize_video_actions(
        self, video_data: bytes, action_queries: List[str]
    ) -> List[Dict[str, Any]]:
        return self._fallback_call("localize_video_actions", video_data, action_queries)

    def transform_image_to_anime(
        self, image_data: bytes, studio_style: str, prompt: str = ""
    ) -> str:
        return self._fallback_call(
            "transform_image_to_anime", image_data, studio_style, prompt
        )

    def transform_video_to_anime(
        self, video_data: bytes, studio_style: str, prompt: str = ""
    ) -> str:
        return self._fallback_call(
            "transform_video_to_anime", video_data, studio_style, prompt
        )

    def process_manga_page(self, image_data: bytes) -> Dict[str, Any]:
        """Même règle que `get_image_embedding` et ses jumelles : une panne se
        lève, elle ne se déguise pas en `{}`. Un OCR qui trouve vraiment
        « aucun texte » rend toujours un dict non vide (`status`/`text`/
        `layout` -- voir MangaOcrMixin, MangaOCRAdapter) : seul un échec
        total de `_fallback_call` produit un dict vide -- et le repli a lieu
        AVANT la levée : voir `result_policy.EMPTY_IS_FAILURE`.
        """
        return self._fallback_call("process_manga_page", image_data)

    def translate_manga_page(
        self, image_data: bytes, target_lang: str = "Français"
    ) -> Dict[str, Any]:
        """Même règle : un échec total se lève, il ne se déguise pas en `{}`
        — et le repli a lieu AVANT la levée : voir
        `result_policy.EMPTY_IS_FAILURE`."""
        return self._fallback_call("translate_manga_page", image_data, target_lang)

    def inpaint_text_bubbles(
        self, image_data: bytes, text_placements: List[Dict]
    ) -> str:
        """Même règle : un in-painting réussi rend toujours une image non
        vide — et le repli a lieu AVANT la levée : voir
        `result_policy.EMPTY_IS_FAILURE`."""
        return self._fallback_call("inpaint_text_bubbles", image_data, text_placements)

    def generate_image_description(self, image_data: bytes, prompt: str = "") -> str:
        return self._fallback_call("generate_image_description", image_data, prompt)

    def generate_video_description(self, video_data: bytes, prompt: str = "") -> str:
        return self._fallback_call("generate_video_description", video_data, prompt)

    def visual_rerank(
        self, query: str, image_urls: List[str], system_prompt: str = ""
    ) -> List[Dict[str, Any]]:
        return self._fallback_call("visual_rerank", query, image_urls, system_prompt)

    def get_multimodal_late_interaction(self, image_data: bytes) -> List[List[float]]:
        return self._fallback_call("get_multimodal_late_interaction", image_data)

    # --- Audio Modality ---
    def generate_soundscape(
        self, video_metadata: Dict[str, Any], prompt: Optional[str] = None
    ) -> str:
        return self._fallback_call("generate_soundscape", video_metadata, prompt)

    def clone_voice(
        self, text: str, reference_audio: bytes, language: str = "fr"
    ) -> bytes:
        return self._fallback_call("clone_voice", text, reference_audio, language)

    def speech_to_speech(self, audio_input: bytes, system_prompt: str = "") -> bytes:
        return self._fallback_call("speech_to_speech", audio_input, system_prompt)

    # --- Spatial 3D Modality ---
    def estimate_depth(self, image_data: bytes) -> bytes:
        return self._fallback_call("estimate_depth", image_data)

    def generate_3d_scene(
        self, image_data: bytes, depth_map: bytes, mode: str = "gaussian_splatting"
    ) -> Dict[str, Any]:
        return self._fallback_call("generate_3d_scene", image_data, depth_map, mode)

    def health_check(self) -> dict:
        self._refresh_health_if_stale()
        is_online = any(s.get("status") == "online" for s in self._cached_statuses)
        return {
            "status": "online" if is_online else "offline",
            "adapters": list(self._cached_statuses),
        }

    def set_primary_adapter(self, index: int) -> bool:
        """Change dynamiquement l'adaptateur prioritaire."""
        if 0 <= index < len(self.adapters):
            adapter = self.adapters.pop(index)
            self.adapters.insert(0, adapter)
            self._capabilities.rebuild(self.adapters)
            logger.info(
                f"🔄 [Fallback] Primary adapter set to {adapter.__class__.__name__}"
            )
            return True
        return False

    @property
    def primary_adapter(self):
        return self.adapters[0] if self.adapters else None

    def rerank_documents(self, query: str, documents: List[str]) -> List[float]:
        """Ré-ordonne les documents avec repli si nécessaire.

        Le contrôle de longueur reste DANS la boucle : un score de mauvaise
        taille doit faire tomber sur le moteur suivant, pas sortir de la
        chaîne.
        """
        if not documents:
            return []

        outcome = self._fallback_outcome(
            "rerank_documents",
            query,
            documents,
            validate=lambda s: len(s) == len(documents),
        )
        if not outcome.ok:
            logger.warning(
                "⚠️ Tous les rerankers ont échoué. Repli sur un score neutre "
                "(0.0). Dernière erreur : %s",
                outcome.error or "aucune",
            )
            return [0.0] * len(documents)
        return outcome.value

    def generate_structured(
        self,
        prompt: str,
        response_model: type,
        system_prompt: str = "Tu es un expert en extraction de données structurées.",
        max_retries: int = 3,
    ) -> Any:
        """Génération structurée avec repli."""
        outcome = self._fallback_outcome(
            "generate_structured", prompt, response_model, system_prompt, max_retries
        )
        if not outcome.ok:
            raise InferenceError(
                "Échec critique : Tous les adaptateurs ont échoué pour la "
                f"génération structurée. Dernière erreur: {outcome.error or 'aucune'}"
            )
        return outcome.value
