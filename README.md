# Automation control: workflows and agents

Three Python demonstrations compare **who controls the next action: application code or the model**. A fourth, complementary demonstration makes an explicit human decision the authority at a consequential gate.

The examples use SAP AI SDK and a local AI proxy where model interpretation adds value. They favor readable code and visible terminal execution over production infrastructure. The human-approval example is a fixed code-controlled workflow, not a new autonomous-agent category.

## The three approaches and human gate

| Approach | Scenario | Code controls | AI decides | Status |
| --- | --- | --- | --- | --- |
| [Deterministic workflow](deterministic-workflow-session-2/README.md) | Invoice approval | Every stage, exception branch, and routing rule | Field extraction inside one fixed step | Implemented |
| [Agentic workflow](agentic-workflow-part-3/README.md) | Support-ticket triage and draft replies | Fixed stages, permitted branches, escalation, and review | Bounded classification, retrieval, evidence assessment, and drafting | Implemented |
| [Agent](agent-part-4/README.md) | Incident investigation | Permissions, validation, execution limits, and safety checks | Next permitted tool or conclusion, based on observations | Implemented |
| [Human approval gate](human-approval-workflow/README.md) | Public API pull-request review | Schema facts, required checks, policy, and workflow transitions | Advisory client-impact explanation only | Implemented; human owns approve/reject/request-changes |

**Deterministic does not mean identical AI output.** It means code owns process control: identical extracted fields and reference data produce identical invoice routing. Calling an LLM or using a tool alone does not make a system an agent.

Start with the invoice workflow, then compare its fixed orchestration with the support workflow and incident agent. The human-approval demo complements those architecture examples: it shows how an explicit reviewer decision—not an AI contribution or a pending-review status—controls a consequential simulated outcome. Each folder README explains control, AI decisions, available actions, and stopping conditions.

## Quick start: invoice workflow

Prerequisites: [uv](https://docs.astral.sh/uv/getting-started/installation/), Python 3.12 (which uv can provision), and a running local HAI proxy for live AI calls.

Run commands from the repository root:

```sh
uv sync --locked
```

Configure your shell using the [invoice setup instructions](deterministic-workflow-session-2/README.md#run-it):

- `AI_PROXY_API_KEY`: your local proxy key, kept out of source control and shell history.
- `AI_MODEL`: an available OpenAI-compatible chat model.
- `AI_PROXY_URL`: defaults to `http://localhost:6655/openai/v1`.

[`.env.example`](.env.example) lists configuration variables. You can either export them in your shell or create a root `.env` file with your actual key and model. **The application does not load `.env` itself**; `uv run --env-file .env` loads it into the process environment. The file is ignored by Git.

With a configured `.env`, select one sample invoice:

```sh
uv run --locked --env-file .env python deterministic-workflow-session-2/run.py \
  deterministic-workflow-session-2/inputs/auto-approval.txt
```

Omit `--env-file .env` if your variables are already exported. Activating `.venv` alone does not load `.env`.

Other bundled inputs demonstrate simulated manager review and a duplicate-invoice exception. See the [invoice README](deterministic-workflow-session-2/README.md) for their commands, expected outcomes, business rules, and code map.

## Next: agentic support workflow

Use the same environment and proxy configuration:

```sh
uv run --locked --env-file .env python agentic-workflow-part-3/run.py \
  agentic-workflow-part-3/inputs/answerable.json
```

The model chooses knowledge queries and assesses evidence within code-owned stages. The result is a draft queued for human review, never a sent reply. Other samples demonstrate mandatory escalation and insufficient documentation. See the [support README](agentic-workflow-part-3/README.md) for the retrieval budget, input format, and comparison with both alternatives.

## Finally: incident investigation agent

Use the same environment and proxy configuration:

```sh
uv run --locked --env-file .env python agent-part-4/run.py \
  agent-part-4/inputs/deployment-related.json
```

The model chooses among metrics, logs, deployments/diffs, runbooks, and dependencies based on observations—not a predefined investigation sequence. Code enforces read-only scope, evidence references, eight tool calls and ten model turns by default. Conclusions are recommendations only; inconclusive and budget-limited results remain explicit. See the [agent README](agent-part-4/README.md) for the other samples, tool schema, and guardrails.

Live execution uses the real proxy. Missing configuration or a failed request produces a technical failure, never a silent fallback to fake AI. SDK request construction is tested offline; end-to-end live execution requires your key and model configuration.

## Explicit human approval: public API pull request

The [human-approval workflow](human-approval-workflow/README.md) computes the schema diff, reports the recorded contract/compatibility check results, and applies a code-owned merge policy. AI only explains possible client impact. A designated human reviewer must explicitly choose `approve`, `reject`, or `request_changes`; missing and invalid choices fail closed, and failed required checks cannot be overridden. Even an approval only records a **simulated `approved_to_merge` outcome**: no Git hosting call, merge, or external action exists.

Run it with the same proxy configuration as the other model-backed examples:

```sh
uv run --locked --env-file .env python human-approval-workflow/run.py \
  human-approval-workflow/inputs/potentially-breaking.json
```

The command needs a live proxy for its advisory explanation and an interactive terminal for the reviewer decision. In a non-interactive process it safely records `review_unavailable`, never approval. Reviewer role/identity is not authenticated; this is a teaching example, not a production merge-approval system. See the [example README](human-approval-workflow/README.md) for offline tests and limitations.

## Watch the code's story

Terminal output distinguishes application decisions from AI contributions:

- `[CODE]`: application-controlled transitions, validation, policy checks, routing, and execution limits.
- `[AI]`: request purpose and validated extracted fields or other model contributions.
- `[TOOL]`: local lookups or tool activity, with ownership explained by the approach.
- `[RESULT]`: final outcome and artifact location.
- `[HUMAN]`: explicit human choice or safe absence/invalidity at the PR approval gate.

Runs save `result.json` and an ordered `trace.jsonl` in fresh directories under the ignored `outputs/` folder. These show observable actions and evidence, not private model reasoning.

All business data is synthetic and local. Approvals, review queues, and recommendations are simulated. No real ERP writes, customer messages, or production changes occur.

## Verify without a proxy

```sh
uv run --locked pytest -q
```

The suite covers all four examples and their shared SAP SDK transport. Tests block real network connections and use stubbed model decisions or an in-memory HTTP transport, so no credentials or proxy are required.

One root [`pyproject.toml`](pyproject.toml) and [`uv.lock`](uv.lock) manage the shared environment, including `sap-ai-sdk-gen==7.4.1`. [`demo_common/`](demo_common/) contains reusable proxy configuration, SDK transport, safe errors, and terminal/artifact formatting. Orchestration and domain logic remain inside each approach's folder; no additional agent framework is used.

## Documentation map

- **This README:** repository overview, implementation status, and getting started.
- **Folder READMEs:** scenario explanations, architectural comparisons, and implementation-specific instructions.
- **[`docs/automations.spec`](docs/automations.spec):** authoritative behavioral contract and acceptance checks for all examples, including the human-authority gate.
- **[`AGENTS.md`](AGENTS.md):** repository-wide guidance for coding assistants.
