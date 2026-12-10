---
name: procore-submittal-workflow-templates
description: Create, edit, audit and replace people in Procore submittal workflow templates using a workflow workbook as the source of truth. Use for any Procore submittal template task, or when swapping a person or name across templates.
---

# Procore submittal workflow templates

The workbook (`Submittal_Workflow_Templates.xlsx`, or a newer copy of it) is the source of truth. Procore is where the templates are applied, so every change made in the workbook must also be made in Procore. The PDF is a Procore screenshot of the templates at one point in time. It can drift from the workbook, so check it when you need to know what is live.

## Workbook layout

- **Index** sheet: header on row 4 (`#, Template, Steps, Starts with, Sheet`), data from row 5. Keep it in sync with the template sheets.
- **One sheet per template**, named exactly as in Procore. Row 1 is the title, row 2 is the legend, row 3 is blank, row 4 is the header (`Step, Role, Name, Company, Mandatory?, Step rule, Days to Submit/Respond`). Members start on row 5, one row per person.
- Step number, Role, Step rule and Days sit on the first row of each step. Columns A, B, F and G are merged across that step's rows.
- Never edit the merged cells by hand. Use the script, which rebuilds them correctly.

## Rules the workbook encodes

- Step 1 is normally the **Submitter** (`Starts with` on the Index). Every other step is an **Approver**.
- **Mandatory (✔)** means the person must act. **Optional** means not required, or for information only.
- Step rule, derived from the ✔ count:
  - One member: `Member must act`.
  - No ✔ in a multi-member step: `ANY ONE of the members acts`. Any one person moves the workflow on.
  - Every member ✔: `ALL members must act`.
  - Some ✔: `ALL ✔ (n) must act; unticked optional / FOR INFORMATION`.
- `Days to Submit/Respond` is a whole number of days (0 is allowed).
- In the Procore screenshots, the tick on a person chip corresponds to Mandatory in the workbook. Confirm that in your own Procore instance before relying on it.
- Template names follow a pattern: a phase digit (0–6), a discipline code (CPR, DRG, GEN, MAT, MIR, PQ, RPT, WIR), and a suffix (CI, ST, AR, EL, ME, or none). Some end in a parenthesised suffix such as `_(SUFFIX)`. Do not rename templates unless asked. Sheet names are limited to 31 characters and cannot contain `[ ] : * ? / \`.
- The `OLD RECORD ENTERY` sheet is a legacy record. Leave it alone unless asked.

## Script

`scripts/procore_workflow.py` needs `python3` and `openpyxl`. Run it from any folder.

| Task | Command |
|---|---|
| List templates | `python3 procore_workflow.py list WB.xlsx` |
| Show one template | `python3 procore_workflow.py show WB.xlsx "1_CPR CI"` |
| Audit the workbook | `python3 procore_workflow.py lint WB.xlsx` (add `--show-repeats` to list people who appear in more than one step) |
| People across templates | `python3 procore_workflow.py roster WB.xlsx` |
| Replace a person | `python3 procore_workflow.py replace WB.xlsx --old "NAME" [--company CO] --new "NAME2" [--new-company CO2] [--templates "T1" "T2"] --dry-run`, then rerun with `--out NEW.xlsx` |
| Export a template to JSON | `python3 procore_workflow.py export WB.xlsx "T" --json t.json` |
| Import JSON into a template | `python3 procore_workflow.py import WB.xlsx --json t.json --out NEW.xlsx` |
| Create a template from JSON | add `--new --style-from "1_CPR CI"` |
| Clone a template | `python3 procore_workflow.py clone WB.xlsx --from "T" --to "NEW NAME" --out NEW.xlsx` |

Rules for the script:
- It never overwrites the input. Write commands require `--out`, and it refuses to write to the input path.
- Run `replace --dry-run` first and read the table. Then apply it.
- After any write, run `lint` on the output.
- Save output as a new file and keep the original. The uploaded workbook is the reference copy.

## Workflows

### 1. Replace a person or name
1. Run `roster` to confirm the exact name and company spelling. Spelling and capitalisation vary across the workbook, and matching is case-insensitive.
2. Run `replace --dry-run`, with `--company` if the name is shared, and with `--templates` to limit the scope.
3. Check the table. The script skips a template or step where the new person is already present.
4. Apply with `--out`, then run `lint`.
5. In Procore, open each changed template on the Workflow Templates page (the one in the PDF screenshots). Edit the step, remove the old chip, add the new person from the `Select a Person` field, and keep the same ✔ state. Set the Role and Days again if they changed. Save.
6. If the person was the Submitter in step 1, the Index `Starts with` line is updated automatically.

### 2. Edit a template (add, remove or reorder steps; change days, role or ✔)
1. `export` the template to JSON.
2. Edit the JSON. Each step has `role`, `days` and `members` (`name`, `company`, `mandatory`). Steps are renumbered on import, so you can add, remove or reorder them freely. Step 1 must stay `Submitter`.
3. `import` to a new file, then `show` and `lint` the result.
4. Make the same changes in Procore. Use Add Step at the bottom of the template, the X on a step row or member chip to remove it, and the Role and Days fields.

### 3. Create a new template
1. Choose the closest existing template as the source, then `clone` it to the new name, or `import --new` from a hand-written JSON file.
2. Run `lint`, then `show` to check the steps.
3. In Procore, on the Workflow Templates page, use Create New Template. Use the same name as the workbook sheet and enter the steps in the same order.

### 4. Audit
Run `lint` after any change, and before the workbook goes back to the team. It reports problems (Index out of step with sheets, ✔ counts that don't match the rule text, invalid names or days) and warnings (step 1 not a Submitter, spelling variants). Warnings need a human decision; problems should be fixed.

## Known issues to raise before changing templates
- Some templates list the same person in two separate steps. The Procore screenshots may show one of them missing. Confirm which version is live before editing those templates.
- Some templates have step 1 as an Approver, not the Submitter. Confirm this is intended.
- Some templates list fewer steps in Procore than in the workbook. Treat the Procore version as live until the workbook is updated.

## What this skill can and cannot do

**Can do**
- Work on the workbook (the source of truth). It never overwrites the input. Write commands need `--out`, and each change is saved as a new file.
- List and show templates, audit with `lint`, list people with `roster`, and replace a person (dry run first).
- Edit a template through JSON (`export`, edit, `import`) or create and clone templates.
- Give the exact manual Procore steps for each change.
- Read the Procore PDF screenshot to show what was live when it was taken.

**Cannot do**
- Change Procore directly. Every Procore change is made by hand, unless the Chrome extension is used (see below).
- Know who is current, which spelling or company is correct, or what the discipline codes and phase numbers mean. Ask first.
- Confirm what is live beyond the PDF snapshot, unless the Chrome extension reads the Procore page.
- Diff two revisions without the earlier workbook.
- Read files that are not uploaded to the chat or in a connected folder.
- Rename templates, touch `OLD RECORD ENTERY`, or edit merged cells by hand, unless asked.

**Using this skill with the Chrome extension**
The script runs in the chat workspace, so the extension cannot run it or read the workbook. Use the two together:
1. Upload the workbook (and the PDF screenshot, if available) to the chat.
2. Open Chrome with the Claude extension, sign in to Procore, and open the Workflow Templates page.
3. Say what to change, for example "Using this skill, replace OLD NAME with NEW NAME in the TEMPLATE templates." The chat runs the dry run and lint, then gives a table to approve.
4. After approval, the chat produces a new workbook file and the extension applies the Procore edits one template at a time.
5. The extension stops before every Save and lists what changed. Approve each save.
6. The extension reads the Procore pages again and compares them with the new workbook. Mismatches go back for a decision.

The skill's rule is that Procore changes are made by hand. Using the extension to make them is a departure, so confirm before starting. Confirm also how your Procore instance applies template edits to submittals already in review.

## Limits
- This skill cannot change Procore directly. Every change in Procore is made by hand, using the steps above.
- It does not know the meaning of the discipline codes or the phase numbers. Ask before reinterpreting them.
- Changing a template in Procore may not change submittals already in review. Confirm how your Procore instance applies template edits before relying on it.