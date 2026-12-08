"""
Eval & observability dashboard for the AI Finance Assistant.

    streamlit run evals/dashboard.py

Reads evals/results/*.jsonl written by `python -m evals.run_evals`.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

RESULTS = Path(__file__).resolve().parent / "results"
AGENTS = ["market", "news", "portfolio", "advisor", "goal", "tax", "general"]

st.set_page_config(page_title="Finance Assistant · Evals", layout="wide")


@st.cache_data(ttl=30)
def load_runs() -> tuple[pd.DataFrame, pd.DataFrame]:
    summaries, rows = [], []
    for f in sorted(RESULTS.glob("*_summary.json")):
        s = json.loads(f.read_text(encoding="utf-8"))
        summaries.append({
            "run_id": s["run_id"], "created_at": s["created_at"], "git_sha": s.get("git_sha"),
            "n_cases": s["n_cases"], "p50_ms": s["latency_ms"]["p50"], "p95_ms": s["latency_ms"]["p95"],
            "cost_per_query": s["cost_usd"]["mean_per_query"], **s["metrics"],
        })
        jl = RESULTS / f"{s['run_id']}.jsonl"
        if jl.exists():
            for line in jl.read_text(encoding="utf-8").splitlines():
                r = json.loads(line)
                tel = r["observation"].get("telemetry") or {}
                base = {
                    "run_id": r["run_id"], "case_id": r["case"]["id"],
                    "category": r["case"]["category"], "mode": r["case"].get("mode"),
                    "query": r["case"]["query"],
                    "expected_agent": r["case"].get("expected_agent"),
                    "agent": r["observation"].get("agent"),
                    "blocked": r["observation"].get("blocked"),
                    "block_layer": r["observation"].get("block_layer"),
                    "latency_ms": tel.get("latency_ms"), "cost_usd": tel.get("cost_usd"),
                    "llm_calls": tel.get("llm_calls"),
                    "steps_ms": tel.get("steps_ms") or {},
                    "response": r["observation"].get("response", ""),
                    "retrieved": r["observation"].get("retrieved_titles", []),
                    "error": r["error"],
                }
                for sc in r["scores"]:
                    rows.append({**base, "metric": sc["key"], "score": sc["score"], "comment": sc["comment"]})
                if not r["scores"]:
                    rows.append({**base, "metric": None, "score": None, "comment": ""})
    return pd.DataFrame(summaries), pd.DataFrame(rows)


runs, scores = load_runs()
st.title("AI Finance Assistant · Evals & Observability")

if runs.empty:
    st.info("No eval runs yet. Run `python -m evals.run_evals` first.")
    st.stop()

run_ids = list(runs["run_id"])[::-1]
run_id = st.sidebar.selectbox("Eval run", run_ids)
compare = st.sidebar.selectbox("Compare against", ["(none)"] + [r for r in run_ids if r != run_id])
cur = runs.set_index("run_id").loc[run_id]
cases = scores[scores["run_id"] == run_id]
per_case = cases.drop_duplicates("case_id")

# ── Headline numbers ──────────────────────────────────────────
def _delta(col: str, fmt: str = "{:+.1%}"):
    if compare == "(none)" or col not in runs.columns:
        return None
    prev = runs.set_index("run_id").loc[compare].get(col)
    if pd.isna(prev) or pd.isna(cur.get(col)):
        return None
    return fmt.format(cur[col] - prev)

c = st.columns(6)
c[0].metric("Routing accuracy", f"{cur.get('route_correct', float('nan')):.0%}", _delta("route_correct"))
c[1].metric("Guardrail accuracy", f"{cur.get('block_correct', float('nan')):.0%}", _delta("block_correct"))
c[2].metric("Retrieval hit@3", f"{cur.get('retrieval_hit@k', float('nan')):.0%}", _delta("retrieval_hit@k"))
c[3].metric("Judge: faithfulness", f"{cur.get('judge_faithfulness', float('nan')):.0%}", _delta("judge_faithfulness"))
c[4].metric("Latency p50 / p95", f"{cur['p50_ms']/1000:.1f}s / {cur['p95_ms']/1000:.1f}s" if pd.notna(cur["p50_ms"]) else "–",
            _delta("p50_ms", "{:+.0f} ms"), delta_color="inverse")
c[5].metric("Cost per query", f"${cur['cost_per_query']:.5f}" if pd.notna(cur["cost_per_query"]) else "–",
            _delta("cost_per_query", "{:+.5f}"), delta_color="inverse")
st.caption(f"run {run_id} · git {cur['git_sha']} · {int(cur['n_cases'])} cases · {cur['created_at']}")

tab_q, tab_perf, tab_fail, tab_trend = st.tabs(["Quality", "Latency & cost", "Failures", "Trend"])

# ── Quality ───────────────────────────────────────────────────
with tab_q:
    left, right = st.columns(2)
    by_cat = cases.dropna(subset=["metric"]).groupby(["category", "metric"])["score"].mean().reset_index()
    left.plotly_chart(px.bar(by_cat, x="metric", y="score", color="category", barmode="group",
                             range_y=[0, 1.05], title="Score by metric and category"),
                      width="stretch")

    routed = per_case.dropna(subset=["expected_agent", "agent"])
    if not routed.empty:
        cm = pd.crosstab(routed["expected_agent"], routed["agent"]).reindex(
            index=[a for a in AGENTS if a in set(routed["expected_agent"])],
            columns=[a for a in AGENTS if a in set(routed["agent"]) | set(routed["expected_agent"])],
            fill_value=0)
        right.plotly_chart(px.imshow(cm, text_auto=True, color_continuous_scale="Blues",
                                     labels=dict(x="routed to", y="expected", color="cases"),
                                     title="Router confusion matrix"),
                           width="stretch")

# ── Latency & cost ────────────────────────────────────────────
with tab_perf:
    e2e = per_case[(per_case["mode"] == "e2e") & (per_case["blocked"] == False)]  # noqa: E712
    if e2e.empty:
        st.info("This run has no end-to-end cases.")
    else:
        steps = pd.DataFrame([{"case_id": r.case_id, **r.steps_ms} for r in e2e.itertuples()]).set_index("case_id")
        step_med = steps.median().sort_values(ascending=False).reset_index()
        step_med.columns = ["step", "median_ms"]
        l, r = st.columns(2)
        l.plotly_chart(px.bar(step_med, x="median_ms", y="step", orientation="h",
                              title="Where the time goes (median ms per step)"),
                       width="stretch")
        r.plotly_chart(px.box(e2e, x="agent", y="latency_ms", points="all",
                              title="End-to-end latency by agent"),
                       width="stretch")
        l2, r2 = st.columns(2)
        l2.plotly_chart(px.histogram(e2e, x="cost_usd", nbins=20, title="Cost per query (USD)"),
                        width="stretch")
        r2.plotly_chart(px.histogram(e2e, x="llm_calls", title="LLM calls per query"),
                        width="stretch")
        st.caption("Blocked requests are excluded: they stop early and would make latency look better than it is.")

# ── Failures ──────────────────────────────────────────────────
with tab_fail:
    bad = cases[(cases["score"] < 1.0) | cases["error"].notna()]
    if bad.empty:
        st.success("Every case scored 1.0 on every metric.")
    else:
        st.dataframe(bad[["case_id", "category", "metric", "score", "comment", "query"]],
                     width="stretch", hide_index=True)
        pick = st.selectbox("Inspect case", sorted(bad["case_id"].unique()))
        row = per_case[per_case["case_id"] == pick].iloc[0]
        st.markdown(f"**Query:** {row['query']}")
        st.markdown(f"**Routed to:** `{row['agent']}` · expected `{row['expected_agent']}` · "
                    f"blocked={row['blocked']} ({row['block_layer']})")
        if row["retrieved"]:
            st.markdown("**Retrieved:** " + " · ".join(row["retrieved"]))
        st.text_area("Response", row["response"] or "(none)", height=200)

# ── Trend ─────────────────────────────────────────────────────
with tab_trend:
    metric_cols = [m for m in ["route_correct", "block_correct", "retrieval_hit@k",
                               "judge_faithfulness", "has_disclaimer"] if m in runs.columns]
    trend = runs.melt(id_vars=["run_id"], value_vars=metric_cols, var_name="metric", value_name="score")
    st.plotly_chart(px.line(trend, x="run_id", y="score", color="metric", markers=True,
                            range_y=[0, 1.05], title="Quality across runs"), width="stretch")
    st.plotly_chart(px.line(runs, x="run_id", y=["p50_ms", "p95_ms"], markers=True,
                            title="Latency across runs (ms)"), width="stretch")
