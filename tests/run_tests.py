#!/usr/bin/env python3
"""
End-to-end tests for the pega-ui-migration skills.

usage:
  python tests/run_tests.py [--node-modules DIR] [--rap HSBCPaym.zip | --xml extracted_dir] [--keep DIR]

1. builds the synthetic fixture export (tests/build_fixtures.py) and runs run_ui_migration.py on it
2. optionally runs the same on the real reference export (--rap / --xml) and checks the reference numbers
3. Python checks: expected forms/fields/choices/conditions, mail sends + fidelity, report SQL, portal routes + identity,
   BPMN well-formed with the right Camunda 7 / 8 extensions, NO secrets in any output
4. Node checks (when --node-modules has react, react-dom, react-router-dom, survey-core, survey-react-ui, recharts,
   esbuild, express, pg): compiles every generated React file and runs tests/node_checks.jsx
Exit code 0 only if every check passes.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
RUN = os.path.join(ROOT, 'skills', 'pega-ui-foundation', 'scripts', 'run_ui_migration.py')
results = []


def check(name, cond, detail=''):
    results.append((name, bool(cond), detail))
    return cond


def load(p):
    return json.load(open(p, encoding='utf-8'))


def run_pipeline(src, out, node_modules, extra=(), expect=2):
    """--allow-review is passed so the converted files exist for the checks; the exit code must still be `expect`."""
    cmd = [sys.executable, RUN, src, out, '--camunda', 'both', '--allow-review'] + list(extra)
    if node_modules:
        cmd += ['--node-modules', node_modules]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    check('pipeline exit %s (principle: review needed, files written by --allow-review): %s' % (expect, os.path.basename(src.rstrip('/\\'))),
          p.returncode == expect, (p.stdout + p.stderr)[-1500:])
    return p.returncode == expect


def common_checks(out, label):
    # BPMN: well-formed + right vendor extensions
    for t in ('7', '8'):
        for feat in ('questionnaires', 'correspondence'):
            d = os.path.join(out, feat, 'camunda%s' % t)
            for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
                txt = open(os.path.join(d, f), encoding='utf-8').read()
                try:
                    ET.fromstring(txt.encode('utf-8'))
                    ok = True
                except ET.ParseError as e:
                    ok = False
                    txt = str(e)
                if t == '7':
                    ok = ok and 'camunda:' in txt and 'zeebe:' not in txt.replace('xmlns:zeebe', '')
                    if 'userTask' in txt:
                        ok = ok and 'camunda:formKey="surveyjs:' in txt
                    if 'serviceTask' in txt:
                        ok = ok and 'camunda:type="external"' in txt
                else:
                    ok = ok and 'zeebe:' in txt and 'camunda:formKey' not in txt
                    if 'userTask' in txt:
                        ok = ok and '<zeebe:userTask' in txt and 'externalReference="surveyjs:' in txt and 'formId' not in txt
                    if 'serviceTask' in txt:
                        ok = ok and 'zeebe:taskDefinition type="pega-send-correspondence"' in txt
                check('[%s] BPMN C%s valid: %s/%s' % (label, t, feat, f), ok, txt[:200] if not ok else '')
    # Camunda version notes written next to every feature output
    for feat in ('questionnaires', 'correspondence', 'reports', 'portals'):
        f = os.path.join(out, feat, 'CAMUNDA_NOTES.md')
        txt = open(f, encoding='utf-8').read() if os.path.isfile(f) else ''
        check('[%s] CAMUNDA_NOTES.md for %s names both versions' % (label, feat), '## Camunda 7' in txt and '## Camunda 8' in txt, txt[:120])
    r = open(os.path.join(out, 'MIGRATION_REPORT.md'), encoding='utf-8').read()
    check('[%s] MIGRATION_REPORT.md has the Camunda version section' % label, '## Camunda version' in r, '')
    # secrets
    leaks = []
    for dp, dn, fn in os.walk(out):
        if os.sep + '_' in dp or '/_' in dp.replace('\\', '/'):
            continue
        for f in fn:
            if f.endswith(('.json', '.js', '.jsx', '.md', '.sql', '.bpmn', '.xml', '.html', '.mjs')):
                t = open(os.path.join(dp, f), encoding='utf-8', errors='replace').read()
                if re.search(r'\{pr\}|\{br\}|\$2a\$\d\d\$|pzPassword|pyPassword', t):
                    leaks.append(os.path.relpath(os.path.join(dp, f), out))
    check('[%s] no passwords / hashes / encrypted secrets in outputs' % label, not leaks, str(leaks))
    # never Camunda Forms
    forms = []
    for dp, dn, fn in os.walk(out):
        for f in fn:
            if f.endswith('.bpmn') and 'formId=' in open(os.path.join(dp, f), encoding='utf-8').read():
                forms.append(f)
    check('[%s] no Camunda Forms (formId) anywhere' % label, not forms, str(forms))


def fixture_checks(out):
    q = os.path.join(out, 'questionnaires')
    surveys = {f[:-5] for f in os.listdir(os.path.join(q, 'surveys'))}
    check('fixture forms produced', {'ApplicantDetails', 'LegacyApplicant', 'HealthPage', 'LifestylePage',
                                     'HealthQuestionnaireQuestionnaire'} <= surveys, sorted(surveys))
    ad = load(os.path.join(q, 'surveys', 'ApplicantDetails.json'))
    els = {e.get('name'): e for e in ad['pages'][0]['elements']}
    check('dropdown choices from picklist', els['Country']['type'] == 'dropdown' and els['Country']['choices'][0] == {'value': 'IN', 'text': 'India'}, els['Country'])
    check('checkbox -> boolean + When visibility', els['Consent']['type'] == 'boolean' and els['Consent']['visibleIf'] == '{Age} > 17', els['Consent'])
    check('date / integer / email input types', els['DOB'].get('inputType') == 'date' and els['Age'].get('inputType') == 'number'
          and els['Email'].get('inputType') == 'email', '')
    check('required + requiredIf', els['Name'].get('isRequired') is True and els['Amount'].get('requiredIf') == "{Country} = 'IN'", '')
    check('embedded page -> panel with dotted names', [x['name'] for x in els['panel_addressview']['elements']] == ['Address.Street', 'Address.City'], '')
    lg = load(os.path.join(q, 'surveys', 'LegacyApplicant.json'))['pages'][0]['elements']
    check('legacy section: labels, dropdown, repeating grid', lg[0]['title'] == 'Applicant name' and lg[1]['type'] == 'dropdown'
          and lg[-1]['type'] == 'matrixdynamic' and [c['name'] for c in lg[-1]['columns']] == ['Name', 'Age'], lg)
    hq = load(os.path.join(q, 'surveys', 'HealthQuestionnaireQuestionnaire.json'))
    check('PegaQ questionnaire flow -> 2 pages', len(hq['pages']) == 2, len(hq['pages']))
    hp = {e['name']: e for e in load(os.path.join(q, 'surveys', 'HealthPage.json'))['pages'][0]['elements']}
    check('PegaQ radio + scores + matrix + display text', hp['Smoker']['pegaScores'] == {'Y': '5', 'N': '0'} and hp['symptoms']['type'] == 'matrix'
          and hp['intro']['type'] == 'html', '')
    disc = load(os.path.join(q, 'pegaq_discovery.json'))
    check('PegaQ discovery logs unknown properties', 'pyMysteryProperty' in disc['Rule-PegaQ-QuestionCollection']['not_understood'], '')
    b = load(os.path.join(q, 'bindings.json'))
    check('bindings: queue -> candidate group, creator -> assignee',
          any(x['form_id'] == 'LegacyApplicant' and x['assignment'] == {'candidateGroups': ['intake-fix'], 'pega_workbasket': 'Intake@fix'} for x in b)
          and any(x['form_id'] == 'ApplicantDetails' and x['assignment']['assignee'] == 'pxCreateOperator' for x in b), b)
    # correspondence
    c = os.path.join(out, 'correspondence')
    fr = load(os.path.join(c, 'fidelity_report.json')) if os.path.isfile(os.path.join(c, 'fidelity_report.json')) else None
    if fr:
        check('mail fidelity: all templates exact', fr['failed'] == 0, fr['summary'])
    m = load(os.path.join(c, 'correspondence.json'))
    s = m['sends'][0]
    check('mail send: Param.To / Param.Subject resolved', s['recipient'] == {'kind': 'property', 'path': 'Email'}
          and s['subject_js'] == '`Welcome ${fmt(get(d, "Name"))} - claim ${fmt(get(d, "pyID"))}`' and s['account'] == 'claims', s)
    check('mail trigger: after form submit', [t['kind'] for t in s['triggers']] == ['after-form-submit'], s['triggers'])
    jsx = open(os.path.join(c, 'emails', 'Welcome.jsx'), encoding='utf-8').read()
    check('mail JSX: when/otherwise, forEach, embedded, include', 'when("IsAdult"' in jsx and '.map((item1, i1)' in jsx
          and 'get(d, "Address")' in jsx and '<FragFooter' in jsx, '')
    iss = {i['kind'] for i in load(os.path.join(c, 'issues.json'))['items']}
    check('mail issues: comment + onclick reported', 'template-markup' in iss, iss)
    # reports
    r = load(os.path.join(out, 'reports', 'reports.sql.json'))['reports']
    sq = r['ClaimsByCountry']['sql']
    check('report SQL: relative date, param, IN list, grouped logic', "date_trunc('month', now())" in sq and ':MinAmount' in sq
          and "IN ('IN', 'US')" in sq and 'AND ((amount > :MinAmount) OR' in sq and 'sum(amount)' in sq, sq)
    check('report SQL: case-insensitive contains + unknown operator flagged', "lower(name) LIKE '%' || lower('a') || '%'" in r['ClaimsList']['sql']
          and 'TODO operator IsMagic' in r['ClaimsList']['sql'], r['ClaimsList']['sql'])
    spec = load(os.path.join(out, 'reports', 'reports.json'))
    ch = spec['reports']['ClaimsByCountry']['chart']
    check('report chart: stacked bar by status', ch['kind'] == 'bar' and ch['stacked'] and ch['series_by'] == 'pyStatusWork', ch)
    check('report chart: pie inner radius -> donut', spec['reports']['ClaimsByStage']['chart']['kind'] == 'donut', '')
    check('data page backed by report', spec['data_pages']['D_Claims']['report'] == 'ClaimsList', spec['data_pages'])
    check('dashboard from landing page insight', spec['dashboards']['ClaimsDashboard']['widgets'][1]['report'] == 'InsightClaimsByStatus', '')
    # portals
    pc = load(os.path.join(out, 'portals', 'portalConfig.json'))
    p = pc['portals'][0]
    check('portal: role-based routes', p['id'] == 'claimsportal' and p['roles'] == ['fixapp-agents']
          and [n['page'] for n in p['navigation']] == ['home', 'worklist', 'landing', 'notMigrated'], p)
    check('portal: design-time portal never default', pc['default_portal_by_role'] == {'fixapp-agents': 'claimsportal'}, pc['default_portal_by_role'])
    check('portal: only this app\'s work queues', list(pc['work_queues']) == ['Intake@fix'], list(pc['work_queues']))
    c7 = load(os.path.join(out, 'portals', 'identity', 'camunda7.json'))
    check('identity C7: groups + start authorization', {'fixapp-agents', 'intake-fix'} <= {g['id'] for g in c7['groups']}
          and any(a['resourceType'] == 6 and 'CREATE_INSTANCE' in a['permissions'] for a in c7['authorizations']), '')
    c8 = load(os.path.join(out, 'portals', 'identity', 'camunda8.json'))
    check('identity C8: roles/groups/authorizations', any(a['permissionTypes'] and 'CREATE_PROCESS_INSTANCE' in a['permissionTypes'] for a in c8['authorizations']), '')


def single_version_checks(src, base, node_modules):
    """--camunda 7 / --camunda 8 must write only that engine's vocabulary and notes."""
    for t in ('7', '8'):
        out = os.path.join(base, 'only_c%s' % t)
        cmd = [sys.executable, RUN, src, out, '--camunda', t, '--allow-review']
        p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
        check('--camunda %s pipeline exit in (0, 2)' % t, p.returncode in (0, 2), (p.stdout + p.stderr)[-800:])
        other = '8' if t == '7' else '7'
        dirs = [d for dp, dn, fn in os.walk(out) for d in dn if d == 'camunda%s' % other]
        check('--camunda %s writes no camunda%s folders' % (t, other), not dirs, dirs)
        mine = [d for dp, dn, fn in os.walk(out) for d in dn if d == 'camunda%s' % t]
        check('--camunda %s writes camunda%s folders' % (t, t), len(mine) >= 2, mine)
        bad = []
        for dp, dn, fn in os.walk(out):
            for f in fn:
                if f.endswith('.bpmn') or f.endswith('.fragment.xml'):
                    txt = open(os.path.join(dp, f), encoding='utf-8').read()
                    body = txt.split('?>', 1)[-1]
                    if t == '7' and re.search(r'<zeebe:|zeebe:[a-zA-Z]+=', body.replace('xmlns:zeebe', '')):
                        bad.append(f)
                    if t == '8' and re.search(r'camunda:(formKey|candidateGroups|assignee|type|topic|inputParameter)', body):
                        bad.append(f)
        check('--camunda %s: no %s vocabulary in BPMN' % (t, 'zeebe' if t == '7' else 'camunda'), not bad, bad[:5])
        notes = open(os.path.join(out, 'questionnaires', 'CAMUNDA_NOTES.md'), encoding='utf-8').read()
        check('--camunda %s: notes mention only camunda %s' % (t, t), ('## Camunda %s' % t) in notes and ('## Camunda %s' % other) not in notes, notes[:200])


def skill_doc_checks():
    """Every SKILL.md must carry the Camunda 7-vs-8 guidance (agents read these)."""
    root = os.path.join(ROOT, 'skills')
    for d in sorted(os.listdir(root)):
        t = open(os.path.join(root, d, 'SKILL.md'), encoding='utf-8').read()
        if d == 'pega-ui-foundation':
            ok = 'Choose the Camunda version FIRST' in t and 'zeebe:' in t and 'camunda:' in t
        else:
            ok = 'Camunda 7 vs Camunda 8' in t and 'zeebe:' in t and 'camunda:' in t and 'CAMUNDA_NOTES.md' in t
        check('SKILL.md documents Camunda 7 vs 8: %s' % d, ok, '')
    ref = os.path.join(root, 'pega-ui-foundation', 'references', 'camunda-7-vs-8.md')
    check('references/camunda-7-vs-8.md present with decision guide', os.path.isfile(ref) and '## 1. Which version?' in open(ref, encoding='utf-8').read(), '')
    for rel in ('pega-questionnaire-to-surveyjs/scripts/convert_questionnaires.py', 'pega-correspondence-to-react-email/scripts/convert_correspondence.py',
                'pega-reports-to-react-charts/scripts/convert_reports.py', 'pega-portals-to-react/scripts/convert_portals.py'):
        check('script docstring explains Camunda 7 vs 8: %s' % os.path.basename(rel),
              'CAMUNDA 7 vs 8' in open(os.path.join(root, rel), encoding='utf-8').read(), '')


def principle_doc_checks():
    """The design principle must be documented everywhere an agent reads, and every flag kind the code can raise must be in the catalogue."""
    root = os.path.join(ROOT, 'skills')
    for d in sorted(os.listdir(root)):
        t = open(os.path.join(root, d, 'SKILL.md'), encoding='utf-8').read()
        ok = ('## Design principle and exit codes' in t and '--allow-review' in t and 'never guesses silently' in t
              and all(('| %d |' % n) in t for n in (0, 1, 2, 3)) and 'review-flags.md' in t)
        check('SKILL.md documents the design principle + exit codes: %s' % d, ok, '')
    for rel in ('pega-questionnaire-to-surveyjs/scripts/convert_questionnaires.py', 'pega-correspondence-to-react-email/scripts/convert_correspondence.py',
                'pega-reports-to-react-charts/scripts/convert_reports.py', 'pega-portals-to-react/scripts/convert_portals.py'):
        check('script docstring lists the exit codes: %s' % os.path.basename(rel), 'EXIT CODES (design principle' in open(os.path.join(root, rel), encoding='utf-8').read(), '')
    cat = open(os.path.join(root, 'pega-ui-foundation', 'references', 'review-flags.md'), encoding='utf-8').read()
    kinds = set()
    for dp, dn, fn in os.walk(root):
        for f in fn:
            if f.endswith('.py'):
                kinds |= set(re.findall(r"\.add\(\s*'(?:error|defect|warning|info)'\s*,\s*'([a-z0-9-]+)'", open(os.path.join(dp, f), encoding='utf-8').read()))
    missing = sorted(k for k in kinds if '`%s`' % k not in cat)
    check('review-flags.md documents every flag kind the code can raise (%d kinds)' % len(kinds), not missing, missing)
    for k in ('records_quarantined', 'bins_failed', 'roundtrip_mismatches'):
        check('review-flags.md documents extraction flag %s' % k, k in cat, '')


def constant_condition_checks(out, label):
    """No survey question may carry a constant condition (visibleIf must be an expression string; 'false'/'!(false)' are noise)."""
    sd = os.path.join(out, 'questionnaires', 'surveys')
    if not os.path.isdir(sd):
        return
    bad = []
    for f in sorted(os.listdir(sd)):
        def walk(o):
            if isinstance(o, dict):
                for k in ('visibleIf', 'requiredIf', 'enableIf'):
                    if k in o and (not isinstance(o[k], str) or o[k].strip().lower() in ('true', 'false', '!(false)', '!(true)', '')):
                        bad.append('%s: %s=%r' % (f, k, o[k]))
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        walk(load(os.path.join(sd, f)))
    check('[%s] no constant visibleIf/requiredIf/enableIf in any survey' % label, not bad, bad[:5])


def audit_checks(out, label):
    constant_condition_checks(out, label)
    """Generic, export-independent: every source rule of the four features is converted or flagged (derived from the RAP's own XML)."""
    xml = os.path.join(out, '_xml')
    if not os.path.isdir(xml):
        return
    p = subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'skills', 'pega-ui-foundation', 'scripts', 'audit_coverage.py'), xml, out],
                       capture_output=True, text=True, encoding='utf-8')
    try:
        res = load(os.path.join(out, 'coverage_audit.json'))
    except Exception:
        check('[%s] coverage audit ran' % label, False, p.stdout[-800:] + p.stderr[-800:])
        return
    bad = [r['rule'] for rs in res['rules'].values() for r in rs if r['status'] == 'UNACCOUNTED']
    n = sum(len(rs) for rs in res['rules'].values())
    check('[%s] coverage audit: all %d source rules converted or flagged, none dropped silently' % (label, n), not bad and p.returncode in (0, 3), bad)


def reference_checks(out):
    q = os.path.join(out, 'questionnaires')
    surveys = {f[:-5] for f in os.listdir(os.path.join(q, 'surveys'))}
    check('[ref] the 5 reference SurveyJS forms are present (an export may hold more)', {'CheckerDecision', 'ClaimInformation', 'ClaimInformation1', 'MakerReview', 'PyPrimaryFields'} <= surveys, surveys)
    mr = {e['name']: e for e in load(os.path.join(q, 'surveys', 'MakerReview.json'))['pages'][0]['elements']}
    check('[ref] MakerReview outcome + visibility', mr['ValidationOutcome']['choices'] == ['Valid', 'Invalid', 'Details Mismatch']
          and mr['MismatchComments']['visibleIf'] == "{ValidationOutcome} = 'Details Mismatch'", '')
    fr = load(os.path.join(out, 'correspondence', 'fidelity_report.json'))
    check('[ref] all mail templates exact (>= the 7 of the reference)', fr['failed'] == 0 and len(fr['items']) >= 7, fr['summary'])
    kinds = [i['kind'] for i in load(os.path.join(out, 'correspondence', 'issues.json'))['items'] if i['severity'] == 'defect']
    check('[ref] both known mail defects found', {'scheduled-activity-sends-nothing', 'send-guard-mismatch'} <= set(kinds), kinds)
    check('[ref] >= 5 send sites', len(load(os.path.join(out, 'correspondence', 'correspondence.json'))['sends']) >= 5, '')
    pc = load(os.path.join(out, 'portals', 'portalConfig.json'))
    check('[ref] work queues Maker/Checker present', {'Checker@hsbc', 'Maker@hsbc'} <= set(pc['work_queues']), list(pc['work_queues']))
    ag = pc['access_groups']['HSBCPaym:Users']['roles']
    check('[ref] access-group roles decoded (fixed extractor)', ag == ['HSBCPaym:UsersManaged', 'HSBCPaym:User4', 'HSBCPaym:PegaAPI'], ag)
    rs = load(os.path.join(out, 'reports', 'reports.sql.json'))['reports']
    check('[ref] summary report SQL', "date_trunc('day', created_at)::date" in rs['PyDefaultSummaryReport']['sql']
          and "NOT LIKE 'Resolve' || '%'" in rs['PyDefaultSummaryReport']['sql'], '')


def node_checks(out, nm, label):
    need = ['react', 'react-dom', 'react-router-dom', 'survey-core', 'survey-react-ui', 'recharts', 'esbuild', 'express', 'pg', 'plotly.js-dist-min', 'react-plotly.js']
    missing = [x for x in need if not os.path.isdir(os.path.join(nm, x))]
    if missing:
        check('[%s] node checks (skipped: missing %s)' % (label, missing), True)
        return
    with tempfile.TemporaryDirectory() as tmp:
        build = os.path.join(tmp, 'build.cjs')
        open(build, 'w', encoding='utf-8').write(r"""
const path = require('path'); const [,, nm, entry, out, outfile] = process.argv;
const esbuild = require(path.join(nm, 'esbuild'));
const outAbs = path.resolve(out);
esbuild.build({ entryPoints: [entry], bundle: true, platform: 'node', format: 'esm', outfile, nodePaths: [nm],
  jsx: 'transform', loader: { '.js': 'jsx', '.jsx': 'jsx', '.css': 'empty' }, logLevel: 'error',
  banner: { js: "import { createRequire as __cr } from 'module'; const require = __cr(import.meta.url);" },
  plugins: [{ name: 'out', setup(b) {
    b.onResolve({ filter: /^OUT\// }, (a) => ({ path: path.join(outAbs, a.path.slice(4)) }));
    b.onResolve({ filter: /\/dist\/emails\.mjs$/ }, () => ({ path: path.join(outAbs, 'correspondence', 'emails', 'index.js') }));
  } }] }).catch((e) => { console.error(e.message); process.exit(1); });
""")
        bundle = os.path.join(tmp, 'checks.mjs')
        p = subprocess.run(['node', build, nm, os.path.join(HERE, 'node_checks.jsx'), out, bundle], capture_output=True, text=True, encoding='utf-8')
        if not check('[%s] all generated React/JS compiles (esbuild bundle)' % label, p.returncode == 0, (p.stderr or p.stdout)[-2000:]):
            return
        p = subprocess.run(['node', bundle], capture_output=True, text=True, encoding='utf-8', cwd=tmp)
        try:
            res = json.loads(p.stdout.strip().splitlines()[-1])
        except Exception:
            check('[%s] node checks ran' % label, False, (p.stderr or p.stdout)[-2000:])
            return
        for c in res['checks']:
            check('[%s] %s' % (label, c['name']), c['ok'], c['detail'])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--node-modules', default=os.environ.get('PEGA_UI_NODE_MODULES'))
    ap.add_argument('--rap', help='reference RAP zip (HSBCPaym) to also test')
    ap.add_argument('--xml', help='already extracted reference xml folder')
    ap.add_argument('--keep', help='write outputs here instead of a temp folder')
    a = ap.parse_args()
    base = a.keep or tempfile.mkdtemp(prefix='pegaui_')
    fx_xml, fx_out = os.path.join(base, 'fixture_xml'), os.path.join(base, 'fixture_out')
    shutil.rmtree(fx_xml, ignore_errors=True)
    subprocess.run([sys.executable, os.path.join(HERE, 'build_fixtures.py'), fx_xml], check=True, capture_output=True)
    if run_pipeline(fx_xml, fx_out, a.node_modules, ['--include-users'], expect=1):
        common_checks(fx_out, 'fixture')
        audit_checks(fx_out, 'fixture')
        fixture_checks(fx_out)
        if a.node_modules:
            node_checks(fx_out, a.node_modules, 'fixture')
    skill_doc_checks()
    principle_doc_checks()
    ref = a.rap or a.xml
    ref_out = os.path.join(base, 'reference_out')
    if ref:
        if run_pipeline(ref, ref_out, a.node_modules, expect=2):
            single_version_checks(ref, base, a.node_modules)
            common_checks(ref_out, 'ref')
            audit_checks(ref_out, 'ref')
            reference_checks(ref_out)
            if a.node_modules:
                node_checks(ref_out, a.node_modules, 'ref')
    sys.path.insert(0, HERE)
    import principle_tests
    principle_tests.principle_checks(base, fx_xml, fx_out, ref_out, check)
    failed = [r for r in results if not r[1]]
    for name, ok, detail in results:
        if not ok:
            print('FAIL  %s\n      %s' % (name, str(detail)[:1500]))
    print('\n%d checks, %d passed, %d failed   (outputs: %s)' % (len(results), len(results) - len(failed), len(failed), base))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
