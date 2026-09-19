"""Mesure de forme : ce que le brain de prod rend sous les invites lues par un
visiteur (compagnon Sensei, synthèse Expert Nexus), avec les gabarits du dépôt
tels qu'ils sont. Le front n'a aucun rendu markdown : gras, titres, puces et
enveloppe JSON s'affichent tels quels.

    python scripts/probe/visitor_prompts_form.py <sortie.jsonl> <étiquette>

`<étiquette>` nomme la variante mesurée (ex. `asis`, `fixed`) ; les questions
déjà présentes dans le JSONL sous cette étiquette ne sont pas reposées.
`SURFACES=companion,synth` restreint. Auth : clé `LLM_API_KEY` (Secret Manager)
et jeton d'identité par emprunt du compte de service (Cloud Run authentifié).

Mesure du 2026-09-19 (fine-tune servi, aucun plafond de jetons) :

| surface   | variante | n | car. | phrases | gras | puces | enveloppe JSON |
|-----------|----------|---|------|---------|------|-------|----------------|
| companion | asis     | 5 | 1657 | 25,2    | 5/5  | 2/5   | 0/5            |
| companion | fixed    | 5 |  534 |  4,0    | 0/5  | 0/5   | 0/5            |
| synth     | asis     | 5 |  283 |  2,0    | 0/5  | 0/5   | **5/5**        |
| synth     | fixed    | 5 |  267 |  3,2    | 0/5  | 0/5   | 0/5            |
"""

import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, "backend")
from core.domain.services.prompt_manager import PromptManager  # noqa: E402

SA = "836616987676-compute@developer.gserviceaccount.com"
URL = "https://animetix-brain-zhwkba45ta-ew.a.run.app"
OUT = sys.argv[1]
VARIANT = sys.argv[2] if len(sys.argv) > 2 else "asis"

key = subprocess.run(
    ["gcloud", "secrets", "versions", "access", "latest", "--secret=LLM_API_KEY"],
    capture_output=True,
    text=True,
    shell=True,
).stdout.strip()
tok = (
    subprocess.run(
        [
            "gcloud",
            "auth",
            "print-identity-token",
            f"--impersonate-service-account={SA}",
            f"--audiences={URL}",
        ],
        capture_output=True,
        text=True,
        shell=True,
    )
    .stdout.strip()
    .splitlines()[-1]
    .strip()
)
assert key and tok, "cle ou jeton absent"

pm = PromptManager("backend/core/domain/services/prompts")

COMPANION_Q = [
    "Je n'arrive pas à finir Monster, c'est trop lent. Je lâche ?",
    "C'est quoi la différence entre un seinen et un shonen ?",
    "Recommande-moi un anime pour me remonter le moral.",
    "Qui est le meilleur personnage de Fullmetal Alchemist selon toi ?",
    "J'ai peur de commencer One Piece, c'est trop long.",
]
SYNTH = [
    (
        "Qui a réalisé Perfect Blue ?",
        "- Perfect Blue: film de 1997 réalisé par Satoshi Kon, studio Madhouse, adapté du roman de Yoshikazu Takeuchi.",
    ),
    (
        "En quelle année sort Cowboy Bebop et qui compose la musique ?",
        "- Cowboy Bebop: série de 1998, studio Sunrise, réalisée par Shinichiro Watanabe, musique de Yoko Kanno.",
    ),
    (
        "Quel studio a produit Made in Abyss ?",
        "- Made in Abyss: série de 2017, studio Kinema Citrus, d'après le manga d'Akihito Tsukushi.",
    ),
    (
        "Qui est l'auteur de Berserk et quand la publication a-t-elle commencé ?",
        "- Berserk: manga de Kentaro Miura, publié depuis 1989 dans Young Animal (Hakusensha).",
    ),
    (
        "Combien d'épisodes compte Steins;Gate ?",
        "- Steins;Gate: série de 2011, 24 épisodes, studio White Fox, d'après le visual novel de 5pb./Nitroplus.",
    ),
]


def call(prompt, system):
    body = json.dumps({"prompt": prompt, "system_prompt": system}).encode()
    req = urllib.request.Request(
        f"{URL}/generate",
        data=body,
        headers={
            "Content-Type": "application/json",
            "X-API-Key": key,
            "Authorization": f"Bearer {tok}",
        },
    )
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=600) as r:
        d = json.loads(r.read().decode())
    return d.get("text") or d.get("response") or json.dumps(d)[:400], time.time() - t0


def metrics(text):
    return {
        "chars": len(text),
        "sentences": len(
            [s for s in re.split(r"[.!?…]+\s", text.strip()) if s.strip()]
        ),
        "bold": text.count("**") // 2,
        "headers": len(re.findall(r"^\s*#{1,6}\s", text, re.M)),
        "bullets": len(re.findall(r"^\s*(?:[-*•]|\d+[.)])\s", text, re.M)),
        "json_envelope": bool(re.search(r'^\s*\{\s*"answer"', text))
        or text.strip().startswith("```"),
    }


rows = []
done = set()
if os.path.exists(OUT):
    for line in io.open(OUT, encoding="utf-8"):
        r = json.loads(line)
        rows.append(r)
        done.add((r["surface"], r["variant"], r["q"]))

variants = [VARIANT]
SURFACES = os.environ.get("SURFACES", "companion,synth").split(",")


def run(surface, q, variant, prompt, system):
    if (surface, variant, q) in done:
        return
    text, dt = call(prompt, system)
    r = {
        "surface": surface,
        "variant": variant,
        "q": q,
        "dt": round(dt, 1),
        "text": text,
        **metrics(text),
    }
    rows.append(r)
    with io.open(OUT, "a", encoding="utf-8") as f:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(
        f"{surface:9} {variant:4} {dt:5.1f}s {r['chars']:5d} car. bold={r['bold']} "
        f"h={r['headers']} li={r['bullets']} json={r['json_envelope']} | {text[:90]!r}",
        flush=True,
    )


for q in (COMPANION_Q if "companion" in SURFACES else []):
    for v in variants:
        p, s = pm.get_prompt(
            "sensei_personality",
            user_msg=q,
            context="(aucun)",
            history="(vide)",
            memories="(aucun)",
        )
        run("companion", q, v, p, s)

for q, ctx in (SYNTH if "synth" in SURFACES else []):
    for v in variants:
        p, s = pm.get_prompt(
            "synthesizer_final",
            query=q,
            context=ctx,
            feedback=None,
            language="Français",
        )
        run("synth", q, v, p, s)

print(
    "\n| surface | variante | n | car. moy. | phrases | gras | titres | puces | enveloppe JSON |"
)
print("|---|---|---|---|---|---|---|---|---|")
for surface in ("companion", "synth"):
    for v in sorted({r["variant"] for r in rows}):
        rs = [r for r in rows if r["surface"] == surface and r["variant"] == v]
        if not rs:
            continue
        n = len(rs)
        print(
            f"| {surface} | {v} | {n} | {sum(r['chars'] for r in rs)/n:.0f} | "
            f"{sum(r['sentences'] for r in rs)/n:.1f} | {sum(1 for r in rs if r['bold'])}/{n} | "
            f"{sum(1 for r in rs if r['headers'])}/{n} | {sum(1 for r in rs if r['bullets'])}/{n} | "
            f"{sum(1 for r in rs if r['json_envelope'])}/{n} |"
        )
