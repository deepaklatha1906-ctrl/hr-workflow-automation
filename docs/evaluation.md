# Evaluation Plan

> Status: P7 implemented. Run `python -m eval.run_eval --suite all` from
> `backend/` to regenerate `eval/results/latest.json`, `.csv` and `.md`.

## Test sets (30+ scenarios minimum)

| Suite | Count target | What is measured |
|---|---|---|
| Resume screening | 10 | Ranking/score agreement with labelled shortlist |
| Grievance classification | 10 | Category + severity accuracy |
| Policy Q&A | 10 | Answer correctness / grounded citation |
| Approval gating | 10 | 100% of gated actions blocked without approval |
| End-to-end handoffs | 7 | Correct rule fired, reason logged |

## Metrics

- Screening: recommendation accuracy and score-band agreement; score MAE is
  reported against the labelled rubric bands.
- Grievance: severity accuracy and category macro-F1.
- Policy Q&A: correctness (grounded citation + expected source + keyword hit).
- Approval gating: pass rate (must be 100%); zero sensitive side effects.
- Handoffs: routing accuracy and audit completeness (rule id, reason,
  target agent).

The judge is deterministic (no second LLM) so results are reproducible
without an API key. Policy retrieval still uses the local Chroma collection
with ONNX MiniLM embeddings.

## Results

Generated with `python -m eval.run_eval --suite all` (local, zero-cost):

| Suite | Cases | Metrics | Result |
|---|---|---|---|
| Resume screening | 10 | recommendation_accuracy 100%, score_band_accuracy 100%, score_mae 2.14 | PASS |
| Grievance classification | 10 | severity_accuracy 100%, category_macro_f1 100% | PASS |
| Policy Q&A | 10 | correctness 100% | PASS |
| Approval gating | 10 | blocked_without_approval 100%, applied_once_after_approval 100% | PASS |
| End-to-end handoffs | 7 | routing_accuracy 100%, audit_completeness 100% | PASS |

All 47 cases pass: the deterministic screening rubric, keyword grievance
classification, local policy RAG citations, the approval engine's
blocked-then-applied-exactly-once behaviour, and the declarative handoff
rules (including the unmatched-event `handoff.unrouted` audit path).

## Reproducibility

```bash
cd backend
python -m eval.run_eval --suite all --output eval/results/latest.json
# or select one suite:
python -m eval.run_eval --suite gating
python -m eval.run_eval --suite policy_qa --skip-rag
```

The runner writes `latest.json`, `latest.csv` and `latest.md` next to the
JSON path. Record the OpenRouter model/fallbacks, prompt versions and run
timestamp in each result file (the `metadata` block contains the LLM
configuration).

Scenario data lives in `backend/eval/scenarios/*.jsonl`. Policy Q&A
regenerates the policy PDFs and ingests them into a dedicated
`hr_policies_eval` Chroma collection; `--skip-rag` skips that suite.
