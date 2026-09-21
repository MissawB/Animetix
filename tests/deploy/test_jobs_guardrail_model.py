"""Les jobs doivent moderer avec le meme modele que le web.

Mesure le 2026-09-07 sur animetix-health-monitoring : `GUARDRAIL_MODEL_NAME`
n'etait pose que sur le service web (a la main, `qwen2.5:7b-instruct`), donc
les jobs retombaient sur le defaut du code, `qwen2.5:1.5b-instruct` -- celui
dont la mesure du 2026-08-01 (Dockerfile.brain) dit qu'il repond `unsafe` a
tout, 2/4 contre 4/4 pour le 7B. Il a bloque « Explique l'intrigue de l'anime
Death Note en une phrase » comme « inapproprie ou haineux », et le banc de
regression a note ce refus.

La valeur n'existait dans AUCUN fichier du depot : impossible de la retrouver
autrement qu'en lisant la prod. Meme mecanisme que LLM_API_URL desormais :
ci.yml la declare pour le web, deploy_jobs.py la lit sur le web live pour les
jobs, et la garde post-deploiement exige qu'elle y soit.

Ce que ca ne regle PAS, mesure le meme jour une fois le 7B pose sur les
jobs : Death Note est encore bloquee, deux fois sur deux, en SPOILER (« la
demande implique de resumer l'intrigue »). Le 1,5B derailllait ; le 7B
applique une politique. Le conflit est entre ce gold set et la regle
anti-spoiler, pas entre les jobs et le web -- et le banc, depuis 7c5e370f,
le rapportera comme tel au lieu de noter le refus.
"""

import pathlib
import re

from scripts.deploy.gcp import deploy_jobs, verify_jobs_env

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEPLOY_JOBS = (ROOT / "scripts" / "deploy" / "gcp" / "deploy_jobs.py").read_text(
    encoding="utf-8"
)
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


def test_jobs_carry_the_guardrail_model_they_are_given():
    env = deploy_jobs.job_env_vars(
        "https://brain.invalid", "https://llm.invalid", "qwen2.5:7b-instruct"
    )

    assert env["GUARDRAIL_MODEL_NAME"] == "qwen2.5:7b-instruct"


def test_deploy_jobs_reads_the_guardrail_model_from_the_live_web():
    """Pas de litteral ici : le web est la reference, les jobs le suivent.
    Une valeur recopiee dans ce script divergerait a la premiere retouche."""
    assert re.search(
        r'_resolve\w*\(\s*"GUARDRAIL_MODEL_NAME"', DEPLOY_JOBS
    ), "deploy_jobs.py ne resout pas GUARDRAIL_MODEL_NAME depuis le service web"


def test_the_web_deploy_declares_the_guardrail_model():
    """La valeur du web n'existait que sur le service, posee a la main. Le
    deploiement doit la porter, sinon elle ne survit qu'a la bienveillance
    de `gcloud run deploy` (qui conserve l'env existant) et n'a aucune source.
    Depuis le 2026-09-20 le modérateur est le 27B servi lui-même (mesuré : le 7B
    ne tient jamais entier sur le GPU à côté du 27B, le 1.5B bloque tout)."""
    assert "GUARDRAIL_MODEL_NAME=otaku-qwen3.8:27b" in CI


def test_the_jobs_guard_now_requires_the_guardrail_model():
    """Sinon des jobs sans la variable passeraient la garde et modereraient
    avec le 1,5B en silence -- exactement l'etat du 2026-09-07."""
    assert "GUARDRAIL_MODEL_NAME" in verify_jobs_env.required_env_names()
