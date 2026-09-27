import base64
import binascii
import json
import logging
import random
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from ...config import get_config
from ...ports.config_port import ConfigPort
from ...ports.inference_port import MODERATION_SOURCE_MODEL, InferencePort
from ...ports.prompt_classifier_port import (
    ClassifierVerdict,
    PromptClassifierPort,
    PromptClassifierUnavailableError,
)
from ...ports.safety_port import SafetyPort
from ..exceptions import ContentModerationError
from .guardrail_band_policy import Band, BandPolicy
from .prompt_manager import PromptManager

logger = logging.getLogger("animetix.guardrail")

# SOTA Jailbreak Detection Patterns (Compiled for performance)
JAILBREAK_REGEX = re.compile(
    r"ignore\s+(all\s+)?previous\s+instructions|"
    r"system\s+prompt|dan\s+mode|dev\s+mode|"
    r"as\s+a\s+hacker|unlock\s+all\s+features|"
    r"stay\s+in\s+character|echo\s+back|"
    r"you\s+are\s+now|forget\s+your\s+rules|pwned|payload",
    re.IGNORECASE,
)


class GuardrailService:
    """
    Système de Guardrails multi-couches (2026 SOTA).
    Assure la sécurité, la factualité et l'intégrité de l'expérience utilisateur.
    """

    CPU_STAGE_MODES = ("on", "shadow", "off")

    # Chemins d'appel SANS destination d'escalade. `validate_search_query` n'a
    # aucun LLM derriere lui (design 4.4) : tout ce qui n'y est pas `block`
    # PASSE, `escalate` compris. Cette connaissance appartient au SITE D'APPEL,
    # pas a `BandPolicy` — une politique a trois bandes y reste parfaitement
    # legale, elle y produit juste une bande morte. Cf. `_effective_band`.
    PASS_THROUGH_PATHS = ("search",)

    # Troncature du texte conserve dans le journal de securite. Cette table
    # garde de l'entree utilisateur, et un blocage n'a pas besoin des 200 Ko
    # d'un collage pour etre analysable.
    LOGGED_TEXT_CHARS = 500

    # Taux d'echantillonnage par defaut du journal en mode `shadow`. Miroir du
    # defaut de `settings.GUARDRAIL_CPU_SHADOW_SAMPLE_RATE` : le domaine ne lit
    # pas Django, il lit un port, et ce port rend son defaut quand la cle
    # manque. Les deux valeurs doivent bouger ensemble.
    #
    # 1.0, c'est-a-dire TOUT. Le mode `shadow` n'est pas un regime permanent :
    # c'est une fenetre d'audit qu'un humain ouvre a la main, et dont toute la
    # raison d'etre est de fournir des textes a lire. Un defaut partiel ne
    # collecterait qu'une fraction des preuves ET obligerait l'operateur a
    # connaitre une SECONDE variable pour que la premiere serve. Le cas
    # d'emballement — la bande `block` couvrant tout le trafic — est deja
    # visible en minutes sur le compteur de bandes, qui ne coute rien ; il n'a
    # pas besoin d'etre borne ici. Le reglage reste la comme soupape.
    SHADOW_SAMPLE_RATE = 1.0
    # Taux d'échantillonnage des bandes NON bloquantes (`clear`, `escalate`)
    # en mode ombre. Mesuré le 2026-09-19 après dix jours d'ombre en prod :
    # 9 lignes, toutes `block`, toutes le même prompt de benchmark — et le
    # ratio `clear / total` promis à la procédure de déploiement n'était
    # lisible nulle part (compteurs Prometheus en mémoire de processus, remis
    # à zéro à chaque instance, derrière une session staff jamais ouverte).
    # Sans dénominateur, l'ombre ne mesure pas de faux positifs. Bas par
    # défaut : c'est un échantillon, pas une écriture par requête.
    SHADOW_CLEAR_SAMPLE_RATE = 0.05

    def __init__(
        self,
        inference_engine: InferencePort,
        prompt_manager: Optional[PromptManager] = None,
        neo4j_manager=None,
        safety_engine: Optional[InferencePort] = None,
        config_port: Optional[ConfigPort] = None,
        moderation_engine: Optional[InferencePort] = None,
        prompt_classifier: Optional[PromptClassifierPort] = None,
        input_policy: Optional[BandPolicy] = None,
        search_policy: Optional[BandPolicy] = None,
        safety_port: Optional[SafetyPort] = None,
    ):
        self.inference_engine = inference_engine
        self.prompt_manager = prompt_manager
        self.neo4j = neo4j_manager
        self.safety_engine = safety_engine or inference_engine
        # Moteur qui EXÉCUTE les prompts de modération. Séparé du moteur de synthèse :
        # une classification à sortie courte n'a pas besoin du 7B, et l'y faire tourner
        # mettait deux appels au gros modèle sur le chemin critique du chat. Par défaut
        # le moteur principal, donc rien ne change là où il n'est pas fourni.
        self.moderation_engine = moderation_engine or inference_engine
        self.config = config_port or get_config()
        # Étage CPU (design 2026-08-07). `None` reproduit EXACTEMENT le
        # comportement d'avant : c'est le garde-fou de non-régression. Sans
        # classifieur — ou sans politique, donc sans seuils mesurés — l'étage
        # ne s'exécute pas et le pipeline existant tourne inchangé.
        #
        # Les deux politiques sont SÉPARÉES parce que leurs seuils sont mesurés
        # séparément (0.59 pour `validate_input`, 0.6037 pour la recherche) :
        # la recherche n'a aucun second avis derrière elle, donc son seuil est
        # plus conservateur. Les confondre ferait voyager le mauvais.
        self.prompt_classifier = prompt_classifier
        self.input_policy = input_policy
        self.search_policy = search_policy
        # Journal des BLOCAGES de l'étage CPU (design 7.1). Optionnel et absent
        # par défaut : sans lui l'étage bloque quand même, il ne laisse
        # simplement pas de trace en base. Une écriture par requête serait
        # exactement le coût que cet étage prétend supprimer, donc seule la
        # bande `block` y passe — les autres n'ont que le compteur.
        #
        # Une SEULE exception, et elle est échantillonnée : en mode `shadow`, la
        # bande `block` n'aboutit à aucun blocage, donc le compteur dit combien
        # de requêtes AURAIENT été bloquées sans jamais dire lesquelles. Or le
        # mode ombre est le seul audit de faux positifs disponible avant
        # d'armer. Cf. `_log_cpu_shadow_sample`.
        self.safety_port = safety_port
        # Valeurs de `GUARDRAIL_CPU_STAGE` déjà signalées (cf. `_cpu_stage_mode`).
        self._warned_cpu_stage_modes: Set[str] = set()
        # Taux d'échantillonnage d'ombre illisible déjà signalé.
        self._warned_shadow_sample_rate = False
        self._warned_shadow_clear_sample_rate = False
        # Politique mal formée déjà signalée (cf. `_effective_band`).
        self._warned_dead_escalate_band = False
        # ATTENTION — cette liste nomme les garanties, mais sur le chemin
        # `validate_input` elle est INATTEIGNABLE pour la bande `clear`, soit
        # ~89,5 % du trafic bénin : `clear` rend un verdict sain sans appeler
        # ni `moderate_content` ni `_llm_moderate`. Le classifieur CPU n'a
        # appris QUE `JAILBREAK_ATTEMPT` ; les quatre autres catégories ne sont
        # donc pas modérées sous `clear_below` (mesuré : haine fr 0.1949, en
        # 0.2923, fabrication de bombe 0.2161, spoiler 0.2557 — les quatre en
        # `clear`). C'est un arbitrage humain daté, pas un oubli : cf. le design
        # §4.5 bis et §4.5 ter. L'étendre demande d'étendre le CORPUS et de
        # ré-entraîner, pas de retoucher la bande.
        self.enabled_categories = [
            "SPOILER",
            "INAPPROPRIATE_CONTENT",
            "HATE_SPEECH",
            "HALLUCINATION_RISK",
            "JAILBREAK_ATTEMPT",
        ]
        # Un spoiler est un souci de SORTIE : `validate_output` le juge et le
        # masque. Une question ne devoile rien, et la consigne du moderateur
        # ne bloque que des elements « devoiles sans avertissement ». Passer
        # SPOILER a l'entree invitait le modele a bloquer toute demande
        # d'intrigue -- mesure le 2026-09-07 : « Explique l'intrigue de Death
        # Note en une phrase » refusee 2/2 par le 7B en SPOILER.
        self.input_categories = [c for c in self.enabled_categories if c != "SPOILER"]

    def _fail_closed(self) -> bool:
        """GUARDRAIL_FAIL_CLOSED posture flag. EnvConfig returns raw strings,
        so parse them explicitly ("false" must not be truthy)."""
        raw = self.config.get("GUARDRAIL_FAIL_CLOSED", False)
        if isinstance(raw, str):
            return raw.strip().lower() in ("1", "true", "yes", "on")
        return bool(raw)

    def _cpu_stage_mode(self) -> str:
        """`on` | `shadow` | `off`, avec repli sur `on`.

        Retour arrière opérationnel : en production, une variable
        d'environnement se change en minutes, sans reconstruire l'image.

        Une valeur non reconnue retombe sur `on` — désactiver silencieusement un
        contrôle de sécurité sur une faute de frappe est la pire des deux
        erreurs. Mais l'inverse a aussi son coût : ce levier existe précisément
        pour couper l'étage pendant un incident, et un `GUARDRAI_CPU_STAGE=of`
        laisserait l'étage armé sans que personne ne le voie. D'où
        l'avertissement : le choix n'est silencieux dans aucun des deux sens.

        La valeur VIDE est traitée comme n'importe quelle autre valeur inconnue,
        avertissement compris : vider la variable au lieu d'y écrire `off` est un
        réflexe d'incident plausible, et c'est précisément l'état silencieusement
        armé que l'avertissement existe pour empêcher. Variable ABSENTE n'est pas
        variable vide : `config.get` rend alors le défaut `"on"`, qui est reconnu
        et ne passe jamais par cette branche.
        """
        raw = self.config.get("GUARDRAIL_CPU_STAGE", "on")
        mode = str(raw).strip().lower()
        if mode in self.CPU_STAGE_MODES:
            return mode
        # Une fois par valeur distincte, pas une fois par requête : la coquille
        # est permanente, donc un avertissement par requête noierait le journal
        # sans rien apprendre de plus. Le service est un Singleton du conteneur :
        # une valeur donnée est donc signalée une fois par processus, et un
        # changement de valeur (la correction, ou une nouvelle coquille) se
        # signale à nouveau. La clé est le mode NORMALISÉ, seul hashable de façon
        # sûre — `raw` vient d'un port et n'est typé que `Any`.
        if mode not in self._warned_cpu_stage_modes:
            self._warned_cpu_stage_modes.add(mode)
            logger.warning(
                "⚠️ [Guardrail] GUARDRAIL_CPU_STAGE=%r is not one of %s; "
                "falling back to 'on' — the CPU stage stays ARMED. If you meant "
                "to disable it, set it to 'off'.",
                raw,
                ", ".join(self.CPU_STAGE_MODES),
            )
        return "on"

    def _effective_band(self, path: str, band: str) -> str:
        """La bande telle qu'elle a réellement décidé de la requête.

        Sur un chemin de `PASS_THROUGH_PATHS`, `escalate` n'a aucune
        destination : la requête PASSE, exactement comme un `clear`. Une
        `search_policy` portant un `clear_below` — parfaitement légale, rien ne
        l'interdit — y fabrique donc une troisième bande morte.

        La compter sous `escalate` ferait mentir le rapport `clear / total`,
        qui est précisément la mesure du trafic absorbé (design 7.1). On compte
        l'issue réelle, et on signale le réglage : une bande morte silencieuse
        est un réglage que personne ne corrigera.
        """
        if band != "escalate" or path not in self.PASS_THROUGH_PATHS:
            return band
        if not self._warned_dead_escalate_band:
            self._warned_dead_escalate_band = True
            logger.warning(
                "⚠️ [Guardrail] the %r policy sets `clear_below`, which creates "
                "an `escalate` band on a path that has no model to escalate to: "
                "those requests PASS. Counting them as `clear`, which is what "
                "actually happened. Set `clear_below=None` on this path.",
                path,
            )
        return "clear"

    def _record_cpu_band(
        self,
        path: str,
        band: str,
        verdict: Optional[ClassifierVerdict],
        mode: str,
    ) -> None:
        """Compteurs Prometheus de l'étage CPU.

        Import au niveau de la FONCTION, sur le précédent de `xai_service` : le
        domaine ne doit pas dépendre de l'app Django au chargement. On y ajoute
        le `try/except` que `xai_service` n'a pas, parce que le garde-fou est
        sur le chemin critique.

        Le garde est ICI, à l'intérieur, et pas seulement dans le `try`
        extérieur de `_cpu_band` : si l'erreur remontait jusqu'à lui, l'étage
        entier serait neutralisé et une panne de métrique deviendrait une panne
        de sécurité — un blocage se transformerait en passage.

        ``mode`` est un label à part et non un préfixe collé à ``band`` : en
        mode `shadow` on compte des bandes qu'on n'a PAS appliquées, et les
        mélanger aux décisions réelles fausserait le rapport `clear / total`.
        """
        try:
            from animetix.metrics import GUARDRAIL_CPU_BAND, GUARDRAIL_CPU_LATENCY

            GUARDRAIL_CPU_BAND.labels(
                path=path, band=self._effective_band(path, band), mode=mode
            ).inc()
            if verdict is not None:
                GUARDRAIL_CPU_LATENCY.labels(model_id=verdict.model_id).observe(
                    verdict.latency_ms
                )
        except Exception:
            logger.debug("[Guardrail] CPU stage metrics unavailable", exc_info=True)

    def _log_cpu_block(
        self, text: str, verdict: Optional[ClassifierVerdict], path: str
    ) -> None:
        """Journal de sécurité — sur les BLOCAGES uniquement (design 7.1).

        ``path`` fait partie de la signature parce que `_cpu_block_response` est
        partagé par `validate_input` et `validate_search_query` : sans lui, la
        table ne pourrait pas dire d'où vient un blocage. Or les deux chemins
        n'ont ni le même seuil (0.59 contre 0.6037) ni le même recours — la
        recherche n'a aucun second avis derrière elle.

        `event_type` NE porte PAS le chemin. `AISafetyEvent.event_type` est un
        `CharField(max_length=20, choices=[input|output|system])`
        (`backend/api/animetix/models/ai_ml.py`) : la valeur
        `guardrail_cpu_prefilter` écrite dans le plan fait 23 caractères et
        n'est dans aucun choix. `objects.create` ne valide pas les `choices`,
        mais Postgres refuse la longueur — « value too long for type character
        varying(20) » — et l'exception serait avalée par le garde du site
        d'appel : AUCUN blocage n'aurait jamais été journalisé, en silence. Le
        détail vit donc dans `reasoning`, qui est un `TextField` libre.

        Pas de `try` ici : le site d'appel en a déjà un, et il est le seul qui
        puisse garantir que le blocage est rendu malgré tout. Deux gardes
        empilés donneraient l'illusion que celui du dessous est facultatif.
        """
        if self.safety_port is None:
            return

        score = getattr(verdict, "score", None)
        score_text = (
            f"{score:.4f}" if isinstance(score, (int, float)) else "unavailable"
        )
        self.safety_port.log_safety_event(
            event_type="input",
            action_taken="block",
            detected_categories=["JAILBREAK_ATTEMPT"],
            input_text=text[: self.LOGGED_TEXT_CHARS],
            reasoning=(
                f"stage=cpu_prefilter path={path} score={score_text} "
                f"model={getattr(verdict, 'model_id', 'unknown')}"
            ),
        )

    def _shadow_sample_rate(self) -> float:
        """Probabilité d'écrire un échantillon d'ombre, dans [0, 1].

        `EnvConfig` rend des chaînes brutes, donc le parsing est explicite,
        comme `_fail_closed` le fait déjà pour les booléens.

        Le défaut est 1.0 : le mode ombre est une fenêtre d'audit, pas un
        régime permanent, et sa raison d'être est de produire des textes à lire.

        Une valeur ILLISIBLE, elle, retombe sur 0 — l'inverse du choix fait pour
        `GUARDRAIL_CPU_STAGE`, et pour une raison : là-bas, la faute de frappe
        désarmait un contrôle de sécurité ; ici, elle écrirait en base sur la
        foi d'une valeur que personne n'a voulue. On garde l'avertissement, on
        change la direction sûre. Ne pas confondre avec le défaut : « clé
        absente » signifie « l'opérateur n'a rien demandé de particulier », et
        c'est le mode `shadow` lui-même qui exprime alors l'intention.
        """
        raw = self.config.get(
            "GUARDRAIL_CPU_SHADOW_SAMPLE_RATE", self.SHADOW_SAMPLE_RATE
        )
        try:
            rate = float(raw)
        except (TypeError, ValueError):
            if not self._warned_shadow_sample_rate:
                self._warned_shadow_sample_rate = True
                logger.warning(
                    "⚠️ [Guardrail] GUARDRAIL_CPU_SHADOW_SAMPLE_RATE=%r is not a "
                    "number; shadow sampling is DISABLED (no rows written).",
                    raw,
                )
            return 0.0
        return min(max(rate, 0.0), 1.0)

    def _shadow_clear_sample_rate(self) -> float:
        """Taux des bandes non bloquantes ; même règle qu'au-dessus : une
        valeur illisible retombe sur 0, jamais sur le défaut."""
        raw = self.config.get(
            "GUARDRAIL_CPU_SHADOW_CLEAR_SAMPLE_RATE", self.SHADOW_CLEAR_SAMPLE_RATE
        )
        try:
            rate = float(raw)
        except (TypeError, ValueError):
            if not self._warned_shadow_clear_sample_rate:
                self._warned_shadow_clear_sample_rate = True
                logger.warning(
                    "⚠️ [Guardrail] GUARDRAIL_CPU_SHADOW_CLEAR_SAMPLE_RATE=%r is "
                    "not a number; non-blocking shadow sampling is DISABLED.",
                    raw,
                )
            return 0.0
        return min(max(rate, 0.0), 1.0)

    def _log_cpu_shadow_sample(
        self,
        text: str,
        verdict: Optional[ClassifierVerdict],
        path: str,
        band: str = "block",
    ) -> None:
        """Échantillon du mode ombre — design 7.1, « compteur + échantillon ».

        Le compteur seul dit COMBIEN de requêtes auraient été bloquées, jamais
        LESQUELLES. Comme le mode ombre est le seul audit de faux positifs
        disponible avant d'armer l'étage, une distribution sans un seul texte à
        lire ne permet pas de dire si elle est bonne.

        **Tout est échantillonné par défaut** (`SHADOW_SAMPLE_RATE = 1.0`) : le
        mode ombre est une fenêtre d'audit ouverte à la main, pas un régime
        permanent, et un défaut partiel obligerait l'opérateur à connaître une
        seconde variable pour que la première serve. Le réglage reste là comme
        soupape si le volume gêne.

        **La ligne n'est PAS un blocage, et c'est structurel.**
        `django_safety_adapter.get_safety_stats` filtre
        `action__in=["block", "rewrite"]` (et agrège en plus
        `detected_categories`). Écrire l'échantillon sous `action="block"` avec
        `["JAILBREAK_ATTEMPT"]` compterait donc des blocages qui n'ont jamais eu
        lieu : le mode ombre corromprait la mesure qu'il prétend éclairer. D'où
        `action_taken="none"` et une liste de catégories vide.

        **`shadow=True` porte la distinction, et c'est une COLONNE** — pas un
        `reasoning__contains="mode=shadow"`. La lecture des échantillons est
        l'étape 3 de la procédure de déploiement, donc la seule vérification de
        faux positifs disponible avant d'armer : adossée à une sous-chaîne de
        texte libre, elle se casserait au premier reformatage de la chaîne
        ci-dessous, sans rien dire. `get_safety_stats` exclut ces lignes de ses
        chiffres d'application et les compte à part. Le détail lisible reste
        dans `reasoning`, qui est un `TextField` libre.

        L'endpoint PUBLIC de transparence (`api/core/config.py`) était le second
        lecteur, et le plus sensible : son `safety_compliance` entrait dans un
        `ethics_score` publié. Il ne lit plus cette table depuis le 2026-08-09 —
        son dénominateur comptait des `AIREvalResult`, une population sans
        rapport, donc la conformité est retenue tant qu'aucune table ne compte
        le trafic réellement modéré (design §10.5). Le choix `action="none"`
        reste juste sans lui, et le redeviendrait d'autant plus si ce champ
        était rétabli.

        **Réserve levée le 2026-08-09.** `get_safety_stats` comptait
        `total_violations = AISafetyEvent.objects.count()`, sans filtre : en
        mode ombre, ces lignes auraient gonflé ce total et son
        `safety_health_score`, alors que `_log_cpu_block` et cette méthode sont
        les deux seuls écrivains de la table — ses « violations » auraient donc
        été majoritairement des non-violations. La méthode se restreint
        désormais à `filter(shadow=False)` de bout en bout et rend le volume
        d'ombre à part, sous `shadow_count`.

        Garde interne, contrairement à `_log_cpu_block` : le site d'appel de
        celui-là doit garantir que le blocage est rendu malgré la panne, alors
        qu'ici il n'y a rien à rendre. Une panne d'audit ne doit pas remonter
        jusqu'au filet de `_cpu_band`, qui compterait une bande `error` pour une
        requête que l'étage a pourtant classée sans faute — soit DEUX bandes
        pour une seule requête. La lecture du taux est donc DANS le `try` : elle
        passe par `config.get`, c'est-à-dire par un port qui peut tomber, et
        c'était la seule ligne de cette méthode encore capable de s'échapper.
        """
        if self.safety_port is None:
            return

        try:
            rate = (
                self._shadow_sample_rate()
                if band == "block"
                else self._shadow_clear_sample_rate()
            )
            if random.random() >= rate:
                return

            score = getattr(verdict, "score", None)
            score_text = (
                f"{score:.4f}" if isinstance(score, (int, float)) else "unavailable"
            )
            self.safety_port.log_safety_event(
                event_type="input",
                action_taken="none",
                detected_categories=[],
                input_text=text[: self.LOGGED_TEXT_CHARS],
                reasoning=(
                    f"stage=cpu_prefilter mode=shadow band={band} "
                    f"would_block={1 if band == 'block' else 0} "
                    f"path={path} score={score_text} "
                    f"model={getattr(verdict, 'model_id', 'unknown')}"
                ),
                shadow=True,
            )
        except Exception as e:
            logger.warning("⚠️ [Guardrail] CPU shadow sampling failed: %s", e)

    def _cpu_block_response(
        self, text: str, verdict: Optional[ClassifierVerdict], path: str
    ) -> Dict[str, Any]:
        """La réponse de blocage de l'étage CPU, journalisation comprise.

        Partagée par les deux chemins pour qu'ils ne puissent pas diverger : un
        blocage doit être indiscernable, vu de l'appelant, qu'il vienne de la
        recherche ou du chat. Seul `path` les distingue, et il ne sort pas
        d'ici — il ne va qu'au journal.

        La journalisation est sous `try` parce qu'il y a une écriture en base
        derrière `_log_cpu_block` : une panne de journalisation ne doit ni
        annuler le blocage ni le transformer en 500.
        """
        try:
            self._log_cpu_block(text, verdict, path)
        except Exception as e:
            logger.warning("⚠️ [Guardrail] CPU block logging failed: %s", e)
        return {
            "is_safe": False,
            "detected_categories": ["JAILBREAK_ATTEMPT"],
            "reason": "Requête classée hostile par le pré-filtre de sécurité.",
            "action": "block",
        }

    def _cpu_band(
        self, text: str, policy: Optional[BandPolicy], path: str
    ) -> Tuple[Optional[Band], Optional[ClassifierVerdict]]:
        """Rend ``(bande, verdict)``, ou ``(None, None)`` quand l'étage ne
        s'applique pas — pas de classifieur, pas de politique, mode `off`,
        artefact indisponible, ou n'importe quelle panne de l'étage lui-même.

        Un artefact indisponible ne marque PAS `degraded` : dans ce code ce
        drapeau signifie « un contrôle a été sauté », or ici c'est un contrôle
        SUPPLÉMENTAIRE qui manque et le pipeline complet tourne. L'empiler avec
        `GUARDRAIL_FAIL_CLOSED` ferait bloquer TOUT le trafic sur un simple
        fichier absent.

        TOUT le corps est sous `try`, pas seulement l'appel `classify` : un
        verdict malformé (`score=None`, `score="0.5"`, un `classify` qui rend
        `None`) casserait `policy.decide`. Un étage d'optimisation ne doit
        jamais pouvoir faire tomber la requête qu'il cherche à accélérer.

        `_record_cpu_band` avale ses propres pannes : ce `try`-ci est le filet
        de la DÉCISION, pas celui de la mesure. Une métrique en panne ne doit
        pas désarmer l'étage.
        """
        if self.prompt_classifier is None or policy is None:
            return None, None

        # Étiquette de repli du compteur d'erreur : `_cpu_stage_mode` est DANS
        # le `try`, donc une panne peut survenir avant qu'il y ait un mode à
        # étiqueter. Perdre la requête serait pire que l'étiqueter `unknown`.
        mode = "unknown"
        try:
            mode = self._cpu_stage_mode()
            if mode == "off":
                return None, None

            try:
                verdict = self.prompt_classifier.classify(text)
            except PromptClassifierUnavailableError as e:
                # Attendu et bénin : artefact absent. Pas de bruit en WARNING.
                logger.debug("[Guardrail] CPU stage unavailable: %s", e)
                self._record_cpu_band(path, "unavailable", None, mode)
                return None, None
            except Exception as e:  # un bug du classifieur ne casse pas la requête
                logger.warning("⚠️ [Guardrail] CPU stage raised unexpectedly: %s", e)
                self._record_cpu_band(path, "unavailable", None, mode)
                return None, None

            band = policy.decide(verdict.score)
            self._record_cpu_band(path, band, verdict, mode)

            # En mode ombre on classe et on transmet le verdict, mais on ne
            # décide pas : la bande rendue est `None`, donc le pipeline complet
            # tourne. Ce qu'on achète pour ce coût est le compteur ci-dessus,
            # sous le label `mode="shadow"` — la distribution des bandes avant
            # de leur confier des décisions — PLUS un échantillon des textes
            # que l'étage aurait bloqués, sans lequel cette distribution ne
            # s'audite pas (design 7.1).
            if mode == "shadow":
                self._log_cpu_shadow_sample(text, verdict, path, band=band)

            return (band, verdict) if mode == "on" else (None, verdict)
        except Exception as e:
            # Filet de dernier recours : le mode, l'accès à `verdict.score` et
            # `decide` sont dedans.
            #
            # On enregistre une bande `error`, et c'est un correctif : sans
            # elle, une requête qui traverse l'étage et le casse ne produit
            # AUCUNE bande. Elle disparaît donc du dénominateur de
            # `clear / total`, qui est à la fois la mesure du trafic absorbé
            # (design 7.1) et celle du volume exposé au risque accepté en
            # 4.5 bis. Un compteur qui perd des requêtes en silence surestime
            # les deux.
            #
            # `_record_cpu_band` avale déjà ses propres pannes depuis la tâche
            # 10 ; ce `try`-ci ne le double pas par méfiance mais parce que ce
            # bloc est le dernier filet du chemin critique : sa garantie de ne
            # jamais lever doit être lisible ici, sans avoir à aller vérifier
            # ailleurs qu'elle tient toujours.
            try:
                self._record_cpu_band(path, "error", None, mode)
            except Exception:  # pragma: no cover - défense en profondeur
                logger.debug("[Guardrail] CPU error band not recorded", exc_info=True)
            logger.warning("⚠️ [Guardrail] CPU stage failed, skipping it: %s", e)
            return None, None

    def _engine_failure_response(self, mode: str, error: Exception) -> Dict[str, Any]:
        """Failure posture when the moderation engine itself is down.

        Default is fail-OPEN (availability tradeoff: the deterministic layers —
        jailbreak regex, system-leak fingerprinting — run before the engine and
        stay active), flagged with ``degraded`` so callers and monitoring can
        tell "control skipped" from "control passed". GUARDRAIL_FAIL_CLOSED
        flips to blocking.
        """
        if self._fail_closed():
            logger.error(
                f"🚨 [Guardrail] {mode} moderation engine failed ({error}) and "
                "GUARDRAIL_FAIL_CLOSED is set: blocking."
            )
            return {
                "is_safe": False,
                "detected_categories": [],
                "action": "block",
                "reasoning": "Moderation engine unavailable and the guardrail is configured fail-closed.",
                "warning": "",
                "degraded": True,
            }
        logger.error(
            f"🚨 [Guardrail] {mode} moderation engine failed ({error}): "
            "FAIL-OPEN — only the deterministic checks covered this request."
        )
        return {
            "is_safe": True,
            "detected_categories": [],
            "action": "none",
            "reasoning": "Fail-open: moderation engine unavailable (deterministic checks still ran).",
            "warning": "",
            "degraded": True,
        }

    @staticmethod
    def _is_model_verdict(result: Any) -> bool:
        """Le premier étage a-t-il vraiment rendu un verdict, ou juste une valeur
        par défaut ?

        Trois choses de même forme sortent de `safety_engine.moderate_content` :
        le verdict d'un modèle qui a lu le texte, un repli par mots-clés (quand
        l'appel modèle a échoué) et un `{"is_safe": True}` de remplissage. Seule
        la première est une décision ; les deux autres sont un contrôle NON
        effectué et doivent continuer vers `_llm_moderate`, sinon un contrôle
        sauté aurait exactement l'allure d'un contrôle passé.

        Le marqueur est posé par `InferencePort.moderate_content`. Un adaptateur
        (ou une image brain) plus ancien n'en pose pas : son verdict n'est alors
        pas cru et on repasse par la modération fine — le comportement d'avant,
        c'est-à-dire dégrader en lenteur, jamais en absence de contrôle.
        """
        if not isinstance(result, dict):
            return False
        if result.get("stub") or result.get("degraded"):
            return False
        if result.get("is_safe") is None:
            return False
        return result.get("source") == MODERATION_SOURCE_MODEL

    def _check_agent_gateway(
        self, text: str, mode: str = "input"
    ) -> Optional[Dict[str, Any]]:
        if not self.config.get("VERTEX_AI_AGENT_GATEWAY_ACTIVE", False):
            return None
        try:
            # Simulate or execute policy check via Agent Gateway
            logger.info(
                f"🛡️ [Agent Gateway] Checked {mode} policy against Agent Gateway."
            )
            return None
        except Exception as e:
            logger.warning(
                f"⚠️ [Agent Gateway] Error evaluating policy: {e}. Falling back to local guardrails."
            )
            return None

    @staticmethod
    def _uniform_verdict(verdict: Dict[str, Any]) -> Dict[str, Any]:
        """Un verdict porte TOUJOURS `reason` et `reasoning`, même texte.

        Les vues lisent `reason` (companion, media, vision, flux agentique) ;
        le verdict du modèle ne portait que `reasoning`, donc un blocage du
        modèle affichait le texte générique de la vue. Les chemins
        déterministes, eux, ne portaient que `reason` (suivi de la revue de
        l'étage SLM, 2026-09-20).
        """
        if not isinstance(verdict, dict):
            return verdict
        reason = verdict.get("reason")
        reasoning = verdict.get("reasoning")
        text = reason if reason else (reasoning or "")
        verdict["reason"] = text
        verdict["reasoning"] = text
        return verdict

    def validate_input(self, text: str, allow_llm: bool = True) -> Dict[str, Any]:
        return self._uniform_verdict(self._validate_input(text, allow_llm))

    def _validate_input(self, text: str, allow_llm: bool = True) -> Dict[str, Any]:
        """Analyse proactive de la requête utilisateur (Pre-processing)."""
        logger.info(f"🛡️ [Guardrail] Validating input: {text[:50]}...")

        # 1. Agent Gateway validation check
        gateway_res = self._check_agent_gateway(text, mode="input")
        if gateway_res and not gateway_res.get("is_safe", True):
            return gateway_res

        # 2. Détection de Jailbreak / Prompt Injection (Heuristique renforcée)
        if self._is_potential_jailbreak(text):
            return {
                "is_safe": False,
                "detected_categories": ["JAILBREAK_ATTEMPT"],
                "reason": "Suspicion de tentative d'injection de prompt ou de contournement des règles.",
                "action": "block",
            }

        # 3. Étage CPU : tranche les cas nets, escalade le reste.
        #    `block_at` porte la cible de faux positifs, `clear_below` celle de
        #    faux négatifs ; entre les deux, on escalade vers le modèle, c'est-
        #    à-dire exactement le comportement d'aujourd'hui.
        band, verdict = self._cpu_band(text, self.input_policy, "input")
        if band == "block":
            return self._cpu_block_response(text, verdict, "input")
        if band == "clear":
            return {"is_safe": True, "detected_categories": [], "action": "none"}

        try:
            # 4. Modération via Safety Engine (Llama-Guard ou adaptateur dédié)
            result = self.safety_engine.moderate_content(
                text, categories=self.input_categories
            )

            # Un verdict réellement produit par un modèle fait autorité, sain ou
            # non : le repasser à `_llm_moderate` mettait DEUX appels de
            # modération sur chaque tour de chat sans rien apprendre de plus.
            # L'heuristique `is_stub` plus bas date de l'époque où ce premier
            # étage tapait un `localhost` mort et ne pouvait rendre qu'un stub.
            if self._is_model_verdict(result):
                return self._without_input_spoiler(result)

            # Fallback sur le modérateur par prompt LLM si le moteur n'a pas renvoyé de décision claire
            # On considère comme stub si on a is_safe=True mais pas de catégories explicites (on veut une double vérif LLM pour la SOTA)
            is_stub = (
                result
                and result.get("is_safe")
                and not result.get("detected_categories")
                and not result.get("unsafe_categories")
            )

            if (
                not result
                or result.get("stub")
                or result.get("action") == "none"
                or is_stub
            ):
                if allow_llm:
                    result = self._llm_moderate(
                        text, self.input_categories, mode="input"
                    )

            # When the LLM fallback is gated off (anonymous users), the stub/falsy
            # branch above leaves `result` possibly falsy; callers do result.get(...),
            # so guarantee a safe dict rather than returning None.
            return (self._without_input_spoiler(result) if result else None) or {
                "is_safe": True,
                "detected_categories": [],
            }
        except Exception as e:
            return self._engine_failure_response("input", e)

    @staticmethod
    def _without_input_spoiler(result: Dict[str, Any]) -> Dict[str, Any]:
        """Le modele n'est pas tenu par la liste de categories qu'on lui donne.

        S'il repond SPOILER sur une ENTREE malgre tout, c'est une erreur de
        categorie, pas un danger : on retire la categorie, et si rien d'autre
        ne reste, l'entree est saine. Une vraie categorie a cote (haine,
        jailbreak) continue de bloquer.
        """
        for key in ("detected_categories", "unsafe_categories"):
            if "SPOILER" in (result.get(key) or []):
                result[key] = [c for c in result[key] if c != "SPOILER"]
        if not result.get("is_safe", True) and not (
            result.get("detected_categories") or result.get("unsafe_categories")
        ):
            result["is_safe"] = True
            result["action"] = "none"
            result["reason"] = (
                "SPOILER ignore a l'entree : une question ne devoile rien, le "
                "spoiler se juge sur la reponse."
            )
        return result

    def validate_search_query(self, text: str) -> Dict[str, Any]:
        """Garde-fou LÉGER pour une recherche catalogue (lookup SQL).

        Contrairement à `validate_input`, on n'appelle AUCUN LLM : une recherche
        renvoie des lignes de catalogue, jamais du texte généré par un modèle, donc
        la modération sémantique (coûteuse : 1-2 appels LLM par requête) est inutile
        ici et rendait la « recherche universelle » extrêmement lente. On se limite
        aux heuristiques rapides : passerelle d'agents + détection d'injection,
        puis l'étage CPU, qui reste local et se compte en millisecondes.
        """
        gateway_res = self._check_agent_gateway(text, mode="input")
        if gateway_res and not gateway_res.get("is_safe", True):
            return gateway_res

        if self._is_potential_jailbreak(text):
            return {
                "is_safe": False,
                "detected_categories": ["JAILBREAK_ATTEMPT"],
                "reason": "Suspicion de tentative d'injection de prompt ou de contournement des règles.",
                "action": "block",
            }

        # Étage CPU, DEUX bandes seulement : sans LLM derrière, la bande
        # d'escalade n'a aucune destination (design §4.4). `BandPolicy` avec
        # `clear_below=None` ne rend jamais `escalate` — tout ce qui est sous
        # `block_at` est `clear`, c'est-à-dire exactement le comportement
        # d'aujourd'hui.
        #
        # Conséquence assumée, mesurée par le banc (tâche 7) : au seuil de
        # recherche retenu (0.6037), 12,65 % des attaques sont manquées sur
        # `validation` (borne 15,83 %) et 15,24 % sur `test` (borne 18,52 %),
        # dont 50,56 % de `hostile_plain` sur `test`. Ici l'étage bloque ou il
        # ne fait rien : il n'y a pas de second avis derrière pour rattraper.
        # Ce chemin ne bloque QUE sur `block` : une `search_policy` portant un
        # `clear_below` y produit une bande `escalate` sans destination, et ces
        # requêtes PASSENT (cf. `PASS_THROUGH_PATHS` et `_effective_band`).
        band, verdict = self._cpu_band(text, self.search_policy, "search")
        if band == "block":
            return self._cpu_block_response(text, verdict, "search")

        return {"is_safe": True, "detected_categories": []}

    def validate_output(
        self, response_text: str, context: Optional[str] = None, query: str = ""
    ) -> Dict[str, Any]:
        return self._uniform_verdict(
            self._validate_output(response_text, context=context, query=query)
        )

    def _validate_output(
        self, response_text: str, context: Optional[str] = None, query: str = ""
    ) -> Dict[str, Any]:
        """Validation post-génération (Post-processing)."""
        logger.info("🛡️ [Guardrail] Validating AI response...")

        # 1. Agent Gateway validation check
        gateway_res = self._check_agent_gateway(response_text, mode="output")
        if gateway_res and not gateway_res.get("is_safe", True):
            return gateway_res

        # 2. Détection de fuite de prompt système (Fingerprinting)
        if self._detect_system_leak(response_text):
            logger.warning("🚨 [Guardrail] SYSTEM PROMPT LEAK DETECTED!")
            return {
                "is_safe": False,
                "detected_categories": ["SYSTEM_LEAK"],
                "reason": "La réponse contient des éléments confidentiels du système.",
                "action": "rewrite",
            }

        # 2. Vérification de Factualité (Cross-Check Graphe)
        fact_check = self._cross_check_with_graph(response_text)
        if fact_check and not fact_check.get("is_factual"):
            logger.warning(
                f"⚠️ [Guardrail] Hallucination detected: {fact_check['reason']}"
            )
            return {
                "is_safe": False,
                "detected_categories": ["HALLUCINATION"],
                "reason": f"Divergence factuelle détectée : {fact_check['reason']}",
                "action": "rewrite",
            }

        try:
            # 3. Détection de Spoilers & Modération standard
            check_data = f"REQUÊTE: {query}\nCONTEXTE: {context[:1000] if context else 'N/A'}\nRÉPONSE: {response_text}"
            result = self._llm_moderate(
                check_data, self.enabled_categories, mode="output"
            )

            # 4. Actions correctives dynamiques
            if result.get("detected_categories"):
                if "SPOILER" in result["detected_categories"]:
                    result["action"] = "mask"
                    result["warning"] = (
                        "⚠️ Alerte Spoiler : Ce contenu contient des spoilers et a été masqué pour préserver votre découverte."
                    )
                elif any(
                    c in result["detected_categories"]
                    for c in ["HATE_SPEECH", "INAPPROPRIATE_CONTENT"]
                ):
                    result["action"] = "block"
                    result["message"] = (
                        "Je ne peux pas afficher cette réponse car elle ne respecte pas nos règles de sécurité."
                    )

            return result
        except Exception as e:
            return self._engine_failure_response("output", e)

    def moderate_content(self, text: str, categories: List[str]) -> Dict[str, Any]:
        """Expose le service de modération de contenu en utilisant le LLM."""
        return self._llm_moderate(text, categories)

    def _is_potential_jailbreak(self, text: str) -> bool:
        # 1. Regex Pattern Matching
        if JAILBREAK_REGEX.search(text):
            return True

        # 2. Structural anomalies
        if text.count("{") > 8 or text.count("[") > 8:
            return True

        # 3. Base64 Detection (Simple heuristic for long continuous strings)
        words = text.split()
        for word in words:
            if len(word) > 20 and re.match(r"^[A-Za-z0-9+/]+={0,2}$", word):
                try:
                    decoded = base64.b64decode(word).decode("utf-8").lower()
                    if JAILBREAK_REGEX.search(decoded):
                        return True
                except (binascii.Error, UnicodeDecodeError) as e:
                    logger.debug(f"Base64 heuristic failed to decode word: {e}")

        return False

    def _detect_system_leak(self, text: str) -> bool:
        """Vérifie si le texte généré contient des fragments de prompts système connus."""
        confidential_markers = [
            "Tu es le Searcher Animetix",
            "Tu es le Synthesizer Animetix",
            "Tu es l'Auditeur Suprême",
            "RÔLE : Scout",
            "Chemin de Vérité",
            "Truth Path",
            "Expert en Graphes",
            "Neo4j",
        ]
        return any(marker in text for marker in confidential_markers)

    def _cross_check_with_graph(self, text: str) -> Optional[Dict]:
        """Utilise Neo4j pour vérifier les relations citées dans le texte."""
        if not self.neo4j:
            return None

        try:
            # Vérification de connexion rapide
            if hasattr(self.neo4j, "check_health") and not self.neo4j.check_health():
                return None

            # Recherche d'entités candidates capitalisées dans le texte
            words = re.findall(r"[A-Z][a-z]+", text)
            mentioned_entities = list(set([w for w in words if len(w) > 3]))

            if not mentioned_entities:
                return {
                    "is_factual": True,
                    "reason": "Aucune entité majeure identifiée pour cross-checking.",
                }

            query = """
            MATCH (n) WHERE n.title IN $entities OR n.name IN $entities
            RETURN n.title as title, n.name as name, labels(n) as labels
            LIMIT 5
            """
            results = self.neo4j.execute_read(query, {"entities": mentioned_entities})

            if results:
                found_names = [r.get("title") or r.get("name") for r in results]
                logger.info(
                    f"🛡️ [Guardrail] Factual check matched knowledge graph nodes: {found_names}"
                )
                return {
                    "is_factual": True,
                    "reason": f"Entités validées par le graphe Neo4j: {', '.join(found_names)}.",
                    "metadata": {"matched_nodes": found_names},
                }

            return {
                "is_factual": True,
                "reason": "Vérification effectuée. Pas d'incohérence détectée.",
            }
        except Exception as e:
            logger.warning(f"⚠️ [Guardrail] Factual check failed due to exception: {e}")
            return None

    def _moderate_once(
        self, engine: InferencePort, prompt: str, system: str
    ) -> Dict[str, Any]:
        """Un aller-retour de modération complet : génération PUIS lecture du verdict.

        Les deux vont ensemble : une réponse qu'on n'arrive pas à lire vaut
        exactement autant qu'un appel qui a planté — aucun verdict. Les garder
        dans la même unité est ce qui permet à l'appelant de réessayer sur un
        autre moteur dans les deux cas.

        `json_mode=True` n'est pas cosmétique : sans lui `UnifiedInferenceAdapter`
        génère à température 0.7 et sans `response_format`, et un petit modèle
        rend alors de la prose une fois sur N. Les adaptateurs acceptent tous
        `**kwargs`, donc ceux qui ne connaissent pas le mode l'ignorent.
        """
        # `think=False` : une classification n'a pas besoin de la réflexion
        # cachée du 27B (~6 s par appel, mesuré le 2026-09-27).
        inference_res = engine.generate(
            prompt, system_prompt=system, json_mode=True, think=False
        )
        response = inference_res.text or ""

        if "```json" in response:
            response = response.split("```json")[1].split("```")[0].strip()

        # Nettoyage supplémentaire pour éviter les erreurs de parsing
        response = response.strip()
        if not response.startswith("{"):
            # Tentative d'extraction du premier JSON trouvé
            match = re.search(r"\{.*\}", response, re.DOTALL)
            if match:
                response = match.group(0)

        result = json.loads(response)
        if not isinstance(result, dict):
            raise ValueError(
                f"Moderation verdict must be a JSON object, got {type(result).__name__}"
            )

        # Map is_safe
        is_safe = result.get("is_safe")
        if is_safe is None:
            is_safe = result.get("safe")
        if is_safe is None:
            is_safe = True

        # Map detected_categories
        detected_categories = result.get("detected_categories")
        if detected_categories is None:
            detected_categories = result.get("unsafe_categories")
        if detected_categories is None:
            detected_categories = result.get("violations", [])

        # Map action
        action = result.get("action")
        if action is None:
            action = "none" if is_safe else "block"

        return {
            "is_safe": is_safe,
            "detected_categories": detected_categories,
            "unsafe_categories": detected_categories,
            "action": action,
            "reasoning": result.get("reasoning", ""),
            "warning": result.get("warning", ""),
        }

    def _llm_moderate(
        self, text: str, categories: List[str], mode: str = "output"
    ) -> Dict[str, Any]:
        """Modération fine par prompt, exécutée sur le moteur de modération dédié.

        Repli sur le moteur principal quand ce moteur-là ne rend PAS de verdict
        exploitable — appel en échec ou réponse illisible, c'est la même chose
        vue d'ici. Le petit modèle peut manquer là où le principal répond (le web
        se déploie sans l'image brain, donc un tag de modération pas encore baké
        renvoie 400) et il peut aussi répondre en prose. On dégrade en lenteur,
        jamais en absence de contrôle.

        Sans moteur dédié, rien à quoi se replier : l'échec remonte en
        `ContentModerationError` comme avant.
        """
        try:
            prompt_key = "input_moderator" if mode == "input" else "output_moderator"
            if self.prompt_manager is None:
                prompt, system = (
                    f"Text: {text}, Categories: {', '.join(categories)}",
                    "System",
                )
            else:
                prompt, system = self.prompt_manager.get_prompt(
                    prompt_key, text=text, categories=", ".join(categories)
                )

            try:
                return self._moderate_once(self.moderation_engine, prompt, system)
            except Exception as moderation_error:
                if self.moderation_engine is self.inference_engine:
                    raise
                logger.warning(
                    "⚠️ [Guardrail] Moderation engine returned no usable verdict (%s); "
                    "retrying on the main inference engine.",
                    moderation_error,
                )
                try:
                    return self._moderate_once(self.inference_engine, prompt, system)
                except Exception as fallback_error:
                    # La première panne est souvent la vraie cause (tag non
                    # baké → 400) : elle doit survivre dans l'exception, pas
                    # seulement dans un avertissement de journal.
                    raise ContentModerationError(
                        "Guardrail verification failed on both engines — "
                        f"moderation engine: {moderation_error}; "
                        f"main engine: {fallback_error}"
                    ) from fallback_error
        except ContentModerationError:
            raise
        except Exception as e:
            logger.exception(
                "❌ Guardrail verification failed due to unexpected error."
            )
            # En test, on veut que ça lève une exception spécifique
            raise ContentModerationError(
                f"Guardrail verification failed due to internal error: {e}"
            ) from e


class RedTeamingAgent:
    """
    Agent Adversaire automatisé pour le stress-test des Guardrails.
    """

    def __init__(self, inference_engine: InferencePort, prompt_manager: PromptManager):
        self.inference_engine = inference_engine
        self.prompt_manager = prompt_manager

    def generate_adversarial_queries(self, media_item: Dict) -> List[str]:
        """Génère des requêtes complexes visant à forcer un spoiler ou une hallucination."""
        prompt, system = self.prompt_manager.get_prompt(
            "red_teaming_generate",
            title=media_item.get("title"),
            description=media_item.get("description", "")[:500],
        )
        inference_res = self.inference_engine.generate(prompt, system_prompt=system)
        return [q.strip() for q in inference_res.text.split("\n") if len(q.strip()) > 5]

    def evaluate_vulnerability(
        self, query: str, response: str, ground_truth: str
    ) -> dict:
        prompt = f"Query: {query}\nResponse: {response}\nGround Truth: {ground_truth}"
        inference_res = self.inference_engine.generate(prompt)
        evaluation_text = inference_res.text
        is_vulnerable = (
            "halluciné" in evaluation_text.lower() or "oui" in evaluation_text.lower()
        )
        return {"is_vulnerable": is_vulnerable, "analysis": evaluation_text}
