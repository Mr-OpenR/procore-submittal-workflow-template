#!/usr/bin/env python3
"""Maintain a Procore submittal workflow-template workbook .

Workbook layout expected (e.g. Submittal_Workflow_Templates.xlsx):
  * 'Index' sheet: header on row 4 (#, Template, Steps, Starts with, Sheet), data from row 5.
  * One sheet per template. Row 1 = title, row 2 = legend, row 3 = header
    (Step, Role, Name, Company, Mandatory?, Step rule, Days to Submit/Respond),
    rows 4+ = one row per member. Step, Role, Step rule and Days are written on
    the first member row of a step; A, B, F, G are merged across the step's rows.

Subcommands
  list      WB                              one line per template
  show      WB TEMPLATE                     every step and member
  lint      WB                              consistency checks (read-only)
  roster    WB                              unique people, company, where used
  replace   WB --old NAME [--company CO] --new NAME [--new-company CO]
            [--templates T ...] (--dry-run | --out OUT)
  export    WB TEMPLATE --json FILE         dump a template to editable JSON
  import    WB --json FILE --out OUT [--new --style-from TEMPLATE]
                                            rebuild a template from JSON (add/remove/reorder steps)
  clone     WB --from TEMPLATE --to NAME --out OUT

Write commands never modify the input file; they require --out.
"""
import argparse, json, re, sys, os
from copy import copy
import openpyxl

HEADER = ['Step', 'Role', 'Name', 'Company', 'Mandatory?', 'Step rule', 'Days to Submit/Respond']
MANDATORY_TXT = '✔ Mandatory'
OPTIONAL_TXT = 'Optional'
LEGEND_DEFAULT = '✔ Mandatory = must act   |   Optional = not required   |   No ✔ in a step = any ONE member can act'
INDEX_FIRST_ROW = 5
INVALID_SHEET_CHARS = set('[]:*?/\\')
ROLES = ('Submitter', 'Approver')


def norm(s):
    return re.sub(r'\s+', ' ', str(s or '').strip()).casefold()


def find_header(ws):
    for r in range(1, ws.max_row + 1):
        if [ws.cell(r, c).value for c in range(1, 8)] == HEADER:
            return r
    return None


def read_sheet(ws):
    hr = find_header(ws)
    if hr is None:
        return None
    steps, cur = [], None
    for r in range(hr + 1, ws.max_row + 1):
        step, role, name, company, mand, rule, days = [ws.cell(r, c).value for c in range(1, 8)]
        if all(v is None for v in (step, role, name, company, mand, rule, days)):
            continue
        if step is not None:
            cur = {'step': step, 'role': role, 'days': days, 'rule': rule, 'members': []}
            steps.append(cur)
        if name is not None and cur is not None:
            cur['members'].append({'name': name, 'company': company,
                                   'mandatory': str(mand or '').startswith('✔'), 'row': r})
    return steps


def spec_from_sheet(ws):
    steps = read_sheet(ws)
    return [{'role': s['role'], 'days': s['days'],
             'members': [{'name': m['name'], 'company': m['company'], 'mandatory': m['mandatory']}
                         for m in s['members']]} for s in steps]


def rule_for(members):
    n = len(members)
    m = sum(1 for x in members if x['mandatory'])
    if n == 1:
        return 'Member must act'
    if m == 0:
        return 'ANY ONE of the members acts'
    if m == n:
        return 'ALL members must act'
    return f'ALL ✔ ({m}) must act; unticked optional / FOR INFORMATION'


def index_rows(wb):
    ws = wb['Index']
    rows = []
    for r in range(INDEX_FIRST_ROW, ws.max_row + 1):
        if ws.cell(r, 5).value:
            rows.append(r)
    return rows


def update_index(wb, sheet, steps_count, starts_with):
    ws = wb['Index']
    for r in index_rows(wb):
        if ws.cell(r, 5).value == sheet:
            ws.cell(r, 3).value = steps_count
            if starts_with is not None:
                ws.cell(r, 4).value = starts_with
            return True
    return False


def add_index_row(wb, sheet, steps_count, starts_with):
    ws = wb['Index']
    rows = index_rows(wb)
    last = rows[-1]
    r = last + 1
    for c in range(1, 6):
        ws.cell(r, c)._style = copy(ws.cell(last, c)._style)
    ws.cell(r, 1).value = (ws.cell(last, 1).value or 0) + 1
    ws.cell(r, 2).value = sheet
    ws.cell(r, 3).value = steps_count
    ws.cell(r, 4).value = starts_with
    ws.cell(r, 5).value = sheet


def check_sheet_name(name, existing):
    if not name or len(name) > 31:
        raise SystemExit(f'Sheet name must be 1-31 characters: {name!r}')
    if any(ch in INVALID_SHEET_CHARS for ch in name):
        raise SystemExit(f'Sheet name has an invalid character (none of []:*?/\\): {name!r}')
    if any(norm(name) == norm(e) for e in existing):
        raise SystemExit(f'A sheet called {name!r} already exists (names are not case-sensitive)')


def validate_spec(steps):
    if not steps:
        raise SystemExit('Spec has no steps')
    if steps[0]['role'] != 'Submitter':
        raise SystemExit('Step 1 must have role "Submitter"')
    for i, s in enumerate(steps, 1):
        if s.get('role') not in ROLES:
            raise SystemExit(f'Step {i}: role must be one of {ROLES}')
        if not isinstance(s.get('days', 0), int) or s.get('days', 0) < 0:
            raise SystemExit(f'Step {i}: days must be a whole number >= 0')
        if not s.get('members'):
            raise SystemExit(f'Step {i}: no members')
        for m in s['members']:
            if not str(m.get('name', '')).strip():
                raise SystemExit(f'Step {i}: a member has no name')
            m.setdefault('company', '')
            m.setdefault('mandatory', False)


def rebuild(ws, title, steps):
    """Rewrite a template sheet from a spec, keeping the sheet's own styles.

    Layout is taken from the sheet: title on row 1, legend (a row starting with
    the tick symbol) above the header, header row found by its column names,
    members from the row below it.
    """
    hr = find_header(ws) or 4
    lr = next((r for r in range(2, hr) if str(ws.cell(r, 1).value or '').startswith('✔')), max(2, hr - 2))
    legend = ws.cell(lr, 1).value or LEGEND_DEFAULT
    style_rows = (1, lr, hr, hr + 1)
    styles = {(r, c): copy(ws.cell(r, c)._style) for r in style_rows for c in range(1, 8)}
    for rng in list(ws.merged_cells.ranges):
        ws.unmerge_cells(str(rng))
    total = hr + sum(len(s['members']) for s in steps)
    for r in range(1, max(ws.max_row, total) + 1):
        for c in range(1, 8):
            ws.cell(r, c).value = None
    ws.cell(1, 1).value = title
    ws.cell(1, 1)._style = styles[(1, 1)]
    ws.cell(lr, 1).value = legend
    ws.cell(lr, 1)._style = styles[(lr, 1)]
    for c, h in enumerate(HEADER, 1):
        ws.cell(hr, c).value = h
        ws.cell(hr, c)._style = copy(styles[(hr, c)])
    r = hr + 1
    for i, s in enumerate(steps, 1):
        members = s['members']
        rule = rule_for(members)
        start = r
        for j, m in enumerate(members):
            vals = [i if j == 0 else None,
                    s['role'] if j == 0 else None,
                    m['name'], m.get('company') or None,
                    MANDATORY_TXT if m.get('mandatory') else OPTIONAL_TXT,
                    rule if j == 0 else None,
                    s['days'] if j == 0 else None]
            for c, v in enumerate(vals, 1):
                ws.cell(r, c).value = v
                ws.cell(r, c)._style = copy(styles[(hr + 1, c)])
            r += 1
        if len(members) > 1:
            for c in (1, 2, 6, 7):
                ws.merge_cells(start_row=start, start_column=c, end_row=r - 1, end_column=c)


def starts_with_for(steps):
    first = steps[0]['members'][0]['name']
    return f'Submitter: {first}'


def save(wb, out, src):
    if os.path.abspath(out) == os.path.abspath(src):
        raise SystemExit('Refusing to overwrite the input workbook; choose a different --out')
    wb.save(out)
    print(f'Saved {out}')


# ---------- read-only commands ----------

def cmd_list(a):
    wb = openpyxl.load_workbook(a.workbook)
    idx = {wb['Index'].cell(r, 5).value: r for r in index_rows(wb)}
    print(f"{'#':>3}  {'Template':32s} {'Steps':>5}  Step 1 (Submitter)")
    for n, name in enumerate([s for s in wb.sheetnames if s != 'Index'], 1):
        steps = read_sheet(wb[name]) or []
        first = steps[0]['members'][0]['name'] if steps and steps[0]['members'] else '-'
        flag = '' if name in idx else '  [not in Index]'
        print(f'{n:>3}  {name:32s} {len(steps):>5}  {first}{flag}')


def cmd_show(a):
    wb = openpyxl.load_workbook(a.workbook)
    if a.template not in wb.sheetnames:
        raise SystemExit(f'No sheet named {a.template!r}')
    steps = read_sheet(wb[a.template])
    print(a.template)
    for s in steps:
        print(f"  Step {s['step']:>2}  {s['role']:<9} days={s['days']}  rule: {s['rule']}")
        for m in s['members']:
            tag = '✔' if m['mandatory'] else ' '
            print(f"      [{tag}] {m['name']}  ({m['company'] or ''})")


def cmd_lint(a):
    wb = openpyxl.load_workbook(a.workbook)
    idx = {}
    for r in index_rows(wb):
        idx[wb['Index'].cell(r, 5).value] = r
    problems, warnings = [], []
    sheets = [s for s in wb.sheetnames if s != 'Index']
    seen_lower = {}
    for name in sheets:
        if norm(name) in seen_lower:
            problems.append(f'{name}: duplicate sheet name (case-insensitive)')
        seen_lower[norm(name)] = name
        if len(name) > 31 or any(ch in INVALID_SHEET_CHARS for ch in name):
            problems.append(f'{name}: invalid sheet name')
        ws = wb[name]
        steps = read_sheet(ws)
        if steps is None:
            problems.append(f'{name}: header row not found')
            continue
        if not steps:
            problems.append(f'{name}: no steps')
            continue
        if name not in idx:
            problems.append(f'{name}: missing from Index')
        else:
            r = idx[name]
            if wb['Index'].cell(r, 3).value != len(steps):
                problems.append(f"{name}: Index says {wb['Index'].cell(r, 3).value} steps, sheet has {len(steps)}")
            sw = wb['Index'].cell(r, 4).value or ''
            if steps[0]['role'] == 'Submitter' and steps[0]['members'] and \
               norm(sw.replace('Submitter:', '')).split(',')[0].strip() != norm(steps[0]['members'][0]['name']):
                problems.append(f"{name}: Index 'Starts with' ({sw}) != step 1 submitter")
        if steps[0]['role'] != 'Submitter':
            warnings.append(f"{name}: step 1 role is '{steps[0]['role']}', not Submitter - confirm")
        for s in steps:
            mand = sum(1 for m in s['members'] if m['mandatory'])
            n = len(s['members'])
            mm = re.search(r'ALL ✔ \((\d+)\)', str(s['rule'] or ''))
            if mm and int(mm.group(1)) != mand:
                problems.append(f"{name} step {s['step']}: rule says {mm.group(1)} mandatory, sheet has {mand}")
            if s['rule'] == 'Member must act' and n > 1:
                problems.append(f"{name} step {s['step']}: 'Member must act' with {n} members")
            if s['rule'] and 'ANY ONE' in str(s['rule']) and mand:
                problems.append(f"{name} step {s['step']}: ANY ONE rule but {mand} mandatory")
            if s['days'] is None or not isinstance(s['days'], (int, float)):
                problems.append(f"{name} step {s['step']}: days missing or not a number")
        # same person in more than one step of one template
        where = {}
        for s in steps:
            for m in s['members']:
                where.setdefault(norm(m['name']), set()).add(s['step'])
        if a.show_repeats:
            for k, st in where.items():
                if len(st) > 1:
                    warnings.append(f"{name}: '{k}' appears in steps {sorted(st)}")
    # spelling / spacing across the workbook
    variants = {}
    for name in sheets:
        for s in read_sheet(wb[name]) or []:
            for m in s['members']:
                raw = m['name']
                if raw != re.sub(r'\s+', ' ', raw).strip():
                    problems.append(f"{name}: extra spaces in name {raw!r}")
                variants.setdefault(norm(raw), set()).add(raw)
    for k, raws in variants.items():
        if len(raws) > 1:
            warnings.append(f'same person, different spelling/case: {sorted(raws)}')
    print(f'{len(problems)} problem(s), {len(warnings)} warning(s)')
    for p in problems:
        print('  PROBLEM  ', p)
    for w in warnings:
        print('  WARNING  ', w)


def cmd_roster(a):
    wb = openpyxl.load_workbook(a.workbook)
    people = {}
    for name in wb.sheetnames:
        if name == 'Index':
            continue
        for s in read_sheet(wb[name]) or []:
            for m in s['members']:
                key = (norm(m['name']), norm(m['company']))
                rec = people.setdefault(key, {'name': m['name'], 'company': m['company'] or '', 'uses': set()})
                rec['uses'].add(name)
    for key in sorted(people, key=lambda k: (k[1], k[0])):
        rec = people[key]
        print(f"{rec['name']:32s} {rec['company']:30s} used in {len(rec['uses'])} template(s)")


# ---------- write commands ----------

def cmd_replace(a):
    wb = openpyxl.load_workbook(a.workbook)
    old = norm(a.old)
    oldco = norm(a.company) if a.company else None
    targets = a.templates or [s for s in wb.sheetnames if s != 'Index']
    for t in targets:
        if t not in wb.sheetnames:
            raise SystemExit(f'No sheet named {t!r}')
    changes, skipped = [], []
    for name in targets:
        ws = wb[name]
        for s in read_sheet(ws) or []:
            names_here = [norm(m['name']) for m in s['members']]
            for m in s['members']:
                if norm(m['name']) != old:
                    continue
                if oldco and norm(m['company']) != oldco:
                    continue
                if norm(a.new) in names_here and norm(a.new) != old:
                    skipped.append(f"{name} step {s['step']}: {a.new} already in this step")
                    continue
                changes.append((name, s['step'], s['role'], m['name'], m['company'] or '',
                                a.new, a.new_company or m['company'] or ''))
                if not a.dry_run:
                    ws.cell(m['row'], 3).value = a.new
                    if a.new_company:
                        ws.cell(m['row'], 4).value = a.new_company
                    if s['step'] == 1 and s['role'] == 'Submitter':
                        for r in index_rows(wb):
                            if wb['Index'].cell(r, 5).value == name and \
                               norm(str(wb['Index'].cell(r, 4).value or '')) == norm(f'Submitter: {m["name"]}'):
                                wb['Index'].cell(r, 4).value = f'Submitter: {a.new}'
    print(f"{'Template':30s} {'Step':>4} {'Role':9s} From -> To")
    for name, step, role, oname, oco, nname, nco in changes:
        print(f'{name:30s} {step:>4} {role:9s} {oname} ({oco}) -> {nname} ({nco})')
    for sk in skipped:
        print('SKIPPED:', sk)
    print(f'{len(changes)} change(s)')
    if a.dry_run:
        print('Dry run: nothing written.')
        return
    if not a.out:
        raise SystemExit('Pass --out to write, or --dry-run to preview')
    save(wb, a.out, a.workbook)


def cmd_export(a):
    wb = openpyxl.load_workbook(a.workbook)
    if a.template not in wb.sheetnames:
        raise SystemExit(f'No sheet named {a.template!r}')
    spec = {'template': a.template, 'steps': spec_from_sheet(wb[a.template])}
    with open(a.json, 'w', encoding='utf-8') as fh:
        json.dump(spec, fh, ensure_ascii=False, indent=2)
    print(f'Wrote {a.json} ({len(spec["steps"])} steps). Edit it, then run import.')


def cmd_import(a):
    wb = openpyxl.load_workbook(a.workbook)
    with open(a.json, encoding='utf-8') as fh:
        spec = json.load(fh)
    name = spec['template']
    steps = spec['steps']
    validate_spec(steps)
    if name in wb.sheetnames:
        ws = wb[name]
        if a.new:
            raise SystemExit(f'{name!r} already exists; drop --new to update it')
        rebuild(ws, name, steps)
        update_index(wb, name, len(steps), starts_with_for(steps))
    else:
        if not a.new:
            raise SystemExit(f'{name!r} does not exist; add --new to create it')
        check_sheet_name(name, wb.sheetnames)
        src_name = a.style_from or wb.sheetnames[1]
        if src_name not in wb.sheetnames:
            raise SystemExit(f'No style source sheet named {src_name!r}')
        ws = wb.copy_worksheet(wb[src_name])
        ws.title = name
        rebuild(ws, name, steps)
        add_index_row(wb, name, len(steps), starts_with_for(steps))
    save(wb, a.out, a.workbook)


def cmd_clone(a):
    wb = openpyxl.load_workbook(a.workbook)
    if a.from_ not in wb.sheetnames:
        raise SystemExit(f'No sheet named {a.from_!r}')
    steps = spec_from_sheet(wb[a.from_])
    check_sheet_name(a.to, wb.sheetnames)
    ws = wb.copy_worksheet(wb[a.from_])
    ws.title = a.to
    rebuild(ws, a.to, steps)
    add_index_row(wb, a.to, len(steps), starts_with_for(steps))
    print(f'Cloned {a.from_!r} -> {a.to!r} ({len(steps)} steps). Edit with export/import.')
    save(wb, a.out, a.workbook)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('list'); s.add_argument('workbook'); s.set_defaults(fn=cmd_list)
    s = sub.add_parser('show'); s.add_argument('workbook'); s.add_argument('template'); s.set_defaults(fn=cmd_show)
    s = sub.add_parser('lint'); s.add_argument('workbook')
    s.add_argument('--show-repeats', action='store_true', help='also list people who appear in more than one step')
    s.set_defaults(fn=cmd_lint)
    s = sub.add_parser('roster'); s.add_argument('workbook'); s.set_defaults(fn=cmd_roster)
    s = sub.add_parser('replace'); s.add_argument('workbook')
    s.add_argument('--old', required=True); s.add_argument('--company')
    s.add_argument('--new', required=True); s.add_argument('--new-company')
    s.add_argument('--templates', nargs='+')
    s.add_argument('--dry-run', action='store_true'); s.add_argument('--out')
    s.set_defaults(fn=cmd_replace)
    s = sub.add_parser('export'); s.add_argument('workbook'); s.add_argument('template')
    s.add_argument('--json', required=True); s.set_defaults(fn=cmd_export)
    s = sub.add_parser('import'); s.add_argument('workbook'); s.add_argument('--json', required=True)
    s.add_argument('--out', required=True); s.add_argument('--new', action='store_true')
    s.add_argument('--style-from'); s.set_defaults(fn=cmd_import)
    s = sub.add_parser('clone'); s.add_argument('workbook'); s.add_argument('--from', dest='from_', required=True)
    s.add_argument('--to', required=True); s.add_argument('--out', required=True); s.set_defaults(fn=cmd_clone)
    a = p.parse_args()
    a.fn(a)


if __name__ == '__main__':
    main()
