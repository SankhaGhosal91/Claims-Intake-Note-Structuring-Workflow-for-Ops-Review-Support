# Claims Intake Synthetic Dataset Pack

This pack contains sanitized synthetic claim intake material for a first-pass insurance operations review workflow. The files are designed to mirror the structure, variation, and messiness of operational intake notes without using real policyholder, customer, or claim information.

## Files Included

- `data/claim_intake_notes.csv`  
  Main structured dataset with 85 synthetic intake records.

- `data/claim_intake_notes.jsonl`  
  Same records in JSON Lines format for API or pipeline testing.

- `data/reviewer_queue_mapping.csv`  
  Suggested queue taxonomy for first-pass reviewer routing.

- `data/data_dictionary.csv`  
  Field-level description of the main dataset.

- `schema/expected_output_schema.json`  
  Suggested output structure for the document intelligence workflow.

- `samples/sample_processed_outputs.csv`  
  Example structured outputs for selected records. These are starter examples, not mandatory final answers.

- `samples/sample_processed_outputs.json`  
  JSON version of the sample outputs.

- `samples/test_case_list.csv`  
  Suggested test cases covering clean, incomplete, ambiguous, and manually reviewable notes.

- `raw_note_exports/`  
  Individual text exports of each intake note for document-style processing tests.

## Intended Workflow

You can use this pack to build a first-pass processing workflow that:

- reads one intake note or a batch of notes
- extracts claim category, date, location, document mentions, missing fields, and urgency cues
- creates a concise reviewer handoff note
- recommends a reviewer queue
- flags unclear or incomplete notes for manual review
- exports structured JSON or CSV output

## Important Handling Notes

- The data is synthetic and safe to share for prototype development.
- Do not treat starter labels as perfectly reliable. Some records are intentionally ambiguous or incomplete.
- Do not generate claim approval, rejection, payout, or liability decisions.
- If a field is not present in the intake note, mark it as missing instead of inventing it.
- Keep generated summaries clearly separate from extracted facts.
- The workflow should remain review-friendly for operations users.

## Suggested Local Stack

- Python
- pandas
- FastAPI or Jupyter Notebook
- Pydantic for schema validation
- regex or rule-based extraction for predictable fields
- optional lightweight LLM use for summary generation
- CSV/JSON output files

## Review Notes

A good submission should demonstrate end-to-end processing on a subset and on the full batch. Include setup steps, assumptions, sample outputs, and limitations with the final project submission.
