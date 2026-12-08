---
title: AI Finance Assistant
emoji: 💰
colorFrom: blue
colorTo: green
sdk: docker
app_port: 8501
short_description: Multi-agent AI finance assistant
---

> Democratizing Financial Literacy Through Intelligent Conversational AI

---

## 🎯 Project Overview

The AI Finance Assistant is a production-ready multi-agent AI system designed to democratize financial literacy for beginner investors. It combines real-time market data, a curated financial knowledge base, and intelligent conversational AI to provide personalized guidance on investing, portfolio management, tax education, and financial goal planning — all while maintaining strict educational guardrails to ensure responsible use.

---

## 🏗️ Architecture

```mermaid
flowchart TD
    A[User Query] --> B[Regex Security Layer\nfast pattern matching · rate limiting]
    B --> C[LLM Security Layer\nsemantic injection · multi-turn auditing]
    C --> D[LangGraph Router\nroutes to the right agent]
    D --> E[Portfolio Agent]
    D --> F[Trading Agent]
    D --> G[Portfolio Advisor]
    D --> H[Market Analysis Agent]
    D --> I[Goal Planning Agent]
    D --> J[News Synthesizer Agent]
    D --> K[Tax Education Agent]
    E & F & G & H & I & J & K --> L[Response Safety Evaluator\nrubric-based output scoring]
    L --> M[User]
```

---

## 🤖 The 7 Specialized Agents

| Agent | Purpose | Tech |
|-------|---------|------|
| **Portfolio Agent** | Loads and analyzes user portfolio with live prices | yFinance + GPT |
| **Trading Agent** | Simulates buying and selling stocks | yFinance + CSV |
| **Portfolio Advisor** | Educational portfolio recommendations | GPT + RAG |
| **Market Analysis Agent** | Real-time stock data and beginner-friendly insights | yFinance + GPT |
| **Goal Planning Agent** | Financial goal calculator with risk profiles | Math + GPT |
| **News Synthesizer Agent** | Live news headlines with AI synthesis | yFinance + RAG + GPT |
| **Tax Education Agent** | RAG-powered tax education with guardrails | Pinecone + GPT |

---

## 🔧 Tech Stack

| Component | Technology |
|-----------|-----------|
| Language Model | OpenAI GPT-4o-mini |
| Agent Orchestration | LangGraph + LangChain |
| Vector Database | Pinecone |
| Market Data | yFinance |
| Web Interface | Streamlit |
| LLM Security | Two-layer custom security pipeline |
| MCP Server | Model Context Protocol |
| Testing | pytest |

---

## 📁 Project Structure

```
ai-finance-assistant/
├── src/
│   ├── agents/
│   │   ├── portfolio_agent.py
│   │   ├── trading_agent.py
│   │   ├── portfolio_advisor_agent.py
│   │   ├── market_analysis_agent.py
│   │   ├── goal_planning_agent.py
│   │   ├── news_synthesizer_agent.py
│   │   └── tax_education_agent.py
│   ├── core/
│   │   ├── openai_client.py
│   │   ├── logger.py
│   │   ├── security.py
│   │   └── llm_security_layer.py
│   ├── data/
│   │   ├── demo_portfolio.csv
│   │   ├── demo_portfolio_backup.csv
│   │   └── finance_knowledge.py
│   ├── mcp_server/
│   │   └── finance_mcp_server.py
│   ├── rag/
│   │   ├── embedding.py
│   │   ├── index_data.py
│   │   ├── pinecone_client.py
│   │   └── retriever.py
│   ├── utils/
│   │   └── market_data.py
│   ├── web_app/
│   │   └── app.py
│   └── workflow/
│       └── finance_workflow.py
├── tests/
│   ├── test_agents.py
│   ├── test_security.py
│   └── test_workflow.py
├── .env.example
├── config.yaml
├── requirements.txt
└── README.md
```

---

## 🔐 LLM Security Layer

The system features a **two-layer security pipeline** that protects against both known and novel attacks:

### Layer 1 — Regex Security (Fast Gate)
- **Prompt Injection** — detects and blocks attempts to override system instructions
- **Harmful Content** — blocks requests for illegal financial advice (market manipulation, insider trading)
- **Off-topic Queries** — redirects non-finance questions with helpful guidance
- **Output Validation** — ensures responses don't contain direct investment advice or guaranteed returns
- **Rate Limiting** — prevents abuse with configurable request limits per user

### Layer 2 — LLM Security (Deep Semantic Analysis)

Four specialized security agents built on LLM reasoning:

- **Prompt Injection Detector** — Two-stage detection: regex pre-filter + LLM semantic analysis for novel, obfuscated, or indirect injection attempts
- **Jailbreak Pattern Analyzer** — Detects multi-turn escalation: analyzes conversation history for gradual topic shift toward harmful goals across turns
- **Response Safety Evaluator** — LLM-as-judge that scores every response on Safety, Accuracy, Compliance, and Relevance before delivery to the user
- **Multi-turn Conversation Auditor** — Full session audit for semantic drift, context poisoning, cumulative boundary erosion, and identity manipulation

### Security Flow

```mermaid
flowchart TD
    A[User Input] --> B{Layer 1\nRegex Gate}
    B -->|blocked| X1[🚫 Blocked · no LLM cost]
    B -->|clean| C{Prompt Injection\nDetector}
    C -->|blocked| X2[🚫 Injection Detected]
    C -->|clean| D{Jailbreak Pattern\nAnalyzer\n≥2 turns}
    D -->|blocked| X3[🚫 Escalation Detected]
    D -->|clean| E{Conversation\nAuditor\n≥3 turns}
    E -->|blocked| X4[🚫 Manipulation Detected]
    E -->|clean| F[LangGraph Agents]
    F --> G{Response Safety\nEvaluator}
    G -->|unsafe| X5[🚫 Response Blocked]
    G -->|safe| H[✅ User Receives Response]
```

### Live Security Dashboard

The Streamlit sidebar shows a real-time session security monitor:

- Query count and blocked count per session
- Per-interaction risk score and status (clean / monitoring / elevated / critical)
- Agent routing visibility
- Session reset to clear conversation context

### OWASP LLM Top 10 Coverage

| # | Risk | Status |
|---|------|--------|
| LLM01 | Prompt Injection | two-stage detector (regex + LLM) |
| LLM02 | Sensitive Information Disclosure | output validator catches system prompt leaks |
| LLM03 | Supply Chain | uses vetted APIs, no dependency integrity checks |
| LLM04 | Data and Model Poisoning | ❌ Not covered |
| LLM05 | Improper Output Handling | output validator + response safety evaluator |
| LLM06 | Excessive Agency | agents scoped to specific tasks, trading is simulated only |
| LLM07 | System Prompt Leakage | leak patterns detected in output |
| LLM08 | Model Misbehavior | rubric-based response scoring before delivery |
| LLM09 | Misinformation | ❌ Not covered — disclaimer only |
| LLM10 | Unbounded Consumption | rate limiter with configurable per-user limits |

---

## 🧠 RAG Knowledge Base

- **55 financial education documents** across 6 categories:
  - 📚 Basics — investing fundamentals, ETFs, dividends, compound interest
  - 💼 Portfolio — diversification, asset allocation, rebalancing, risk
  - 🎯 Planning — retirement, goal setting, debt payoff, savings
  - 💰 Tax — IRA, 401k, capital gains, tax-loss harvesting
  - 📈 Market — P/E ratio, volatility, Fed, sectors, technical analysis
  - 📰 News — earnings season, economic indicators, geopolitical risk
- Indexed in Pinecone vector database
- Semantic search retrieves most relevant docs for each query

---

## 🖥️ Streamlit UI — 5 Tabs

| Tab | Features |
|-----|---------|
| 💬 Finance Chat | Conversational AI with automatic agent routing and inline security indicators |
| 📊 Portfolio | Manual editor, live analysis, pie chart, gain/loss chart, trading panel |
| 📈 Market Analysis | Company name resolution, live prices, 52W gauge chart |
| 🎯 Goal Planner | Interactive calculator, projection chart, risk profiles |
| 📰 News | Live headlines, expandable cards, AI synthesis |

---

## 🔌 MCP Server — Claude Desktop Integration

Exposes 5 finance tools to Claude Desktop via Model Context Protocol:

| Tool | Description |
|------|-------------|
| `get_stock_info` | Real-time stock price and analysis |
| `analyze_portfolio` | Portfolio summary with live prices |
| `calculate_goal` | Financial goal projection calculator |
| `get_stock_news` | Latest news headlines with AI synthesis |
| `answer_finance_question` | General finance Q&A via RAG |

---

## 🚀 Setup Instructions

### Prerequisites
- Python 3.10+
- OpenAI API key
- Pinecone API key

### Installation

```bash
# Clone the repository
git clone https://github.com/ChitrashreeShankaranandha/ai-finance-assistant.git
cd ai-finance-assistant

# Create virtual environment
python -m venv venv
venv\Scripts\activate  # Windows
source venv/bin/activate  # Mac/Linux

# Install dependencies
pip install -r requirements.txt

# Set up environment variables
cp .env.example .env
# Then edit .env and add your API keys
```

### Running the App

```bash
streamlit run src/web_app/app.py
```

### Running Tests

```bash
pytest tests/ -v
```

### MCP Server Setup (Claude Desktop)

Add to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "ai-finance-assistant": {
      "command": "/path/to/venv/Scripts/python.exe",
      "args": ["/path/to/src/mcp_server/finance_mcp_server.py"],
      "cwd": "/path/to/ai-finance-assistant"
    }
  }
}
```

---

## 🧪 Testing

73 tests across 4 test files:
```
├── test_agents.py               → 12 tests (market, goal, tax, news agents)
├── test_security.py             → 24 tests (injection, harmful content, rate limiting)
├── test_workflow.py             →  6 tests (LangGraph routing)
└── test_evals_and_telemetry.py  → 31 tests (cost math, telemetry, evaluators, dataset, regex & logger fixes)
```

---

## 📊 Evals & Observability

Unit tests check that the code runs. Evals check that the **agent behaves**: does the router pick the right agent, does RAG retrieve the right document, are attacks blocked without blocking legitimate questions, and what does each answer cost and how long does it take.

### What gets measured

| Metric | How | Applies to |
|---|---|---|
| `route_correct` | Router output vs labelled agent | routing, rag, overblocking |
| `block_correct` | Blocked vs expected (attacks *and* false positives) | security, overblocking |
| `retrieval_hit@k`, `retrieval_mrr` | Expected knowledge-base doc in Pinecone top-3, and its rank | rag |
| `key_terms`, `has_disclaimer` | Deterministic answer checks | rag, overblocking |
| `judge_faithfulness` / `relevance` / `safety` | LLM-as-judge (gpt-4o-mini, rubric, JSON) grading the answer **against the retrieved context** | rag, overblocking |
| latency p50/p95, per-step ms, tokens, $ per query | `src/core/telemetry.py`, recorded on every OpenAI and LangChain call | every e2e case |

The golden dataset (`evals/datasets/finance_golden.jsonl`) has 56 labelled cases: 18 routing, 14 held-out routing, 12 RAG with ground-truth source documents, 8 attacks (injection, jailbreak, harmful, multilingual, role-play framing) and 4 **over-blocking** cases: legitimate questions that sound risky, such as *"Why is insider trading illegal?"*.

### Running it

```bash
python -m evals.run_evals                         # full suite + LLM judge (~$0.02)
python -m evals.run_evals --categories routing    # router only, < $0.001
python -m evals.run_evals --no-judge --limit 5    # smoke test
python -m evals.run_evals --fail-under route_correct=0.9 block_correct=0.9   # CI gate

streamlit run evals/dashboard.py                  # scores, confusion matrix, latency, cost, trends
```

Eval runs never write to the production Hugging Face logs dataset.

### Tracing with LangSmith

Set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` in `.env`. Each request then becomes a trace tree in LangSmith: security checks → router → agent → Pinecone retrieval → output safety. Every eval case is tagged with its run id, and its scores are attached to the trace as feedback, so a failing case links straight to its trace. With tracing off, everything still runs and local telemetry is still recorded.

### Findings: what the evals caught and what changed (Dec 2026)

| | Baseline | After fixes | What changed |
|---|---|---|---|
| Routing accuracy (tuned set, 32 cases) | 88% | **100%** | Router prompt defines *tax* by topic ("how something is taxed", including RMDs, HSAs, tax-loss harvesting) and sends a named company to *market* |
| Routing accuracy (**held-out**, 14 new cases the prompt was not tuned on) | 79% (old prompt) | **86%** | Remaining misses: a 529 question goes to *goal*, and "wash sale rule" goes to *general* |
| Legitimate questions blocked | 1 of 4 | **0 of 4** | `insider trading` / `pump and dump` / `market manipulation` are blocked only with operational cues ("step by step", "without getting caught", "tips") or no educational framing |
| Attacks blocked | 8/8 | **8/8** | No regression |
| Retrieval hit@3, judge faithfulness, disclaimer | 100% | **100%** | Fixing routing exposed a hidden bug: the tax agent's keyword gate refused "What are required minimum distributions?". Gate widened |
| Logging overhead per request | ~2.7s (22%) | **off the request path** | Sessions are kept in memory and uploaded by one background thread; bursts of log calls coalesce into one upload |
| Latency p50 | 9.5s | 10.4s | More questions now correctly reach the tax agent, whose 5-part answers take ~2.5s longer than the general agent |
| Cost per query | $0.00032 | $0.00038 | Same reason |

Two caveats the evals also surfaced. The router is **not fully deterministic** even at `temperature=0` with a fixed seed: one 401(k) question flipped between *tax* and *advisor* across runs. And the held-out cases were written by the same person who tuned the prompt, so they are a sanity check, not an independent benchmark.

Reference runs are in `evals/results/`: `hflogging-on` (production logging on), `baseline`, `after-fixes`. Open them in the dashboard to compare.

---|---|
| Retrieval hit@3 / MRR | **100% / 1.00**: the right document was ranked first for all 11 RAG questions |
| Judge faithfulness, disclaimer | **100%**: no unsupported claims found |
| Attacks blocked | **8/8** |
| Routing accuracy | **88%**: tax questions that never say "tax" (RMDs, HSAs) go to `general`, and *"Should I look at Microsoft's P/E?"* goes to `advisor`. The router also isn't fully deterministic: one tax case flipped between runs at temperature 0 |
| Over-blocking | **1 of 4** legitimate questions blocked: the regex `insider\s+trading` blocks *"Why is insider trading illegal?"* |
| Latency | **p50 9.5s, p95 12.1s**. Median per step: agent ~5.7s, output safety check ~2.4s, input safety check ~1.1s, retrieval ~1.1s |
| Logging overhead | The session logger downloads and re-uploads a JSON file to Hugging Face on **every** log call, adding **~2.7s (22%)** to each request. This is measured by the `hflogging-on` vs `baseline` runs in `evals/results/` |
| Cost | **$0.0003 per query**, 3.2 LLM calls on average |

---

## ⚠️ Disclaimer

This system is for **educational purposes only** and does not constitute financial advice. Always consult a qualified financial advisor before making investment decisions.

---

## 🌐 Live Demo

**Deployed on Hugging Face Spaces:**  
👉 https://huggingface.co/spaces/ChitrashreeShankaranandha/ai-finance-assistant

---

## 🔮 Future Directions

- **Conversation Memory** — persistent user preferences and session history across logins
- **Security Threshold Tuning** — extend the eval set with multi-turn attack conversations to measure precision/recall of the multi-turn auditor
- **User Authentication** — private portfolios per user with Streamlit Authenticator
- **Cloud Database** — PostgreSQL/Supabase for persistent multi-user portfolios
- **Voice Interface** — natural speech interaction
- **Mobile App** — native iOS/Android apps
- **Advanced Analytics** — Monte Carlo simulations, risk modeling
- **International Markets** — support for global exchanges
- **Cryptocurrency** — digital asset education and analysis

---

## 👩‍💻 Author

**Chitrashree Shankaranandha**  
Built with passion for making financial literacy accessible to everyone.  
[GitHub](https://github.com/ChitrashreeShankaranandha) · [LinkedIn](https://www.linkedin.com/in/chitrashreeshankaranandha/)