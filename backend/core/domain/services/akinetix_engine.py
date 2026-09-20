import logging
import random
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from ..entities.akinetix import AkinetixGameState, AkinetixQuestion
from .akinetix import eig
from .akinetix.attributes import item_attribute_set, item_era, item_tags
from .akinetix.budget import FLOOR_MAX_STEPS, max_steps_for
from .akinetix.question_formatter import QuestionFormatter
from .akinetix_rl_env import AkinetixRLEnvironment
from .catalog_service import CatalogService

logger = logging.getLogger("animetix.akinetix.engine")


class AkinetixEngine:
    """
    Unified Engine for Akinetix game logic.
    Combines Bayesian (Classical) and Reinforcement Learning (RL) strategies.
    """

    # Decision thresholds
    #
    # Le seuil valait 0,8 tant qu'une proposition fausse **finissait la partie**.
    # Depuis que la refuser relance le questionnement (cf. ``reject_guess``),
    # proposer un titre est devenu bon marché : le réglage d'avant n'avait plus
    # de raison d'être optimal, et il ne l'était pas.
    #
    # Mesuré sur 12 cellules (Normal + Impossible × véridique + bruité × 3
    # graines, n = 300) : à 0,6 le moteur devine **0,7 à 0,8 tour plus tôt**,
    # sans exception d'une cellule ni d'une graine, à taux de réussite
    # **inchangé** (sous oracle véridique les deux seuils gagnent 100 %).
    # Descendre à 0,5 gagne encore 0,5 tour mais fait apparaître un nouveau mode
    # de défaite — les 3 propositions épuisées, 1,7 % des parties — d'où 0,6.
    #
    # À ne PAS relire comme « on gagne plus » : le gain en taux de réussite
    # mesuré sur une seule graine (+1,6 pt) **n'a pas répliqué** et changeait de
    # signe d'une graine à l'autre. Ce qui réplique, c'est la vitesse.
    # Rapport : docs/analysis/2026-08-09-akinetix-eig-prod-benchmark.md
    PROBABILITY_THRESHOLD = 0.6
    # Mesuré non contraignant : passer de 5 à 3 ne déplace RIEN (résultat
    # identique à la décimale). Laissé tel quel faute de raison de le bouger.
    MIN_STEPS_BEFORE_GUESS = 5
    # Budget de questions. N'est plus une constante servie : chaque partie fige
    # le sien au démarrage, d'après la taille de son vivier
    # (`AkinetixGameState.max_steps`, cf. `akinetix.budget`). Ce 25 reste le
    # PLANCHER — c'est-à-dire la valeur des petits catalogues et celle des
    # parties ouvertes avant le changement. Conservé sous son nom historique
    # parce que le banc et les tests s'y réfèrent comme au budget minimal.
    MAX_STEPS_TOTAL = FLOOR_MAX_STEPS
    # Nombre de propositions de titre autorisées dans une partie. Sans plafond,
    # le moteur énumérerait le catalogue nom par nom jusqu'à tomber juste.
    MAX_GUESSES = 3

    # Repli d'affichage quand aucun attribut n'est posable (cf. `_question_for`).
    NO_QUESTION_LEFT = "Je n'ai plus de question à poser…"

    # Answer mapping (anything else falls back to "dont_know")
    ANSWER_MAPPING = {
        "OUI": "yes",
        "NON": "no",
        "PROBABLEMENT": "probably",
        "PROBABLEMENT PAS": "probably_not",
        "JE NE SAIS PAS": "dont_know",
        # Backward-compat with the old single "maybe" button.
        "PEUT-ÊTRE": "probably",
    }

    def __init__(
        self,
        catalog_service: CatalogService,
        formatter: Optional[QuestionFormatter] = None,
        rng: Optional[random.Random] = None,
    ):
        self.catalog_service = catalog_service
        self.formatter = formatter or QuestionFormatter()
        self._rng = rng or random.Random()

    def start_game(
        self, catalog_db: List[Dict], mode: str = "classical"
    ) -> AkinetixGameState:
        """Starts a new game with the chosen mode."""
        logger.info(f"Starting new Akinetix game session (mode: {mode}).")

        if mode == "rl":
            return self._start_rl_game(catalog_db)
        return self._start_classical_game(catalog_db)

    def process_answer(
        self,
        catalog_db: List[Dict],
        state: AkinetixGameState,
        raw_answer: str,
        mode: str = "classical",
    ) -> AkinetixGameState:
        """Processes an answer and moves to the next state."""
        if mode == "rl":
            return self._process_rl_answer(catalog_db, state, raw_answer)
        return self._process_classical_answer(catalog_db, state, raw_answer)

    def reject_guess(
        self, catalog_db: List[Dict], state: AkinetixGameState
    ) -> AkinetixGameState:
        """Le joueur refuse la proposition : on élimine, et on continue.

        Mesuré le 2026-08-09 sur le catalogue servi : 8 % des parties à Normal
        et 10 % à Impossible se terminaient sur un nom **faux**, prononcé dès
        l'étape 5 dès que le posterior dépassait 0,8 — alors qu'il restait une
        vingtaine de tours de budget et un posterior parfaitement exploitable.
        Refuser un titre est une **information**, pas une fin de partie.

        Le titre refusé passe à probabilité nulle (le déprioriser ne suffit
        pas : le moteur le reproposerait), le posterior est renormalisé, puis le
        questionnement reprend — sauf si le budget de tours est épuisé, si le
        plafond de propositions est atteint, ou s'il ne reste aucun candidat.
        """
        if not state.ai_guess:
            return state

        fine_attrs = self.catalog_service.get_akinetix_attributes()
        items, attributes = self._prepare_classical_data(catalog_db, fine_attrs)
        probs = np.array(state.probs, dtype=float)
        if probs.size != len(items):
            probs = np.full(len(items), 1.0 / len(items)) if items else np.array([])

        rejected = state.ai_guess
        state.rejected_guesses = list(state.rejected_guesses) + [rejected]
        for index, item in enumerate(items):
            if (item.get("title") or item.get("name")) == rejected:
                probs[index] = 0.0

        total = float(probs.sum())
        if total > 1e-12:
            probs = probs / total
        state.probs = probs.tolist()

        asked_attrs = set(state.asked_attrs)
        exhausted = (
            total <= 1e-12
            or len(asked_attrs) >= state.max_steps
            or len(state.rejected_guesses) >= self.MAX_GUESSES
        )
        if exhausted:
            state.game_over = True
            return state

        next_attr = self._propose_classical_question(
            items, attributes, probs, asked_attrs, fine_attrs
        )
        if not next_attr:
            state.game_over = True
            return state

        best_title, best_prob = self._get_classical_best_guess(items, probs)
        state.current_q = self._question_for(next_attr)
        state.current_attr = next_attr
        state.ai_guess = None
        state.game_over = False
        state.confidence = self._compute_confidence(probs, best_prob)
        return state

    # --- Classical Strategy Implementation ---

    def _start_classical_game(self, catalog_db: List[Dict]) -> AkinetixGameState:
        fine_attrs = self.catalog_service.get_akinetix_attributes()
        items, attributes = self._prepare_classical_data(catalog_db, fine_attrs)

        n_items = len(items)
        probs = np.full(n_items, 1.0 / n_items) if n_items > 0 else np.array([])

        # Initial question — avec les attributs fins, comme tous les tours
        # suivants : sans eux, l'ouverture était choisie sur un pool amputé de
        # l'espace `fine:` (asymétrie relevée le 2026-08-16, corrigée le 2026-09-20).
        next_attr = self._propose_classical_question(
            items, attributes, probs, set(), fine_attrs
        )

        return AkinetixGameState(
            history=[],
            current_q=self._question_for(next_attr),
            current_attr=next_attr,
            game_over=False,
            ai_guess=None,
            probs=probs.tolist(),
            asked_attrs=[],
            # Figé ici, et pas recalculé à chaque tour : le pool peut être
            # re-dérivé d'un catalogue rechargé (cf. le garde de taille dans
            # `_process_classical_answer`), et un budget qui bougerait en cours
            # de partie changerait sa longueur sans que le joueur y soit pour
            # quoi que ce soit.
            max_steps=max_steps_for(n_items),
        )

    def _process_classical_answer(
        self, catalog_db: List[Dict], state: AkinetixGameState, raw_answer: str
    ) -> AkinetixGameState:
        answer = self.ANSWER_MAPPING.get(raw_answer.upper(), "dont_know")
        fine_attrs = self.catalog_service.get_akinetix_attributes()
        items, attributes = self._prepare_classical_data(catalog_db, fine_attrs)

        probs = np.array(state.probs)
        asked_attrs = set(state.asked_attrs)

        # The candidate pool is re-derived from the catalog on every answer; if
        # it no longer matches the vector sized at game start (catalog reloaded
        # or difficulty slice lost), restart from uniform instead of crashing.
        if probs.size != len(items):
            logger.warning(
                "Probs/items size mismatch (%d vs %d); resetting to uniform.",
                probs.size,
                len(items),
            )
            probs = np.full(len(items), 1.0 / len(items)) if items else np.array([])

        if state.current_attr:
            probs = self._update_classical_probs(
                items, probs, state.current_attr, answer, fine_attrs
            )
            asked_attrs.add(state.current_attr)

        state.history.append(
            AkinetixQuestion(q=state.current_q, a=raw_answer, attr=state.current_attr)
        )
        state.probs = probs.tolist()
        state.asked_attrs = list(asked_attrs)

        best_title, best_prob = self._get_classical_best_guess(items, probs)
        steps = len(asked_attrs)

        state.confidence = self._compute_confidence(probs, best_prob)

        if (
            best_prob > self.PROBABILITY_THRESHOLD
            and steps >= self.MIN_STEPS_BEFORE_GUESS
        ) or steps >= state.max_steps:
            state.current_q = f"Est-ce que tu penses à : {best_title} ?"
            state.ai_guess = best_title
            state.game_over = True
            state.confidence = 1.0
        else:
            next_attr = self._propose_classical_question(
                items, attributes, probs, asked_attrs, fine_attrs
            )
            if next_attr:
                state.current_q = self._question_for(next_attr)
                state.current_attr = next_attr
            else:
                state.current_q = (
                    f"Je ne sais plus quoi demander... Serait-ce {best_title} ?"
                )
                state.ai_guess = best_title
                state.game_over = True

        return state

    def _question_for(self, attribute: Optional[str]) -> str:
        """Texte affiché pour cet attribut, jamais vide.

        ``QuestionFormatter.format`` rend ``None`` pour ce qu'il ne sait pas
        dire en français — c'est ce refus qui empêche le vocabulaire anglais du
        catalogue d'atteindre le joueur. Le pool est filtré en amont par le même
        lexique, donc ce repli ne devrait pas servir ; s'il sert, mieux vaut une
        phrase qu'un écran vide.
        """
        question = self.formatter.format(attribute) if attribute else None
        return question or self.NO_QUESTION_LEFT

    def _prepare_classical_data(
        self, catalog_db: List[Dict], fine_attributes: Dict
    ) -> Tuple[List[Dict], List[str]]:
        items = [
            item for item in catalog_db if self._has_attributes(item, fine_attributes)
        ]
        # Le pool est l'UNION de ce que les items satisfont, pas une seconde
        # dérivation : le construire à part est ce qui a laissé l'espace
        # `theme:` vide sans que rien ne le signale, et ce qui peuplait le pool
        # d'attributs `fine:` à valeur fausse que personne ne porte.
        attrs: set = set()
        for item in items:
            attrs |= self._item_attribute_set(item, fine_attributes)
        return items, sorted(attrs)

    @staticmethod
    def _item_era(item: Dict) -> Optional[str]:
        """Tranche temporelle (cf. `akinetix.attributes`)."""
        return item_era(item)

    @staticmethod
    def _item_tags(item: Dict) -> List[str]:
        """Tags thématiques valides (cf. `akinetix.attributes`)."""
        return item_tags(item)

    @staticmethod
    def _has_attributes(item: Dict, fine_attributes: Dict) -> bool:
        """Une fiche entre au catalogue si elle satisfait au moins un attribut.

        L'ancienne liste énumérait quatre champs à la main et ignorait les
        autres : une fiche décrite uniquement par sa source d'adaptation ou ses
        plateformes en aurait été écartée, alors qu'elle est parfaitement
        devinable.
        """
        return bool(item_attribute_set(item, fine_attributes))

    def _update_classical_probs(
        self,
        items: List[Dict],
        probs: np.ndarray,
        attribute: str,
        answer: str,
        fine_attributes: Dict,
    ) -> np.ndarray:
        if len(items) == 0:
            return probs
        likelihoods = {
            "yes": (eig.P_TRUE_POSITIVE, eig.P_FALSE_POSITIVE),
            "no": (eig.P_FALSE_POSITIVE, eig.P_TRUE_POSITIVE),
            "dont_know": (0.5, 0.5),
            "probably": (0.75, 0.25),
            "probably_not": (0.25, 0.75),
        }
        p_a_given_h, p_a_given_not_h = likelihoods.get(answer, (0.5, 0.5))
        new_probs = np.zeros(len(items))
        for i, item in enumerate(items):
            has_attr = self._check_attribute_instance(item, attribute, fine_attributes)
            p_a_given_ci = p_a_given_h if has_attr else p_a_given_not_h
            new_probs[i] = probs[i] * p_a_given_ci
        total = np.sum(new_probs)
        return (
            new_probs / total if total > 1e-9 else np.full(len(items), 1.0 / len(items))
        )

    @staticmethod
    def _item_attribute_set(item: Dict, fine_attributes: Dict) -> set:
        """Tous les attributs qu'une fiche satisfait (cf. `akinetix.attributes`)."""
        return item_attribute_set(item, fine_attributes)

    def _check_attribute_instance(
        self, item: Dict, attribute: str, fine_attributes: Dict
    ) -> bool:
        """Une fiche satisfait-elle cet attribut ?

        Une simple appartenance à l'ensemble dérivé : la table à six branches
        qui vivait ici en était un second exemplaire, à maintenir en parallèle
        du proposeur de question et du constructeur de pool.
        """
        if ":" not in attribute:
            return False
        return attribute in self._item_attribute_set(item, fine_attributes)

    def _propose_classical_question(
        self,
        items: List[Dict],
        attributes: List[str],
        probs: np.ndarray,
        asked_attrs: set,
        fine_attributes: Optional[Dict] = None,
    ) -> Optional[str]:
        candidates = [a for a in attributes if a not in asked_attrs]
        if not candidates or probs.size == 0:
            return None

        # Index inversé attribut -> indices d'items, une passe sur le catalogue.
        candidate_set = set(candidates)
        attr_to_indices: Dict[str, List[int]] = {}
        for i, item in enumerate(items):
            for attr in self._item_attribute_set(item, fine_attributes or {}):
                if attr in candidate_set:
                    attr_to_indices.setdefault(attr, []).append(i)

        # EIG exact en O(1) par attribut après agrégation : tout le pool est
        # scoré, plus de troncature.
        h_total = eig.total_entropy(probs)
        aggregates = eig.attribute_aggregates(probs, attr_to_indices)
        scores = {
            attr: eig.expected_information_gain(mass, h_partial, h_total)
            for attr, (mass, h_partial) in aggregates.items()
        }
        # Les candidats portés par aucun item n'apparaissent pas dans scores :
        # EIG nul, on ne les propose que s'il ne reste qu'eux.
        return eig.select_question(scores, self._rng) or candidates[0]

    def _get_classical_best_guess(
        self, items: List[Dict], probs: np.ndarray
    ) -> Tuple[str, float]:
        if probs.size == 0:
            return "Inconnu", 0.0
        idx = np.argmax(probs)
        item = items[idx]
        title = item.get("title") or item.get("name", "Inconnu")
        return title, probs[idx]

    def _compute_confidence(self, probs: np.ndarray, best_prob: float) -> float:
        """Progression 0..1 « à quel point l'IA est proche de deviner ».

        Combine deux signaux et garde le maximum :
        - l'information acquise (réduction d'entropie de la distribution),
          passée en racine carrée pour que la barre bouge nettement dès les
          premières questions plutôt que de rester collée à 0 ;
        - la confiance du meilleur candidat normalisée par le seuil de décision,
          qui garantit que la barre atteint 100 % au moment où l'IA tranche.
        """
        threshold = self.PROBABILITY_THRESHOLD
        threshold_progress = (
            min(1.0, best_prob / threshold) if threshold > 0 else min(1.0, best_prob)
        )

        reactive = 0.0
        positive = probs[probs > 0]
        n = probs.size
        if positive.size and n > 1:
            entropy = float(-np.sum(positive * np.log(positive)))
            max_entropy = float(np.log(n))
            if max_entropy > 0:
                info_gained = 1.0 - entropy / max_entropy
                reactive = float(np.sqrt(max(0.0, min(1.0, info_gained))))

        return float(min(1.0, max(reactive, threshold_progress)))

    # --- RL Strategy Implementation ---

    def _start_rl_game(self, catalog_db: List[Dict]) -> AkinetixGameState:
        env = AkinetixRLEnvironment(catalog_db)
        # Simulation d'une action initiale (gain d'info max)
        action_idx = self._rl_get_best_action(env)
        next_attr = env.attributes[action_idx]

        return AkinetixGameState(
            history=[],
            current_q=self._rl_format_question(next_attr),
            current_attr=next_attr,
            game_over=False,
            ai_guess=None,
            probs=[],
            asked_attrs=[],
        )

    def _process_rl_answer(
        self, catalog_db: List[Dict], state: AkinetixGameState, raw_answer: str
    ) -> AkinetixGameState:
        # Simplification: l'env RL est stateless ici, on simule le filtrage
        asked_attrs = state.asked_attrs
        if state.current_attr:
            asked_attrs.append(state.current_attr)

        state.history.append(
            AkinetixQuestion(q=state.current_q, a=raw_answer, attr=state.current_attr)
        )
        steps = len(state.history)

        # Reconstruire un env partiel pour la décision
        env = AkinetixRLEnvironment(catalog_db)
        # On réduit le pool de candidats manuellement pour l'heuristique
        filtered_candidates = self._rl_filter_candidates(
            catalog_db, state.history, asked_attrs
        )
        env.active_candidates = filtered_candidates

        pool_size = len(filtered_candidates)

        if pool_size <= 1 or steps >= 20:
            best_match = (
                filtered_candidates[0] if filtered_candidates else catalog_db[0]
            )
            state.current_q = f"L'IA prédictive pense à : {best_match['title']}"
            state.ai_guess = best_match["title"]
            state.game_over = True
        else:
            action_idx = self._rl_get_best_action(env)
            next_attr = env.attributes[action_idx]
            state.current_q = self._rl_format_question(next_attr)
            state.current_attr = next_attr
            state.asked_attrs = asked_attrs

        return state

    def _rl_get_best_action(self, env: AkinetixRLEnvironment) -> int:
        best_action = 0
        max_gain = -1.0
        sample_size = min(20, len(env.attributes))
        indices = np.random.choice(len(env.attributes), sample_size, replace=False)
        for idx in indices:
            gain = self._rl_simulate_info_gain(env, idx)
            if gain > max_gain:
                max_gain = gain
                best_action = idx
        return best_action

    def _rl_simulate_info_gain(
        self, env: AkinetixRLEnvironment, action_idx: int
    ) -> float:
        attr = env.attributes[action_idx]
        attr_type, attr_val = attr.split(":", 1)
        count = sum(
            1
            for item in env.active_candidates
            if self._rl_check_attr(item, attr_type, attr_val)
        )
        ratio = count / len(env.active_candidates) if env.active_candidates else 0
        return 1.0 - abs(0.5 - ratio)

    def _rl_check_attr(self, item, attr_type, attr_val):
        if attr_type == "genre":
            return attr_val in item.get("genres", [])
        if attr_type == "tag":
            return attr_val in item.get("micro_tags", [])
        if attr_type == "studio":
            return attr_val in item.get("studios", [])
        return False

    def _rl_filter_candidates(
        self, db: List[Dict], history: List[Any], asked_attrs: List[str]
    ) -> List[Dict]:
        # Filtrage réel basé sur l'historique des réponses utilisateur
        candidates = db
        for i, question_obj in enumerate(history):
            if i >= len(asked_attrs):
                break
            attr = asked_attrs[i]
            if ":" not in attr:
                continue
            attr_type, attr_val = attr.split(":", 1)
            raw_ans = question_obj.a.upper()

            if raw_ans == "OUI":
                candidates = [
                    c for c in candidates if self._rl_check_attr(c, attr_type, attr_val)
                ]
            elif raw_ans == "NON":
                candidates = [
                    c
                    for c in candidates
                    if not self._rl_check_attr(c, attr_type, attr_val)
                ]

        return candidates if candidates else db[:1]

    def _rl_format_question(self, attribute: str) -> str:
        return self._question_for(attribute)
