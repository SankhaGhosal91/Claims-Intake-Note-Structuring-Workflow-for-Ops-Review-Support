# ADR 0001 — Deterministic-first pipeline & separation of starter labels

**Status:** accepted (Phase 1)

## Context
The brief demands that the system (a) separate extracted facts from generated
summaries, (b) never fabricate missing details, and (c) not make claim decisions.
The dataset also ships "starter labels" that are explicitly *not* reliable.

## Decision
1. **Deterministic-first.** All facts (IDs, dates, amounts, documents, category
   keywords, routing, urgency) are produced by auditable regex/rule code. The LLM is
   confined to human-readable narrative, which is grounded and can fall back to a
   template with no network access.
2. **Physical separation of concerns in the schema.** Starter labels live in their own
   `starter_labels` table and are absent from `processed_notes`. Generated text lives
   in dedicated columns distinct from extracted-fact columns.

## Consequences
- Outputs are explainable and testable field-by-field (feeds Step 31).
- The system cannot accidentally "learn" from or leak starter labels into its output.
- A reviewer can always see which part of an output is fact vs. generated.
- Slightly more schema surface up front, accepted for long-term stability (see A9).
