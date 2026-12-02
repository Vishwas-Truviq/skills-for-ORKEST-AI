# Pipeline contracts: how the UI skills fit the Orkest Pega-to-Camunda pipeline

Coding agent: read this once before touching more than one feature skill. It says which other skills and stages this package
depends on, which depend on it, why, what to do when an input is missing, and which decisions are **not yours to make**.
Sources are cited; anything not verified says `UNVERIFIED`.

## Contents
- [Where this package sits](#where-this-package-sits)
- [Shared contracts](#shared-contracts)
- [Standards that apply to every generated screen](#standards-that-apply-to-every-generated-screen)
- [Open decisions (record them, do not settle them)](#open-decisions-record-them-do-not-settle-them)
- [Verified platform facts](#verified-platform-facts)
- [What to do when an input is missing](#what-to-do-when-an-input-is-missing)
- [Paths (relative to the Orkest repo root)](#paths-relative-to-the-orkest-repo-root)

## Where this package sits
The pipeline (`pega-camunda8-e2e-pipeline` / `pega-camunda7-e2e-pipeline`) plans with the person first (Studio interview, approved
`implementation-plan.md`), then builds stage by stage. This package covers only the plan's section 7 line **"UI, correspondence,
access & reporting"**, and the pipeline loads it as optional evidence ("Service conversions"), never as a gate:
"A rule that needs review is an open question or a `deviation`; the result never replaces a Stage 2 gate."

| Pipeline stage (manifest) | Main skills (related skills noted) | Our relation |
|---|---|---|
| Stage 1 plan + interview | `.claude/standards/plan-interview.md` | We supply flags that become interview questions (exit 2) |
| Stage 2 process design (BPMN, DMN, forms) | `camunda-bpmn` / `camunda7-bpmn`, `pega-decision-*-to-dmn-*`, `pega-casematch-*`, `pega-scorecard-*` | They own the BPMN; we supply user-task and send-task snippets to paste in |
| Stage 4 workers | `camunda-job-workers` (related, not in manifest: `pega-connector-to-camunda`) | Our correspondence workers overlap the mail step (see OD-4) |
| Stage 5-6 database | `new-database` | Reports read tables this stage designs |
| Stage 7 frontend | `new-react-app` (`references/case-workspace.md`) | Consumes our forms, dashboards, portal pieces (see OD-1) |
| Stage 7b security | `camunda-security-review` (related, not in manifest: `pega-access-to-camunda-authorizations`) | Reviews our forms and front end; owns identity |
| Stage 8-9 tests, runtime | `pega_coverage.py`, process tests | Need a form per user task |

## Shared contracts
Keep each of these identical everywhere it appears. A mismatch fails silently (empty inbox, task with no form).

| Contract | Written by | Read by | Why it matters |
|---|---|---|---|
| Form reference `surveyjs:<form>` in `camunda:formKey` (C7) or `zeebe:formDefinition externalReference` (C8) | questionnaire skill, pasted into BPMN by Stage 2 | `TaskFormPage`, Stage 7 `FORM_MAP` | Without it the task has no form |
| Candidate group id = `slug(workbasket)` | portals seeds, `bindings.json`, BPMN | Camunda authorizations, inbox | Case-sensitive in 8.9; must equal the identity skill's group ids |
| Role id = `slug(access group)` (RoleGate and Camunda role) | portals seeds | `RoleGate`, authorizations | Must equal the identity skill's role ids (OD-3) |
| Send job type / topic `pega-send-correspondence` | `c8-worker.mjs` / `c7-worker.mjs`, correspondence BPMN snippet | Stage 2 BPMN, worker | A different name means the send task never runs |
| Process variable name = form field `key` | Stage 2 / data stage | forms, reports, correspondence merge fields | Prefill and write-back break on a rename |
| `camundaClient.js` | copied in questionnaire, portals (and reports sync) | React app | Two copies drift; keep identical |
| Time zone IST (`Asia/Kolkata`) | all screens, e-mails, reports | people | Pipeline default, `intake-and-prefill.md` section 3 |

## Standards that apply to every generated screen
From `.claude/standards/intake-and-prefill.md` and `new-react-app/references/case-workspace.md`; apply them or flag a conflict:
- Forms classify every field as prefilled, looked up, person-entered or choice list; field `key` equals the variable name; never ask for what is already a variable.
- Every e-mail field accepts only a valid address, one rule in backend and frontend.
- Credentials and mail settings are declared by NAME in `<slug>-required-env.json`; never write a value.
- A UI template in `BRD/<slug>/organization/frontend/` wins over our default styling.
- Stage 7 requires **one login for every participant**; see OD-1 before generating role-gated routes.

## Open decisions (record them, do not settle them)
Coding agent: when your work touches one of these, put it in `issues.json` as a review flag (exit 2) and let the Studio interview ask the person. Do not pick a side in code or docs.

| ID | Conflict | Evidence | Who decides |
|---|---|---|---|
| OD-1 | `pega-portals-to-react` generates role-gated routes (`RoleGate`) and per-portal navigation; Stage 7 standard says one login, no role-based screens, UI never filters tasks by candidate group | `case-workspace.md` section 1 | Person, via plan interview |
| OD-2 (closed) | **Decided by the owner: SurveyJS only, no Camunda Forms.** Integrator follow-up: the plan prompt (sections 5, 7) still offers "Camunda Forms JSON vs SurveyJS" and the manifest has capability `has.camundaForms`; make the plan say SurveyJS and keep that capability false | `pega-chat.ts` plan prompt; `skill-manifest.json` | Closed |
| OD-3 | Group/role/authorization seeds exist in both `pega-portals-to-react` and `pega-access-to-camunda-authorizations` | both SKILL.md | Integrator: one owner, the other consumes |
| OD-4 | The mail send step exists in both `pega-correspondence-to-react-email` (worker + React templates) and `pega-connector-to-camunda` (Email connector, `mail-send`, notifications) | both SKILL.md | Person: connector vs custom worker (the plan interview already asks this per integration type; the Studio choice wins over the plan) |
| OD-5 | Browser calls Camunda directly (our `camundaClient.js`) vs through the generated backend API | see Verified platform facts | Person / security review |
| OD-6 | The pipeline loads this package only as optional evidence; Stage 7 is owned by `new-react-app` | `pega-camunda8-e2e-pipeline` SKILL.md | Integrator |

## Verified platform facts
Camunda 8.9 (https://docs.camunda.io/docs/8.9/...):
- Complete a user task: `POST /v2/user-tasks/{userTaskKey}/completion`, 204; search `POST /v2/user-tasks/search`; assign `POST /v2/user-tasks/{key}/assignment`; `variables` is a plain JSON object (apis-tools/migration-manuals/migrate-to-camunda-api).
- The v2 API supports only Camunda user tasks (`zeebe:userTask`), not job-worker user tasks (components/modeler/bpmn/user-tasks). Tasklist v1 API is deprecated, not removed, in 8.9.
- External form: `zeebe:formDefinition externalReference` ("how the identifier is interpreted depends on your implementation"); `formKey` is for job-worker user tasks.
- Since 8.8 `candidateGroups` are case-sensitive group ids, and Tasklist V2 does **not** evaluate them for visibility or assignment; use USER_TASK / PROCESS_DEFINITION authorizations (components/concepts/access-control/authorizations).
- Authorizations are enforced only when `camunda.security.authorizations.enabled=true` (self-managed).
- Gateway auth: none (local dev only), Basic, or OIDC; mapping rules apply only with OIDC.

Camunda 7.24 (https://docs.camunda.org/manual/7.24/...):
- `camunda:formKey` accepts any value as a reference to a custom form (user-guide/task-forms).
- Typed variables `{"value", "type", "valueInfo"}` (reference/rest/overview/variables).
- REST authentication is HTTP Basic, off by default; `authorizationEnabled` defaults to false; Camunda Run CORS is off by default and a wildcard origin must not be combined with auth.

Pega (docs.pega.com; versions 7.x-8.5, no 8.9+/Constellation page verified):
- Correspondence is sent from a Notify shape or Utility shape (`Work-.CorrNew`), queued and sent by the SendCorr agent; flow e-mail needs a `Data-EmailAccount` of type Notify.
- Survey rules are `Rule-PegaQ-Questionnaire` / `Rule-PegaQ-QuestionGroup` / `Rule-PegaQ-Question`; a survey must be included in a flow to be reachable.
- An access group sets the default portal and work pool; privileges are tokens on access roles.
- Report Definitions run against the database by default, optionally Elasticsearch; BIX is a separate add-on.

`UNVERIFIED` (do not state as fact in generated output): the field name `externalFormReference` in the 8.9 user-task search result; request/response schemas of the `/v2` identity endpoints; Declare Trigger as a correspondence trigger; the exact flow surface of a questionnaire; whether `/v2/user-tasks/search` filters by candidate group; any Camunda statement recommending a BFF (a BFF is our recommendation, not a documented rule).

## What to do when an input is missing
1. Never invent it (design principle in `review-flags.md`). Write a flag with rule, field and reason; exit 2.
2. Name the upstream skill or stage that should have provided it (the Upstream rows in each feature skill's `references/dependencies.md`).
3. Continue with the rest; leave the dependent field empty and editable, the route visible as `NotMigrated`, the send step unwired.

## Paths (relative to the Orkest repo root)
Coding agent: open these when you need the upstream or downstream detail. They exist in the Orkest repo (`.claude/...`); in the standalone package replace `.claude/skills/` with `skills/` for our own five skills, and treat the others as unavailable (flag, do not guess).

| Relation | Path | Use it for |
|---|---|---|
| Manifest (stages, skills per engine) | `.claude/skill-manifest.json` | Real stage names and which skills load when |
| Index (engine to skills) | `.claude/skills-index.json` | `byEngine.pega-camunda8` / `pega-camunda7` |
| Plan interview prompt | `apps/studio/server/src/pega-chat.ts` | Feature areas and plan sections 1-12 |
| Pipeline (C8) | `.claude/skills/pega-camunda8-e2e-pipeline/SKILL.md` | Stages, gates, optional evidence rule |
| Pipeline (C7) | `.claude/skills/pega-camunda7-e2e-pipeline/SKILL.md` | Same for Camunda 7.24 |
| Stage 2 BPMN detail | `.claude/skills/camunda-e2e-pipeline/references/stage-2-bpmn.md` | Pega handover, mapping matrix |
| Stage 7/7b/9 detail | `.claude/skills/camunda-e2e-pipeline/references/stage-7-9-frontend-security-runtime.md` | Frontend, security review, runtime |
| Frontend standard | `.claude/skills/new-react-app/references/case-workspace.md` | One login, stage chevrons, `FORM_MAP` (OD-1) |
| Standards | `.claude/standards/intake-and-prefill.md` | Prefill, IST, e-mail validation |
| Standards | `.claude/standards/required-env.md` | Settings by NAME |
| Standards | `.claude/standards/plan-interview.md` | How open points become interview questions |
| Standards | `.claude/standards/organization-inputs.md` | Organization UI template wins |
| Identity owner | `.claude/skills/pega-access-to-camunda-authorizations/SKILL.md` | Groups, roles, authorizations (OD-3) |
| Mail owner | `.claude/skills/pega-connector-to-camunda/SKILL.md` | Connector vs worker (OD-4) |
| Schedulers / SLA | `.claude/skills/pega-job-scheduler-to-camunda/SKILL.md` | SLA timers, queue processors |
| Coverage check | `.claude/skills/pega-camunda7-e2e-pipeline/scripts/pega_coverage.py` | Pega mapping coverage |
| Security gate | `.claude/skills/camunda-security-review/scripts/security_gate.py` | Stage 7b gate |
| Validator | `.claude/skills/orkest-core/scripts/validate_skills.py` | Skill format check before a PR |
