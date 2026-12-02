# Dependencies: questionnaire / forms skill

Coding agent: this skill converts only forms. It depends on other skills for the process, the rules and the data a form uses,
and other skills depend on it for the form behind every user task. Shared rules and open decisions (OD-n):
`../pega-ui-foundation/references/pipeline-contracts.md`.

## Contents
- [Needs from upstream](#needs-from-upstream)
- [Feeds downstream](#feeds-downstream)
- [Why the coupling exists](#why-the-coupling-exists)
- [Paths (relative to the Orkest repo root)](#paths-relative-to-the-orkest-repo-root)

## Needs from upstream
| Area / skill | Contract (exact artifact) | Why we need it | If missing |
|---|---|---|---|
| Process design (Stage 2): `camunda-bpmn` (C8) / `camunda7-bpmn` (C7) | A user task per Pega assignment, carrying `zeebe:userTask` + `zeebe:formDefinition externalReference="surveyjs:FORM"` (C8) or `camunda:formKey="surveyjs:FORM"` (C7) | We only emit `user-tasks.fragment.xml`; the BPMN owner pastes it. The 8.9 v2 task API manages only Camunda user tasks, not job-worker ones | Flag; never create the process |
| Decision rules: `pega-decision-table-to-dmn-camunda8` / `-camunda7`, `pega-decision-tree-*`, `pega-scorecard-*`, `pega-casematch-*` | Decision id and the variables it reads/writes | A field whose visibility, default or validation comes from a decision must call the same logic, not a re-typed copy | Flag the field (exit 2); leave visible and editable |
| Declarative rules, when rules (no skill in this package covers them) | The expression and its inputs | Visibility / calculated fields | Flag; no guessed expression |
| Data pages and DB (Stage 5-6 `new-database`, backend endpoints) | Endpoint or variable per choice list / prefill | Choice lists and prefilled values must come from data, not typed options | List the endpoint as required; field empty and editable |
| `pega-connector-to-camunda` | Service task that does a lookup before the user task | "Looked up" fields (`intake-and-prefill.md` section 2) | Treat as person-entered, flag |
| `pega-access-to-camunda-authorizations` | Group ids for candidate groups | `bindings.json` candidate groups must equal them (case-sensitive in 8.9) | Keep `slug(workbasket)`, flag as OD-3 |
| Stage 1 plan section 5 (forms) | Form technology: SurveyJS only (decided by the owner, OD-2 closed) | The plan prompt still offers "Camunda Forms JSON vs SurveyJS" and the manifest has `has.camundaForms`; the plan must say SurveyJS and that capability must stay false | A plan naming Camunda Forms: flag it for the integrator; never emit a `.form` |

## Feeds downstream
| Consumer | What it takes | Why it needs us |
|---|---|---|
| `pega-portals-to-react` | `TaskFormPage` for `pages.task` | Without it task items render `NotMigrated` |
| Stage 7 frontend, `new-react-app` | Form JSON and `forms/index.js` for `FORM_MAP` keyed by task key | One case screen renders the form of the open task |
| Stage 7b `camunda-security-review` | Generated form code and client | It reviews forms and front end |
| Stage 8-9 tests, `pega_coverage.py` | A form per user task | A task with no form cannot be completed in a live run |
| Plan section 9 traceability | `bindings.json` (form, flow action, assignment) | Step -> screen -> Camunda element row |

## Why the coupling exists
- Who sees a task is backend: the BPMN user task and Camunda authorizations. In 8.9 candidate groups are not evaluated by Tasklist V2, so a portal that filters by group is a convenience, not a control (UNVERIFIED whether `/v2/user-tasks/search` filters by group).
- `externalReference` is opaque to Camunda ("depends on your implementation"), so the name `surveyjs:FORM` is our contract with the BPMN owner. The field returned to the client (`externalFormReference`) is UNVERIFIED for 8.9: check the OpenAPI spec before relying on it.
- Submit validation in SurveyJS is UX only. Authoritative validation belongs in the worker or backend (OD-5).

## Paths (relative to the Orkest repo root)
Coding agent: open these when you need the upstream or downstream detail. They exist in the Orkest repo (`.claude/...`); in the standalone package replace `.claude/skills/` with `skills/` for our own five skills, and treat the others as unavailable (flag, do not guess).

| Relation | Path | Use it for |
|---|---|---|
| Upstream | `.claude/skills/camunda-bpmn/SKILL.md` | C8 BPMN owner (user task, `zeebe:formDefinition`) |
| Upstream | `.claude/skills/camunda7-bpmn/SKILL.md` | C7 BPMN owner (`camunda:formKey`) |
| Upstream | `.claude/skills/pega-decision-table-to-dmn-camunda8/SKILL.md` | Decision rules behind field logic (also `pega-decision-table-to-dmn-camunda7`, `pega-decision-tree-to-dmn-camunda8`, `pega-scorecard-to-camunda8`, `pega-casematch-to-camunda8`) |
| Upstream | `.claude/skills/pega-connector-to-camunda/SKILL.md` | Lookup service tasks that fill form fields |
| Upstream | `.claude/skills/pega-access-to-camunda-authorizations/SKILL.md` | Group ids for candidate groups |
| Upstream | `.claude/skills/new-database/SKILL.md` | Data stage tables for choice lists and prefill |
| Upstream | `.claude/standards/intake-and-prefill.md` | Prefilled / looked-up / person-entered field rules (section 2) |
| Not used (decided) | `.claude/skills/camunda-forms/SKILL.md` | Camunda Forms is out of scope for this package; do not load it for these forms (OD-2 closed) |
| Downstream | `.claude/skills/pega-portals-to-react/SKILL.md` | Consumes `TaskFormPage` |
| Downstream | `.claude/skills/new-react-app/references/case-workspace.md` | Stage 7 `FORM_MAP`, one-login rule |
| Downstream | `.claude/skills/camunda-security-review/SKILL.md` | Reviews forms and front end |
| Downstream | `.claude/skills/pega-camunda7-e2e-pipeline/scripts/pega_coverage.py` | Coverage check: a form per user task |
