# Human approval gate: public API pull-request review

A synthetic public-API PR demonstrates a consequential human decision inside a **fixed, code-controlled workflow**. Python computes the schema diff, reports the supplied check snapshot, and applies merge policy. AI offers a validated explanation of possible client impact. A human reviewer then explicitly chooses `approve`, `reject`, or `request_changes`. Only an explicit valid approval with all required checks passing reaches the simulated `approved_to_merge` outcome.

That outcome is only a local teaching artifact. The example has no Git-hosting integration, merge capability, or external write. Reviewer identity and role are not authenticated, so this is not a production approval system.

## Run it

From the repository root, synchronize the verified shared Python 3.12 environment:

```sh
uv sync --locked
```

Configure the same SAP AI SDK/local HAI proxy variables used by the other examples (`AI_PROXY_API_KEY`, `AI_MODEL`, and optionally `AI_PROXY_URL`). See the [root setup](../README.md#quick-start-invoice-workflow) and [configuration template](../.env.example). The application does not load `.env` itself; pass `--env-file .env` to uv when using that file.

Run the synthetic potentially-breaking PR in an interactive terminal:

```sh
uv run --locked --env-file .env python human-approval-workflow/run.py \
  human-approval-workflow/inputs/potentially-breaking.json
```

The real proxy supplies only the advisory explanation; there is no stub fallback. After seeing the computed diff, recorded check results, policy, and AI advisory, the terminal asks the human for exactly one choice: `approve`, `reject`, or `request_changes`. No interactive reviewer or EOF yields `review_unavailable`, not approval. Invalid input is recorded as `review_invalid` and exits nonzero.

The fixture removes the public `legacyCode` response field. Its contract and compatibility check results are **synthetic recorded snapshots**, not tests executed by this demo. Python validates that both expected check records exist and computes whether they passed. If either fails, even an explicit human `approve` is blocked.

## Follow the fixed control flow

[`approval_demo/workflow.py`](approval_demo/workflow.py) exposes the stages:

1. **Read input — code:** validate one bounded JSON snapshot before contacting AI.
2. **Establish facts — code:** compute added/removed/changed schema fields and compare required properties; report the two required check results.
3. **Apply policy — code:** require both checks to pass and require explicit human approval. A potentially breaking public API change requires the designated `api_owner` role; other changes use `maintainer`.
4. **Explain impact — AI:** produce a concise advisory about possible client effects and review questions. The strict schema accepts no approval or routing field.
5. **Review — human:** see the evidence and advisory, then choose approve, reject, or request changes. Python validates the exact choice.
6. **Gate — code:** rejection and request-changes stop the approval path; missing/invalid input fails closed; failed checks block approval. Only explicit valid approval with passing checks records `approved_to_merge`.
7. **Record — code:** save the simulated result and trace. `action_taken` and `merge_performed` remain false on every path.

The testable reviewer callback is injected into `run_review`, so every path runs offline without terminal input or proxy credentials. Live execution still requires the configured proxy and does not silently use test responses.

## Terminal story and artifacts

The `[CODE]` messages distinguish computed facts and policy from decisions. `[AI]` identifies its output as advisory. `[HUMAN]` records the explicit reviewer choice or its absence. `[RESULT]` reports the final simulated outcome. These messages summarize observable contributions; they do not expose private model reasoning.

Each run creates a fresh ignored `outputs/pr-review-.../` directory containing:

- `result.json`: schema-diff evidence, both check results, policy/reviewer requirements, validated AI advice, human choice/status, final simulated outcome, and `action_taken: false` / `merge_performed: false`.
- `trace.jsonl`: ordered code, AI, human, and result events with evidence references.

No prior run or mutable fixture determines a later result. The selected file and AI response are untrusted; Python enforces the input/output schemas, required checks, policy gate, and reviewer choice. AI cannot approve, reject, request changes, bypass checks, or invoke an action.

## Verify offline

```sh
uv run --locked pytest human-approval-workflow/tests -q
uv run --locked pytest -q
uv run --locked python human-approval-workflow/run.py --help
```

The tests inject advisory responses and reviewer callbacks; they need no proxy or credentials. They cover explicit approval, rejection, request changes, missing/invalid decisions, failed/missing checks, malformed or authority-claiming model output, input validation, and the invariant that no actual action occurs.

## Compare the control models

| Dimension | This human-approval workflow | Deterministic invoice workflow | Agentic support workflow | Incident agent |
| --- | --- | --- | --- | --- |
| Code control | Fixed stages, schema/check facts, policy, and gate enforcement | Every stage, branch, and route | Fixed stages and permitted bounded branches | Scope, tool permissions, budgets, and termination |
| AI decisions | Advisory client-impact explanation only | Field extraction only | Bounded classification, retrieval, evidence assessment, and drafting | Next permitted tool or conclusion |
| Available actions | No external action; human choice controls only a simulated outcome | Extraction and local reference checks | Scoped local reads and draft queue; never sends | Read-only local investigation tools |
| Stopping | Human decision, unavailable/invalid decision, failed checks, or technical failure | Code-owned route or failure | Code-owned escalation/review queue or failure | Conclusion, evidence gap, budget stop, or failure |

This is not a fourth autonomous-agent pattern. Unlike the agent, AI never chooses the next action. Unlike the bounded agentic support workflow, AI does not make a workflow decision. Unlike the invoice example, a person makes an explicit decision at a consequential gate rather than the application merely recording that review is pending.

## Code map

- [`run.py`](run.py), [`approval_demo/cli.py`](approval_demo/cli.py): one-file CLI and interactive/non-interactive reviewer input.
- [`approval_demo/workflow.py`](approval_demo/workflow.py): fixed orchestration, schema facts, merge gate, and artifacts.
- [`approval_demo/models.py`](approval_demo/models.py): strict input and advisory contracts.
- [`approval_demo/ai.py`](approval_demo/ai.py): advisory-only prompt and shared SDK request.
- [`inputs/potentially-breaking.json`](inputs/potentially-breaking.json): synthetic API change and captured check results.
- [`demo_common/`](../demo_common/): shared SDK/proxy transport and artifact formatting; no PR policy or orchestration is shared.

The [behavioral specification](../docs/automations.spec) is authoritative for shared requirements and acceptance checks.
