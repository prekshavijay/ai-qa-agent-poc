# Feature plan: learn from human decisions and train local models

Status: **planned, not started.** Build after the current roadmap stages. Steps 1–3 can start earlier because they only record data.

## Goal

Record every agent result and what a human did with it (kept, edited, rejected), so that per-step local models can later be fine-tuned on approved outcomes and used in place of, or alongside, Claude.

A model does not learn by receiving results one at a time. The loop is: record → curate → fine-tune in batches → evaluate on a held-out set → switch only if the new model is better.

## Why

- **Privacy:** stories, criteria, and later code diffs stay on the local network.
- **Cost and latency:** narrow, high-volume steps (extraction, test-case formatting, mapping) suit small tuned models.
- **The data is free:** QA reviewers already approve, edit, and reject agent output. Those decisions are labels.

The architecture already supports this: every agent calls `LLMClient`, replies use structured output, and the deterministic draft plus grounding checks limit what a weaker model can get wrong.

## What exists today (checked 2026-12-01)

| Step | Agent output stored | Human outcome stored | Usable as training data |
|---|---|---|---|
| Test case generation | Yes: original `TestCaseVersion` (`is_original`) | Yes: later versions, plus `TestCaseReview` approve/reject/clarify with comments | **Yes, best source** |
| Story refinement | Yes: `story_refinements.proposal` | Yes: the applied text (`story_analyses` vN) | **Yes** |
| Requirement analysis | Only the merged final result | Requirements cannot be edited | Weak |
| Automation mapping | Suggestions are not saved | Only confirmations | Weak |
| All steps | **Prompt and raw model reply are not stored** | — | **Gap** |

## Plan

### 1. Recording layer

- `RecordingLLMClient` wraps whichever provider is configured.
- Each call is written to a new `llm_interactions` table:
  - step;
  - messages sent;
  - response schema name;
  - raw reply;
  - provider and model;
  - latency, token counts, and the error if the call failed.
- Agent results carry the `interaction_id`, so the final human decision can be linked back to the exact prompt.
- Mock calls are recorded but flagged, so they can be left out of training.

### 2. Close the outcome gaps

- Store mapping suggestions, including the ones QA rejects.
- Store what the validator dropped from each reply: requirements the story does not support, and findings that are not grounded.
- Optional: let QA correct requirements, so requirement analysis gets real labels.

### 3. Export

`GET /api/training/export?step=…` returns two kinds of file:

- **Supervised pairs (JSONL):** `{messages, completion}`, where the completion is what the human kept (an approved or edited test case, or applied refinement text).
- **Preference pairs (JSONL):** `{prompt, chosen, rejected}`, for later preference tuning such as DPO.

Filters:
- only human-reviewed outcomes;
- exclude mock- and rule-generated output;
- date range;
- deduplication.

### 4. Training (offline script, separate environment)

- Apple MLX (`mlx-lm`) LoRA fine-tuning of a 3B–8B open model, quantised to 4-bit.
- Runs in its own Python 3.12 environment. MLX may not support the backend's Python 3.14.
- Train/validation/test split per step. Test sets are frozen and never trained on.

### 5. Local serving and routing

- `LocalLLMClient` for an OpenAI-compatible local server (Ollama or `mlx_lm.server`), using JSON-schema-constrained decoding.
- Per-step provider settings, for example:

  ```
  LLM_PROVIDER_ANALYSIS=local
  LLM_PROVIDER_TESTCASES=local
  LLM_PROVIDER_REFINEMENT=anthropic
  ```

### 6. Evaluation and promotion

- One evaluation set per step, scored against the current model (Claude or the base local model).
- A tuned model replaces the current one for a step only if it scores at least as well on that step's test set.
- Keep the previous model so a step can be rolled back.

## Feasibility on the development machine

- **Hardware:** Apple M4 Pro, 24 GB unified memory, 68 GB free disk.
- **Training:** LoRA on an 8B model at 4-bit fits; 14B and above does not fit comfortably.
- **Software:** neither MLX nor Ollama is installed yet.

## Risks and decisions to make first

- **Volume:** a few hundred good examples per step are needed before tuning beats an untuned local model. Recording (steps 1–3) should start early.
- **Label quality:** only human-reviewed outcomes are labels. Training on mock output would only teach the rule engine back.
- **Provider terms:** check Anthropic's terms before training on raw Claude replies. Text written or edited by the team is safe to use.
- **Privacy and retention:** training data contains client stories. Decide where it is stored, for how long, and who can export it.
- **Operations:** one model per step multiplies training, serving, and evaluation work. Start with the highest-volume narrow step (test case generation), not all five.

## Suggested order

1. Steps 1–3: record and export. Cheap, and useful even without training.
2. Step 6's evaluation sets. Needed to judge any model, including Claude.
3. Step 5 with an untuned local model. Measure the gap first.
4. Step 4: fine-tune only the steps where evaluation shows a gap and volume justifies it.
