"""Measure whole-file retrieval, then score analysis with the retrieved context."""

import argparse
import hashlib
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from pydantic import Field, TypeAdapter

EXERCISE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EXERCISE_DIR.parent / "exercise-02"))

from context_data import Artifact, ContextBenchmark, load_benchmark
from context_eval import CONTEXT_PROMPT, DEFAULT_MODEL, OLLAMA_OPTIONS, ollama_invoker

from baseline_eval import main as run_evaluation, save_report
from evaluation import NonBlank, StrictModel, execution_error_details, rate

EMBEDDING_MODEL = "embeddinggemma"
QUESTION_FILE = EXERCISE_DIR / "questions.json"
STOP_WORDS = set("a an and are as at by does for in is it of on or the this to was what where which with".split())


class Question(StrictModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    case_id: NonBlank
    text: NonBlank
    expected_artifacts: list[str] = Field(min_length=1)


def load_questions(path: Path, benchmark: ContextBenchmark) -> list[Question]:
    questions = TypeAdapter(list[Question]).validate_json(path.read_bytes())
    if not questions:
        raise ValueError("At least one retrieval question is required")
    if len({item.id for item in questions}) != len(questions):
        raise ValueError("Question IDs must be unique")
    cases = {item.case_id for item in questions}
    if len(cases) != len(questions) or not cases <= {case.id for case in benchmark.manifest.cases}:
        raise ValueError("Questions must reference distinct benchmark cases")
    for item in questions:
        if len(set(item.expected_artifacts)) != len(item.expected_artifacts):
            raise ValueError(f"{item.id} has duplicate expected artifacts")
        if not set(item.expected_artifacts) <= benchmark.artifacts.keys():
            raise ValueError(f"{item.id} references an unknown artifact")
    return questions


def terms(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.casefold())) - STOP_WORDS


def lexical_search(artifacts: list[Artifact]):
    # Both methods index the same text for each whole-file artifact.
    index = [(artifact.id, terms(artifact.search_text)) for artifact in artifacts]

    def search(query: str, k: int) -> list[str]:
        query_terms = terms(query)
        ranked = sorted((-len(query_terms & words), name) for name, words in index)
        return [name for score, name in ranked[:k] if score < 0]

    return search


def semantic_search(artifacts: list[Artifact], embeddings=None):
    from langchain_community.vectorstores import FAISS
    from langchain_core.documents import Document

    if embeddings is None:
        from langchain_ollama import OllamaEmbeddings

        embeddings = OllamaEmbeddings(model=EMBEDDING_MODEL)
    documents = [
        Document(page_content=artifact.search_text, metadata={"artifact_id": artifact.id})
        for artifact in artifacts
    ]
    index = FAISS.from_documents(documents, embeddings, ids=[artifact.id for artifact in artifacts])

    def search(query: str, k: int) -> list[str]:
        return [doc.metadata["artifact_id"] for doc in index.similarity_search(query, k=k)]

    return search


def score_retrieval(retrieved: list[str], expected: list[str]) -> dict:
    if len(set(retrieved)) != len(retrieved) or len(set(expected)) != len(expected):
        raise ValueError("Retrieval metrics require unique artifact IDs")
    relevant = set(expected)
    matched = [name for name in retrieved if name in relevant]
    missed = [name for name in expected if name not in retrieved]
    return {
        "relevant_retrieved": matched,
        "relevant_missed": missed,
        "precision": rate(len(matched), len(retrieved)),
        "recall": rate(len(matched), len(expected)),
    }


def run_strategy(make_search, artifacts: list[Artifact], questions: list[Question], k: int) -> dict:
    started = perf_counter()
    index_error = None
    try:
        search = make_search(artifacts)
    except Exception as exc:
        index_error = execution_error_details(exc)
    index_seconds = perf_counter() - started

    known_ids = {item.id for item in artifacts}
    rows = []
    for item in questions:
        row = {
            "question_id": item.id,
            "question": item.text,
            "case_id": item.case_id,
            "expected_artifacts": item.expected_artifacts,
            "retrieved_artifacts": None,
            "metrics": None,
            "retrieval_seconds": None,
            "error": None,
        }
        if index_error:
            row["error"] = {"stage": "index", **index_error}
        else:
            query_started = perf_counter()
            try:
                # Relevance judgments are used only after the search returns.
                try:
                    retrieved = search(item.text, k)
                finally:
                    row["retrieval_seconds"] = perf_counter() - query_started
                if len(retrieved) > k or not set(retrieved) <= known_ids:
                    raise ValueError("Search returned invalid artifact IDs")
                row["metrics"] = score_retrieval(retrieved, item.expected_artifacts)
                row["retrieved_artifacts"] = retrieved
            except Exception as exc:
                row["error"] = {"stage": "search", **execution_error_details(exc)}
        rows.append(row)
    return {"index_seconds": index_seconds, "questions": rows}


def print_retrieval(strategy: str, report: dict) -> None:
    print(f"\n{strategy} index setup: {report['index_seconds']:.2f}s")
    for row in report["questions"]:
        if error := row["error"]:
            duration = row["retrieval_seconds"]
            elapsed = f" in {duration:.3f}s" if duration is not None else ""
            reason = error.get("provider_code", error["type"])
            print(f"  {row['question_id']}: {error['stage']} failed{elapsed} ({reason})")
            continue
        metrics = row["metrics"]
        print(
            f"  {row['question_id']}: {row['retrieval_seconds']:.3f}s | "
            f"retrieved {', '.join(row['retrieved_artifacts']) or 'none'} | "
            f"relevant {', '.join(metrics['relevant_retrieved']) or 'none'} | "
            f"missed {', '.join(metrics['relevant_missed']) or 'none'}"
        )
        for key in ("precision", "recall"):
            metric = metrics[key]
            value = "undefined" if metric["value"] is None else f"{metric['value']:.1%}"
            print(f"    {key}: {value} ({metric['numerator']}/{metric['denominator']})")


class RetrievalUnavailable(RuntimeError):
    """A failed search cannot supply context for the corresponding model call."""


def downstream_invoker(model_id, prompt, aws_configuration):
    invoke = ollama_invoker(model_id, prompt)

    def classify(sample):
        if sample.context is None:
            raise RetrievalUnavailable()
        return invoke(sample)

    return classify


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path, help="New directory for saved reports")
    parser.add_argument("--k", default=2, type=int, help="Maximum whole files per query")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Ollama model for downstream analysis")
    parser.add_argument("--retrieval-only", action="store_true", help="Skip downstream analysis")
    parser.add_argument("--lexical-only", action="store_true", help="Run the offline lexical demo only")
    args = parser.parse_args(argv)
    try:
        benchmark = load_benchmark()
        questions = load_questions(QUESTION_FILE, benchmark)
        if not 1 <= args.k <= len(benchmark.artifacts):
            raise ValueError(f"--k must be between 1 and {len(benchmark.artifacts)}")
        args.output_dir.mkdir(parents=True, exist_ok=False)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    identity = benchmark.identity([item.model_dump(mode="json") for item in questions])
    strategies = {"lexical": lexical_search}
    if not args.lexical_only:
        strategies["semantic"] = semantic_search
    results = {
        method: run_strategy(search, list(benchmark.artifacts.values()), questions, args.k)
        for method, search in strategies.items()
    }
    for method, result in results.items():
        print_retrieval(method, result)
    retrieval_path = args.output_dir / "retrieval.json"
    try:
        save_report(retrieval_path, {
            "report_version": 1,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "benchmark_sha256": hashlib.sha256(identity).hexdigest(),
            "retrieval_unit": "whole_file",
            "top_k": args.k,
            "embedding_model": EMBEDDING_MODEL if "semantic" in strategies else None,
            "strategies": results,
        })
    except OSError as exc:
        parser.error(str(exc))
    print(f"\nRetrieval report saved to {retrieval_path}")

    failed = any(row["error"] for report in results.values() for row in report["questions"])
    if not (args.retrieval_only or args.lexical_only):
        questions_by_case = {item.case_id: item.text for item in questions}
        for method, report in results.items():
            supplied = {row["case_id"]: row["retrieved_artifacts"] for row in report["questions"]}
            dataset = benchmark.evaluation_dataset(supplied, questions_by_case)
            status = run_evaluation(
                ["--model", args.model, "--output", str(args.output_dir / f"{method}-analysis.json")],
                default_prompt=CONTEXT_PROMPT,
                make_invoker=downstream_invoker,
                inference_configuration=OLLAMA_OPTIONS,
                benchmark=(dataset, identity),
                report_metadata={
                    "provider": "ollama",
                    "execution_configuration": {"retrieval_strategy": method, "top_k": args.k},
                    "supplied_artifacts": supplied,
                },
            )
            failed = failed or bool(status)
    return int(failed)


if __name__ == "__main__":
    if sys.platform == "darwin":
        # Match the course's FAISS/OpenMP workaround on macOS.
        os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    raise SystemExit(main())
