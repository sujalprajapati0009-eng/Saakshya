"""Hybrid retrieval: BM25 (exact terms) + dense vectors (meaning) + identifier boost.

Dense vectors use sentence-transformers when installed (EMBEDDING_BACKEND=auto), otherwise a
TF-IDF vector model, so the project runs on any laptop without a GPU or big downloads."""
import logging
import math
import threading
from dataclasses import dataclass

import numpy as np
from rank_bm25 import BM25Okapi
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .extract import STOPWORDS, entity_tokens, extract_datetimes, extract_entities, stem, words
from .models import Chunk, Document

log = logging.getLogger("forensicquery.retrieval")

_st_model = None
_st_failed = False
_lock = threading.Lock()


def _sentence_model():
    global _st_model, _st_failed
    if config.EMBEDDING_BACKEND == "tfidf" or _st_failed:
        return None
    if _st_model is None:
        try:
            from sentence_transformers import SentenceTransformer
            _st_model = SentenceTransformer(config.EMBEDDING_MODEL)
            log.info("Loaded embedding model %s", config.EMBEDDING_MODEL)
        except Exception as exc:  # not installed or no internet for the first download
            if config.EMBEDDING_BACKEND == "sentence-transformers":
                log.warning("sentence-transformers unavailable (%s); falling back to TF-IDF", exc)
            _st_failed = True
            return None
    return _st_model


def embedding_backend_name() -> str:
    return "sentence-transformers" if _sentence_model() is not None else "tfidf"


def index_tokens(text: str) -> list[str]:
    toks = [stem(w) for w in words(text) if w not in STOPWORDS]
    return toks + entity_tokens(text)


def query_keywords(question: str) -> tuple[list[str], list[str]]:
    """Content keywords (stemmed) and entity/date tokens of a question.
    Words that are part of a recognised date or identifier are replaced by its normalised token."""
    q = question
    for _, _, raw, _ in extract_datetimes(question):
        q = q.replace(raw, " ")
    for _, _, raw in extract_entities(question):
        q = q.replace(raw, " ")
    kws = []
    for w in words(q):
        if w in STOPWORDS or len(w) < 2:
            continue
        s = stem(w)
        if s not in kws:
            kws.append(s)
    ents = list(dict.fromkeys(entity_tokens(question)))
    return kws, ents


@dataclass
class Hit:
    chunk_id: int
    document_id: int
    filename: str
    doc_type: str
    locator: str
    text: str
    sha256: str
    score: float
    bm25: float
    dense: float
    entity_matches: int


class CaseIndex:
    def __init__(self, db: Session, case_id: int):
        rows = db.execute(
            select(Chunk, Document).join(Document, Chunk.document_id == Document.id)
            .where(Chunk.case_id == case_id).order_by(Chunk.id)
        ).all()
        self.case_id = case_id
        self.meta = [(c.id, d.id, d.filename, d.doc_type, c.locator, c.text, d.sha256) for c, d in rows]
        self.tokens = [index_tokens(f"{d.filename} {c.text}") for c, d in rows]
        self.token_sets = [set(t) for t in self.tokens]
        self.n = len(self.meta)
        df: dict[str, int] = {}
        for ts in self.token_sets:
            for t in ts:
                df[t] = df.get(t, 0) + 1
        self.df = df
        self.max_idf = math.log(1 + self.n) + 1.0
        self.bm25 = BM25Okapi(self.tokens) if self.n else None
        self.backend = "none"
        self.vectors = None
        self._tfidf = None
        if self.n:
            texts = [f"{m[2]}: {m[5]}" for m in self.meta]
            model = _sentence_model()
            if model is not None:
                self.backend = "sentence-transformers"
                self.vectors = np.asarray(model.encode(texts, normalize_embeddings=True, batch_size=32))
            else:
                from sklearn.feature_extraction.text import TfidfVectorizer
                self.backend = "tfidf"
                self._tfidf = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1)
                self.vectors = self._tfidf.fit_transform(texts)

    def idf(self, tok: str) -> float:
        return math.log(1 + self.n / (1 + self.df.get(tok, 0))) + (1.0 if tok not in self.df else 0.0)

    def in_corpus(self, tok: str) -> bool:
        return tok in self.df

    def _dense_scores(self, question: str) -> np.ndarray:
        if self.backend == "sentence-transformers":
            qv = _sentence_model().encode([question], normalize_embeddings=True)[0]
            return self.vectors @ qv
        qv = self._tfidf.transform([question])
        return (self.vectors @ qv.T).toarray().ravel()

    def search(self, question: str, top_k: int) -> list[Hit]:
        if not self.n:
            return []
        q_tokens = index_tokens(question)
        bm = np.asarray(self.bm25.get_scores(q_tokens), dtype=float) if q_tokens else np.zeros(self.n)
        bm_norm = bm / bm.max() if bm.max() > 0 else bm
        dense = np.clip(self._dense_scores(question), 0, 1)
        dense_norm = dense / dense.max() if dense.max() > 0 else dense
        _, ents = query_keywords(question)
        ent_match = np.array([sum(1 for e in ents if e in ts) for ts in self.token_sets], dtype=float)
        score = 0.5 * bm_norm + 0.5 * dense_norm + 0.35 * np.minimum(ent_match, 3)
        order = np.argsort(-score)[:top_k]
        hits = []
        for i in order:
            if score[i] <= 0:
                continue
            cid, did, fn, dt, loc, txt, sha = self.meta[i]
            hits.append(Hit(cid, did, fn, dt, loc, txt, sha, float(score[i]), float(bm[i]), float(dense[i]), int(ent_match[i])))
        return hits

    def coverage(self, question: str, chunk_text: str, filename: str = "") -> tuple[float, list[str], list[str]]:
        """IDF-weighted share of the question's key terms present in one chunk.
        Returns (coverage, missing_terms, terms_absent_from_whole_case)."""
        kws, ents = query_keywords(question)
        ctoks = set(index_tokens(f"{filename} {chunk_text}"))
        total = found = 0.0
        missing, absent = [], []
        for k in kws:
            w = self.idf(k)
            total += w
            if k in ctoks:
                found += w
            else:
                missing.append(k)
                if not self.in_corpus(k):
                    absent.append(k)
        for e in ents:
            w = 2 * self.max_idf
            total += w
            if e in ctoks:
                found += w
            else:
                missing.append(e.split("_", 2)[-1] if e.startswith("ent_") else e.replace("date_", "date "))
        return (found / total if total else 0.0), missing, absent


_cache: dict[int, CaseIndex] = {}


def get_index(db: Session, case_id: int) -> CaseIndex:
    with _lock:
        idx = _cache.get(case_id)
        if idx is None:
            idx = CaseIndex(db, case_id)
            _cache[case_id] = idx
        return idx


def invalidate(case_id: int) -> None:
    with _lock:
        _cache.pop(case_id, None)
