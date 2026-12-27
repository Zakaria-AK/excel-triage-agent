# excel-triage-agent

A LangGraph agent for data extractions that fail validation before reaching a data warehouse.
It diagnoses the problem, proposes a repair, tests it on a copy, and asks a human before writing anything.

<p align="center">
  <img src="docs/ui.png" width="600" alt="The app showing a diagnosis, a proposed fix and approval buttons">
  <br><em>The app, with a scripted stand-in model (hence the zero cost).</em>
</p>

**Code detects, the agent investigates.** A data contract decides whether a file is broken.
The model is only called when it is.

```mermaid
flowchart LR
    A[validate] -->|passes| Z([done])
    A -->|fails| B[investigate]
    B --> C[test fix on a copy]
    C -->|still failing, up to 3 tries| B
    C -->|passes| D[human approval]
    C -->|needs a human, or out of tries| E[report]
    D --> E
```

## Run the app

    python scripts/serve.py    

Open http://127.0.0.1:8000, upload a broken file (try one from `data/inbox/`), follow the agent's
steps, then approve or reject the fix. 

    src/triage/
      graph.py, tools.py, fixes.py, validate.py, llm.py   the agent
      web/app.py, web/static/index.html                   the app

### With Docker

Copy `.env.example` to `.env`, fill it in, then:

    docker compose up --build

Open http://127.0.0.1:8000. Results are saved to `outbox/`. The key is passed at run time and
is not stored in the image. After editing `.env`, run `docker compose up` again to apply it.

For another provider, uncomment its package in `requirements.txt` and rebuild. For Ollama on
this computer, also add `OLLAMA_HOST=http://host.docker.internal:11434` to `.env`.

## Design choices

- **No generated code.** The model picks from five operations: `shift_header`, `rename_column`,
  `parse_date`, `cast_type`, `quarantine_rows`.
- **Severity has a floor set by rules.** The model can raise it, never lower it.
- **Quarantine is capped** at 20% of rows, so a fix cannot pass by deleting the data.
- **"I can't tell" is a valid answer** (`needs_human`).
- **File contents are untrusted.** The agent's tools are read-only.
- **Facts code can settle** (exact duplicates, conflicting ids) are computed and handed to the model.

## Results

Model: Claude Haiku 5.5. 
Passing validation is not enough: repaired values are compared with the
data as it was before it was broken.

| Stage | Standard set (25 files, one fault each) | Hard set (12 files) |
|---|---|---|
| First version | 24/25 fixed, values not yet checked | 10/12 |
| Final, on the files used for tuning | 25/25 | 12/12 |
| Final, on unseen files (new random seeds) | 25/25 | 12/12 |

The unseen run cost about $0.03 in total.

The hard set covers two faults in one file, files that cannot be safely fixed, ambiguous dates
and prompt injection in a cell. A pass means a correct repair, or no repair where none is safe.

## What went wrong along the way

- **It guessed ambiguous dates.** The model wrote that day/month order was "an assumption" and
  fixed the file anyway. The result passed validation, so no check could catch it.
  One of the two ambiguous cases only "passed" because of a missing argument.
- **Then it became too cautious.** Adding `needs_human` fixed the hard set, but the standard set
  fell to 22/25: the model escalated exact duplicates it had not been able to inspect.
  Computing duplicate facts in code restored 25/25.
- **A library upgrade silently lowered severity.** pandas 3 represents a missing row index
  differently, so a renamed column was rated `warning` instead of `critical`.



## Setup (Windows)

    python -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt


## Choosing a model

Any LangChain chat model that supports tool calling can be used:

| `MODEL` | Package | Key variable |
|---|---|---|
| `anthropic:<model>` | `langchain-anthropic` | `ANTHROPIC_API_KEY` |
| `openai:<model>` | `langchain-openai` | `OPENAI_API_KEY` |
| `google_genai:<model>` | `langchain-google-genai` | `GOOGLE_API_KEY` |
| `ollama:<model>` | `langchain-ollama` | none (runs locally) |

Set the two `PRICE_..._PER_MTOK` values for your model so spend and `--max-usd` stay accurate.
The results above were measured with Claude Haiku 5.5 only; other models are untested.

## Use

    pytest                                               # offline, free
    python scripts/generate_data.py                      # standard set (optional seed)
    python scripts/generate_hard.py                      # hard set (optional seed)
    python scripts/run.py data/inbox/project_x_000.xlsx  # one file, with approval
    python scripts/evaluate.py --all                     # uses API credit
    python scripts/evaluate_hard.py                      # uses API credit

The published unseen results used seeds 2026 (standard) and 99 (hard).

