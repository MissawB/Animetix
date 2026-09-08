"""Le manifeste peut etre juste et la prod morte quand meme.

Le 2026-09-06, le deploiement web a pousse aux 8 jobs Cloud Run le code ou
`settings.py` rend `LLM_API_KEY` obligatoire en production. Les jobs tournent
sur le tag `web:latest`, donc ils ont recu le nouveau code -- mais rien ne
reapplique leur environnement (`deploy_jobs.py` n'est appele par aucun
workflow). Les 5 jobs planifies sont morts a `django.setup()`, un par un, dans
la nuit : manga-updates 22:00, sync-catalog 00:00, dpo-optimization 01:00,
maintenance-mlops 03:00.

`test_llm_credentials_are_provisioned.py` etait VERT pendant toute la panne :
il lit le source de `deploy_jobs.py`, qui monte bien la cle. Un test de source
ne peut pas voir une configuration qui n'a jamais ete appliquee. Celui-ci
verifie l'etat LIVE, et les fonctions pures qu'il exerce sont celles que
`verify_jobs_env.main()` appelle sur la sortie de `gcloud`.
"""

import pathlib

import pytest

from scripts.deploy.gcp import deploy_jobs, verify_jobs_env

CI = (
    pathlib.Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml"
).read_text(encoding="utf-8")

# L'environnement d'un job sain : ce que `deploy_jobs.py` declare.
HEALTHY = verify_jobs_env.required_env_names()

# Celui des jobs le 2026-09-06 au soir -- la panne reelle, rejouee.
BROKEN_2026_09_06 = HEALTHY - {"LLM_API_KEY", "LLM_API_URL"}


def test_the_2026_09_06_outage_is_reported():
    problems = verify_jobs_env.audit_jobs(
        {"animetix-sync-catalog": BROKEN_2026_09_06}, required=HEALTHY
    )

    assert problems == {"animetix-sync-catalog": ["LLM_API_KEY", "LLM_API_URL"]}, (
        "la panne du 2026-09-06 doit etre rapportee, nommement : c'est le seul "
        "moment ou elle est rattrapable avant la nuit"
    )


def test_a_fully_provisioned_job_is_not_reported():
    problems = verify_jobs_env.audit_jobs(
        {"animetix-sync-catalog": HEALTHY}, required=HEALTHY
    )

    assert problems == {}


def test_an_extra_variable_on_the_job_is_not_a_problem():
    """La prod porte des variables que le manifeste ne connait pas (reglages
    poses a la main). Le contrat est un sur-ensemble, pas une egalite : exiger
    l'egalite ferait echouer chaque deploiement sur du bruit."""
    problems = verify_jobs_env.audit_jobs(
        {"animetix-sync-catalog": HEALTHY | {"POSE_A_LA_MAIN"}}, required=HEALTHY
    )

    assert problems == {}


def test_an_empty_required_set_fails_instead_of_passing():
    """Le mode de defaillance de cette garde, c'est de ne rien exiger.

    Si `required_env_names()` rend un ensemble vide -- constante renommee,
    parsing casse -- alors toute prod devient conforme et la garde annonce
    vert sur des jobs morts. C'est precisement le mensonge qu'elle existe pour
    empecher, donc il doit lever."""
    with pytest.raises(verify_jobs_env.VacuousAuditError):
        verify_jobs_env.audit_jobs({"animetix-sync-catalog": HEALTHY}, required=set())


def test_finding_no_job_at_all_fails_instead_of_passing():
    """`gcloud run jobs list` rendant vide (mauvais projet, mauvaise region,
    droits manquants) ne prouve pas que tout va bien : ca ne prouve rien. Une
    garde qui passe sur zero observation est pire qu'absente."""
    with pytest.raises(verify_jobs_env.VacuousAuditError):
        verify_jobs_env.audit_jobs({}, required=HEALTHY)


def test_required_names_cover_what_settings_demands_in_production():
    """Le lien avec la vraie source d'exigence.

    `settings.py` leve `ImproperlyConfigured` en production sur des variables
    qu'il lit lui-meme. Toute variable ajoutee a cette garde doit etre montee
    sur les jobs, sinon le prochain deploiement web les tue exactement comme
    le 2026-09-06. Ce test l'exige au moment de la PR, hors ligne."""
    demanded = verify_jobs_env.production_required_settings()

    assert demanded, (
        "aucune variable extraite de settings.py : l'extraction est cassee et "
        "ce test ne verifie plus rien"
    )
    assert "LLM_API_KEY" in demanded, "la variable de la panne du 2026-09-06"
    assert demanded <= verify_jobs_env.required_env_names(), (
        f"settings.py exige {sorted(demanded - verify_jobs_env.required_env_names())} "
        "en production, que deploy_jobs.py ne monte pas sur les jobs"
    )


def test_the_prod_deploy_runs_this_guard():
    """Ecrire la garde ne suffit pas -- c'est precisement la lecon.

    `deploy_jobs.py` decrivait la panne mot pour mot dans son propre
    commentaire, et elle est arrivee quand meme : aucun workflow ne l'execute.
    Un fichier qui n'est lance par rien ne protege rien."""
    assert "verify_jobs_env.py" in CI, (
        "deploy-to-prod pousse web:latest, donc le nouveau code, aux 8 jobs ; "
        "sans cette etape rien ne verifie qu'ils ont encore de quoi demarrer"
    )


def test_a_missing_mandatory_setting_is_separated_from_ordinary_drift():
    """Les deux echecs n'ont pas la meme urgence, et les confondre coute cher.

    `LLM_API_KEY` manquante TUE le job a `django.setup()` -- c'est la panne du
    2026-09-06. `NEO4J_URI` manquante est une derive : le job demarre, et n'a
    de probleme que s'il touche au graphe. Annoncer « mourra au demarrage »
    pour les deux, c'est ce qui apprend a ne plus lire le rapport."""
    problems = {
        "animetix-sync-catalog": ["LLM_API_KEY", "NEO4J_URI"],
        "animetix-lora-sensor": ["NEO4J_URI"],
    }

    fatal = verify_jobs_env.fatal_problems(problems, demanded={"LLM_API_KEY"})

    assert fatal == {"animetix-sync-catalog": ["LLM_API_KEY"]}, (
        "seul le job auquel il manque une variable exigee par settings.py "
        "meurt a l'import ; l'autre derive sans mourir"
    )


def test_gcloud_is_resolved_before_being_launched(monkeypatch):
    """Sur Windows `gcloud` est un `.cmd` : `CreateProcess` ne le trouve pas
    sous son nom nu et leve `FileNotFoundError`. `deploy_jobs.py` resout par
    `shutil.which` depuis toujours ; l'oublier ici rendrait la garde
    inutilisable en local, la ou on l'execute avant de deployer."""
    monkeypatch.setattr(
        verify_jobs_env.shutil, "which", lambda _name: r"C:\sdk\bin\gcloud.cmd"
    )

    assert verify_jobs_env.gcloud_command(["run", "jobs", "list"]) == [
        r"C:\sdk\bin\gcloud.cmd",
        "run",
        "jobs",
        "list",
    ]


def test_an_absent_gcloud_is_reported_instead_of_crashing(monkeypatch):
    """Une garde qui se termine sur une trace de pile n'apprend rien a qui
    deploie. `gcloud` absent est un audit impossible, pas une conformite."""
    monkeypatch.setattr(verify_jobs_env.shutil, "which", lambda _name: None)

    def _no_binary(*_args, **_kwargs):
        raise FileNotFoundError(2, "Le fichier specifie est introuvable")

    monkeypatch.setattr(verify_jobs_env.subprocess, "run", _no_binary)

    with pytest.raises(verify_jobs_env.VacuousAuditError, match="gcloud"):
        verify_jobs_env.live_env_by_job("animetix", "europe-west9")


def test_required_names_come_from_deploy_jobs_itself():
    """Recopier la liste ici la ferait deriver de celle qui est appliquee."""
    assert "LLM_API_KEY" in verify_jobs_env.required_env_names()
    assert set(deploy_jobs.job_env_vars("http://brain", "http://llm", "m")) <= (
        verify_jobs_env.required_env_names()
    )
