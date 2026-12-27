# PMW · Manpower & Workflow Management

A local Windows application for reviewing staff changes and visualizing multi-company approval workflows. PMW records manual implementation decisions. It has no connection to Procore or any cloud service.

## Run

Use Python 3.12 or 3.13 with SQLite. No pip dependencies are needed.

    python server.py

Open http://127.0.0.1:18764 on the same machine. On Windows you can also run **Start-PMW.cmd** with the Python launcher installed. Keep the console open. Press Ctrl+C to stop.

To build a portable Windows x64 package, run the following from this directory in PowerShell.

    .\build-windows.ps1

The script downloads the official embeddable Python runtime, checks its SHA-256 digest and bundles only the named application files. Extract the ZIP in dist to a writable folder and double-click **Start-PMW.cmd**. The runtime includes its own license notices.

## First run

1. Create an administrator with a password of at least 12 characters. Enter your own project code and company. The database starts empty.
2. Open **Administration**. Create distinct document controller (DC), quality reviewer (QC) and project manager (PM) accounts for each requesting company. Use the same company label for each team.
3. Use **Manpower** to propose employee records. Sign out between reviews. The QC reviewer checks each proposal and the PM attaches the signed company PDF (up to 8 MB).
4. As administrator, authorize the change, apply it manually in the external system, then enter the implementation reference to close it. Each closure increments the local company revision.
5. Create a workflow using approved employees. **Visual** displays the sequence and **People by company** groups participants across steps. Every marked participant must act. If none are marked, any one participant can respond.

## Data handling

Use only on a trusted single workstation. Each instance has its own SQLite file under Data. Local administrators and people with folder access can read or change these records. Role checks are application controls. Password confirmations are local acknowledgments. Verify signed PDFs independently. Do not expose the HTTP port to a network.

Back up from Administration. To restore, stop the app, preserve the old folder, then copy a backup into Data/PMW.sqlite. Protect backups like the live database. Never commit runtime data or project exports. The source distribution contains no accounts, records, attachments or sample projects.

## Tests

    python test_clean.py

Tests run in temporary directories. Released under the MIT license. See LICENSE.txt.
