from core.ports.mlops_port import MlopsPort


class MlopsAdapter(MlopsPort):
    def __init__(self):
        from adapters.infrastructure.vertex_pipelines_client import (
            VertexPipelinesClient,
        )

        self.pipelines_client = VertexPipelinesClient()

    def log_dpo_preference(
        self, query: str, chosen: str, rejected: str, project_root: str
    ):
        """Pas branché : la tâche `log_dpo_preference_task` n'a jamais été
        enregistrée, aucun code n'appelle cette méthode, et la file Cloud Tasks
        n'a jamais tourné en prod (constaté le 2026-09-24). Échoue bruyamment
        plutôt que de mettre en file vers nulle part."""
        raise NotImplementedError(
            "log_dpo_preference n'est pas branché (ni tâche, ni file)."
        )

    def trigger_dpo_pipeline(self, min_samples: int = 100) -> dict:
        from pipeline.mlops.vertex_pipelines import dpo_retraining_pipeline

        return self.pipelines_client.submit_pipeline(
            pipeline_func=dpo_retraining_pipeline,
            pipeline_name="dpo-retraining",
            parameter_values={"min_samples": min_samples},
        )

    def trigger_rag_pipeline(self) -> dict:
        from pipeline.mlops.vertex_pipelines import rag_reindexing_pipeline

        return self.pipelines_client.submit_pipeline(
            pipeline_func=rag_reindexing_pipeline,
            pipeline_name="rag-reindexing",
            parameter_values={},
        )

    def trigger_star_pipeline(self) -> dict:
        from pipeline.mlops.vertex_pipelines import star_lora_pipeline

        return self.pipelines_client.submit_pipeline(
            pipeline_func=star_lora_pipeline,
            pipeline_name="star-lora-tuning",
            parameter_values={},
        )

    def list_pipeline_runs(
        self, pipeline_name: "str | None" = None, limit: int = 20
    ) -> list:
        return self.pipelines_client.list_pipeline_runs(pipeline_name, limit)
