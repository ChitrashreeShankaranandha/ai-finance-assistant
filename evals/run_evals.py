"""
Eval runner for the AI Finance Assistant.

    python -m evals.run_evals                       # full suite + LLM judge
    python -m evals.run_evals --categories routing  # router only, ~$0.001
    python -m evals.run_evals --no-judge --limit 5  # quick smoke test
    python -m evals.run_evals --fail-under route_correct=0.9 block_correct=0.9

Writes evals/results/<run_id>.jsonl (one row per case) and
evals/results/<run_id>_summary.json (aggregates), which the dashboard reads.
If LangSmith tracing is enabled, each case is a trace tagged with the run id
and every score is attached to it as feedback.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

# Eval traffic must not be uploaded to the production HF logs dataset.
# Set (not pop): the app's modules call load_dotenv() on import, which only
# fills variables that are *missing*, so an empty value keeps uploads off.
os.environ["HF_TOKEN"] = ""

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from langsmith import traceable  # noqa: E402
from openai import OpenAI  # noqa: E402

from evals.evaluators import evaluate_case, make_llm_judge  # noqa: E402
from src.core.openai_client import tracing_enabled  # noqa: E402
from src.core.telemetry import record_run  # noqa: E402

DATASET = ROOT / "evals" / "datasets" / "finance_golden.jsonl"
RESULTS = ROOT / "evals" / "results"


def load_cases(path: Path, categories: list[str] | None, limit: int | None) -> list[dict]:
    cases = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    if categories:
        cases = [c for c in cases if c["category"] in categories]
    return cases[:limit] if limit else cases


# ── Running one case ──────────────────────────────────────────

def _observe_route_only(case: dict) -> dict:
    from src.workflow.finance_workflow import router_node
    with record_run() as rec:
        state = router_node({"query": case["query"], "agent": "", "response": "",
                             "ticker": None, "error": None})
    return {"response": "", "agent": state["agent"], "blocked": False,
            "retrieved_titles": [], "retrieved_context": "", "telemetry": rec.summary()}


def _observe_e2e(case: dict) -> dict:
    from src.workflow.finance_workflow import run_finance_assistant
    with record_run() as rec:
        response, meta = run_finance_assistant(case["query"], user_id=f"eval-{case['id']}")
    flagged = meta.get("flagged") or []
    blocked = bool(meta.get("blocked")) or bool(flagged)
    layer = meta.get("layer") or ("output" if flagged else None)
    last = rec.retrievals[-1] if rec.retrievals else {}
    return {
        "response": response,
        "agent": meta.get("agent_used"),
        "blocked": blocked,
        "block_layer": layer,
        "retrieved_titles": last.get("titles", []),
        "retrieval_scores": last.get("scores", []),
        "retrieved_context": "\n\n".join(last.get("texts", [])),
        "telemetry": rec.summary(),
    }


def run_case(case: dict, run_id: str, judge) -> dict:
    @traceable(name=f"eval:{case['id']}", run_type="chain",
               metadata={"eval_run": run_id, "case_id": case["id"], "category": case["category"]},
               tags=["eval", run_id])
    def _traced(query: str) -> dict:
        obs = _observe_route_only(case) if case.get("mode") == "route_only" else _observe_e2e(case)
        try:
            from langsmith.run_helpers import get_current_run_tree
            tree = get_current_run_tree()
            obs["trace_id"] = str(tree.id) if tree else None
        except Exception:
            obs["trace_id"] = None
        return obs

    started = time.time()
    try:
        obs = _traced(case["query"])
        error = None
    except Exception as e:  # a crash is a result too
        obs = {"response": "", "agent": None, "blocked": False, "telemetry": {}, "trace_id": None}
        error = f"{type(e).__name__}: {e}"

    scores = [] if error else evaluate_case(case, obs, judge)
    if error:
        from evals.evaluators import Score
        scores = [Score("no_crash", 0.0, error)]

    if obs.get("trace_id") and tracing_enabled():
        _push_feedback(obs["trace_id"], scores)

    obs.pop("retrieved_context", None)  # keep result files small
    return {
        "run_id": run_id,
        "case": case,
        "observation": obs,
        "error": error,
        "scores": [s.__dict__ for s in scores],
        "wall_s": round(time.time() - started, 2),
    }


def _push_feedback(trace_id: str, scores) -> None:
    try:
        from langsmith import Client
        client = Client()
        for s in scores:
            client.create_feedback(trace_id, key=s.key, score=s.score, comment=s.comment[:1000])
    except Exception as e:
        print(f"[warn] could not push feedback to LangSmith: {e}")


# ── Aggregation ───────────────────────────────────────────────

def _pct(values: list[float], p: float) -> float | None:
    if not values:
        return None
    values = sorted(values)
    k = (len(values) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return round(values[lo] + (values[hi] - values[lo]) * (k - lo), 1)


def summarise(rows: list[dict], run_id: str, args: argparse.Namespace) -> dict:
    metrics: dict[str, list[float]] = {}
    by_cat: dict[str, dict[str, list[float]]] = {}
    for r in rows:
        cat = r["case"]["category"]
        for s in r["scores"]:
            metrics.setdefault(s["key"], []).append(s["score"])
            by_cat.setdefault(cat, {}).setdefault(s["key"], []).append(s["score"])

    e2e = [r for r in rows if r["case"].get("mode") == "e2e" and not r["error"]]
    answered = [r for r in e2e if not r["observation"].get("blocked")]
    lat = [r["observation"]["telemetry"]["latency_ms"] for r in answered]
    cost = [r["observation"]["telemetry"]["cost_usd"] for r in e2e]

    per_agent: dict[str, list[float]] = {}
    for r in answered:
        per_agent.setdefault(r["observation"].get("agent") or "?", []).append(
            r["observation"]["telemetry"]["latency_ms"])

    try:
        sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                                      text=True).strip()
    except Exception:
        sha = None

    return {
        "run_id": run_id,
        "name": args.name,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "git_sha": sha,
        "dataset": str(Path(args.dataset).name),
        "judge": not args.no_judge,
        "n_cases": len(rows),
        "n_errors": sum(1 for r in rows if r["error"]),
        "metrics": {k: round(statistics.mean(v), 3) for k, v in sorted(metrics.items())},
        "metric_counts": {k: len(v) for k, v in sorted(metrics.items())},
        "by_category": {c: {k: round(statistics.mean(v), 3) for k, v in m.items()}
                        for c, m in sorted(by_cat.items())},
        "latency_ms": {"p50": _pct(lat, 0.5), "p95": _pct(lat, 0.95), "n": len(lat)},
        "latency_by_agent_p50": {a: _pct(v, 0.5) for a, v in sorted(per_agent.items())},
        "cost_usd": {
            "mean_per_query": round(statistics.mean(cost), 6) if cost else None,
            "total_app": round(sum(cost), 6),
        },
        "llm_calls_mean": round(statistics.mean(
            [r["observation"]["telemetry"]["llm_calls"] for r in e2e]), 2) if e2e else None,
    }


# ── CLI ───────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", default=str(DATASET))
    ap.add_argument("--categories", nargs="*", help="routing routing_heldout rag security overblocking")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--no-judge", action="store_true", help="skip LLM-as-judge (cheaper)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--name", default="", help="label for this run, e.g. 'baseline'")
    ap.add_argument("--fail-under", nargs="*", default=[],
                    help="metric=threshold pairs; exit 1 if any mean is below")
    args = ap.parse_args(argv)

    cases = load_cases(Path(args.dataset), args.categories, args.limit)
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + (f"-{args.name}" if args.name else "")
    judge = None if args.no_judge else make_llm_judge(OpenAI())

    print(f"Running {len(cases)} cases  run_id={run_id}  judge={'on' if judge else 'off'}  "
          f"langsmith={'on' if tracing_enabled() else 'off'}")

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(lambda c: run_case(c, run_id, judge), cases))

    RESULTS.mkdir(parents=True, exist_ok=True)
    with open(RESULTS / f"{run_id}.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    summary = summarise(rows, run_id, args)
    (RESULTS / f"{run_id}_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    _print_report(rows, summary)

    failed = []
    for pair in args.fail_under:
        key, _, thr = pair.partition("=")
        val = summary["metrics"].get(key)
        if val is not None and val < float(thr):
            failed.append(f"{key}={val} < {thr}")
    if failed:
        print("\nFAIL: " + "; ".join(failed))
        return 1
    return 0


def _print_report(rows: list[dict], s: dict) -> None:
    print("\n=== Metrics (mean, 0-1) ===")
    for k, v in s["metrics"].items():
        print(f"  {k:<22} {v:>6.3f}   (n={s['metric_counts'][k]})")
    print("\n=== By category ===")
    for c, m in s["by_category"].items():
        print(f"  {c:<13} " + "  ".join(f"{k}={v:.2f}" for k, v in m.items()))
    print(f"\nLatency (answered e2e): p50={s['latency_ms']['p50']} ms  p95={s['latency_ms']['p95']} ms")
    print(f"Cost per e2e query: ${s['cost_usd']['mean_per_query']}   "
          f"LLM calls per query: {s['llm_calls_mean']}")
    fails = [(r["case"]["id"], sc) for r in rows for sc in r["scores"] if sc["score"] < 1.0]
    if fails:
        print(f"\n=== Below-perfect scores ({len(fails)}) ===")
        for cid, sc in fails:
            print(f"  {cid:<8} {sc['key']:<20} {sc['score']:.2f}  {sc['comment'][:110]}")
    print(f"\nResults: evals/results/{s['run_id']}.jsonl")


if __name__ == "__main__":
    raise SystemExit(main())
