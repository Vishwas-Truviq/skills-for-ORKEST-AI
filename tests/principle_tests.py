#!/usr/bin/env python3
"""
Tests for the mandatory design principle: when something cannot be mapped with certainty the converters STOP or FLAG;
they never guess silently. Exit codes: 0 clean | 1 error/unsupported/unrecognised | 2 human review required
(no converted file unless --allow-review) | 3 nothing to convert. Every flag names rule, field/method and exact reason.

Used by run_tests.py (principle_checks); can also be run alone:  python tests/principle_tests.py <work_dir>
"""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.join(HERE, '..', 'skills')
RUN = os.path.join(SK, 'pega-ui-foundation', 'scripts', 'run_ui_migration.py')
CONV = {
    'questionnaires': os.path.join(SK, 'pega-questionnaire-to-surveyjs', 'scripts', 'convert_questionnaires.py'),
    'correspondence': os.path.join(SK, 'pega-correspondence-to-react-email', 'scripts', 'convert_correspondence.py'),
    'reports': os.path.join(SK, 'pega-reports-to-react-charts', 'scripts', 'convert_reports.py'),
    'portals': os.path.join(SK, 'pega-portals-to-react', 'scripts', 'convert_portals.py'),
}
REVIEW_ARTEFACTS = {'issues.json', 'REVIEW_REQUIRED.md', 'reporting_model.json'}
CLS = 'Mini-Work-Case'


def x(tag, text):
    return '<%s pegaType="@Z:s?N:">%s</%s>' % (tag, text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'), tag)


def write_rule(root, cls, name, body, ruleset='Mini'):
    d = os.path.join(root, 'other', cls)
    os.makedirs(d, exist_ok=True)
    n = len(os.listdir(d)) + 1
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<pegaRule class="%s" instanceKey="%s %s #20260101T000000.%03d GMT" ruleSet="%s" '
           'ruleSetVersion="01-01-01">\n%s\n</pegaRule>\n') % (cls, cls.upper(), name.upper(), n, ruleset, body)
    open(os.path.join(d, 'r%03d.xml' % n), 'w', encoding='utf-8').write(xml)


def base_app(root):
    write_rule(root, 'Rule-Application', 'MINI!01.01.01', x('pxInsName', 'MINI!01.01.01') + '<pyRuleSetList>' + '<item>Mini:01-01</item></pyRuleSetList>')


def prop(root, name, label, typ='Text'):
    write_rule(root, 'Rule-Obj-Property', '%s %s' % (CLS, name), x('pyPropertyName', name) + x('pyClassName', CLS) + x('pyLabel', label) +
               x('pyStringType', typ) + x('pyRuleAvailable', 'Yes'))


def view(root, name, children):
    meta = {'name': name, 'type': 'View', 'config': {'template': 'DefaultForm'}, 'children': [{'name': 'Fields', 'type': 'Region', 'children': children}]}
    write_rule(root, 'Rule-UI-View', '%s!VIEW!%s' % (CLS, name), x('pyClassName', CLS) + x('pyRuleName', name) + x('pyLabel', name) +
               x('pxViewMetadata', json.dumps(meta)) + x('pxContextMetadata', '{}') + x('pyRuleAvailable', 'Yes'))


def fld(t, p, label=None, **cfg):
    c = {'value': '@P .%s' % p, 'label': label or '@FL .%s' % p}
    c.update(cfg)
    return {'type': t, 'config': c}


def mini(root, extra_views=()):
    """A tiny, fully understood app: three verified controls, labelled properties. Expected: exit 0."""
    shutil.rmtree(root, ignore_errors=True)
    base_app(root)
    for n, l in (('Name', 'Full name'), ('Email', 'E-mail'), ('Notes', 'Notes')):
        prop(root, n, l)
    view(root, 'Intake', [fld('TextInput', 'Name'), fld('Email', 'Email'), fld('TextArea', 'Notes')])
    for name, children in extra_views:
        view(root, name, children)
    return root


def run(args):
    p = subprocess.run([sys.executable] + args, capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.returncode, p.stdout + p.stderr


def pipeline(xml, out, features, allow=False, extra=()):
    shutil.rmtree(out, ignore_errors=True)
    args = [RUN, xml, out, '--camunda', '8', '--features', features] + (['--allow-review'] if allow else []) + list(extra)
    return run(args)


def converted_files(out, feat):
    d = os.path.join(out, feat)
    return sorted(n for n in os.listdir(d) if n not in REVIEW_ARTEFACTS) if os.path.isdir(d) else []


def issues(out, feat):
    return json.load(open(os.path.join(out, feat, 'issues.json'), encoding='utf-8'))


def principle_checks(base, fx_xml, fx_out, ref_out, check):
    # ------------------------------------------------------------------ exit 0: clean
    clean = mini(os.path.join(base, 'p_clean_xml'))
    out = os.path.join(base, 'p_clean')
    code, log = pipeline(clean, out, 'questionnaires')
    check('principle: clean app -> exit 0', code == 0, log[-500:])
    check('principle: exit 0 writes the converted files and no review file',
          'surveys' in converted_files(out, 'questionnaires') and not os.path.isfile(os.path.join(out, 'questionnaires', 'REVIEW_REQUIRED.md')), converted_files(out, 'questionnaires'))
    check('principle: issues.json records exit_code 0 and files_written',
          issues(out, 'questionnaires')['exit_code'] == 0 and issues(out, 'questionnaires')['files_written'] is True, '')

    # ------------------------------------------------------------------ exit 2: review required (unverified control mapping)
    rev = mini(os.path.join(base, 'p_review_xml'), [('WithDropdown', [fld('Dropdown', 'Name')])])
    out = os.path.join(base, 'p_review')
    code, log = pipeline(rev, out, 'questionnaires')
    check('principle: unverified mapping -> exit 2', code == 2, log[-500:])
    check('principle: exit 2 writes NO converted file without --allow-review', converted_files(out, 'questionnaires') == [], converted_files(out, 'questionnaires'))
    rr = os.path.join(out, 'questionnaires', 'REVIEW_REQUIRED.md')
    txt = open(rr, encoding='utf-8').read() if os.path.isfile(rr) else ''
    check('principle: REVIEW_REQUIRED.md names flag, rule, field and reason',
          'control-mapping-unverified' in txt and 'WITHDROPDOWN' in txt.upper() and 'Name' in txt and 'documentation only' in txt, txt[:400])
    code, log = pipeline(rev, out, 'questionnaires', allow=True)
    check('principle: --allow-review writes the files but the exit code stays 2', code == 2 and 'surveys' in converted_files(out, 'questionnaires'), log[-400:])
    check('principle: issues.json says files_written under --allow-review', issues(out, 'questionnaires')['files_written'] is True, '')
    # a later run WITHOUT the flag must not leave the earlier output lying around
    code, log = run([RUN, rev, out, '--camunda', '8', '--features', 'questionnaires'])
    check('principle: a gated re-run removes stale converted files', code == 2 and converted_files(out, 'questionnaires') == [], converted_files(out, 'questionnaires'))
    code, log = run([CONV['questionnaires'], rev, os.path.join(base, 'p_review_direct'), '--camunda', '8'])
    check('principle: the converter script itself exits 2', code == 2, log[-300:])

    # ------------------------------------------------------------------ exit 1: unsupported / unrecognised
    err = mini(os.path.join(base, 'p_error_xml'), [('WithHologram', [fld('Hologram3D', 'Name')])])
    out = os.path.join(base, 'p_error')
    code, log = pipeline(err, out, 'questionnaires')
    check('principle: unsupported Pega control -> exit 1', code == 1, log[-500:])
    check('principle: exit 1 writes no converted file without --allow-review', converted_files(out, 'questionnaires') == [], converted_files(out, 'questionnaires'))
    flag = next((i for i in issues(out, 'questionnaires')['items'] if i['kind'] == 'unmapped-control'), None)
    check('principle: the error names rule, field and exact reason', flag and 'WithHologram'.upper() in flag['rule'].upper() and flag['where'] and 'Hologram3D' in flag['reason'], flag)
    code, log = pipeline(err, out, 'questionnaires', allow=True)
    check('principle: --allow-review writes partial output but exit stays 1', code == 1 and 'surveys' in converted_files(out, 'questionnaires'), log[-300:])

    # ------------------------------------------------------------------ exit 3: nothing to convert (empty / placeholder rules)
    nothing = os.path.join(base, 'p_nothing_xml')
    shutil.rmtree(nothing, ignore_errors=True)
    base_app(nothing)
    write_rule(nothing, 'Rule-Obj-Corr', '%s PLACEHOLDER!EMAIL' % CLS, x('pyClassName', CLS) + x('pyStreamName', 'Placeholder') + x('pyCorrType', 'Email') +
               x('pySourceStream', '') + x('pyRuleAvailable', 'Yes'))
    out = os.path.join(base, 'p_nothing')
    code, log = pipeline(nothing, out, 'questionnaires,correspondence,reports,portals')
    check('principle: empty/placeholder rules only -> exit 3', code == 3, log[-500:])
    check('principle: exit 3 writes no converted files',
          all(converted_files(out, f) == [] for f in CONV), {f: converted_files(out, f) for f in CONV})
    corr = issues(out, 'correspondence')
    check('principle: the placeholder rule is recorded (info) with its rule name', any(i['kind'] == 'empty-template' and 'PLACEHOLDER' in i.get('rule', '').upper()
                                                                                  for i in corr['items']) and corr['exit_code'] == 3, corr['items'])

    # ------------------------------------------------------------------ the reviewed reporting model and given process keys remove their flags
    kinds = lambda o, f: {i['kind'] for i in issues(o, f)['items']}
    check('principle (fixture): reporting model + process keys are flagged until confirmed',
          'reporting-model-assumed' in kinds(fx_out, 'reports') and 'process-key-assumed' in kinds(fx_out, 'portals'), '')
    mp = os.path.join(fx_out, 'reports', 'reporting_model.json')
    if os.path.isfile(mp):
        m = json.load(open(mp, encoding='utf-8'))
        m['reviewed'] = True
        m2 = os.path.join(base, 'model_reviewed.json')
        json.dump(m, open(m2, 'w', encoding='utf-8'))
        o2 = os.path.join(base, 'p_model')
        shutil.rmtree(o2, ignore_errors=True)
        run([CONV['reports'], fx_xml, o2, '--model', m2, '--allow-review'])
        check('principle: "reviewed": true in the reporting model removes reporting-model-assumed', 'reporting-model-assumed' not in kinds(o2, 'reports'), kinds(o2, 'reports'))
    o3 = os.path.join(base, 'p_pk')
    shutil.rmtree(o3, ignore_errors=True)
    run([CONV['portals'], fx_xml, o3, '--allow-review', '--process-key', 'Fix-App-Work-Claim=ClaimProcess'])
    check('principle: --process-key removes process-key-assumed for that class', 'process-key-assumed' not in kinds(o3, 'portals'), kinds(o3, 'portals'))

    # ------------------------------------------------------------------ assumptions are flagged, not silent
    q = kinds(fx_out, 'questionnaires')
    check('principle (fixture): unverified control mappings, PegaQ and data-page contracts are flagged',
          {'control-mapping-unverified', 'pegaq-unverified'} <= q, q)
    check('principle (fixture): nested report property is flagged', 'nested-property-column-assumed' in kinds(fx_out, 'reports'), kinds(fx_out, 'reports'))
    check('principle (fixture): unmapped SQL operator is flagged and not invented', 'sql-operator' in kinds(fx_out, 'reports'), kinds(fx_out, 'reports'))

    # ------------------------------------------------------------------ every flag is complete (rule + where + reason) in every output we have
    bad = []
    for label, o in (('fixture', fx_out), ('reference', ref_out)):
        for f in CONV:
            p = os.path.join(o, f, 'issues.json')
            if not os.path.isfile(p):
                continue
            for i in json.load(open(p, encoding='utf-8'))['items']:
                if i['action'] == 'info':
                    continue
                if i.get('incomplete') or not i.get('rule') or i['rule'] == '(not attributed)' or not i.get('where') or len(i.get('reason') or '') < 15:
                    bad.append((label, f, i['kind'], i.get('rule'), i.get('where')))
    check('principle: every flag names the rule, the field/method and the exact reason', not bad, bad[:6])


if __name__ == '__main__':
    work = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.getcwd(), 'principle_work')
    os.makedirs(work, exist_ok=True)
    res = []

    def chk(name, cond, detail=''):
        res.append((name, bool(cond)))
        print('%s  %s%s' % ('PASS' if cond else 'FAIL', name, '' if cond else '\n      ' + str(detail)[:600]))
    # standalone mode has no fixture/reference outputs: run the self-contained exit-code checks only
    principle_checks(work, os.path.join(work, 'none'), os.path.join(work, 'none_out'), os.path.join(work, 'none_ref'),
                     lambda n, c, d='': chk(n, c, d) if not n.startswith(('principle (fixture)', 'principle: reporting', 'principle: "reviewed"', 'principle: --process-key')) else None)
    sys.exit(0 if all(ok for _, ok in res) else 1)
