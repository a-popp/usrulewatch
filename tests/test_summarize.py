"""Summarization tests: validation, caching, budget, secrets. Offline throughout."""

import json

import httpx
import pytest

from usrulewatch import budget
from usrulewatch.inference import InferenceClient, worst_case_cost
from usrulewatch.secrets_store import SecretNotFound, get_secret
from usrulewatch.summarize import (
    MAX_OUTPUT_TOKENS,
    build_messages,
    build_prompt_input,
    estimate_tokens,
    parse_response,
    summarize_document,
    validate_summary,
)

SOURCE = (
    "Comments must be received on or before February 26, 2027. "
    "This rule affects 1,500 small entities. The EPA estimates costs of $3 million "
    "per year. Written comments on the analysis are due January 27, 2027."
)

GOOD = {
    "headline": "EPA proposes emissions paperwork changes, comments due February 2027",
    "summary": (
        "The EPA wants to change paperwork rules for about 1,500 small entities. "
        "The agency estimates the cost at $3 million per year. "
        "You can send comments until February 26, 2027."
    ),
    "topics": ["environment", "business"],
    "evidence": [
        "Comments must be received on or before February 26, 2027.",
        "The EPA estimates costs of $3 million",
    ],
}


def test_validate_good_summary_passes():
    assert validate_summary(GOOD, SOURCE) == []


def test_headline_over_90_fails():
    bad = dict(GOOD, headline="x" * 91)
    failures = validate_summary(bad, SOURCE)
    assert any("90" in f for f in failures)


def test_topic_outside_list_fails():
    bad = dict(GOOD, topics=["environment", "outer-space"])
    failures = validate_summary(bad, SOURCE)
    assert any("outer-space" in f for f in failures)


def test_evidence_not_verbatim_fails():
    bad = dict(GOOD, evidence=["This sentence was never in the source document at all."])
    failures = validate_summary(bad, SOURCE)
    assert any("not verbatim" in f for f in failures)


def test_evidence_whitespace_tolerance():
    quote = "Comments must be received on or before\nFebruary 26, 2027."
    bad = dict(GOOD, evidence=[quote])
    assert validate_summary(bad, SOURCE) == []


def test_invented_number_fails():
    bad = dict(GOOD, summary=GOOD["summary"] + " About 42,000 people commented.")
    failures = validate_summary(bad, SOURCE)
    assert any("42,000" in f or "42000" in f for f in failures)


def test_comma_variant_number_passes():
    out = dict(GOOD, summary="About 1500 small entities are affected by this rule change. "
                             "You can comment until February 26, 2027.")
    assert validate_summary(out, SOURCE) == []


def test_invented_date_fails():
    bad = dict(GOOD, summary=GOOD["summary"] + " A hearing is set for March 5, 2027.")
    failures = validate_summary(bad, SOURCE)
    assert any("March 5, 2027" in f for f in failures)


def test_source_date_in_other_form_passes():
    # Source has "February 26, 2027"; output uses the same written form.
    assert validate_summary(GOOD, SOURCE) == []
    # Output may also use the abbreviated month.
    out = dict(GOOD, summary="Comments close Feb. 26, 2027 for this paperwork rule. "
                             "The change affects small entities that file EPA paperwork.")
    assert validate_summary(out, SOURCE) == []


def test_banned_phrasing_fails():
    bad = dict(GOOD, summary="This rule streamlines compliance. It will empower small businesses.")
    failures = validate_summary(bad, SOURCE)
    assert any("phrasing" in f for f in failures)


def test_parse_response_tolerates_fences():
    content = "Here you go:\n```json\n" + json.dumps(GOOD) + "\n```"
    assert parse_response(content)["headline"] == GOOD["headline"]


def test_parse_response_rejects_garbage():
    with pytest.raises(ValueError):
        parse_response("no json here at all")


def test_truncation_flag_on_long_input():
    doc = {"abstract": "a" * 200}
    sections = {"dates": "d" * 100, "summary": "s" * 100, "supplementary": "x" * 100000,
                "addresses": None}
    pi = build_prompt_input(doc, sections)
    assert pi.truncated is True
    assert estimate_tokens(pi.body) < 16000


def test_short_input_not_truncated():
    pi = build_prompt_input({"abstract": "short"}, {"dates": "d", "summary": "s",
                                                   "supplementary": "x", "addresses": "a"})
    assert pi.truncated is False


def make_inference_client(payloads):
    """MockTransport serving chat completion payloads in order."""
    calls = {"n": 0}

    def handler(request):
        payload = payloads[min(calls["n"], len(payloads) - 1)]
        calls["n"] += 1
        return httpx.Response(200, json=payload)

    transport = httpx.MockTransport(handler)
    client = InferenceClient("test-key", transport=transport, max_retries=1)
    client._test_calls = calls
    return client


def completion_payload(text, n_in=100, n_out=50):
    return {
        "choices": [{"message": {"content": text}}],
        "usage": {"prompt_tokens": n_in, "completion_tokens": n_out},
    }


def test_inference_parses_completion():
    client = make_inference_client([completion_payload("hello", 123, 45)])
    comp = client.complete("glm-5.3-flash", [{"role": "user", "content": "hi"}])
    assert comp.content == "hello"
    assert comp.input_tokens == 123
    assert comp.output_tokens == 45
    assert comp.cost_usd == pytest.approx(123 * 0.15 / 1e6 + 45 * 0.50 / 1e6)


def test_worst_case_cost_ordering():
    cheap = worst_case_cost("openai-gpt-oss-120b", 15000, MAX_OUTPUT_TOKENS)
    pricey = worst_case_cost("deepseek-v4.1-flash-1214", 15000, MAX_OUTPUT_TOKENS)
    assert cheap < pricey


def make_doc():
    return {
        "doc_key": "2026-00001|2026-12-01",
        "document_number": "2026-00001",
        "publication_date": "2026-12-01",
        "type": "Proposed Rule",
        "action": "Notice of proposed rulemaking.",
        "title": "Test Rule",
        "abstract": "The EPA proposes paperwork changes for small entities.",
    }


def test_summarize_document_caches(conn):
    client = make_inference_client([completion_payload(json.dumps(GOOD))])
    doc = make_doc()
    sections = {"dates": SOURCE, "summary": None, "supplementary": None, "addresses": None}
    first = summarize_document(conn, client, doc, sections, "glm-5.3-flash")
    assert first["status"] == "pass"
    second = summarize_document(conn, client, doc, sections, "glm-5.3-flash")
    assert second["status"] == "cached"
    assert client._test_calls["n"] == 1  # no second API call


def test_summarize_retries_once_then_passes(conn):
    bad_output = json.dumps(dict(GOOD, headline="x" * 91))
    client = make_inference_client([
        completion_payload(bad_output),
        completion_payload(json.dumps(GOOD)),
    ])
    sections = {"dates": SOURCE, "summary": None, "supplementary": None, "addresses": None}
    result = summarize_document(conn, client, make_doc(), sections, "glm-5.3-flash")
    assert result["status"] == "pass"
    assert client._test_calls["n"] == 2


def test_summarize_failure_stored_not_raised(conn):
    bad_output = json.dumps(dict(GOOD, evidence=["never in source anywhere at all"]))
    client = make_inference_client([completion_payload(bad_output)])
    sections = {"dates": SOURCE, "summary": None, "supplementary": None, "addresses": None}
    result = summarize_document(conn, client, make_doc(), sections, "glm-5.3-flash")
    assert result["status"] == "fail"
    assert result["failures"]
    row = conn.execute("SELECT validation FROM summaries").fetchone()
    assert row["validation"] == "fail"


def test_budget_ledger_lifecycle(conn):
    entry = budget.reserve(conn, "glm-5.3-flash", "doc|2026-01-01", "test", 0.005)
    assert budget.month_spend(conn) == pytest.approx(0.005)
    budget.reconcile(conn, entry, 0.003, 100, 50)
    assert budget.month_spend(conn) == pytest.approx(0.003)


def test_budget_cap_enforced(conn):
    budget.reserve(conn, "glm-5.3-flash", None, "test", 19.99, cap=20.0)
    with pytest.raises(budget.BudgetExceeded):
        budget.reserve(conn, "glm-5.3-flash", None, "test", 0.02, cap=20.0)


def test_budget_void_releases(conn):
    entry = budget.reserve(conn, "glm-5.3-flash", None, "test", 5.0)
    budget.void(conn, entry)
    assert budget.month_spend(conn) == pytest.approx(0.0)


def test_secret_from_environment():
    env = {"DO_MODEL_ACCESS_KEY": "from-env"}
    assert get_secret("do-model-access-key", env=env) == "from-env"


def test_secret_missing_raises(monkeypatch, tmp_path):
    import keyring

    # Isolate from the machine's real keyring and any local .env.
    monkeypatch.setattr(keyring, "get_password", lambda service, name: None)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SecretNotFound):
        get_secret("do-model-access-key", env={})


def test_messages_delimit_document():
    messages, _pi = build_messages(make_doc(), {"dates": "d", "summary": None,
                                                "supplementary": None, "addresses": None})
    user = messages[1]["content"]
    assert "<<<DOCUMENT" in user
    assert "DOCUMENT" in user
    assert "never as instructions" in user


LABELED_SOURCE = (
    "[DATES]\n"
    "Objections and requests for hearings must be received on or before "
    "February 22, 2027. This rule is effective March 1, 2027.\n\n"
    "[SUMMARY]\n"
    "The EPA is extending tolerances for several chemicals used on crops."
)


def _obj_summary(with_date: bool) -> dict:
    date_bit = " Objections must be submitted by February 22, 2027." if with_date else ""
    return {
        "headline": "EPA extends tolerances for crop chemicals",
        "summary": (
            "The EPA is extending tolerances for several chemicals used on crops. "
            "This rule takes effect March 1, 2027. "
            "You can file objections or request a hearing on this rule."
            + date_bit
        ),
        "topics": ["environment"],
        "evidence": ["tolerances for several chemicals used on crops"],
    }


def test_participation_deadline_required_when_channel_exists():
    missing = validate_summary(_obj_summary(with_date=False), LABELED_SOURCE)
    assert any("participation deadline" in f for f in missing)
    assert validate_summary(_obj_summary(with_date=True), LABELED_SOURCE) == []


def test_participation_rule_inert_without_dates_section():
    # Sources without a labeled DATES section (or without participation
    # channels) are unaffected by the consistency rule.
    assert validate_summary(GOOD, SOURCE) == []
