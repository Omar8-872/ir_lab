import csv
import json
import sys
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple, Union

DATA_FILE = "data/qrels.json"


def _project_base() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def _load_qrels() -> Dict[str, Set[str]]:
    p = Path(DATA_FILE)
    if not p.exists():
        p = _project_base() / DATA_FILE
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    result = {}
    for query, relevant in data.items():
        if isinstance(relevant, list):
            result[query] = set(relevant)
        elif isinstance(relevant, set):
            result[query] = relevant
        else:
            result[query] = set()
    return result


def evaluate(
    query: str,
    qrels: Dict[str, Set[str]],
    retrievals: Dict[str, List[Union[Tuple[str, float], str]]],
    k: Optional[int] = None,
) -> Dict[str, Dict[str, float]]:
    relevant_set = qrels.get(query, set())
    if not relevant_set:
        return {model: {"precision": 0.0, "recall": 0.0} for model in retrievals}
    results: Dict[str, Dict[str, float]] = {}
    for model, ranked_docs in retrievals.items():
        if k is not None:
            ranked_docs = ranked_docs[:k]
        if ranked_docs and isinstance(ranked_docs[0], tuple):
            retrieved_ids = {doc_id for doc_id, _ in ranked_docs}
        else:
            retrieved_ids = set(ranked_docs)
        num_retrieved = len(retrieved_ids)
        num_relevant_retrieved = len(retrieved_ids.intersection(relevant_set))
        precision = num_relevant_retrieved / num_retrieved if num_retrieved > 0 else 0.0
        recall = num_relevant_retrieved / len(relevant_set) if relevant_set else 0.0
        results[model] = {"precision": precision, "recall": recall}
    return results


def log_search(
    csv_path: str,
    query: str,
    model: str,
    timestamp: str,
    top_k: int,
    num_results: int,
    precision: float,
    recall: float,
    extra: Optional[Dict] = None,
) -> None:
    if getattr(sys, "frozen", False):
        base_dir = Path(sys.executable).parent
    else:
        base_dir = Path(__file__).resolve().parent.parent
    path = Path(csv_path) if csv_path else base_dir / "logs" / "search_log.csv"
    if not path.is_absolute():
        path = base_dir / path
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    _write_header_if_needed(path)
    extra_json = json.dumps(extra, ensure_ascii=False) if extra else ""
    row = (query, timestamp, model, top_k, num_results, precision, recall, extra_json)
    _append_row(path, row)


def _write_header_if_needed(csv_path: Path) -> None:
    if not csv_path.exists():
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "query",
                "timestamp",
                "model",
                "top_k",
                "num_results",
                "precision",
                "recall",
                "extra_json",
            ])


def _append_row(csv_path: Path, row: Tuple) -> None:
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(row)


if __name__ == "__main__":
    qrels = _load_qrels()
    print("Loaded qrels entries:", len(qrels))
    mock_retrieval = {
        "Boolean": [("doc1", 1.0), ("doc3", 0.9), ("doc5", 0.8)],
        "TF-IDF+Cosine": [("doc1", 0.95), ("doc3", 0.92), ("doc5", 0.88)],
        "BM25": [("doc1", 1.0), ("doc3", 0.96), ("doc5", 0.94)],
    }
    metrics = evaluate("information retrieval", qrels, mock_retrieval)
    print(metrics)