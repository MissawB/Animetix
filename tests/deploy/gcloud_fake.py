"""Un faux `gcloud` qui distingue les appels JSON des appels texte.

Depuis que `deploy_brain.py` verifie, AVANT de construire, qu'il ne va pas
couper la generation de texte (`preflight_text_serving`), un mock qui rend la
meme chaine a tous les appels ne suffit plus : l'etape lit un service Cloud Run
en `--format=json` et le parse. Un `stdout` unique la fait echouer sur
`json.loads`, ce qui masquerait la vraie question posee par ces tests.

Le defaut est deliberement l'etat SAIN -- le texte servi par un service
distinct -- pour que les tests de deploiement testent le deploiement. Le cas
casse s'obtient en passant `web_llm_url=brain_url`.
"""

import json
from unittest.mock import MagicMock

BRAIN_URL = "https://animetix-brain-zhwkba45ta-ew.a.run.app"
LLM_URL = "https://animetix-llm-zhwkba45ta-ew.a.run.app"


def service_payload(llm_api_url):
    """La forme que rend `gcloud run services describe --format=json`."""
    return {
        "spec": {
            "template": {
                "spec": {
                    "containers": [
                        {
                            "image": "…/web:latest",
                            "env": [{"name": "LLM_API_URL", "value": llm_api_url}],
                        }
                    ]
                }
            }
        }
    }


def gcloud_responder(*, brain_url=BRAIN_URL, web_llm_url=LLM_URL, text_stdout=None):
    """Un `side_effect` pour `subprocess.run`.

    `text_stdout` remplace la sortie des appels non-JSON quand un test en
    depend (certains asserted sur « Success »).
    """
    plain = brain_url if text_stdout is None else text_stdout

    def run(cmd_args, *args, **kwargs):
        if "--format=json" in " ".join(cmd_args):
            return MagicMock(
                returncode=0,
                stdout=json.dumps(service_payload(web_llm_url)),
                stderr="",
            )
        return MagicMock(returncode=0, stdout=plain, stderr="")

    return run
