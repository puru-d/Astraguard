# Sources and contribution credit

The `eps_guard_v` directory was supplied by a teammate. Its EPS detector architecture, preprocessing, quality checks, feature engineering, fault catalogue, injection scenarios and original evaluation artifacts are credited to that contribution. Original reports remain in place. The integration changes add optional past-only features without changing the default behavior of its original batch implementation.

The golden references, reference evaluator, provider handling and recorded evaluation reports were contributed in `0ca5ed1` and merged upstream at `87bc1bf`. They are credited to that teammate and preserved in the isolated `evaluation/reference/` package and frozen `evaluation/saved/` artifacts. `evaluation/SOURCE.json` records upstream/source hashes and path-only integration adaptations. The read-only presentation tab, compressed evidence packaging and offline verification entry point integrate that contribution without replacing the live investigator.

The four raw workbooks originate from the public Kyutech BIRDS EPS dataset (BIRDS-3 and BIRDS-4), described in Data in Brief 45 (2022), article 108697, DOI 10.1016/j.dib.2022.108697. Consult https://github.com/BIRDSOpenSource/EPS_dataset for the upstream data and its distribution terms. This project does not claim ownership of those recordings.

NASA PDFs in `knowledge/eps/references` are cached from official public NASA URLs. Each file's source and checksum are recorded in `knowledge/eps/documents.json`. NASA's small-spacecraft report is a technology survey; NASA-HDBK-1002 is an unapproved draft. Neither source authorizes BIRDS flight commands. Team-authored operating rules and action effects are clearly identified as assumptions of this experiment.

Python dependencies retain their respective upstream licenses. A dependency lock records the tested environment; it is not a license grant or a statement of flight qualification.
