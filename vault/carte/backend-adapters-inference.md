<!-- GENERE par scripts/vault/generate_map.py - ne pas editer a la main. Toute modification sera ecrasee a la prochaine generation. -->

# backend/adapters/inference

Couche **backend** - 40 fichiers, 9026 lignes.

## Fichiers

- `backend/adapters/inference/__init__.py` (1 l.)
- `backend/adapters/inference/audio_mixin.py` (303 l.)
- `backend/adapters/inference/audio_transformers_adapter.py` (66 l.)
- `backend/adapters/inference/brain_api_adapter.py` (425 l.)
- `backend/adapters/inference/brain_api_capabilities.py` (397 l.)
- `backend/adapters/inference/brain_schemas.py` (162 l.)
- `backend/adapters/inference/brain_service.py` (589 l.)
- `backend/adapters/inference/call_conventions.py` (62 l.)
- `backend/adapters/inference/capability_registry.py` (67 l.)
- `backend/adapters/inference/ccip_vision.py` (175 l.)
- `backend/adapters/inference/char_ngram_prompt_classifier.py` (111 l.)
- `backend/adapters/inference/clip_vision.py` (390 l.)
- `backend/adapters/inference/compact_reasoning_adapter.py` (78 l.)
- `backend/adapters/inference/depth_estimation.py` (237 l.)
- `backend/adapters/inference/diffusers_adapter.py` (78 l.)
- `backend/adapters/inference/embedding_prompt_classifier.py` (105 l.)
- `backend/adapters/inference/fallback_adapter.py` (560 l.)
- `backend/adapters/inference/fallback_capability_delegation.py` (216 l.)
- `backend/adapters/inference/fallback_text_generation.py` (365 l.)
- `backend/adapters/inference/google_genai_adapter.py` (486 l.)
- `backend/adapters/inference/google_genai_video.py` (135 l.)
- `backend/adapters/inference/google_genai_vision.py` (305 l.)
- `backend/adapters/inference/gpu_budget.py` (516 l.)
- `backend/adapters/inference/image_gen_mixin.py` (399 l.)
- `backend/adapters/inference/lazy_load_mixin.py` (63 l.)
- `backend/adapters/inference/lazy_local_model_adapter.py` (44 l.)
- `backend/adapters/inference/local_guardrail_adapter.py` (77 l.)
- `backend/adapters/inference/local_rerank_adapter.py` (68 l.)
- `backend/adapters/inference/local_text_adapter.py` (242 l.)
- `backend/adapters/inference/manga_ocr.py` (88 l.)
- `backend/adapters/inference/manga_ocr_adapter.py` (102 l.)
- `backend/adapters/inference/moondream_adapter.py` (123 l.)
- `backend/adapters/inference/qwen3_vl_adapter.py` (214 l.)
- `backend/adapters/inference/reachability_health_mixin.py` (70 l.)
- `backend/adapters/inference/result_policy.py` (101 l.)
- `backend/adapters/inference/unified_inference_adapter.py` (919 l.)
- `backend/adapters/inference/video_analysis.py` (318 l.)
- `backend/adapters/inference/vision_transformers_adapter.py` (78 l.)
- `backend/adapters/inference/vlm_mixin.py` (179 l.)
- `backend/adapters/inference/workflows_client.py` (112 l.)

## Depend de

- [[backend-adapters-inference-components]]
- [[backend-api-animetix]]
- [[backend-core]]
- [[backend-core-domain]]
- [[backend-core-domain-entities]]
- [[backend-core-ports]]
- [[backend-core-utils]]

## Utilise par

- [[backend-adapters-inference-components]]
- [[backend-api-animetix]]
- [[backend-api-animetix-api-labs]]
