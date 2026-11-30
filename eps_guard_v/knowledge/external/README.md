# External documents

Put documents you want the advisor to cite here: sensor datasheets (LMP8640, ACS722,
Eneloop), mission procedures, NASA / ESA small-satellite power handbooks, papers. Supported
formats: `.md`, `.txt`, `.pdf` (text is extracted with pypdf). Check each document's licence
before adding it, then re-run:

    .venv/bin/eps-guard kb

To tag a Markdown section with the fault types it covers, add a comment under its heading:

    ## Section title
    <!-- faults: panel_open_circuit, panel_degradation -->

This README itself is not indexed.
