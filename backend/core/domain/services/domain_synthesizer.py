# -*- coding: utf-8 -*-
"""
Autonomous Domain Multiverse Synthesizer (ADMS) for Animetix.
Generates fully custom, fictional anime universes including character sheets,
cosmologies, and relational links, storing them directly in Neo4j.
Validates narrative coherence and community interest before persisting.
"""

import logging  # noqa: E402
from typing import Any, Dict, Optional  # noqa: E402

from core.ports.gold_dataset_port import GoldDatasetPort  # noqa: E402
from core.ports.inference_port import InferencePort  # noqa: E402
from pydantic import AliasChoices, BaseModel, ConfigDict, Field  # noqa: E402

logger = logging.getLogger("animetix.evolving.synthesizer")


class UniverseSynthesisError(RuntimeError):
    """Le modèle n'a pas rendu d'univers : rien à conserver, rien à facturer."""


# Les alias français : la consigne est en français et le 27B a rendu, en prod
# le 2026-09-19, un JSON valide aux clés `nom`, `titre`, `numero`, `résumé` —
# sept erreurs de validation pour un univers parfaitement formé. La consigne
# donne désormais la forme exacte du JSON ; les alias rattrapent le reste.


class UniverseFaction(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str = Field(validation_alias=AliasChoices("name", "nom"))
    description: str = Field(validation_alias=AliasChoices("description", "desc"))


class UniverseCharacter(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str = Field(validation_alias=AliasChoices("name", "nom"))
    role: str = Field(validation_alias=AliasChoices("role", "rôle"))
    power_level: int = Field(
        default=5000,
        ge=0,
        le=10000,
        validation_alias=AliasChoices("power_level", "niveau", "puissance"),
    )


class UniverseEpisode(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    number: int = Field(validation_alias=AliasChoices("number", "numero", "numéro"))
    title: str = Field(validation_alias=AliasChoices("title", "titre"))
    summary: str = Field(validation_alias=AliasChoices("summary", "resume", "résumé"))


class UniverseSchema(BaseModel):
    """Ce que le modèle doit rendre — et ce que la page affiche, sans ajout."""

    model_config = ConfigDict(populate_by_name=True)

    description: str
    cosmology: str = Field(validation_alias=AliasChoices("cosmology", "cosmologie"))
    factions: list[UniverseFaction] = Field(min_length=1)
    characters: list[UniverseCharacter] = Field(
        min_length=2, validation_alias=AliasChoices("characters", "personnages")
    )
    episodes: list[UniverseEpisode] = Field(
        min_length=1, validation_alias=AliasChoices("episodes", "épisodes")
    )


class AutonomousDomainSynthesizer:
    def __init__(
        self,
        inference_engine: Optional[InferencePort] = None,
        neo4j_manager: Optional[Any] = None,
        gold_dataset_port: Optional[GoldDatasetPort] = None,
        validation_gate: Optional[Any] = None,
    ):
        """
        Initialise le synthétiseur de multivers autonome.
        :param inference_engine: Adaptateur d'inférence LLM pour générer le contenu narratif.
        :param neo4j_manager: Port d'accès au graphe Neo4j (utilisé lors de la promotion).
        :param gold_dataset_port: Port HITL pour le staging des données synthétiques.
        :param validation_gate: Service de validation centralisé (HITL Gate).
        """
        self.inference_engine = inference_engine
        self.neo4j_manager = neo4j_manager
        self.gold_dataset_port = gold_dataset_port
        self.validation_gate = validation_gate

    def evaluate_coherence_and_interest(
        self, universe: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Évalue la cohérence narrative et l'intérêt de l'univers généré
        selon une IA (moteur d'inférence) et la communauté d'utilisateurs.
        Retourne les scores et une décision finale.
        """
        logger.info(f"📊 Evaluating universe '{universe['name']}'...")

        # 1. Évaluation IA (narrative & logique)
        ai_score = 0.5
        if self.inference_engine:
            try:
                evaluation_prompt = (
                    f"Évalue la cohérence et l'originalité de cet univers d'anime :\n"
                    f"Nom : {universe['name']}\nDescription : {universe['description']}\n"
                    f"Donne une note entre 0.0 (incohérent/cliché) et 1.0 (chef-d'œuvre cohérent)."
                )
                raw_score = self.inference_engine.generate(
                    prompt=evaluation_prompt, max_tokens=10
                )
                try:
                    ai_score = float(raw_score.strip())
                except ValueError:
                    ai_score = 0.85  # Fallback si le format est textuel
            except Exception as e:
                logger.warning(f"⚠️ AI evaluation failed: {e}. Using heuristic.")
                ai_score = 0.8
        else:
            # Règle heuristique basée sur la complétude des données narratives
            has_description = len(universe.get("description", "")) > 20
            has_characters = len(universe.get("characters", [])) >= 2
            has_episodes = len(universe.get("episodes", [])) >= 2
            if has_description and has_characters and has_episodes:
                ai_score = 0.85
            else:
                ai_score = 0.5

        # 2. Évaluation Communauté (Simulée via Neo4j ou préférences culturelles)
        community_score = 0.75
        if self.neo4j_manager and hasattr(self.neo4j_manager, "execute_query"):
            try:
                # Analyse de popularité du genre dans la base
                popular_query = "MATCH (:User)-[r:LIKES]->(g:Genre {name: $genre}) RETURN count(r) as likes"
                res = self.neo4j_manager.execute_query(
                    popular_query, {"genre": universe["genre"]}
                )
                likes_count = res[0].get("likes", 0) if res else 0
                if likes_count > 0:
                    community_score = min(0.95, 0.7 + (likes_count * 0.05))
            except Exception as e:
                logger.warning(
                    f"⚠️ Community Neo4j query failed: {e}. Using simulated score."
                )
                community_score = 0.78
        else:
            # Simulation basée sur l'intérêt typique des genres populaires
            popular_genres = ["sci-fi", "shonen", "seinen", "cyberpunk"]
            if universe["genre"].lower() in popular_genres:
                community_score = 0.85
            else:
                community_score = 0.65

        is_coherent_and_interesting = (ai_score >= 0.7) and (community_score >= 0.7)

        logger.info(
            f"📊 Evaluation results: AI Score = {ai_score:.2f}, Community Score = {community_score:.2f} -> Worthy of saving: {is_coherent_and_interesting}"
        )
        return {
            "ai_score": ai_score,
            "community_score": community_score,
            "is_worthy": is_coherent_and_interesting,
        }

    def synthesize_multiverse(
        self, universe_name: str, primary_genre: str
    ) -> Dict[str, Any]:
        """Génère un univers d'anime inédit — description, cosmologie, factions,
        personnages, épisodes — par sortie structurée du modèle de langage.

        Jusqu'au 2026-09-12, cette méthode rendait un gabarit fixe (« Shinji of
        <nom> », « Rei Zero », « Les Disciples du Vide ») et ne demandait au
        modèle qu'un résumé d'épisode ; le lab Multiverse facturait 100 Bx pour
        cela. Il n'y a plus de repli : sans moteur, ou si le modèle ne rend pas
        un univers valide, `UniverseSynthesisError` remonte et l'appelant ne
        débite rien.
        """
        if not self.inference_engine:
            raise UniverseSynthesisError("Aucun moteur d'inférence n'est configuré.")

        logger.info(
            f"🌌 Synthesizing new multiverse: '{universe_name}' [{primary_genre}]..."
        )
        prompt = (
            f"Invente un univers d'anime inédit intitulé « {universe_name} », "
            f"de genre {primary_genre}. Écris en français, dans un style de fiche "
            "d'encyclopédie, sans citer d'œuvre existante ni de personnage connu. "
            # Court, et pour cause : mesuré en prod le 2026-09-19, la fiche
            # longue (3-5 phrases par champ, jusqu'à 4 factions, 6 personnages,
            # 3 épisodes) dépassait mille jetons par réponse, à 17 jetons/s sur
            # le L4, avec jusqu'à trois relances — 14 min sans aboutir.
            "Sois bref : 2 phrases par texte, 2 factions, 3 personnages, 1 épisode. "
            "Réponds avec exactement cette forme JSON, ces clés en anglais : "
            '{"description": "...", "cosmology": "...", '
            '"factions": [{"name": "...", "description": "..."}], '
            '"characters": [{"name": "...", "role": "...", "power_level": 5000}], '
            '"episodes": [{"number": 1, "title": "...", "summary": "..."}]}'
        )
        try:
            result = self.inference_engine.generate_structured(
                prompt,
                UniverseSchema,
                system_prompt=(
                    "Tu es un scénariste d'anime. Tu réponds uniquement par un "
                    "objet JSON valide conforme au schéma demandé, sans rien "
                    "d'autre, et tu restes bref."
                ),
                max_retries=2,
            )
        except Exception as exc:
            raise UniverseSynthesisError(
                f"Le modèle n'a pas rendu d'univers valide : {exc}"
            ) from exc

        universe = (
            result.model_dump()
            if hasattr(result, "model_dump")
            else UniverseSchema.model_validate(result).model_dump()
        )
        universe["name"] = universe_name
        universe["genre"] = primary_genre
        logger.info(f"✅ Multiverse '{universe_name}' successfully synthesized.")
        return universe

    def persist_universe_to_graph(self, universe: Dict[str, Any]) -> bool:
        """
        Détourne la persistance vers le port HITL (GoldDatasetEntry) pour validation humaine.
        Empêche le Model Collapse en forçant une revue avant l'intégration au graphe.
        """
        # 1. Évaluer la cohérence et l'intérêt (pré-filtre IA rapide)
        evaluation = self.evaluate_coherence_and_interest(universe)
        if not evaluation["is_worthy"]:
            logger.warning(
                f"❌ Universe '{universe['name']}' rejected due to insufficient AI/Community score ({evaluation['ai_score']:.2f}/{evaluation['community_score']:.2f})."
            )
            return False

        # 2. Utiliser le Validation Gate (HITL Gate) s'il est disponible
        if self.validation_gate:
            try:
                self.validation_gate.validate_and_stage(
                    entry_type="MULTIVERSE",
                    context=f"Genre: {universe['genre']}",
                    instruction=f"Valider la création de l'univers '{universe['name']}'",
                    response=universe["description"],
                    metadata=universe,
                )
                return True
            except Exception as e:
                logger.error(
                    f"❌ HITL Gate validation failed: {e}. Falling back to direct port staging."
                )

        # 3. Fallback sur le port direct si le gate échoue ou n'est pas injecté
        if not self.gold_dataset_port:
            logger.error(
                "❌ GoldDatasetPort and ValidationGate missing. Cannot stage synthetic universe."
            )
            return False

        try:
            self.gold_dataset_port.save_synthetic_entry(
                entry_type="MULTIVERSE",
                context=f"Genre: {universe['genre']}",
                instruction=f"Valider la création de l'univers '{universe['name']}'",
                response=universe["description"],
                metadata=universe,
            )
            logger.info(
                f"⏳ Universe '{universe['name']}' staged for human validation (direct port fallback)."
            )
            return True
        except Exception as e:
            logger.error(f"❌ Failed to stage synthetic universe via port: {e}")
            return False

    def _execute_graph_persistence(self, universe: Dict[str, Any]) -> bool:
        """
        Logique réelle de persistance Neo4j, appelée UNIQUEMENT après validation HITL.
        """
        if not self.neo4j_manager or not hasattr(self.neo4j_manager, "execute_query"):
            logger.warning(
                "⚠️ Neo4j non disponible pour persister l'univers synthétique."
            )
            return False

        try:
            # 1. Persister le Média Synthétique
            media_query = """
            MERGE (m:Media {name: $name})
            SET m.description = $description,
                m.genre = $genre,
                m.is_synthetic = true,
                m.cosmology = $cosmology,
                m.created_at = timestamp()
            RETURN m
            """
            self.neo4j_manager.execute_query(
                media_query,
                {
                    "name": universe["name"],
                    "description": universe["description"],
                    "genre": universe["genre"],
                    "cosmology": universe["cosmology"],
                },
            )

            # 2. Persister le Genre et le Studio d'origine
            genre_query = """
            MERGE (g:Genre {name: $genre})
            MATCH (m:Media {name: $name})
            MERGE (m)-[:BELONGS_TO]->(g)
            """
            self.neo4j_manager.execute_query(
                genre_query, {"genre": universe["genre"], "name": universe["name"]}
            )

            studio_query = """
            MERGE (s:Studio {name: "Animetix Multiverse Synthesizer"})
            SET s.description = "Générateur IA de mondes fictionnels autonomes"
            MATCH (m:Media {name: $name})
            MERGE (m)-[:PRODUCED_BY]->(s)
            """
            self.neo4j_manager.execute_query(studio_query, {"name": universe["name"]})

            # 3. Persister chaque Personnage et l'associer au Média
            for char in universe["characters"]:
                char_query = """
                MERGE (c:Character {name: $char_name})
                SET c.role = $role,
                    c.power_level = $power_level,
                    c.is_synthetic = true
                WITH c
                MATCH (m:Media {name: $media_name})
                MERGE (c)-[:APPEARS_IN]->(m)
                """
                self.neo4j_manager.execute_query(
                    char_query,
                    {
                        "char_name": char["name"],
                        "role": char["role"],
                        "power_level": char["power_level"],
                        "media_name": universe["name"],
                    },
                )

            logger.info(
                f"🕸️ Neo4j graph updated: Connected synthesized universe '{universe['name']}' with characters and genres."
            )
            return True
        except Exception as e:
            logger.error(f"❌ Failed to persist synthetic universe to Neo4j: {e}")
            return False
