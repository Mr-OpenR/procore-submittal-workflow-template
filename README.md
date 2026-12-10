# procore-submittal-workflow-template

A Claude skill and command-line tool for maintaining Procore submittal workflow templates from a workbook.

- `SKILL.md` describes the workflow, the workbook layout and the rules the tool enforces.
- `scripts/procore_workflow.py` lists, shows, audits (`lint`), rosters, replaces people in, imports and exports templates. It needs `python3` and `openpyxl`.

The workbook is the source of truth. Procore changes are made by hand, using the steps in `SKILL.md`. The script never overwrites its input; write commands require `--out`.

## Quick start

    pip install openpyxl
    python3 scripts/procore_workflow.py list Submittal_Workflow_Templates.xlsx
    python3 scripts/procore_workflow.py lint Submittal_Workflow_Templates.xlsx

## License

MIT. See `LICENSE`.

## Credits

Thanks and credit to M Rehan Saghir for the project work this tool was built around.
