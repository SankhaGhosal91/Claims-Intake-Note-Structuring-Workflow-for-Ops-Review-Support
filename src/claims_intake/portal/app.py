"""Streamlit Reviewer Portal (Step 28).

A reviewer-facing screen over the same service layer the API uses (in-process — no need
to run the API separately). It shows the dashboard, a filterable claims queue, a full
claim detail view that clearly separates *extracted facts* from *AI-generated* text,
semantic search, and the quarantine list. Reviewer actions are workflow-only — the
portal never approves, rejects, or prices a claim.

Run:  streamlit run src/claims_intake/portal/app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

# make the package importable when launched via `streamlit run` without installation
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import streamlit as st  # noqa: E402

from claims_intake.api import service  # noqa: E402
from claims_intake.api.security import get_current_user  # noqa: E402

st.set_page_config(page_title="Claims Intake Reviewer", page_icon="📋", layout="wide")

_CONF_COLOR = {"High": "🟢", "Medium": "🟡", "Low": "🔴"}
_SEV_COLOR = {"block": "🔴", "warn": "🟠", "info": "🔵"}


def _badge(label: str, value: str) -> str:
    return f"**{label}:** {value}"


def dashboard():
    st.header("📊 Operations Dashboard")
    s = service.stats()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Processed claims", s["processed"])
    c2.metric("Need manual review", s["manual_review"])
    c3.metric("Open quarantine", s["quarantined_open"])
    c4.metric("Ingested (raw)", s["raw_notes"])

    col_a, col_b, col_c = st.columns(3)
    with col_a:
        st.caption("By reviewer queue")
        st.bar_chart(s["by_queue"], horizontal=True)
    with col_b:
        st.caption("By confidence")
        st.bar_chart(s["by_confidence"])
    with col_c:
        st.caption("By claim category")
        st.bar_chart(s["by_category"], horizontal=True)

    st.markdown("---")
    d1, d2, d3 = st.columns(3)
    d1.caption("By urgency"); d1.bar_chart(s.get("by_urgency", {}))
    d2.caption("Discrepancies detected"); d2.bar_chart(s.get("by_discrepancy", {}), horizontal=True)
    d3.metric("Text via OCR", s.get("ocr_used", 0))
    d3.metric("Duplicate links", s.get("duplicate_links", 0))


def claims_queue():
    st.header("🗂️ Claims Queue")
    f1, f2, f3 = st.columns(3)
    queue = f1.selectbox("Queue", ["(all)"] + list(service.stats()["by_queue"].keys()))
    manual = f2.selectbox("Manual review", ["(all)", "Yes", "No"])
    conf = f3.selectbox("Confidence", ["(all)", "High", "Medium", "Low"])

    claims = service.list_claims(
        queue=None if queue == "(all)" else queue,
        manual_review=None if manual == "(all)" else manual,
        confidence=None if conf == "(all)" else conf, limit=500)
    st.caption(f"{len(claims)} claim(s)")

    for c in claims:
        cols = st.columns([2, 3, 3, 2, 2, 1])
        cols[0].write(f"**{c['claim_note_id']}**")
        cols[1].write(c.get("detected_claim_category") or "_Unclassified_")
        cols[2].write(c.get("recommended_reviewer_queue") or "-")
        cols[3].write(f"{_CONF_COLOR.get(c.get('confidence_level'), '')} {c.get('confidence_level') or '-'}")
        cols[4].write("🚩 manual" if c.get("manual_review_required") == "Yes" else "auto")
        if cols[5].button("Open", key=f"open_{c['claim_note_id']}"):
            st.session_state["selected"] = c["claim_note_id"]
            st.session_state["page"] = "Claim detail"
            st.rerun()


def claim_detail():
    st.header("🔎 Claim Detail")
    claim_id = st.session_state.get("selected")
    claim_id = st.text_input("Claim note ID", value=claim_id or "")
    if not claim_id:
        st.info("Enter a claim ID or open one from the Claims Queue.")
        return
    d = service.get_claim(claim_id)
    if d is None:
        st.error(f"No claim found: {claim_id}")
        return

    top = st.columns(5)
    top[0].markdown(_badge("Category", d.get("detected_claim_category") or "Unclassified"))
    top[1].markdown(_badge("Queue", d.get("recommended_reviewer_queue") or "-"))
    top[2].markdown(_badge("Confidence",
                    f"{_CONF_COLOR.get(d.get('confidence_level'),'')} {d.get('confidence_level') or '-'}"))
    top[3].markdown(_badge("Manual review", d.get("manual_review_required") or "-"))
    top[4].markdown(_badge("Urgency", d.get("urgency_indicator") or "-"))

    left, right = st.columns(2)

    with left:
        st.subheader("✅ Extracted facts")
        st.caption("Deterministic — copied from the note, never guessed.")
        st.table([{"field": k, "value": v} for k, v in d["extracted_key_fields"].items()])

        st.subheader("📎 Supporting documents")
        docs = d["supporting_document_mentions"]
        if docs:
            st.table([{"document": m["surface_text"],
                       "available": "yes" if m.get("available") else "no"} for m in docs])
        else:
            st.write("_none mentioned_")

    with right:
        st.subheader("📝 AI-generated summary")
        st.caption("Generated text — grounded against the note, not an extracted fact.")
        st.info(d.get("short_incident_summary") or "_not generated_")
        st.markdown("**Reviewer handoff note**")
        st.write(d.get("reviewer_handoff_note") or "_not generated_")
        st.caption(f"🔒 Grounding: {d.get('source_grounding_note') or '-'}")

    st.subheader("⚠️ Flags & discrepancies")
    fc1, fc2 = st.columns(2)
    with fc1:
        st.markdown("**Missing information**")
        miss = d["missing_information_flags"]
        st.write("\n".join(f"- {m}" for m in miss) if miss else "_none_")
    with fc2:
        st.markdown("**Discrepancies**")
        disc = d["discrepancies"]
        if disc:
            for x in disc:
                st.write(f"{_SEV_COLOR.get(x['severity'],'')} **{x['rule_code']}** — {x['detail']}")
        else:
            st.write("_none_")

    with st.expander("🕑 Timeline & relationships"):
        for e in d["timeline"]:
            st.write(f"`{e['event_time']}`  **{e['event_type']}**  {e['detail']}")
        rel = d["relationships"]
        st.caption(f"Duplicates: {rel['duplicates'] or '-'} | Duplicate of: "
                   f"{rel['duplicate_of'] or '-'} | Same claimant: {rel['same_claimant'] or '-'}")

    with st.expander("📄 Original note text"):
        st.text(d["source"].get("normalized_text") or d["source"].get("intake_note_text") or "")

    st.subheader("🧑‍💼 Reviewer action")
    st.caption("Workflow only — the system never approves, rejects, or prices a claim.")
    ac1, ac2 = st.columns([1, 3])
    action = ac1.selectbox("Action", ["reviewed", "needs_info", "comment"])
    note = ac2.text_input("Note", key="review_note")
    if st.button("Record action"):
        user = get_current_user()
        res = service.review_action(claim_id, action, note, user.username)
        st.success(f"Recorded: {res.get('status')}") if res.get("status") == "recorded" \
            else st.error(res.get("detail"))


def search_page():
    st.header("🔍 Semantic search")
    q = st.text_input("Find claims by meaning (e.g. 'water leak in kitchen', 'car collision')")
    if q:
        hits = service.search(q, k=8)
        if not hits:
            st.write("_no matches_")
        for h in hits:
            cols = st.columns([2, 1, 6])
            cols[0].write(f"**{h['claim_note_id']}**")
            cols[1].write(f"{h['score']:.3f}")
            cols[2].write(h["snippet"])


def quarantine_page():
    st.header("🚧 Quarantine")
    items = service.list_quarantine(resolved=False)
    st.caption(f"{len(items)} open item(s)")
    for it in items:
        cols = st.columns([1, 2, 2, 4, 1])
        cols[0].write(f"#{it['id']}")
        cols[1].write(it["reason_code"])
        cols[2].write(it.get("claim_note_id") or "-")
        cols[3].write(it.get("detail") or "")
        if cols[4].button("Resolve", key=f"res_{it['id']}"):
            from claims_intake import qc
            qc.resolve_quarantine(it["id"], "resolved in portal")
            st.rerun()
    if not items:
        st.success("Nothing in quarantine.")


def assistant_page():
    st.header("💬 Ask the claims (RAG assistant)")
    st.caption("Answers are drawn only from the actual claim notes, with citations. "
               "The assistant does not make claim decisions.")
    q = st.text_input("Ask a question (e.g. 'which claims mention baggage delay?')")
    if q:
        from claims_intake.ai import ask
        with st.spinner("Retrieving and answering..."):
            ans = ask(q, k=6)
        st.markdown(f"**Answer** _(via {ans.generated_by})_")
        st.write(ans.answer)
        st.caption("Sources")
        for s in ans.sources:
            st.write(f"- **{s['claim_note_id']}** ({s['score']:.3f}) — {s['snippet']}")


PAGES = {
    "Dashboard": dashboard,
    "Assistant": assistant_page,
    "Claims queue": claims_queue,
    "Claim detail": claim_detail,
    "Search": search_page,
    "Quarantine": quarantine_page,
}


def main():
    st.sidebar.title("📋 Claims Intake")
    st.sidebar.caption("First-pass reviewer support · single-reviewer mode")
    st.session_state.setdefault("page", "Dashboard")
    choice = st.sidebar.radio("Go to", list(PAGES), index=list(PAGES).index(st.session_state["page"]))
    st.session_state["page"] = choice
    st.sidebar.markdown("---")
    st.sidebar.caption("This tool structures intake notes for a human reviewer. "
                       "It does not make claim decisions.")
    PAGES[choice]()


main()
