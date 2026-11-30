# pega-ui-migration-skills

Agent Skills (agentskills.io format) that migrate the **user-facing** features of a Pega application to
**React + SurveyJS** on **Camunda 7 or Camunda 8**: questionnaires/forms, correspondence (e-mails), reports/charts,
role-based portals. Code does the conversion; the SKILL.md files tell an agent which script to run and how to read the result.

```
INTEGRATION_GUIDE.md                  FOR THE INTEGRATOR: data flow, usage, Camunda 7 vs 8, conventions, merge checklist (see also "For the integrator" below)
extractor/                            the two RAP extractor scripts (fixed + original) and how they relate
skills/
  pega-ui-foundation/                 START HERE - run_ui_migration.py (one command), extract_pega_rap.py (fixed), pegaxml.py, bpmn.py
  pega-questionnaire-to-surveyjs/     PegaQ question pages, Constellation views, legacy sections -> SurveyJS + user tasks
  pega-correspondence-to-react-email/ Rule-Obj-Corr -> React e-mail components + C7/C8 send workers (fidelity-tested)
  pega-reports-to-react-charts/       report definitions / insights -> Recharts or Plotly + SQL + report API + Camunda data sync
  pega-portals-to-react/              portals / personas / access groups -> React portal + C7/C8 identity seeds
tests/                                fixture Pega app + 188 end-to-end checks (Python + Node) + robustness tests
reference-output/                      (not in the repository - contains customer data; regenerate with run_ui_migration.py)
REPORT.md                             what was built, how it maps, what is verified, what is not
```

## For the integrator: merging these skills into the mega repo (Orkest-AI)

**Read this first if you are merging this into `Orkest-AI`.** This repo is the *latest* version of the four UI features. The copy that already
sits in `Orkest-AI/services/pega-to-camunda/ui_migration/` is an **older version and has been restructured** (a Python package), so these
files cannot simply be copied over it: `foundation/pegaxml.py` differs by about 2,000 lines, `portals/convert_portals.py` by about 740 and
`correspondence/convert_correspondence.py` by about 40. **Port the changes below; do not overwrite.**

### Where things go
| This repo | In `Orkest-AI` (`services/pega-to-camunda/ui_migration/`) |
|---|---|
| `skills/pega-ui-foundation/scripts/` (`pegaxml.py`, `bpmn.py`, `audit_coverage.py`) | `foundation/` |
| `skills/pega-ui-foundation/scripts/run_ui_migration.py` | `runner.py` (already ported from it; it reads the XML the pipeline decoded once into `<output>/xml`) |
| `skills/pega-correspondence-to-react-email/` | `correspondence/` |
| `skills/pega-questionnaire-to-surveyjs/` (with `control_map.json`) | `questionnaires/` |
| `skills/pega-reports-to-react-charts/` | `reports/` |
| `skills/pega-portals-to-react/` | `portals/` |
| `skills/*/SKILL.md` and `references/` | `docs/<feature>/` and `.agents/skills/pega-*/` |
| `tests/` | `services/pega-to-camunda/tests/` (adapt the imports) |
| `extractor/` | reference only. Orkest-AI decodes the RAP itself in its pipeline (`extract_application.py`), so the extractor is not copied into `ui_migration/` |

The pipeline already calls the UI conversion as one step (`services/pega-to-camunda/conversions.py`:
`"ui": ("ui_migration", {"camunda": "both", "allow_review": True})`). That call does not change.

### What changed since the copy in Orkest-AI (port each one)
1. **Coverage audit (new file).** `skills/pega-ui-foundation/scripts/audit_coverage.py` proves that every source rule of the four features is
   converted or flagged and none is dropped silently (exit 2 otherwise). It needs only `pegaxml.Repo.rules(cls, include_unavailable=True)`,
   `Rule.ins_name`, `Rule.ref()`, `Rule.t()` and `PX.write_json` / `PX.write_text`. Add it to `foundation/` and run it after the converters
   (output: `coverage_audit.json` and `COVERAGE.md`). In Orkest-AI the natural place is `runner.py`, after the four converters, with the pipeline's
   `<output>/xml` as `<xml_dir>` and the UI output folder as `<out>`.
2. **Correspondence.** In `convert_correspondence.py`, a new block handles `Rule-Service-Email` (inbound e-mail). It is recorded in
   `correspondence.json -> email_services` and flagged `inbound-email-service-not-implemented`. Before, it was ignored without a flag.
3. **Questionnaires.** In `convert_questionnaires.py`:
   * The `PQ` alias table now has the real stored PegaQ names first in every list (`pyQuestion`/`pyPSName`, `PropertyName`, `QuestionMode`,
     `DisplayTextWrapper`, `pyAnswer` with `Value`/`DisplayValue`/`Score`). Before, a real PegaQ export gave 0 questions.
   * New cross-check in `main()`, where a PegaQ group is skipped because a sibling view exists. It now runs the PegaQ path, compares it with the
     view (`_signature`, `_signature_diff`), records `forms.json -> <form> -> covers / pegaq_crosscheck`, and raises `pegaq-matches-view` or
     `pegaq-view-mismatch`.
   * Constant conditions are no longer emitted (`requiredIf: "false"`, `enableIf: "!(false)"`, `visibleIf: true`). An explicit visible=false
     writes `visible: false`.
4. **Reports.** A Plotly renderer now sits next to Recharts. New files in `assets/react/`: `shapeData.js` (moved out of `ReportChart.jsx`, which
   re-exports it), `plotlyFigure.js` (pure mapper, no DOM), `ReportChartPlotly.jsx` and `chartLib.js`. `ReportView.jsx` gets a `renderer` prop and
   loads Plotly lazily. `convert_reports.py` gets `--chart-lib recharts|plotly` and writes `react/chartLib.js` and `react/chart-deps.json`.
   Recharts stays the default.
5. **Flag catalogue.** Add the new kinds to `references/review-flags.md`. A test fails if the code raises a flag that is not documented:
   `inbound-email-service-not-implemented`, `pegaq-view-mismatch`, `pegaq-matches-view`.

### The hand-off contract with the process (BPMN) side
The UI skills emit user-task and send-task snippets. **The BPMN process they attach to is built by the Orkest-AI pipeline (`bpmn` stage), not
here.** Both sides must use the same names. Check these once the pipeline output exists:

| Contract | Value produced here | Must match in the BPMN |
|---|---|---|
| User-task form key | C7 `camunda:formKey="surveyjs:<FormId>"`, C8 `zeebe:formDefinition externalReference="surveyjs:<FormId>"` (see `questionnaires/bindings.json`) | every user task that shows a form |
| Queue / assignee | work basket becomes a candidate group slug (`Maker@hsbc` becomes `maker-hsbc`) | `candidateGroups` / `zeebe:assignmentDefinition` |
| Mail send task | external task / job type `pega-send-correspondence` (`correspondence.json -> worker_topic`) | one send task per entry of `correspondence.json -> sends` |
| Process id | **assumed** from the case class name unless `--process-key PegaCaseClass=bpmnProcessId` is passed (flag `process-key-assumed`) | the real `bpmnProcessId` of each case type: pass it, do not rely on the default |
| Identity | `portals/identity/camunda7.json` and `camunda8.json` (a proposal, flag `authorization-set-assumed`) | review against the `pega-access-to-camunda-authorizations` output |

### Acceptance checks (run these after merging)
```bash
python -I tests/run_tests.py --rap <RAP.zip> --node-modules <dir>             # expect: all checks pass (260 on the reference export)
python -I tests/robustness_tests.py <RAP.zip>                                 # expect: 12/12
python skills/pega-ui-foundation/scripts/audit_coverage.py <xml_dir> <out>    # expect: UNACCOUNTED 0 for every feature
```
`<dir>` needs `react@18 react-dom@18 react-router-dom@6 survey-core@2 survey-react-ui@2 recharts@2 plotly.js-dist-min react-plotly.js esbuild express pg`.

### Rules the merge must keep
* **Nothing is hard-coded to one application.** No app, class, operator or e-mail names in code. Counts and names come from each export. Do not
  add a test that pins one export's numbers (use "at least").
* **Never guess.** Anything not mappable with certainty is flagged or stops the run (exit 0/1/2/3, `--allow-review`; every flag names the rule,
  the field and the reason).
* **Camunda 7 and 8 stay separate.** C7 output uses only `camunda:` attributes and JUEL. C8 output uses only `zeebe:` attributes and FEEL.

### Not in this repo (so do not look for it here)
Process flows and BPMN, DMN, connectors, services, job schedulers and the access-role to authorization mapping belong to the Orkest-AI pipeline
and its integration/DMN skills. Also not done here: in-app/push notifications, an inbound e-mail listener, branching between PegaQ pages, and the
Pega case-worker screen (work-object harness, tabs, history). Camunda 8 REST paths and the 8.8 identity API have not been run against a live cluster.

## Design principle (mandatory)
Anything that cannot be mapped with certainty is **flagged or stops the run** - nothing is guessed silently and no business logic, API
contract, configuration or dependency is invented. Every flag names the rule, the field/method and the exact reason.
Exit codes: **0** converted, nothing to review | **1** error / unsupported / unrecognised structure | **2** human review required |
**3** nothing to convert. On 1 and 2 no converted file is written unless `--allow-review` is passed (the exit code never changes).
Catalogue: `skills/pega-ui-foundation/references/review-flags.md`.

## Use
```bash
python skills/pega-ui-foundation/scripts/run_ui_migration.py <RAP.zip> out --camunda both [--node-modules <dir>]
```
Install for an agent: copy the five `skills/*` folders into your skills directory unchanged (feature skills import
`../pega-ui-foundation/scripts`). Python 3.9+ standard library only; Node 18+ only for the e-mail fidelity test and workers.

## Test
```bash
python tests/run_tests.py --rap <HSBCPaym.zip>                       # Python checks
python tests/run_tests.py --rap <HSBCPaym.zip> --node-modules <dir>  # + React/SurveyJS/Recharts runtime checks (260 total on the latest reference export)
python tests/robustness_tests.py <any RAP.zip>                       # nested zip, renamed/split jars, corrupted record/file,
                                                                     # missing contents.txt, odd rule shapes, non-RAP zip
```
`<dir>` needs: react@18 react-dom@18 react-router-dom@6 survey-core@2 survey-react-ui@2 recharts@2 plotly.js-dist-min react-plotly.js esbuild express pg.

Tested on 4 different Pega exports: HSBCPaym, BankProc, Loan Management, USBank.
