#!/usr/bin/env python3
"""
Robustness tests: the pipeline must work on ANY Pega RAP, including unusual packaging and damaged records.
Builds variants of a real RAP and checks that run_ui_migration.py completes and reports what it could not read.

usage: python tests/robustness_tests.py <any RAP.zip> [--keep DIR]

Variants
  nested        RAP zip inside another zip, inside a folder
  renamed       jars renamed (no _rules/_schema suffix), schema jar removed
  split         rules jar split into two jars (bins distributed)
  bad_record    one record's bytes corrupted          -> quarantined in failed/, everything else converted
  bad_bin       one instances_N.bin header corrupted  -> that file skipped, others converted
  no_contents   META-INF/contents.txt removed         -> no cross-check, still converts
  odd_contents  contents.txt with extra '*' fields and junk lines
  weird_rules   valid XML rules with unexpected shapes fed to the converters -> 'rule-not-converted' errors, no crash
  not_a_rap     a zip with no rules jar               -> clean exit code 2 with a message
"""
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(HERE, '..', 'skills', 'pega-ui-foundation', 'scripts', 'run_ui_migration.py')
results = []


def check(name, cond, detail=''):
    results.append((name, bool(cond), detail))


def read_rap(path):
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist()}


def write_zip(path, files):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items():
            z.writestr(n, b)


def jar_bytes(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items():
            z.writestr(n, b)
    return buf.getvalue()


def unjar(b):
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        return {n: z.read(n) for n in z.namelist()}


def run(src, out, allow=True):
    cmd = [sys.executable, RUN, src, out, '--camunda', 'both'] + (['--allow-review'] if allow else [])
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    audit = os.path.join(out, '_xml', 'extraction_audit.json')
    return p.returncode, p.stdout + p.stderr, (json.load(open(audit, encoding='utf-8')) if os.path.isfile(audit) else None)


def all_features_ran(out):
    return all(os.path.isfile(os.path.join(out, f, 'issues.json')) for f in ('questionnaires', 'correspondence', 'reports', 'portals'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('rap')
    ap.add_argument('--keep')
    a = ap.parse_args()
    base = a.keep or tempfile.mkdtemp(prefix='pegarob_')
    os.makedirs(base, exist_ok=True)
    files = read_rap(a.rap)
    rules_name = next(n for n in files if n.endswith('_rules.jar'))
    schema_name = next((n for n in files if n.endswith('_schema.jar')), None)
    rules = unjar(files[rules_name])
    bins = sorted(n for n in rules if re.match(r'instances_\d+\.bin$', n))

    # baseline
    code, log, au = run(a.rap, os.path.join(base, 'baseline'))
    check('baseline converts', code in (0, 2) and au and not any(au['problems'][k] for k in au['problems'] if k != 'archive_notes'), log[-600:])
    total = au['records_total'] if au else 0

    # nested
    d = os.path.join(base, 'nested_src')
    os.makedirs(d, exist_ok=True)
    inner = os.path.join(d, 'inner.zip')
    shutil.copy(a.rap, inner)
    outer = os.path.join(base, 'nested.zip')
    with zipfile.ZipFile(outer, 'w') as z:
        z.write(inner, 'delivery/export/' + os.path.basename(a.rap))
    code, log, au = run(outer, os.path.join(base, 'nested'))
    check('nested zip-in-zip converts all records', code in (0, 2) and au and au['records_decoded'] == total, log[-600:])

    # renamed + no schema
    f2 = {k: v for k, v in files.items() if k != schema_name}
    f2['application_rules_payload.jar'] = f2.pop(rules_name)
    p = os.path.join(base, 'renamed.zip')
    write_zip(p, f2)
    code, log, au = run(p, os.path.join(base, 'renamed'))
    check('renamed jars + missing schema jar still convert', code in (0, 2) and au and au['records_decoded'] == total
          and any('no schema jar' in n['message'] for n in au['problems']['archive_notes']), log[-600:])

    # split rules jar
    if len(bins) >= 2:
        half = len(bins) // 2
        meta = {k: v for k, v in rules.items() if not re.match(r'instances_\d+\.bin$', k)}
        j1 = dict(meta, **{b: rules[b] for b in bins[:half]})
        j2 = dict(meta, **{b: rules[b] for b in bins[half:]})
        f3 = {k: v for k, v in files.items() if k != rules_name}
        f3['part1_rules.jar'], f3['part2_rules.jar'] = jar_bytes(j1), jar_bytes(j2)
        p = os.path.join(base, 'split.zip')
        write_zip(p, f3)
        code, log, au = run(p, os.path.join(base, 'split'))
        check('rules split over two jars: all records decoded, no false missing', code in (0, 2) and au and au['records_decoded'] == total
              and len(au['rules_jars']) == 2 and not au['problems']['contents_txt_not_found_in_bins'], log[-600:])
    else:
        check('rules split over two jars (skipped: only one bin in this RAP)', True)

    # bad record: corrupt the PR7d magic of the 3rd record of the first bin
    b0 = bytearray(rules[bins[0]])
    p_ = 8
    for _ in range(2):
        n = int.from_bytes(b0[p_:p_ + 4], 'big')
        p_ += 4 + n
    assert b0[p_ + 4:p_ + 8] == b'PR7d'
    b0[p_ + 4:p_ + 8] = b'XXXX'
    r4 = dict(rules)
    r4[bins[0]] = bytes(b0)
    f4 = dict(files)
    f4[rules_name] = jar_bytes(r4)
    p = os.path.join(base, 'bad_record.zip')
    write_zip(p, f4)
    code, log, au = run(p, os.path.join(base, 'bad_record'))
    q = (au or {}).get('problems', {}).get('records_quarantined', [])
    check('one corrupted record: quarantined, all others decoded, pipeline completes',
          code == 1 and len(q) == 1 and au['records_decoded'] == total - 1 and all_features_ran(os.path.join(base, 'bad_record'))
          and os.path.isfile(os.path.join(base, 'bad_record', '_xml', q[0]['file'])), log[-800:])

    code2, log2, au2 = run(os.path.join(base, 'bad_record.zip'), os.path.join(base, 'bad_record_gated'), allow=False)
    check('one corrupted record WITHOUT --allow-review: exit 1, no converter runs, no converted file',
          code2 == 1 and not any(os.path.isfile(os.path.join(base, 'bad_record_gated', f, 'issues.json')) for f in ('questionnaires', 'correspondence', 'reports', 'portals')),
          log2[-600:])

    # bad bin header
    if len(bins) >= 2:
        r5 = dict(rules)
        r5[bins[-1]] = b'\x00\x00\x00\x07' + rules[bins[-1]][4:]
        f5 = dict(files)
        f5[rules_name] = jar_bytes(r5)
        p = os.path.join(base, 'bad_bin.zip')
        write_zip(p, f5)
        code, log, au = run(p, os.path.join(base, 'bad_bin'))
        bf = (au or {}).get('problems', {}).get('bins_failed', [])
        check('one corrupted .bin file: skipped and reported (exit 1), rest converts with --allow-review', code == 1 and len(bf) == 1 and 0 < au['records_decoded'] < total
              and all_features_ran(os.path.join(base, 'bad_bin')), log[-800:])

    # no contents.txt / odd contents.txt
    r6 = {k: v for k, v in rules.items() if k != 'META-INF/contents.txt'}
    f6 = dict(files)
    f6[rules_name] = jar_bytes(r6)
    p = os.path.join(base, 'no_contents.zip')
    write_zip(p, f6)
    code, log, au = run(p, os.path.join(base, 'no_contents'))
    check('missing contents.txt: converts, reports no cross-check', code in (0, 2) and au and au['records_decoded'] == total
          and au['records_in_contents_txt'] is None, log[-600:])
    lines = rules['META-INF/contents.txt'].decode('utf-8').splitlines()
    odd = [lines[0], 'garbage line without separators', ''] + [l.replace('*', '*extra*', 1) if i % 2 else l for i, l in enumerate(lines[1:])]
    r7 = dict(rules)
    r7['META-INF/contents.txt'] = '\n'.join(odd).encode('utf-8')
    f7 = dict(files)
    f7[rules_name] = jar_bytes(r7)
    p = os.path.join(base, 'odd_contents.zip')
    write_zip(p, f7)
    code, log, au = run(p, os.path.join(base, 'odd_contents'))
    check('contents.txt with extra fields and junk lines: converts', code in (0, 2) and au and au['records_decoded'] == total, log[-600:])

    # weird rule shapes fed to the converters (valid XML, unexpected content)
    xml = os.path.join(base, 'baseline', '_xml')
    wx = os.path.join(base, 'weird_xml')
    lp = (lambda x: chr(92) * 2 + '?' + chr(92) + os.path.abspath(x)) if os.name == 'nt' else (lambda x: x)   # Windows long paths
    shutil.rmtree(lp(wx), ignore_errors=True)
    shutil.copytree(lp(xml), lp(wx))
    weird = {
        'Rule-UI-View': '<pyClassName>X-Work</pyClassName><pyRuleName>WeirdView</pyRuleName><pxViewMetadata>{"type":"View","config":{"template":"DefaultForm"},"children":[{"type":"Region","children":"not-a-list"},{"type":"TextInput","config":"not-a-dict"},5,null]}</pxViewMetadata>',
        'Rule-Obj-Report-Definition': '<pyClassName>X-Work</pyClassName><pyStreamName>WeirdReport</pyStreamName><pyContent><pyFields><pyAggregate><page index="1"><pyAggregateFunction>MEDIAN</pyAggregateFunction></page></pyAggregate><pyGroupBy><page index="1"><pyGroupByField><pyFieldName>@@pxNoSuchFn(.x)</pyFieldName></pyGroupByField></page></pyGroupBy></pyFields></pyContent><pyUI><pyChart><pyGraphType>Hologram</pyGraphType></pyChart></pyUI>',
        'Rule-UI-Insight': '<pyClassName>X-Work</pyClassName><pyLabel>WeirdInsight</pyLabel><pyContent>{"query":{"columns":[1,null,{"field":42}],"measures":"x","filters":[{"filter":7}]}}</pyContent>',
        'Rule-Obj-Corr': '<pyClassName>X-Work</pyClassName><pyStreamName>WeirdMail</pyStreamName><pyCorrType>Email</pyCorrType><pySourceStream>&lt;p&gt;unclosed &lt;b&gt;bold &lt;pega:when&gt;no test&lt;/p&gt; &lt;pega:forEach&gt;&lt;/pega:forEach&gt; &lt;/div&gt;&lt;pega:unknownTag x="1"/&gt;</pySourceStream>',
        'Rule-Portal': '<pyRuleName>WeirdPortal</pyRuleName><pyPrimaryNavPages><page index="1"><pyLabel/></page></pyPrimaryNavPages>',
        'Rule-Obj-Flow': '<pyClassName>X-Work</pyClassName><pyRuleName>WeirdFlow</pyRuleName><pyModelProcess><pyShapes><S1><pyFromMODefName>Assignment</pyFromMODefName></S1></pyShapes><pyConnectors><page index="1"><pyFrom>S1</pyFrom></page></pyConnectors></pyModelProcess>',
        'Data-Admin-Operator-AccessGroup': '<pyAccessGroup>Weird:Group</pyAccessGroup><pyUserPortals><page index="1"/></pyUserPortals>',
    }
    for i, (cls, body) in enumerate(weird.items()):
        d = os.path.join(wx, 'other', cls)
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, 'weird_%d.xml' % i), 'w', encoding='utf-8').write(
            '<?xml version="1.0" encoding="UTF-8"?>\n<pegaRule class="%s" instanceKey="%s WEIRD%d" ruleSet="" ruleSetVersion="">%s</pegaRule>\n' % (cls, cls.upper(), i, body))
    open(os.path.join(wx, 'other', 'Rule-UI-View', 'broken.xml'), 'w', encoding='utf-8').write('<pegaRule class="Rule-UI-View"><unclosed>')
    os.remove(os.path.join(wx, 'manifest.csv'))          # force directory walk so the new files are seen
    out = os.path.join(base, 'weird')
    p = subprocess.run([sys.executable, RUN, wx, out, '--camunda', 'both', '--scope', 'all'], capture_output=True, text=True, encoding='utf-8', errors='replace')
    errs = []
    for f in ('questionnaires', 'correspondence', 'reports', 'portals'):
        fp = os.path.join(out, f, 'issues.json')
        if os.path.isfile(fp):
            errs += [i for i in json.load(open(fp, encoding='utf-8'))['items'] if i['kind'] == 'rule-not-converted']
    check('weird rule shapes: every converter completes, problems reported per rule (exit 1)', p.returncode == 1 and all_features_ran(out),
          (p.stdout + p.stderr)[-1500:])
    check('weird rule shapes: reported as rule-not-converted (%d)' % len(errs), len(errs) >= 1, '')

    # not a RAP
    p = os.path.join(base, 'not_a_rap.zip')
    write_zip(p, {'readme.txt': b'hello', 'lib/some.jar': jar_bytes({'a.class': b'x'})})
    code, log, au = run(p, os.path.join(base, 'not_a_rap'))
    check('not a RAP: clean exit 1 with a message', code == 1 and 'no rules jar' in log, log[-400:])

    for name, ok, detail in results:
        print('%s  %s%s' % ('PASS' if ok else 'FAIL', name, '' if ok else '\n      ' + str(detail)[:1500]))
    bad = [r for r in results if not r[1]]
    print('\n%d robustness checks, %d passed, %d failed   (outputs: %s)' % (len(results), len(results) - len(bad), len(bad), base))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
