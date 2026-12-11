# Agentic SRE


<svg xmlns="http://www.w3.org/2000/svg"
     width="1200" height="360"
     viewBox="0 0 1200 360"
     fill="none">

  <defs>
    <linearGradient id="background" x1="0" y1="0" x2="1" y2="1">
      <stop stop-color="#091720"/>
      <stop offset="1" stop-color="#142733"/>
    </linearGradient>

    <pattern id="grid" width="40" height="40"
             patternUnits="userSpaceOnUse">
      <path d="M40 0H0V40"
            stroke="#91A6B1"
            stroke-opacity=".07"/>
    </pattern>

    <filter id="glow" x="-200%" y="-200%"
            width="400%" height="400%">
      <feGaussianBlur stdDeviation="4" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>

    <filter id="ambient" x="-100%" y="-100%"
            width="300%" height="300%">
      <feGaussianBlur stdDeviation="24"/>
    </filter>
  </defs>

  <!-- Background -->
  <rect width="1200" height="360" rx="18"
        fill="url(#background)"/>
  <rect width="1200" height="360" rx="18"
        fill="url(#grid)"/>

  <ellipse cx="900" cy="180" rx="230" ry="130"
           fill="#14B8A6" opacity=".07"
           filter="url(#ambient)"/>

  <!-- Hero typography -->
  <text x="82" y="153"
        fill="#E6F0F2"
        font-family="Arial, Helvetica, sans-serif"
        font-size="55"
        font-weight="700"
        letter-spacing="-2">
    Agentic SRE
  </text>

  <text x="85" y="198"
        fill="#91A6B1"
        font-family="Arial, Helvetica, sans-serif"
        font-size="21"
        letter-spacing=".2">
    Trace the failure. Find the cause.
  </text>

  <path d="M85 225H290"
        stroke="#14B8A6"
        stroke-width="2"
        stroke-opacity=".6"/>

  <!-- Signal routes -->
  <g id="routes" stroke="#5EEAD4"
     stroke-width="1.5"
     stroke-opacity=".25"
     stroke-linecap="round"
     stroke-linejoin="round">

    <path id="route1"
          d="M610 90 H700 L765 145 H850 L925 90 H1090"/>

    <path id="route2"
          d="M610 180 H700 L765 180 H850 L925 180 H1090"/>

    <path id="route3"
          d="M610 270 H700 L765 215 H850 L925 270 H1090"/>

    <path d="M765 145 V180"/>
    <path d="M765 180 V215"/>
    <path d="M850 145 V215"/>
  </g>

  <!-- Animated line highlights -->
  <g stroke="#14B8A6"
     stroke-width="2.5"
     stroke-linecap="round"
     filter="url(#glow)">

    <path d="M610 90 H700 L765 145 H850 L925 90 H1090"
          stroke-dasharray="22 300">
      <animate attributeName="stroke-dashoffset"
               from="322" to="0"
               dur="4s"
               repeatCount="indefinite"/>
    </path>

    <path d="M610 180 H700 L765 180 H850 L925 180 H1090"
          stroke-dasharray="28 300">
      <animate attributeName="stroke-dashoffset"
               from="328" to="0"
               dur="3.2s"
               repeatCount="indefinite"/>
    </path>

    <path d="M610 270 H700 L765 215 H850 L925 270 H1090"
          stroke-dasharray="22 300">
      <animate attributeName="stroke-dashoffset"
               from="322" to="0"
               dur="4.5s"
               repeatCount="indefinite"/>
    </path>
  </g>

  <!-- Moving signal particles -->
  <g fill="#5EEAD4" filter="url(#glow)">

    <circle r="4">
      <animateMotion dur="4s" repeatCount="indefinite"
        path="M610 90 H700 L765 145 H850 L925 90 H1090"/>
    </circle>

    <circle r="4">
      <animateMotion dur="3.2s" repeatCount="indefinite"
        path="M610 180 H700 L765 180 H850 L925 180 H1090"/>
    </circle>

    <circle r="4">
      <animateMotion dur="4.5s" repeatCount="indefinite"
        path="M610 270 H700 L765 215 H850 L925 270 H1090"/>
    </circle>
  </g>

  <!-- Nodes -->
  <g fill="#142733"
     stroke="#14B8A6"
     stroke-width="2">

    <circle cx="610" cy="90" r="5"/>
    <circle cx="610" cy="180" r="5"/>
    <circle cx="610" cy="270" r="5"/>

    <circle cx="765" cy="145" r="6"/>
    <circle cx="765" cy="180" r="6"/>
    <circle cx="765" cy="215" r="6"/>

    <circle cx="850" cy="145" r="5"/>
    <circle cx="850" cy="215" r="5"/>

    <circle cx="1090" cy="90" r="5"/>
    <circle cx="1090" cy="270" r="5"/>
  </g>

  <!-- Central investigation point -->
  <circle cx="850" cy="180" r="8"
          fill="#14B8A6" opacity=".13">
    <animate attributeName="r"
             values="9;24;9"
             dur="2.8s"
             repeatCount="indefinite"/>
    <animate attributeName="opacity"
             values=".25;.02;.25"
             dur="2.8s"
             repeatCount="indefinite"/>
  </circle>

  <circle cx="850" cy="180" r="5"
          fill="#5EEAD4"
          filter="url(#glow)"/>

  <!-- Final signal endpoint -->
  <circle cx="1090" cy="180" r="5"
          fill="#5EEAD4"
          filter="url(#glow)"/>

  <circle cx="1090" cy="180" r="8"
          stroke="#5EEAD4"
          stroke-opacity=".45">
    <animate attributeName="r"
             values="7;17;7"
             dur="2.5s"
             repeatCount="indefinite"/>
    <animate attributeName="opacity"
             values=".6;0;.6"
             dur="2.5s"
             repeatCount="indefinite"/>
  </circle>

</svg>

### Evidence-Grounded AI Incident Investigation

An AI-powered incident investigation system that correlates logs, runtime metrics, deployment history, source-code evidence, and similar incidents to investigate production-style failures.

It evaluates supporting and contradicting evidence, produces traceable findings, and abstains when the available evidence is insufficient or conflicting.

**It investigates incidents. It does not autonomously remediate them.**

<br/>

<a href="https://agenti-sre.vercel.app">
  <img src="https://img.shields.io/badge/LIVE_DEMO-6366F1?style=for-the-badge&logo=vercel&logoColor=white" alt="Live Demo"/>
</a>
<a href="https://github.com/soham04mehra/Agenti_SRE">
  <img src="https://img.shields.io/badge/SOURCE_CODE-18181B?style=for-the-badge&logo=github&logoColor=white" alt="GitHub Repository"/>
</a>
<a href="eval/REPORT.md">
  <img src="https://img.shields.io/badge/EVALUATION_REPORT-0891B2?style=for-the-badge&logo=readthedocs&logoColor=white" alt="Evaluation Report"/>
</a>

<br/><br/>

`PYTHON` · `LANGGRAPH` · `FASTAPI` · `LLM EVALUATION` · `EVIDENCE VALIDATION`

</div>

---

## 01 · The Problem

Incident investigation often requires engineers to correlate information spread across multiple sources:

- Application logs showing errors and unusual behavior.
- Runtime metrics revealing resource exhaustion or performance degradation.
- Deployment history indicating recent changes.
- Source code containing potentially relevant implementation details.
- Previous incidents that may provide useful context.

Collecting information is only part of the problem. The harder task is determining which evidence actually supports a suspected root cause, which evidence contradicts it, and when there is not enough information to reach a reliable conclusion.

Agentic SRE explores this problem through a bounded, evidence-grounded investigation workflow.

> **A diagnosis should be supported by evidence, not merely generated by an LLM.**

## 02 · System Architecture

The investigation is orchestrated through a six-stage LangGraph workflow.

```mermaid
flowchart TD
    A([" INCIDENT ALERT "])

    subgraph INVESTIGATION["AGENTIC INVESTIGATION · LANGGRAPH"]
        direction TB
        B["01 · Understand Incident"]
        C["02 · Plan Investigation"]
        D["03 · Execute Diagnostic Tools"]
        E["04 · Observe & Judge Evidence"]
        F["05 · Evaluate Confidence"]

        B --> C
        C --> D
        D --> E
        E --> F

        F -->|"More evidence needed"| C
    end

    subgraph OUTCOME["DECISION & REPORTING"]
        direction TB
        G["06 · Generate Report"]
        H(["Diagnosis / Abstention"])
        I["Evidence-Linked Findings"]

        G --> H
        H --> I
    end

    A --> B
    F -->|"Resolved / Conflict / Insufficient"| G

    style A fill:#312e81,color:#fff,stroke:#818cf8,stroke-width:2px
    style B fill:#172554,color:#e0e7ff,stroke:#6366f1
    style C fill:#172554,color:#e0e7ff,stroke:#6366f1
    style D fill:#172554,color:#e0e7ff,stroke:#6366f1
    style E fill:#172554,color:#e0e7ff,stroke:#6366f1
    style F fill:#312e81,color:#fff,stroke:#818cf8,stroke-width:2px
    style G fill:#164e63,color:#cffafe,stroke:#06b6d4
    style H fill:#164e63,color:#cffafe,stroke:#06b6d4
    style I fill:#164e63,color:#cffafe,stroke:#06b6d4
    style INVESTIGATION fill:#0f172a,stroke:#6366f1,color:#c7d2fe
    style OUTCOME fill:#0c2430,stroke:#06b6d4,color:#cffafe
```

### How the workflow operates

<details>
<summary><strong>01 · Understand Incident</strong> — Interpret the incoming alert</summary>

Extracts the affected service, symptom, and severity from the incident description.

</details>

<details>
<summary><strong>02 · Plan Investigation</strong> — Decide what to investigate</summary>

Selects diagnostic tools for the current investigation iteration based on the incident context and investigation state.

</details>

<details>
<summary><strong>03 · Execute Diagnostic Tools</strong> — Gather operational evidence</summary>

Collects information from logs, runtime metrics, deployment records, source-code matches, and similar incidents.

</details>

<details>
<summary><strong>04 · Observe & Judge Evidence</strong> — Interpret what was found</summary>

Organizes retrieved information and evaluates whether individual evidence items support, contradict, or are irrelevant to candidate causes.

</details>

<details>
<summary><strong>05 · Evaluate Confidence</strong> — Decide whether evidence is sufficient</summary>

Uses deterministic scoring and conflict checks to decide whether the investigation should continue, resolve, or abstain.

</details>

<details>
<summary><strong>06 · Generate Report</strong> — Produce an evidence-linked outcome</summary>

Generates the final investigation report with findings and references to collected evidence.

</details>

The investigation loop is bounded to a maximum of three iterations. This prevents indefinite investigation and limits repeated tool calls and model usage.

Exact routing conditions are implemented in `agent/graph.py`.

## 03 · Engineering Decisions

The central engineering challenge is controlling how model-generated judgments become system decisions.

### 3.1 · LLM reasoning with deterministic control

The system separates semantic interpretation from deterministic validation.

| LLM responsibilities | Python responsibilities |
|---|---|
| Interpret retrieved evidence in context | Validate evidence IDs |
| Evaluate relationships between evidence and candidate causes | Reject invalid evidence references |
| Classify evidence as supporting, contradicting, or irrelevant | Check citation provenance |
| Handle different descriptions of similar faults | Compute evidence-sufficiency scores |
| Provide structured evidence judgments | Evaluate conflicts and control workflow routing |

Semantic interpretation benefits from language models. Evidence references, validation, and workflow control require predictable behavior.

### 3.2 · Evidence-grounded citations

A generated diagnosis should be traceable to the information used during investigation.

Each citation records information such as:

- Evidence identifier.
- Source path.
- Line range.
- Retrieved snippet.
- SHA-256 hash of the snippet.

The validation process checks that cited evidence corresponds to recorded source content.

The hash helps detect content changes and reference drift. However, content integrity is not semantic correctness: a valid hash cannot establish that a piece of evidence actually supports a diagnosis.

**Citation validity and evidence relevance are measured separately.**

### 3.3 · Evidence sufficiency instead of artificial certainty

The system uses a deterministic score to evaluate the evidence supporting a candidate root cause.

\[
S = \min\left(
0.95,\,
\frac{\text{Supports}}
{\text{Supports}+\text{Contradicts}+1.0}
\times P
\right)
\]

Where:

\[
P =
\begin{cases}
0.7 & \text{if Contradicts} > 0\\
1.0 & \text{otherwise}
\end{cases}
\]

A score of at least **0.75**, with no contradictions, is treated as sufficient.

For example, three uncontradicted supporting items produce:

\[
S = \frac{3}{3+0+1}=0.75
\]

Contradicting evidence reduces the score through both the denominator and an additional penalty.

This is a transparent heuristic used to control investigation decisions. It is **not a calibrated probability of diagnostic correctness**.

### 3.4 · Explicit abstention

The system does not treat every investigation as a successful diagnosis.

| Terminal state | Meaning |
|---|---|
| `resolved` | A candidate cause has sufficient uncontradicted support. |
| `insufficient_evidence` | The investigation reaches its limit without sufficient support. |
| `unresolved_conflict` | Conflicting or near-tied evidence remains unresolved. |
| `failed` | A failure prevents the investigation from completing. |

Abstention is a deliberate system behavior. It prevents an unsupported diagnosis from being presented as an established conclusion.

### 3.5 · Bounded agent execution

The investigation loop has a documented maximum of three iterations.

This provides a practical boundary on repeated searches, tool execution, and LLM calls. It also makes the investigation process easier to reason about and evaluate.

### 3.6 · Observability

Langfuse is used to trace investigations and inspect execution behavior.

The project tracks information such as stage-level timing, token usage, and estimated cost, making the workflow more observable than a single opaque LLM request.

## 04 · Supported Incident Hypotheses

The current system investigates four predefined incident categories.

| Hypothesis | Description |
|---|---|
| `db_pool_exhaustion` | Database connection pool capacity is exhausted. |
| `bad_deployment` | A recent deployment introduced a regression. |
| `memory_leak` | Memory consumption grows over time and degrades service behavior. |
| `downstream_timeout` | A downstream dependency responds slowly or fails to respond. |

The system reasons over these four bounded classes. It should not be interpreted as a general-purpose root-cause diagnosis engine for arbitrary production failures.

## 05 · Evaluation at a Glance

The following results are reported for the independently authored holdout v2 benchmark.

<div align="center">

### 30 simulated incident scenarios

`6 scenarios per hypothesis class` · `Frozen evaluation set` · `Executed once`

</div>

| Evaluation measure | Reported result |
|---|---:|
| Classification accuracy | **25/30 · 83.3%** |
| Macro-F1 | **0.8381** |
| Confident wrong diagnoses | **0/30** |
| Correct abstentions on unresolved cases | **6/6** |
| Conservative abstentions on diagnosable cases | **5/24 · 20.8%** |
| Evidence precision | **85/101 · 84.2%** |
| Evidence recall | **85/120 · 70.8%** |
| Evidence F1 | **0.7692** |
| Structural citation validity | **104/104** |
| Average investigation latency | **20.88 seconds** |
| Median latency (P50) | **17.69 seconds** |
| 95th percentile latency (P95) | **55.01 seconds** |
| Average blended cost | **$0.000661 per investigation** |

<details>
<summary><strong>How should these results be interpreted?</strong></summary>

**Classification accuracy uncertainty:** Wilson 95% confidence interval: 66.4%–92.7%.

- **0/30 confident wrong diagnoses** means no confidently incorrect root-cause verdict was recorded in this test set. It does not establish hallucination-free behavior.
- **6/6 correct abstentions** shows that all six unresolved scenarios were left unresolved.
- **5/24 conservative abstentions** means the system also declined to diagnose some cases where a cause was available.
- **84.2% evidence precision and 70.8% evidence recall** show that evidence selection remains an area for improvement.
- **104/104 structural citation validity** means the evaluated citations passed structural checks. It does not prove that every citation was semantically relevant or that every diagnosis was correct.

The 25/30 classification result is reported as supplied in the project evaluation notes. It should not be interpreted as 25 confirmed root-cause diagnoses without clarifying whether correct classification of unresolved cases is included.

These results come from a small simulated benchmark, not real production incident traffic. They are measurements of this evaluation setup, not production reliability guarantees.

</details>

## 06 · Evaluation: Testing the Investigation Approach

One of the important lessons from developing this project was that retrieving more information does not automatically produce better diagnoses.

### 6.1 · Why the first benchmark was discarded

The initial benchmark produced near-perfect results, but the simulated faults, test descriptions, and keyword-matching logic shared overlapping wording.

That meant the evaluation risked measuring similarity to the answer key rather than genuine incident reasoning.

The original result was withdrawn, and a revised evaluation approach was developed using independently authored scenarios.

The audit is documented in [`eval/audit.md`](eval/audit.md).

### 6.2 · Comparing investigation strategies

Three configurations were compared on the same 30 development scenarios.

| Configuration | Correct results | Accuracy |
|---|---:|---:|
| Keyword rules + last 10 log lines | 10/30 | 33.3% |
| Keyword rules + full retrieval | 10/30 | 33.3% |
| Full retrieval + structured LLM evidence judgment | **24/30** | **80.0%** |

<sub>Development-set comparison, not the final holdout result.</sub>

**Increasing the amount of retrieved log data did not improve the rules-based result.**

The improvement appeared when the system evaluated the meaning and relationship of retrieved evidence through structured LLM judgment.

This is a finding from the project's benchmark. It does not establish that LLM-based judgment is universally better than rules-based methods.

### 6.3 · Independent holdout evaluation

The revised holdout contained:

- 30 independently authored scenarios.
- Six scenarios per hypothesis class.
- Independently authored telemetry.
- A leakage check that flagged 0 of 1,350 scenario pairs.
- A frozen evaluation set executed once.

An earlier 15-case holdout was excluded because it shared telemetry with the development set. Its results are not included in the headline metrics.

### 6.4 · Manual qualitative review

A sample of 15 development-set evidence judgments was manually reviewed.

- 10 of 15 matched the manual interpretation.
- 5 of 15 differed.

This is a small qualitative review, not a formal inter-annotator agreement study.

For further detail, see [`eval/REPORT.md`](eval/REPORT.md).

## 07 · Limitations and Current Scope

The evaluation and implementation have several known limitations.

| Limitation | Implication |
|---|---|
| **Simulated telemetry** | Evaluation uses hand-written simulated data. Performance on real production incidents remains unmeasured. |
| **Four hypotheses** | The system has a bounded diagnostic scope and does not cover arbitrary incident categories. |
| **Evidence recall** | Some expected evidence is not cited, even when the system reaches a diagnosis. |
| **Heuristic scoring** | The evidence-sufficiency score is not a calibrated probability. |
| **Mixed LLM providers** | The holdout used multiple providers after rate limits, and some development runs used keyword-rule fallbacks. |
| **Concurrency** | Telemetry files are truncated per request, so simultaneous investigations can interfere with each other. |
| **Caching defect** | Empty LLM judgments could be cached and reused. The reported evaluation notes identify this as affecting some runs; its current status and impact require verification. |

Future improvements include better evidence recall, more consistent evidence judgments, reliable caching, per-request telemetry isolation, and evaluation on independently collected real-world incident data.

## 08 · Technology Stack

<div align="center">

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?style=flat-square)
![LangChain](https://img.shields.io/badge/LangChain-1C3C3C?style=flat-square)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-E92063?style=flat-square)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase-3ECF8E?style=flat-square&logo=supabase&logoColor=white)
![pgvector](https://img.shields.io/badge/pgvector-4169E1?style=flat-square)
![Langfuse](https://img.shields.io/badge/Langfuse-0F172A?style=flat-square)
![Vercel](https://img.shields.io/badge/Vercel-000000?style=flat-square&logo=vercel&logoColor=white)

</div>

| Layer | Technologies |
|---|---|
| Language | Python |
| Agent orchestration | LangGraph, LangChain |
| API backend | FastAPI, Pydantic |
| LLM providers | Groq, Gemini, OpenAI |
| Storage | Supabase, PostgreSQL |
| Vector retrieval | pgvector |
| Observability | Langfuse |
| Deployment | Vercel |

## 09 · Run Locally

### Prerequisites

- Python 3.10 or later.
- Provider API keys.
- A configured `.env` file.

### Installation

```bash
git clone https://github.com/soham04mehra/Agenti_SRE.git

cd "Agenti_SRE"

pip install -r requirements.txt

cp .env.example .env
```

Configure the required API keys and environment variables in `.env`. Refer to `.env.example` for the exact variable names.

### Run tests

```bash
python -m unittest discover tests
```

### Start the application

```bash
python api.py
```

The documented local console address is:

`http://localhost:8000`

### Summarize evaluation results

```bash
python eval/conclusions.py
```

## 10 · Repository Structure

```text
Agenti_SRE/
│
├── agent/
│   ├── graph and workflow
│   ├── investigation nodes
│   ├── state management
│   ├── evidence judgment
│   ├── confidence scoring
│   ├── citations
│   └── observability
│
├── tools/
│   └── diagnostic tools and registry
│
├── database/
│   └── database connection and repository
│
├── eval/
│   ├── scenarios
│   ├── telemetry
│   ├── evaluation scripts
│   ├── saved results
│   └── REPORT.md
│
├── tests/
│   └── unit tests
│
└── api.py
```

## Closing

<div align="center">

### How can an AI system investigate an incident without treating its own diagnosis as proof?

Agentic SRE explores that question through structured evidence retrieval, semantic evidence judgment, deterministic validation, bounded investigation, explicit abstention, and measurable evaluation.

**The objective is not to build an agent that always gives an answer.**

**It is to build an investigation system that can explain what it found, show why it reached a conclusion, and recognize when the available evidence is not enough.**

<br/>

<a href="https://agenti-sre.vercel.app">
  <img src="https://img.shields.io/badge/EXPLORE_THE_LIVE_PROJECT-6366F1?style=for-the-badge&logo=vercel&logoColor=white" alt="Explore Agentic SRE"/>
</a>

<br/><br/>

<sub>Built by <a href="https://github.com/soham04mehra">Soham Mehra</a></sub>

</div>
