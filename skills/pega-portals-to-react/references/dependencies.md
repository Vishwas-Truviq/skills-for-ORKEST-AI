# Dependencies: portals skill

Coding agent: this skill converts navigation, roles and work queues. Two of its outputs (identity seeds, role-gated routes)
conflict with other owners; read OD-1 and OD-3 in `../pega-ui-foundation/references/pipeline-contracts.md` before generating.

## Contents
- [Needs from upstream](#needs-from-upstream)
- [Feeds downstream](#feeds-downstream)
- [Why the coupling exists](#why-the-coupling-exists)
- [Paths (relative to the Orkest repo root)](#paths-relative-to-the-orkest-repo-root)

## Needs from upstream
| Area / skill | Contract | Why we need it | If missing |
|---|---|---|---|
| `pega-access-to-camunda-authorizations` | Group / role ids and authorizations (owner of identity) | Our seeds must match exactly or users see an empty inbox | Do not run the seed; raise OD-3 |
| Case design / work routing (Stage 2 BPMN) | Candidate groups and assignees on user tasks; work baskets, worklists, Get Next Work | The portal only displays what Camunda returns | List as unmapped, flag |
| `pega-questionnaire-to-surveyjs` | `TaskFormPage` | Fills `pages.task` | `NotMigrated` |
| `pega-reports-to-react-charts` | Dashboard components | Fills `pages.landing` | `NotMigrated` |
| Stage 7 standard `case-workspace.md` | One login for every participant, no role picker, UI does not filter by candidate group | Conflicts with `RoleGate` per role (OD-1) | Flag; do not generate role-based screens silently |
| `required-env.md` | Sign-in settings by NAME | No credentials in code | Names only |

## Feeds downstream
| Consumer | What it takes | Why it needs us |
|---|---|---|
| Stage 7 frontend `new-react-app` | Shell, inbox, create-case pieces (if OD-1 allows) | Screens |
| Stage 7b security | `identity/*.json`, seeds, `idp-claims.md` | Roles, no passwords, least privilege |
| Approvals (Stage 2) | Groups that approval tasks route to | Routing works only if the group exists |
| Stage 8-9 | Login, inbox, case creation | Live run |

## Why the coupling exists
- Pega: the access group sets the default portal and work pool; privileges are tokens on access roles, most permissive wins (Academy). Dev/Admin studios are not migrated.
- Camunda 8.9: candidate groups are case-sensitive group ids and Tasklist V2 does not evaluate them for visibility; control comes from USER_TASK / PROCESS_DEFINITION authorizations, enforced only when `camunda.security.authorizations.enabled=true`. `RoleGate` is therefore UX, not security.
- Camunda 7.24: authorizations apply only with `authorizationEnabled=true`; the REST API has auth off by default; browser-direct calls also need CORS (OD-5).
- Candidate group ids in the BPMN, `bindings.json` and our seeds must be the same string.

## Paths (relative to the Orkest repo root)
Coding agent: open these when you need the upstream or downstream detail. They exist in the Orkest repo (`.claude/...`); in the standalone package replace `.claude/skills/` with `skills/` for our own five skills, and treat the others as unavailable (flag, do not guess).

| Relation | Path | Use it for |
|---|---|---|
| Upstream / overlap | `.claude/skills/pega-access-to-camunda-authorizations/SKILL.md` | Identity owner; OD-3 |
| Upstream | `.claude/skills/pega-access-to-camunda-authorizations/references/camunda-authorization-model.md` | Owners, resource types, permissions |
| Upstream | `.claude/skills/pega-questionnaire-to-surveyjs/SKILL.md` | `TaskFormPage` for `pages.task` |
| Upstream | `.claude/skills/pega-reports-to-react-charts/SKILL.md` | Dashboards for `pages.landing` |
| Upstream | `.claude/skills/camunda-bpmn/SKILL.md` | Candidate groups on user tasks (C7: `camunda7-bpmn`) |
| Upstream / conflict | `.claude/skills/new-react-app/references/case-workspace.md` | One login, no role-based screens; OD-1 |
| Upstream | `.claude/standards/required-env.md` | Sign-in settings by NAME |
| Downstream | `.claude/skills/new-react-app/SKILL.md` | Stage 7 frontend |
| Downstream | `.claude/skills/camunda-security-review/SKILL.md` | Reviews seeds and roles |
