"""`LLM_API_KEY` et `LLM_API_URL` doivent exister LÀ OÙ ILS SONT LUS.

`settings.py` lève `ImproperlyConfigured` en production sur la clé par défaut,
et `containers/inference.py` construit le Singleton d'inférence sur `LLM_API_URL`
à `django.setup()`. Trois scripts décident si ces variables existent en prod :

- `bootstrap_infra.py` crée les secrets Secret Manager ;
- `deploy_jobs.py` monte les secrets et pose les env vars des 8 jobs Cloud Run
  (avec `DJANGO_ENV=production`, donc la garde de settings s'applique) ;
- `deploy_llm.py` propage l'URL du nouveau service vers `animetix-web`.

Aucun des trois ne les portait au moment de la revue finale : les 8 jobs
auraient planté à `django.setup()`, et le web aurait vu une chaîne vide -->
`ConfigurationError` à la construction du conteneur.
"""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
GCP = ROOT / "scripts" / "deploy" / "gcp"

BOOTSTRAP = (GCP / "bootstrap_infra.py").read_text(encoding="utf-8")
DEPLOY_JOBS = (GCP / "deploy_jobs.py").read_text(encoding="utf-8")
DEPLOY_LLM = (GCP / "deploy_llm.py").read_text(encoding="utf-8")
DEPLOY_BRAIN = (GCP / "deploy_brain.py").read_text(encoding="utf-8")


# --- point 4 : le secret doit exister ---------------------------------------


def test_bootstrap_creates_the_llm_api_key_secret():
    import scripts.deploy.gcp.bootstrap_infra as boot

    assert "LLM_API_KEY" in boot.SECRETS, (
        "settings.py exige LLM_API_KEY en production ; sans ce secret il n'y a "
        "rien à monter et tout service en production meurt à l'import"
    )
    assert "BRAIN_API_KEY" in boot.SECRETS, "la vision a toujours besoin du sien"


def test_jobs_mount_the_llm_api_key_secret():
    assert "LLM_API_KEY=LLM_API_KEY:latest" in DEPLOY_JOBS, (
        "les 8 jobs posent DJANGO_ENV=production : sans ce secret monté, "
        "settings.py lève ImproperlyConfigured à django.setup()"
    )


# --- point 5 : l'URL doit être posée sur les consommateurs -------------------


def test_jobs_receive_the_llm_api_url():
    assert "LLM_API_URL" in DEPLOY_JOBS, (
        "les pipelines lisent LLM_API_URL ; absente, ils tombent sur None et "
        "échouent en silence dans un job nocturne"
    )


def test_deploy_llm_refuses_an_empty_url():
    """`deploy_brain.py` porte cette garde depuis toujours. Sans elle, l'étape
    de liaison pose une chaîne vide et le web ne l'apprend qu'au prochain
    démarrage, en `ConfigurationError`."""
    assert "Could not retrieve" in DEPLOY_LLM or "could not retrieve" in DEPLOY_LLM
    assert "sys.exit(1)" in DEPLOY_LLM


def test_deploy_llm_actually_links_the_url_to_the_web_service():
    """Un `print` n'est pas un déploiement. `deploy_brain.py` fait un vrai
    `--update-env-vars` sur animetix-web ; le LLM doit faire pareil, sinon
    LLM_API_URL n'est posée sur AUCUN service."""
    assert "--update-env-vars=BRAIN_API_URL=" in DEPLOY_BRAIN  # référence
    assert (
        "--update-env-vars=LLM_API_URL=" in DEPLOY_LLM
    ), "deploy_llm.py se contente d'imprimer l'URL : rien ne la reçoit"
    assert "services" in DEPLOY_LLM and "update" in DEPLOY_LLM


# --- point 1+2 : l'assertion de tag déménage ici -----------------------------


def test_deploy_llm_probes_that_the_served_tag_is_registered():
    """L'assertion « le tag servi est registré » quitte le canari du brain (qui
    ne sert plus de texte) pour le service qui sert réellement le texte.

    C'est elle qui ferme la panne `qwen3.5:9b` : un tag non baké, Ollama qui
    404 sur chaque génération, et un /health qui dit « online » six semaines.
    """
    assert (
        "LLM_OLLAMA_MODEL" in DEPLOY_LLM
    ), "le tag attendu doit être LU dans local_models.py, pas recopié"
    assert "/health" in DEPLOY_LLM
    assert "models" in DEPLOY_LLM
