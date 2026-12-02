# Dependencies: correspondence skill

Coding agent: this skill converts mail templates and finds where mails are sent. Whether the send step is a connector or this
skill's worker is **not yours to decide** (OD-4). Shared rules: `../pega-ui-foundation/references/pipeline-contracts.md`.

## Contents
- [Needs from upstream](#needs-from-upstream)
- [Feeds downstream](#feeds-downstream)
- [Why the coupling exists](#why-the-coupling-exists)
- [Paths (relative to the Orkest repo root)](#paths-relative-to-the-orkest-repo-root)

## Needs from upstream
| Area / skill | Contract | Why we need it | If missing |
|---|---|---|---|
| Process design (Stage 2) | A send task or service task per mail, topic / job type `pega-send-correspondence` (as in the shipped workers) | The trigger is a flow shape, not the template. We emit the send snippet; the BPMN owner pastes it | Flag the template as "trigger not found" (exit 2) |
| `pega-connector-to-camunda` | Email connector (`io.camunda.connectors.email.v1`) or `mail-send`; notification handling (`notify_c8_map.py`) | It also maps e-mail account, send step, correspondence and notifications: the same step as our worker | Do not wire a worker; raise OD-4 |
| `pega-job-scheduler-to-camunda` | Boundary timers for SLA escalations; queue processors / schedulers that send | Mails sent by an SLA passed-deadline action or a queue processor have no flow shape | Record the trigger as unknown, flag |
| `pega-service-to-camunda` | Service-Email / listener for two-way mail | Reply handling is an inbound start or message catch, not a template | Out of scope; flag |
| Data pages / process variables | Source of each merge field | Properties map to React props; a missing variable renders blank | List the variable as required, flag |
| `.claude/standards/required-env.md` | SMTP / provider settings declared by NAME | Mail settings are never in the export or in code | Declare names only |
| `intake-and-prefill.md` sections 3-4 | IST times, valid e-mail address rule | Dates in mails use IST; addresses are validated | Apply, flag deviations |

## Feeds downstream
| Consumer | What it takes | Why it needs us |
|---|---|---|
| Stage 2 / Stage 4 workers (`camunda-job-workers`) | `c7-worker.mjs` / `c8-worker.mjs` and rendered templates | Implementation of the send task, if the person chose a worker |
| `pega-connector-to-camunda` | Rendered HTML bodies | A connector body can reuse converted content |
| Stage 7b security | Worker and mailer code | Secret handling review |
| Stage 8-9 | Fidelity test output | Proof that content matches |

## Why the coupling exists
- Pega sends correspondence from a Notify shape or a Utility shape (`Work-.CorrNew`), queued and sent by the SendCorr agent; flow mail needs a `Data-EmailAccount` of type Notify (docs.pega.com help v8.2-8.5). Declare Trigger as a mail trigger is UNVERIFIED.
- So the template alone is not enough: the same mail needs a trigger (process design), a transport (connector or worker) and settings (required-env).
- The plan interview asks connector vs custom worker per integration type, and the connector the person picks in Studio wins over the plan.

## Paths (relative to the Orkest repo root)
Coding agent: open these when you need the upstream or downstream detail. They exist in the Orkest repo (`.claude/...`); in the standalone package replace `.claude/skills/` with `skills/` for our own five skills, and treat the others as unavailable (flag, do not guess).

| Relation | Path | Use it for |
|---|---|---|
| Upstream | `.claude/skills/camunda-bpmn/SKILL.md` | Where the send task is placed (C7: `camunda7-bpmn`) |
| Upstream / overlap | `.claude/skills/pega-connector-to-camunda/SKILL.md` | Email connector, `mail-send`, notifications; OD-4 |
| Upstream / overlap | `.claude/skills/pega-connector-to-camunda/scripts/notify_c8_map.py` | Notification delivery process generator |
| Upstream | `.claude/skills/pega-job-scheduler-to-camunda/SKILL.md` | SLA timers, queue processors, schedulers that send |
| Upstream | `.claude/skills/pega-service-to-camunda/SKILL.md` | Service-Email / listeners (inbound mail) |
| Upstream | `.claude/standards/required-env.md` | Declare SMTP settings by NAME |
| Upstream | `.claude/standards/intake-and-prefill.md` | IST time (section 3), e-mail address rule (section 4) |
| Downstream | `.claude/skills/camunda-job-workers/SKILL.md` | Worker binding plan for the send task |
| Downstream | `.claude/skills/camunda-security-review/SKILL.md` | Reviews worker and mailer code |
