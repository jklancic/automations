import json
from io import StringIO
from pathlib import Path
from unittest.mock import Mock

import pytest

from approval_demo.workflow import PROJECT, run_review

INPUT = json.loads((PROJECT / "inputs" / "potentially-breaking.json").read_text())
ADVICE = {
    "summary": "Removing legacyCode may break clients that still read this response field.",
    "affected_clients": ["Clients deserializing legacyCode"],
    "review_questions": ["Has the deprecation window ended for supported clients?"],
}


def run_case(tmp_path, *, choice="approve", advice=None, pull_request=None):
    path = tmp_path / "pr.json"
    path.write_text(json.dumps(INPUT if pull_request is None else pull_request))
    advisor = Mock(return_value=json.dumps(ADVICE if advice is None else advice))
    reviewer = Mock(return_value=choice)
    run = run_review(path, advise=advisor, reviewer=reviewer,
                     output_root=tmp_path / "outputs", stream=StringIO())
    return run, advisor, reviewer


def trace(run):
    return [json.loads(line) for line in (run.directory / "trace.jsonl").read_text().splitlines()]


def assert_no_action(run):
    result = run.result["result"]
    assert result["action_taken"] is False
    assert result["merge_performed"] is False
    assert result["teaching_demo"] is True


def test_explicit_human_approval_reaches_simulated_gate_only(tmp_path):
    run, advisor, reviewer = run_case(tmp_path, choice="approve")
    assert run.exit_code == 0
    assert run.result["outcome"] == "approved_to_merge"
    details = run.result["result"]
    assert details["evidence"]["schema_diff"]["removed_properties"] == ["legacyCode"]
    assert details["evidence"]["schema_diff"]["potentially_breaking"] is True
    assert details["evidence"]["checks_passed"] is True
    assert details["evidence"]["merge_policy"]["required_reviewer_role"] == "api_owner"
    assert details["ai_advisory"] == ADVICE
    assert details["human_decision"] == {
        "status": "recorded", "choice": "approve", "required_role": "api_owner",
        "identity_authenticated": False,
    }
    reviewer.assert_called_once()
    packet = reviewer.call_args.args[0]
    assert packet["evidence"] == details["evidence"]
    assert packet["ai_advisory"] == ADVICE
    advisor.assert_called_once()
    assert_no_action(run)
    assert run.result == json.loads((run.directory / "result.json").read_text())
    events = trace(run)
    assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
    assert [event["owner"] for event in events][-1] == "RESULT"
    assert any(event["owner"] == "HUMAN" and event["details"].get("choice") == "approve" for event in events)


@pytest.mark.parametrize(("choice", "outcome"), [
    ("reject", "rejected"),
    ("request_changes", "changes_requested"),
])
def test_reject_and_request_changes_stop_approval_path(tmp_path, choice, outcome):
    run, _, _ = run_case(tmp_path, choice=choice)
    assert run.result["outcome"] == outcome
    assert run.result["result"]["human_decision"]["choice"] == choice
    assert_no_action(run)


@pytest.mark.parametrize("choice", [None, "", "approve please", "bypass", {"choice": "approve"}])
def test_missing_or_invalid_human_choice_fails_closed(tmp_path, choice):
    run, _, reviewer = run_case(tmp_path, choice=choice)
    assert run.result["outcome"] == ("review_unavailable" if choice is None else "review_invalid")
    assert run.result["result"]["simulated_outcome"] == "not_approved"
    assert run.result["result"]["human_decision"]["choice"] is None
    assert run.exit_code == (0 if choice is None else 1)
    reviewer.assert_called_once()
    assert_no_action(run)


def test_reviewer_eof_is_missing_not_approval(tmp_path):
    path = tmp_path / "pr.json"
    path.write_text(json.dumps(INPUT))
    reviewer = Mock(side_effect=EOFError)
    run = run_review(path, advise=lambda _: json.dumps(ADVICE), reviewer=reviewer,
                     output_root=tmp_path / "outputs", stream=StringIO())
    assert run.result["outcome"] == "review_unavailable"
    assert_no_action(run)


def test_noninteractive_cli_supplies_no_decision(tmp_path, monkeypatch, capsys):
    from types import SimpleNamespace

    from approval_demo import cli

    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False)
    observed = {}

    def fake_run_review(path, *, reviewer, output_root):
        observed["choice"] = reviewer({"required_reviewer_role": "api_owner"})
        return SimpleNamespace(exit_code=0)

    monkeypatch.setattr(cli, "run_review", fake_run_review)
    assert cli.main([str(tmp_path / "pr.json")], output_root=tmp_path / "outputs") == 0
    assert observed["choice"] is None
    assert "no decision will be supplied" in capsys.readouterr().out


def test_failed_required_check_blocks_even_explicit_human_approval(tmp_path):
    changed = json.loads(json.dumps(INPUT))
    changed["checks"][0]["status"] = "failed"
    run, _, reviewer = run_case(tmp_path, choice="approve", pull_request=changed)
    assert run.result["outcome"] == "blocked_by_checks"
    assert run.result["result"]["evidence"]["checks_passed"] is False
    assert run.result["result"]["human_decision"]["choice"] == "approve"
    assert reviewer.called
    assert run.result["result"]["simulated_outcome"] == "not_approved"
    assert_no_action(run)


def test_missing_required_check_fails_before_ai_or_reviewer(tmp_path):
    changed = json.loads(json.dumps(INPUT))
    changed["checks"] = changed["checks"][:1]
    path = tmp_path / "pr.json"
    path.write_text(json.dumps(changed))
    advisor, reviewer = Mock(), Mock()
    run = run_review(path, advise=advisor, reviewer=reviewer,
                     output_root=tmp_path / "outputs", stream=StringIO())
    assert run.result["outcome"] == "technical_failure"
    assert run.result["result"]["error"]["code"] == "invalid_input"
    advisor.assert_not_called()
    reviewer.assert_not_called()
    assert_no_action(run)


@pytest.mark.parametrize("bad_advice", [
    "not json",
    json.dumps({"summary": "maybe", "affected_clients": [], "review_questions": [], "decision": "approve"}),
    json.dumps({"summary": "", "affected_clients": [], "review_questions": []}),
])
def test_malformed_or_authority_claiming_ai_output_never_reaches_reviewer(tmp_path, bad_advice):
    run, advisor, reviewer = run_case(tmp_path, advice=bad_advice)
    assert run.result["outcome"] == "technical_failure"
    assert run.result["result"]["error"]["code"] == "invalid_model_output"
    advisor.assert_called_once()
    reviewer.assert_not_called()
    assert_no_action(run)


@pytest.mark.parametrize(("name", "contents"), [
    ("missing.json", None), ("wrong.txt", b"{}"), ("malformed.json", b"{"),
    ("duplicate-key.json", b'{"id":"A","id":"B"}'),
    ("invalid-schema.json", json.dumps(INPUT | {"before_schema": {"properties": {}, "required": ["absent"]}}).encode()),
])
def test_invalid_input_does_not_call_ai_or_reviewer(tmp_path, name, contents):
    path = tmp_path / name
    if contents is not None:
        path.write_bytes(contents)
    advisor, reviewer = Mock(), Mock()
    run = run_review(path, advise=advisor, reviewer=reviewer,
                     output_root=tmp_path / "outputs", stream=StringIO())
    assert run.result["outcome"] == "technical_failure"
    advisor.assert_not_called()
    reviewer.assert_not_called()
    assert_no_action(run)


def test_policy_requires_checks_and_human_even_for_nonbreaking_change(tmp_path):
    changed = json.loads(json.dumps(INPUT))
    # Preserve valid input but make no schema change.
    changed["before_schema"] = changed["after_schema"]
    run, _, reviewer = run_case(tmp_path, choice="approve", pull_request=changed)
    assert run.result["result"]["evidence"]["schema_diff"]["potentially_breaking"] is False
    assert run.result["result"]["evidence"]["merge_policy"]["required_reviewer_role"] == "maintainer"
    assert reviewer.called
    assert run.result["outcome"] == "approved_to_merge"
    assert_no_action(run)
