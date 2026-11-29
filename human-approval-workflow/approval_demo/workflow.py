"""Fixed code-owned PR review stages with a human-only consequential gate."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from demo_common.artifacts import Story
from demo_common.errors import DemoError

from .models import ImpactAdvice, PullRequest, parse_json

PROJECT = Path(__file__).resolve().parents[1]
OUTPUT_ROOT = PROJECT.parent / "outputs"
REQUIRED_CHECKS = ("contract_tests", "compatibility_tests")
HUMAN_CHOICES = {"approve", "reject", "request_changes"}


@dataclass(frozen=True)
class Run:
    result: dict
    directory: Path

    @property
    def exit_code(self):
        return 1 if self.result["outcome"] in {"technical_failure", "review_invalid"} else 0


def read_pull_request(path: Path) -> PullRequest:
    try:
        if path.suffix.lower() != ".json" or not path.is_file():
            raise ValueError("Not a JSON file")
        with path.open("rb") as handle:
            raw = handle.read(32_769)
        if not raw or len(raw) > 32_768:
            raise ValueError("Empty or oversized input")
        return parse_json(raw.decode("utf-8"), PullRequest, code="invalid_input")
    except (OSError, UnicodeError, ValueError) as exc:
        raise DemoError("invalid_input", "Select a readable UTF-8 PR JSON file of at most 32 KiB.") from exc


def schema_diff(pr: PullRequest) -> dict:
    before, after = pr.before_schema, pr.after_schema
    before_names, after_names = set(before.properties), set(after.properties)
    removed = sorted(before_names - after_names)
    added = sorted(after_names - before_names)
    changed = sorted(name for name in before_names & after_names
                     if before.properties[name] != after.properties[name])
    incompatible = sorted(name for name in before_names & after_names
                          if (before.properties[name].type, before.properties[name].format)
                          != (after.properties[name].type, after.properties[name].format))
    required_removed = sorted(set(before.required) - set(after.required))
    required_added = sorted(set(after.required) - set(before.required))
    breaking_reasons = []
    if removed:
        breaking_reasons.append("removed_public_fields")
    if required_added:
        breaking_reasons.append("newly_required_fields")
    if incompatible:
        breaking_reasons.append("changed_field_types_or_formats")
    return {
        "removed_properties": removed,
        "added_properties": added,
        "changed_properties": changed,
        "incompatible_properties": incompatible,
        "no_longer_required": required_removed,
        "newly_required": required_added,
        "potentially_breaking": bool(breaking_reasons),
        "breaking_reasons": breaking_reasons,
    }


def run_review(input_path: Path, *, advise: Callable[[dict], str] | None = None,
               reviewer: Callable[[dict], str | None] | None = None,
               output_root: Path = OUTPUT_ROOT, stream: TextIO | None = None) -> Run:
    """A person owns this consequential gate, unlike code-owned invoice routing.

    Unlike support or incident AI, the model only advises and never selects an action.
    """
    story = Story(output_root, stream, prefix="pr-review-")
    details = {
        "pull_request": None,
        "evidence": None,
        "ai_advisory": None,
        "human_decision": {"status": "not_requested", "choice": None, "required_role": None},
        "simulated_outcome": None,
        "action_taken": False,
        "merge_performed": False,
        "teaching_demo": True,
    }
    result = {"approach": "human_approval_workflow", "input_reference": input_path.name,
              "outcome": None, "result": details}
    stage = "1/read_input"
    try:
        story.event("CODE", stage, "Read one synthetic PR snapshot; reject invalid input before AI.")
        pr = read_pull_request(input_path)
        details["pull_request"] = {"id": pr.id, "title": pr.title}

        stage = "2/establish_facts"
        diff = schema_diff(pr)
        check_results = {check.name: check.model_dump() for check in pr.checks}
        checks_passed = all(check_results[name]["status"] == "passed" for name in REQUIRED_CHECKS)
        required_role = "api_owner" if diff["potentially_breaking"] else "maintainer"
        evidence = {
            "schema_diff": diff,
            "checks": check_results,
            "required_checks": list(REQUIRED_CHECKS),
            "checks_passed": checks_passed,
            "merge_policy": {
                "checks_must_pass": True,
                "human_approval_required": True,
                "required_reviewer_role": required_role,
                "breaking_change_requires_api_owner": diff["potentially_breaking"],
            },
        }
        details["evidence"] = evidence
        story.event("CODE", stage,
                    f"Computed schema diff: removed={diff['removed_properties'] or 'none'}, "
                    f"added={diff['added_properties'] or 'none'}, changed={diff['changed_properties'] or 'none'}, "
                    f"newly_required={diff['newly_required'] or 'none'}, "
                    f"potentially_breaking={diff['potentially_breaking']}.",
                    evidence_reference="input.before_schema -> input.after_schema", schema_diff=diff)
        for name in REQUIRED_CHECKS:
            check = check_results[name]
            story.event("CODE", stage, f"Observed {name}: {check['status']} ({check['summary']}).",
                        evidence_reference=f"input.checks.{name}", check=check)
        story.event("CODE", stage,
                    f"Policy requires both checks to pass and explicit {required_role} approval; code owns eligibility.",
                    required_checks=list(REQUIRED_CHECKS), checks_passed=checks_passed,
                    required_reviewer_role=required_role)

        stage = "3/interpret_impact"
        if advise is None:
            from .ai import explain
            advise = explain
        context = {
            "pull_request": {"id": pr.id, "title": pr.title, "description": pr.description},
            "schema_diff": diff,
            "check_results": check_results,
            "policy": evidence["merge_policy"],
        }
        story.event("AI", stage, "Explain possible client impact for the reviewer; AI cannot decide policy or approval.")
        advice = parse_json(advise(context), ImpactAdvice, code="invalid_model_output")
        details["ai_advisory"] = advice.model_dump()
        story.event("AI", stage,
                    f"Advisory: {advice.summary}; possible affected clients={advice.affected_clients or 'unspecified'}; "
                    f"review questions={advice.review_questions or 'none'}.",
                    affected_clients=advice.affected_clients, review_questions=advice.review_questions)

        stage = "4/human_review"
        packet = {"evidence": evidence, "ai_advisory": advice.model_dump(),
                  "required_reviewer_role": required_role,
                  "allowed_choices": ["approve", "reject", "request_changes"]}
        details["human_decision"] = {"status": "awaiting_decision", "choice": None,
                                      "required_role": required_role,
                                      "identity_authenticated": False}
        story.event("CODE", stage,
                    f"Present evidence and advisory to the human {required_role}; only that person's explicit choice controls this gate.",
                    evidence_references=["input.before_schema", "input.after_schema", *[f"input.checks.{name}" for name in REQUIRED_CHECKS]],
                    advisory=advice.model_dump(), allowed_choices=packet["allowed_choices"])
        if reviewer is None:
            choice = None
        else:
            try:
                choice = reviewer(packet)
            except EOFError:
                choice = None
        if choice is None:
            details["human_decision"] = {"status": "not_provided", "choice": None,
                                          "required_role": required_role,
                                          "identity_authenticated": False}
            result["outcome"] = "review_unavailable"
            details["simulated_outcome"] = "not_approved"
            story.event("HUMAN", stage, "No reviewer decision was supplied; fail closed with no approval or merge.",
                        choice=None)
        elif not isinstance(choice, str) or choice not in HUMAN_CHOICES:
            details["human_decision"] = {"status": "invalid", "choice": None,
                                          "required_role": required_role,
                                          "identity_authenticated": False}
            result["outcome"] = "review_invalid"
            details["simulated_outcome"] = "not_approved"
            story.event("HUMAN", stage, "Reviewer input was invalid; no approval or merge is permitted.",
                        valid_choices=sorted(HUMAN_CHOICES))
        else:
            details["human_decision"] = {"status": "recorded", "choice": choice,
                                          "required_role": required_role,
                                          "identity_authenticated": False}
            if choice == "approve" and not checks_passed:
                result["outcome"] = "blocked_by_checks"
                details["simulated_outcome"] = "not_approved"
                story.event("CODE", stage, "Human approval cannot override failed required checks; block simulated merge approval.",
                            failed_checks=[name for name in REQUIRED_CHECKS if check_results[name]["status"] != "passed"])
            elif choice == "approve":
                result["outcome"] = "approved_to_merge"
                details["simulated_outcome"] = "approved_to_merge"
                story.event("HUMAN", stage, f"Human {required_role} explicitly approved after reviewing the evidence; simulated approval only.",
                            choice=choice, required_role=required_role)
            elif choice == "reject":
                result["outcome"] = "rejected"
                details["simulated_outcome"] = "rejected"
                story.event("HUMAN", stage, "Human reviewer rejected the PR; the approval path stops.", choice=choice)
            else:
                result["outcome"] = "changes_requested"
                details["simulated_outcome"] = "changes_requested"
                story.event("HUMAN", stage, "Human reviewer requested changes; the approval path stops.", choice=choice)

        stage = "5/result"
        details["action_taken"] = False
        details["merge_performed"] = False
        story.event("CODE", stage, "Record a local simulated outcome only; no Git host, merge, or external write is available.",
                    action_taken=False, merge_performed=False)
    except DemoError as exc:
        result["outcome"] = "technical_failure"
        details["simulated_outcome"] = "not_approved"
        details["error"] = {"code": exc.code, "message": str(exc), "stage": stage}
    except Exception:  # noqa: BLE001 - do not expose raw SDK errors or untrusted payloads
        result["outcome"] = "technical_failure"
        details["simulated_outcome"] = "not_approved"
        details["error"] = {"code": "execution_failed", "message": "PR review failed; no merge or external action occurred.", "stage": stage}

    story.event("RESULT", "final", f"{result['outcome']}; action_taken=false; merge_performed=false.",
                outcome=result["outcome"], action_taken=False, merge_performed=False)
    return Run(story.result(result), story.directory)
