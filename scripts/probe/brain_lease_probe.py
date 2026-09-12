"""Sonde du brain sous bail VRAM, sur un vrai L4.

Frappe les routes FastAPI du brain (pas le web Django) dans un ordre choisi
pour faire jouer le bail : le 27B résident, un petit à côté, un VLM qui
force le 27B dehors, un appel texte qui le rappelle, puis les gros
(VLM vidéo 7B, FLUX nf4, SDXL-Turbo). Chaque ligne mesure HTTP, latence et
le champ que le handler rend. Le journal du bail n'est pas exposé par le
brain : la sonde le lit dans Cloud Logging (`gpu_budget:` lignes de log) si
`--service` est donné, et l'écrit dans le rapport.

Usage (le service est fermé : jeton d'identité + clé API) :

    python -m scripts.probe.brain_lease_probe \
        --base https://<service>.run.app --service animetix-brain-lease-eval \
        --report docs/analysis/2026-09-12-brain-l4-lease.md

La clé vient de `BRAIN_API_KEY` (env) ou de Secret Manager ; le jeton de
`gcloud auth print-identity-token`. Pièces jointes : celles de
`labs_fixtures` (planche dessinée, voix synthétique, clip de 8 images) --
elles exercent la chaîne, pas la qualité.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import requests

from scripts.probe.labs_fixtures import manga_page_png, tiny_mp4, voice_like_wav

TIMEOUT_S = 1800


@dataclass
class Step:
    name: str
    route: str
    payload: Callable[[], dict[str, Any]]
    field_read: str
    capability: str  # clés du bail attendues, pour la lecture du journal


@dataclass
class Result:
    name: str
    route: str
    capability: str
    status: int | None
    latency_s: float
    verdict: str
    detail: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def steps() -> list[Step]:
    page = manga_page_png()
    wav = voice_like_wav(3.0)
    mp4 = tiny_mp4()
    if mp4 is None:
        raise SystemExit("imageio indisponible : pas de clip mp4 pour la sonde")
    gen = lambda: {  # noqa: E731
        "prompt": "Cite trois animes de mecha et une phrase sur chacun.",
        "system_prompt": "Tu es un expert en anime. Réponds en français, brièvement.",
    }
    return [
        # 1. Résident : le 27B répond (chargé au démarrage par la CMD de l'image).
        Step("generate-1", "/generate", gen, "text", "llm"),
        # 2. Un petit à côté du 27B : aucune éviction attendue.
        Step(
            "depth",
            "/vision/depth",
            lambda: {"image": _b64(page)},
            "depth_b64",
            "depth",
        ),
        # 3. Le VLM image (SmolVLM + OwlV2 = 5 700) : 17 700 + 5 700 > 22 000,
        #    le 27B doit sortir.
        Step(
            "describe-image",
            "/vision/describe",
            lambda: {"image": _b64(page), "prompt": "Décris cette planche."},
            "description",
            "vlm",
        ),
        # 4. Retour du 27B : c'est la latence de rappel qu'on veut lire.
        Step("generate-2", "/generate", gen, "text", "llm"),
        # 5. XTTS, petit.
        Step(
            "clone-voice",
            "/audio/clone-voice",
            lambda: {
                "text": "Bonjour, ceci est un test.",
                "reference_audio": _b64(wav),
                "language": "fr",
            },
            "audio_b64",
            "xtts",
        ),
        # 6. Le VLM vidéo 7B (16 000) : premier gros, premier téléchargement.
        Step(
            "describe-video",
            "/video/describe",
            lambda: {"video": _b64(mp4), "prompt": "Que se passe-t-il ?"},
            "description",
            "video_vlm",
        ),
        # 7. Manga : OCR -> LLM -> FLUX nf4 (téléchargement + quantification).
        Step(
            "manga-translate",
            "/vision/manga/translate",
            lambda: {"image": _b64(page), "target_lang": "fr"},
            "image_url_or_b64",
            "ocr+llm+flux",
        ),
        # 8. FLUX seul, déjà chargé si 7 a réussi.
        Step(
            "transform-image",
            "/vision/transform/anime",
            lambda: {
                "image": _b64(page),
                "studio_style": "ghibli",
                "prompt": "anime style",
            },
            "image_url_or_b64",
            "flux",
        ),
        # 9. FateZero : SDXL-Turbo + attention inter-images, 8 images.
        Step(
            "transform-video",
            "/video/transform/anime",
            lambda: {
                "video": _b64(mp4),
                "studio_style": "ghibli",
                "prompt": "anime style",
            },
            "video_url_or_b64",
            "sdxl_turbo",
        ),
        # 10. Soundscape : AudioLDM (petit).
        Step(
            "soundscape",
            "/audio/generate/soundscape",
            lambda: {
                "video_metadata": {
                    "actions": ["pluie sur une forêt", "vent"],
                    "duration": 5,
                },
                "prompt": "ambiance calme",
            },
            "audio_url_or_b64",
            "audioldm",
        ),
        # 11. S2S : STT -> LLM -> XTTS (le 27B doit revenir une seconde fois).
        Step(
            "speech-to-speech",
            "/audio/speech-to-speech",
            lambda: {"audio": _b64(wav), "system_prompt": "Réponds en une phrase."},
            "audio_b64",
            "stt+llm+xtts",
        ),
        # 12. Dernier appel texte : état final du résident.
        Step("generate-3", "/generate", gen, "text", "llm"),
    ]


def _gcloud(*args: str) -> str:
    return subprocess.run(
        ["gcloud", *args], capture_output=True, text=True, shell=(os.name == "nt")
    ).stdout.strip()


def identity_token(audience: str, impersonate: str | None) -> str | None:
    """Jeton d'identité pour Cloud Run.

    Un jeton de compte UTILISATEUR (`gcloud auth print-identity-token`) porte
    l'audience du client OAuth de gcloud ; les clients récents
    (`681255809395-…`) sont refusés par Cloud Run en 401 (mesuré le
    2026-09-12). Le chemin sûr est l'emprunt d'identité du compte de service
    invocateur, avec l'audience du service -- il demande
    `roles/iam.serviceAccountTokenCreator` sur ce compte.
    """
    if impersonate:
        return (
            _gcloud(
                "auth",
                "print-identity-token",
                f"--impersonate-service-account={impersonate}",
                f"--audiences={audience}",
            )
            or None
        )
    return _gcloud("auth", "print-identity-token") or None


def _headers(api_key: str, token: str | None) -> dict[str, str]:
    h = {"X-API-Key": api_key, "Content-Type": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def run_step(base: str, step: Step, headers: dict[str, str]) -> Result:
    t0 = time.monotonic()
    try:
        r = requests.post(
            base + step.route, json=step.payload(), headers=headers, timeout=TIMEOUT_S
        )
    except requests.RequestException as exc:
        return Result(
            step.name,
            step.route,
            step.capability,
            None,
            time.monotonic() - t0,
            "BROKEN",
            f"transport : {exc}",
        )
    dt = time.monotonic() - t0
    try:
        body = r.json()
    except ValueError:
        body = {"_raw": r.text[:300]}
    if r.status_code == 200:
        value = body.get(step.field_read) if isinstance(body, dict) else None
        if value in (None, "", [], {}):
            return Result(
                step.name,
                step.route,
                step.capability,
                200,
                dt,
                "BROKEN",
                f"200 sans le champ `{step.field_read}`",
                {"keys": list(body)[:8] if isinstance(body, dict) else []},
            )
        size = len(value) if isinstance(value, (str, list)) else 1
        return Result(
            step.name,
            step.route,
            step.capability,
            200,
            dt,
            "OK",
            f"{step.field_read} : {size} car./élts",
        )
    detail = body.get("detail") if isinstance(body, dict) else body
    if r.status_code == 503:
        return Result(
            step.name,
            step.route,
            step.capability,
            503,
            dt,
            "UNAVAILABLE",
            json.dumps(detail, ensure_ascii=False)[:300],
        )
    return Result(
        step.name,
        step.route,
        step.capability,
        r.status_code,
        dt,
        "BROKEN",
        json.dumps(detail, ensure_ascii=False)[:300],
    )


def health(base: str, headers: dict[str, str]) -> dict[str, Any]:
    try:
        r = requests.get(base + "/health", headers=headers, timeout=600)
        return {
            "status": r.status_code,
            "body": (
                r.json()
                if r.headers.get("content-type", "").startswith("application/json")
                else r.text[:300]
            ),
        }
    except Exception as exc:  # pragma: no cover - réseau
        return {"status": None, "body": str(exc)}


def read_journal_from_service(
    base: str, headers: dict[str, str]
) -> list[dict[str, Any]]:
    """`GET /gpu-budget` du brain : le journal complet du bail (résidents,
    load/evict/unload avec `free_mb`), là où Cloud Logging n'a que les refus."""
    try:
        r = requests.get(base + "/gpu-budget", headers=headers, timeout=120)
        if r.status_code != 200:
            return [{"error": f"HTTP {r.status_code}"}]
        body = r.json()
    except Exception as exc:  # pragma: no cover - réseau
        return [{"error": str(exc)}]
    rows = [
        {
            "t": datetime.utcfromtimestamp(e.get("t", 0)).strftime("%H:%M:%S"),
            "line": " ".join(f"{k}={v}" for k, v in e.items() if k != "t"),
        }
        for e in body.get("journal", [])
    ]
    rows.append(
        {
            "t": "",
            "line": "résidents à la fin : " + ", ".join(body.get("residents", [])),
        }
    )
    return rows


def read_journal(service: str, region: str, since: datetime) -> list[dict[str, Any]]:
    """Lignes `gpu_budget:` du service dans Cloud Logging, du plus ancien au plus récent."""
    flt = (
        f'resource.type="cloud_run_revision" AND resource.labels.service_name="{service}" '
        f'AND resource.labels.location="{region}" AND textPayload:"gpu_budget:" '
        f'AND timestamp>="{since.strftime("%Y-%m-%dT%H:%M:%SZ")}"'
    )
    out = subprocess.run(
        [
            "gcloud",
            "logging",
            "read",
            flt,
            "--limit",
            "1000",
            "--format",
            "json",
            "--order",
            "asc",
        ],
        capture_output=True,
        text=True,
        shell=(os.name == "nt"),
    )
    if out.returncode != 0:
        return [{"error": out.stderr[-500:]}]
    rows = []
    for e in json.loads(out.stdout or "[]"):
        text = e.get("textPayload", "")
        i = text.find("gpu_budget:")
        rows.append({"t": e.get("timestamp", "")[11:19], "line": text[i:].strip()})
    return rows


def write_report(
    path: Path,
    base: str,
    results: list[Result],
    h0: dict,
    h1: dict,
    journal: list[dict],
    env: dict,
) -> None:
    lines = [
        f"# Brain sous bail VRAM sur le L4 — mesure du {datetime.now():%Y-%m-%d %H:%M}",
        "",
        f"_Service : `{base}`. `OK` = 200 et le champ que le handler rend est non vide ; `UNAVAILABLE` = 503 (bail refusé ou moteur) ; `BROKEN` = autre. Latences : premier appel = téléchargement + chargement inclus._",
        "",
        "## Environnement",
        "",
        *[f"- `{k}` : {v}" for k, v in env.items()],
        "",
        f"## /health avant : {h0['status']}",
        "",
        "```json",
        json.dumps(h0["body"], ensure_ascii=False, indent=1)[:1500],
        "```",
        "",
        "## Résultats",
        "",
        "| # | étape | route | bail | verdict | HTTP | latence (s) | détail |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for i, r in enumerate(results, 1):
        lines.append(
            f"| {i} | {r.name} | `{r.route}` | {r.capability} | {r.verdict} | {r.status or '-'} | {r.latency_s:.1f} | {r.detail} |"
        )
    lines += [
        "",
        f"## /health après : {h1['status']}",
        "",
        "```json",
        json.dumps(h1["body"], ensure_ascii=False, indent=1)[:1500],
        "```",
        "",
        "## Journal du bail (Cloud Logging)",
        "",
    ]
    if not journal:
        lines.append(
            "_Aucune ligne `gpu_budget:` lue (pas de `--service`, ou logs pas encore indexés)._"
        )
    else:
        lines += ["| heure (UTC) | ligne |", "|---|---|"]
        lines += [
            f"| {j.get('t', '')} | `{j.get('line', j.get('error', ''))}` |"
            for j in journal
        ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Sonde du brain sous bail, sur le L4")
    p.add_argument(
        "--base", required=True, help="URL du service brain (sans barre finale)"
    )
    p.add_argument(
        "--service",
        default=None,
        help="Nom du service Cloud Run, pour lire le journal du bail dans les logs",
    )
    p.add_argument("--region", default="europe-west1")
    p.add_argument(
        "--only",
        action="append",
        default=[],
        help="Ne lancer que ces étapes (répétable)",
    )
    p.add_argument(
        "--no-token", action="store_true", help="Ne pas joindre de jeton d'identité"
    )
    p.add_argument(
        "--impersonate",
        default="836616987676-compute@developer.gserviceaccount.com",
        help="Compte de service à emprunter pour le jeton (vide : jeton utilisateur)",
    )
    p.add_argument(
        "--report", default=f"docs/analysis/{datetime.now():%Y-%m-%d}-brain-l4-lease.md"
    )
    args = p.parse_args(argv)

    api_key = os.environ.get("BRAIN_API_KEY")
    if not api_key:
        api_key = subprocess.run(
            [
                "gcloud",
                "secrets",
                "versions",
                "access",
                "latest",
                "--secret=BRAIN_API_KEY",
            ],
            capture_output=True,
            text=True,
            shell=(os.name == "nt"),
        ).stdout.strip()
    if not api_key:
        print("BRAIN_API_KEY introuvable (env ou Secret Manager)", file=sys.stderr)
        return 2
    base = args.base.rstrip("/")
    token = None
    if not args.no_token:
        token = identity_token(base, args.impersonate or None)
        if token is None:
            print("jeton d'identité introuvable (gcloud auth ?)", file=sys.stderr)
            return 2
    headers = _headers(api_key, token)
    since = datetime.utcnow()

    h0 = health(base, headers)
    print(f"/health avant : {h0['status']}")
    results: list[Result] = []
    for step in steps():
        if args.only and step.name not in args.only:
            continue
        print(f"→ {step.name:18} {step.route:30}", end="", flush=True)
        res = run_step(base, step, headers)
        results.append(res)
        print(
            f" {res.verdict:12} {res.status or '-':>4} {res.latency_s:8.1f}s  {res.detail[:90]}"
        )
        if token and step.name in ("manga-translate", "transform-video"):
            # les jetons d'identité expirent en 1 h ; les gros téléchargements peuvent y toucher
            token = identity_token(base, args.impersonate or None) or token
            headers = _headers(api_key, token)
    h1 = health(base, headers)
    print(f"/health après : {h1['status']}")
    journal = read_journal_from_service(base, headers)
    if args.service:
        journal += [{"t": "", "line": "--- Cloud Logging (refus, WARNING) ---"}]
        journal += read_journal(args.service, args.region, since)
    env = {
        "service": args.service or "-",
        "region": args.region,
        "étapes": len(results),
        "commit": subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
        ).stdout.strip(),
    }
    write_report(Path(args.report), base, results, h0, h1, journal, env)
    print(f"rapport écrit : {args.report}")
    return 0 if all(r.verdict != "BROKEN" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
