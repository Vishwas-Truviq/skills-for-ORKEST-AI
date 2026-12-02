# Dependencies: reports skill

Coding agent: this skill converts report definitions into queries, an API and charts. The data must already exist in a table
or be synced into one. Shared rules: `../pega-ui-foundation/references/pipeline-contracts.md`.

## Contents
- [Needs from upstream](#needs-from-upstream)
- [Feeds downstream](#feeds-downstream)
- [Why the coupling exists](#why-the-coupling-exists)
- [Paths (relative to the Orkest repo root)](#paths-relative-to-the-orkest-repo-root)

## Needs from upstream
| Area / skill | Contract | Why we need it | If missing |
|---|---|---|---|
| Data stage (Stage 5-6, `new-database`) | Table and column names for each report source | Our SQL is one parameterised query per report; the schema owner decides names | Emit SQL with the unresolved column flagged (exit 2), never a guessed column |
| Data pages / data sets (plan section 7 "Data & batching") | Report-backed data page and its source | A report on a data page has no table of its own | Flag as "data page source" |
| Process design (Stage 2) | Process variables / case fields reports group or filter by | Sync jobs read them from Camunda | List the missing variable |
| `pega-job-scheduler-to-camunda` | Schedule for the sync jobs | Reporting tables stay fresh only if the sync runs | Document the job; do not schedule it |
| `pega-access-to-camunda-authorizations` | Roles that may see a report | Pega gates reports by access roles / privileges | Flag; the API must still enforce it |
| `intake-and-prefill.md` section 3 | IST formatting | Report screens show times in IST | Apply |

## Feeds downstream
| Consumer | What it takes | Why it needs us |
|---|---|---|
| `pega-portals-to-react` | Dashboard components for `pages.landing` | Landing pages show reports |
| Stage 7 frontend | Chart and table components | Screens |
| Stage 7b security | Report API (`reportsRouter.mjs`) | SQL parameters, access checks |
| Stage 8-9 | Report API endpoints | Live checks |

## Why the coupling exists
- Pega Report Definitions run against the database by default and optionally Elasticsearch (queries with joins or embedded properties fall back to the database); BIX is a separate export add-on (docs.pega.com help 8.7, Academy). Camunda has no equivalent store, so the data stage must provide tables and our sync jobs fill them from Camunda.
- Insights and data-page-backed reports: Pega behaviour UNVERIFIED; flag instead of mapping.
- Row-level access has no Camunda equivalent; the report API must enforce it, not the chart component.

## Paths (relative to the Orkest repo root)
Coding agent: open these when you need the upstream or downstream detail. They exist in the Orkest repo (`.claude/...`); in the standalone package replace `.claude/skills/` with `skills/` for our own five skills, and treat the others as unavailable (flag, do not guess).

| Relation | Path | Use it for |
|---|---|---|
| Upstream | `.claude/skills/new-database/SKILL.md` | Schema owner: tables the report SQL reads |
| Upstream | `.claude/skills/pega-job-scheduler-to-camunda/SKILL.md` | Scheduling of the sync jobs |
| Upstream | `.claude/skills/pega-access-to-camunda-authorizations/SKILL.md` | Roles allowed to see reports |
| Upstream | `.claude/standards/intake-and-prefill.md` | IST formatting (section 3) |
| Upstream | `.claude/skills/camunda-bpmn/SKILL.md` | Process variables the sync reads (C7: `camunda7-bpmn`) |
| Downstream | `.claude/skills/pega-portals-to-react/SKILL.md` | Landing pages use our dashboards |
| Downstream | `.claude/skills/new-react-app/SKILL.md` | Stage 7 frontend |
| Downstream | `.claude/skills/camunda-security-review/SKILL.md` | Reviews report API and SQL |
