import re
from typing import Dict, List

import numpy as np
from core.utils.lazy_import import lazy_import

# Lazy import for sklearn's TfidfVectorizer
sklearn_text = lazy_import("sklearn.feature_extraction.text")
TfidfVectorizer = sklearn_text.TfidfVectorizer


def _titles_of(item: Dict) -> List[str]:
    """Les formes du titre qu'un visiteur peut citer, normalisées et dédoublonnées."""
    seen: List[str] = []
    for key in ("title", "name", "title_english"):
        value = _normalize(str(item.get(key) or ""))
        if value and value not in seen:
            seen.append(value)
    return seen


def _normalize(text: str) -> str:
    """Minuscules, tout ce qui n'est pas lettre ou chiffre devient un espace :
    « Monster d'Urasawa » → « monster d urasawa », « Re:Monster » → « re monster »."""
    return " ".join(re.sub(r"[^\w]+", " ", text.lower()).split())


class HybridSearchIndex:
    """
    Gère l'indexation lexicale (BM25/TF-IDF) avec support du RAG Hiérarchique
    et du Contextual Retrieval.
    """

    def __init__(self):
        self.vectorizer = TfidfVectorizer(use_idf=True, smooth_idf=True)
        self.matrix = None
        self.chunks = []
        self.parent_child_map = {}
        self._context_headers = {}
        # Titres normalisés (titre + titre anglais), alignés sur chunks : un
        # visiteur écrit « Fullmetal Alchemist Brotherhood », pas « Hagane no
        # Renkinjutsushi » (1 573 animes sur 2 181 ont un titre anglais distinct).
        self._chunk_titles: List[List[str]] = []

    def is_initialized(self) -> bool:
        return self.matrix is not None

    def initialize(self, items: List[Dict], media_type: str):
        """Construit l'index à partir d'une liste de médias."""
        documents = []
        for item in items:
            context_header = self._generate_context_header(item, media_type)

            title = item.get("title") or item.get("name") or ""
            desc = item.get("description") or item.get("clean_description") or ""
            full_text = f"{title} {desc}"
            item_chunks = self._chunk_text(full_text, size=300)

            for chunk in item_chunks:
                contextual_chunk = (context_header + chunk).lower()
                self.parent_child_map[contextual_chunk] = item
                documents.append(contextual_chunk)
                self._chunk_titles.append(_titles_of(item))

        if documents:
            self.matrix = self.vectorizer.fit_transform(documents)
            self.chunks = documents

    # Vu en prod le 2026-09-20 : « Pourquoi Monster d'Urasawa est-il un
    # chef-d'œuvre ? » rendait Monster Musume, Re:Monster, Pocket Monsters —
    # le mot « monster » y revient sans cesse — et jamais MONSTER, dont le
    # synopsis ne répète pas son titre. Un titre ENTIER cité dans la question
    # pèse plus que n'importe quelle fréquence de mot : bonus au-dessus de tout
    # score TF-IDF (borné par 1), croissant avec la longueur du titre pour que
    # « Monster Musume no Iru Nichijou » l'emporte sur « Monster » quand les
    # deux sont cités.
    TITLE_BONUS = 1.0
    TITLE_BONUS_PER_TOKEN = 0.01

    def _scores(self, query: str) -> np.ndarray:
        query_vec = self.vectorizer.transform([query.lower()])
        scores = (self.matrix * query_vec.T).toarray().flatten()
        padded = f" {_normalize(query)} "
        for i, titles in enumerate(self._chunk_titles):
            hit = max(
                (len(t.split()) for t in titles if t and f" {t} " in padded),
                default=0,
            )
            if hit:
                scores[i] += self.TITLE_BONUS + self.TITLE_BONUS_PER_TOKEN * hit
        return scores

    def search(self, query: str, limit: int = 10) -> List[Dict]:
        """Exécute une recherche lexicale et retourne les parents uniques."""
        if not self.is_initialized():
            return []

        scores = self._scores(query)

        top_indices = np.argsort(scores)[::-1][: limit * 2]

        seen_parents = set()
        results = []
        for i in top_indices:
            if scores[i] <= 0:
                continue
            chunk = self.chunks[i]
            parent = self.parent_child_map.get(chunk)
            if parent and parent["id"] not in seen_parents:
                results.append(parent)
                seen_parents.add(parent["id"])
                if len(results) >= limit:
                    break

        return results

    def search_with_scores(self, query: str, limit: int = 20) -> List[tuple]:
        """Exécute une recherche lexicale et retourne les parents avec leurs scores bruts."""
        if not self.is_initialized():
            return []

        scores = self._scores(query)

        top_indices = np.argsort(scores)[::-1][: limit * 2]

        seen_parents = set()
        results = []
        for i in top_indices:
            if scores[i] <= 0:
                continue
            chunk = self.chunks[i]
            parent = self.parent_child_map.get(chunk)
            if parent and parent["id"] not in seen_parents:
                results.append((parent, float(scores[i])))
                seen_parents.add(parent["id"])
                if len(results) >= limit:
                    break

        return results

    @staticmethod
    def reciprocal_rank_fusion(
        lexical_list: List[Dict], semantic_list: List[Dict], k: int = 60
    ) -> List[Dict]:
        """Fusionne deux listes de résultats en utilisant le Reciprocal Rank Fusion (RRF)."""
        rrf_scores: Dict[str, float] = {}
        doc_map: Dict[str, Dict] = {}

        def get_doc_id(doc):
            return str(doc.get("id") or doc.get("external_id") or "")

        for rank, doc in enumerate(lexical_list):
            doc_id = get_doc_id(doc)
            if not doc_id:
                continue
            doc_map[doc_id] = doc
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + 1.0 / (k + rank + 1)

        for rank, doc in enumerate(semantic_list):
            doc_id = get_doc_id(doc)
            if not doc_id:
                continue
            doc_map[doc_id] = doc
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + 1.0 / (k + rank + 1)

        sorted_docs = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
        return [doc_map[doc_id] for doc_id, score in sorted_docs]

    def _generate_context_header(self, item: Dict, media_type: str) -> str:
        title = item.get("title") or item.get("name", "Inconnu")
        key = f"{media_type}:{title}"

        if key in self._context_headers:
            return self._context_headers[key]

        context = f"[Document: {title} | Type: {media_type}] "
        genres = item.get("genres", [])[:2]
        if genres:
            context += f"Genre: {', '.join(genres)}. "
        # Les tags AniList (« Philosophy », « Medicine », « Police »…) portent
        # le thème que ni le titre ni le synopsis ne nomment ; présents sur
        # 2 159 animes sur 2 181 et 4 182 mangas sur 4 542 (mesuré 2026-09-20).
        tags = [
            t if isinstance(t, str) else str((t or {}).get("name") or "")
            for t in (item.get("tags") or [])[:6]
        ]
        tags = [t for t in tags if t]
        if tags:
            context += f"Tags: {', '.join(tags)}. "

        self._context_headers[key] = context
        return context

    def _chunk_text(self, text: str, size: int) -> List[str]:
        """Découpage intelligent par phrases sémantiquement cohérentes."""
        import re  # noqa: E402

        sentence_end = re.compile(r"(?<=[.!?])\s+")
        sentences = sentence_end.split(text)

        chunks: List[str] = []
        current_chunk: List[str] = []
        current_length = 0

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue

            if current_length + len(sentence) > size and current_chunk:
                chunks.append(" ".join(current_chunk))
                current_chunk = [sentence]
                current_length = len(sentence)
            else:
                current_chunk.append(sentence)
                current_length += len(sentence) + 1

        if current_chunk:
            chunks.append(" ".join(current_chunk))

        return chunks
