# Dependencies: portals skill

Coding agent: this skill converts navigation, roles and work queues. Two of its outputs (identity seeds, role-gated routes)
conflict with other owners; read OD-1 and OD-3 in `../pega-ui-foundation/references/pipeline-contracts.md` before generating.

## Contents
- [Needs from upstream](#needs-from-upstream)
- [Feeds downstream](#feeds-downstream)
- [Why the coupling exists](#why-the-coupling-exists)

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
