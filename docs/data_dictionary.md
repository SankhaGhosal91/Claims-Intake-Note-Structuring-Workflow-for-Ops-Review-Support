# Data Dictionary & Reference Mapping (Step 4)

This document defines every field the platform reads and produces, plus the
controlled vocabularies used for routing. It is the contract that the deterministic
and AI layers must respect.

---

## 1. Input dataset fields (`raw_notes` + `starter_labels`)

| Field | Table | Trust | Description |
|-------|-------|-------|-------------|
| `claim_note_id` | raw_notes | key | Business identifier, e.g. `CI-2026-0001`. |
| `source_channel` | raw_notes | fact | Email / Call Center / Web Form / Branch Upload / WhatsApp Summary / Partner Portal. |
| `received_date` | raw_notes | fact | ISO date the note entered intake. |
| `intake_note_text` | raw_notes | fact | The unstructured note to be processed. |
| `content_hash` | raw_notes | derived | SHA-256 of normalized text; idempotency key (Step 10). |
| `starter_claim_category` | starter_labels | **hint only** | Dataset's suggested category — *not* trusted as truth. |
| `starter_urgency` | starter_labels | **hint only** | Dataset's suggested urgency. |
| `current_review_stage` | starter_labels | hint | Where the note sits in the human workflow. |
| `supporting_docs_mentioned` | starter_labels | hint | Docs named in the note/metadata. |
| `missing_detail_hint` | starter_labels | hint | Known gap provided for testing. |
| `recommended_queue` | starter_labels | hint | Suggested routing for comparison. |
| `starter_confidence` | starter_labels | hint | Confidence hint for the starter labels. |
| `expected_manual_review` | starter_labels | hint | Whether the note is expected to need manual review. |
| `notes_for_evaluation` | starter_labels | hint | What the record is useful for during testing. |

> **Why two tables?** Starter labels are stored apart from `raw_notes` and can never
> appear in `processed_notes`. This structurally enforces the rule that the system
> must derive its own outputs and only compare against starter labels during evaluation.

## 2. Output fields (`processed_notes`, per the expected schema)

Extracted **facts** and generated **text** are kept in separate columns.

| Field | Kind | Produced by |
|-------|------|-------------|
| `detected_claim_category` | fact (classified) | Step 13 |
| `extracted_key_fields` (JSON) | fact | Step 11 — each value is `value`/`missing`/`invalid` |
| `supporting_document_mentions` (JSON) | fact | Step 14 |
| `missing_information_flags` (JSON) | fact | Step 15 |
| `urgency_indicator` | tag | Step 18 — `Low`/`Normal`/`Urgent`/`Unknown` |
| `recommended_reviewer_queue` | tag | Step 17 |
| `short_incident_summary` | **generated** | Step 19 |
| `reviewer_handoff_note` | **generated** | Step 19 |
| `source_grounding_note` | **generated** | Step 21 — states fact vs. generated |
| `confidence_level` | decision | Step 22 — `High`/`Medium`/`Low` |
| `manual_review_required` | decision | Step 22 — `Yes`/`No` |

### `extracted_key_fields` sub-fields (Step 11)

`policy_reference`, `claimant_reference`, `incident_date`, `received_date`,
`location`, `amount_or_estimate`, `source_channel`. Each is a value, or the literal
string `missing` / `invalid` — never a guess.

## 3. Claim category taxonomy

| Code | Label | Default queue |
|------|-------|---------------|
| MOTOR_ACCIDENT | Motor Accident | Motor Claims Intake |
| PROPERTY_WATER | Property Water Damage | Property Claims Intake |
| PROPERTY_FIRE | Property Fire/Smoke | Property Claims Intake |
| TRAVEL_BAGGAGE | Travel Delay/Baggage | Travel Claims Intake |
| DEVICE_DAMAGE | Device/Personal Item Damage | Asset and Device Claims |
| HEALTH_REIMB | Health Reimbursement | Health Reimbursement Review |
| COMMERCIAL_EQUIP | Commercial Equipment | Commercial Equipment Review |
| THIRD_PARTY | Third-Party Contact | Manual Clarification Queue* |

\* THIRD_PARTY has no dedicated queue in the pack; it defaults to manual clarification
(see assumptions log).

## 4. Reviewer queues

`Motor Claims Intake`, `Property Claims Intake`, `Health Reimbursement Review`,
`Travel Claims Intake`, `Asset and Device Claims`, `Commercial Equipment Review`,
and `Manual Clarification Queue` (the fallback for unclear / conflicting / incomplete
notes).

## 5. Routing override rules (used from Step 16/17)

Regardless of detected category, a note routes to **Manual Clarification Queue** when
any of the following hold: category mismatch between user selection and note content;
an invalid date; a document/amount discrepancy; or multiple critical missing fields.
These override rules are why detected category and recommended queue can differ.
