# Golden set, saved evidence and isolated reference evaluator

This directory is part of the submitted source. The website's **Golden Set &
Report** tab displays previously generated results and case definitions. It makes
only GET requests. It does not import this reference evaluator or submit trials.

## Presentation

Run the usual app with `sh scripts/run_local.sh`. Open **Golden Set & Report**.
Show the summary, inspect a reference case, and open the saved report. Its native
expandable sections work without JavaScript or an external service. The embedded
report loads only when explicitly shown; Operations does not load the report data.

The original **Evaluation** tab still contains the existing detector, retrieval and
workflow measurements. Its denominators remain separate from this golden suite.

| Mode | Selected results | Passed | Failed checks | Unresolved errors |
|---|---:|---:|---:|---:|
| Rules | 385 | 337 | 48 | 0 |
| RAG | 385 | 263 | 122 | 0 |
| Deep Agents | 385 | 127 | 258 | 0 |

There are **385 unique cases**, not 1,155 independent spacecraft failures. The
first pass had 434 execution errors, which were retried with another model. There
are 1,589 total attempts, 727 selected passes and 428 selected failed checks. This
is a mixed-model latest-attempt resolution, not a fresh same-model benchmark.

## Included files

- `saved/report.html`: byte-identical compact submission overview from the reviewed
  contribution. It is standalone, with inline styles and no scripts or external assets.
- `saved/evidence.json.gz`: losslessly compressed original resolution JSON. It
  preserves original reports, retries, references, selected results and provenance.
  Decompress it with standard gzip tools for the complete recorded evidence.
- `saved/summary.json`: small display projection and SHA-256 identities for the
  HTML, compressed/original evidence and canonical manifest.
- `SOURCE.json`: upstream commit IDs, original/copied source hashes and the
  isolated runtime's path adaptations.
- `reference/astraguard/eps_golden.py`: reference contracts, input checks and scorer.
- `reference/astraguard/eps_golden_evaluation.py`: isolated trials, authorization,
  fingerprinting, journaling, resumption and failure accounting.
- `reference/astraguard/golden_suite.py`: three-mode suite orchestration.
- `reference/scripts/build_eps_golden.py`: canonical manifest/stage rebuild.
- `reference/scripts/retry_eps_errors.py`: lineage-preserving error-only retries.
- `../benchmarks/eps_golden_*_v2.json` and checksums: complete reference definitions,
  stage manifests and selection/exclusion audit.

The reference package preserves the colleague's v3 investigator, strict structured
output and provider handling from contribution `0ca5ed1`, merged at `87bc1bf`.
Only resource/output/source-fingerprint paths are adapted, as listed in SOURCE.json.
The live application uses its own v2.1 investigator and source-validation policy,
with named acknowledgement for non-executable reports. Its detector, retrieval
configuration and simulated action/approval restrictions remain separate from this
v3 reference package. The two entry
points use separate Python processes; the web app never changes its import path.

## Offline saved-result verification

From the repository root, with the existing environment:

```sh
.venv/bin/python evaluation/verify_saved.py
```

This verifies file hashes and rescoring consistency for all 1,155 saved selected
results, plus coverage and attempt accounting. It does **not** run an investigator,
train a detector, generate telemetry, call an API, or approve the reference labels.
Recorded result: 385 cases, 1,155 rescored results, 1,589 attempts, zero paid calls.

## Separate future execution

The reference runner requires the same installed project dependencies and data.
Worker execution requires Linux (`fcntl` and `/proc`); report display and saved
verification work on the Mac. No benchmark was rerun for this integration.

```sh
# Inspect commands without executing a benchmark.
.venv/bin/python evaluation/run.py --help
.venv/bin/python evaluation/run.py suite --help

# Rebuild canonical stage files; this does not create new labels or run models.
.venv/bin/python evaluation/run.py build

# Linux only: a new offline Rules experiment, explicitly separate from saved results.
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python evaluation/run.py suite --mode rules

# Linux only: intentionally authorize paid chat/embedding work.
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python evaluation/run.py suite --paid
```

New outputs go to ignored `evaluation/runs/` and isolated
`data/runtime/golden_reference/`. They cannot overwrite the frozen `saved/` files
or the live incident database. Root telemetry, models, corpus and manifests are
shared inputs. Use `evaluation/run.py`, not a manual PYTHONPATH change in the
running app. Reference-only `EPS_CHAT_*` environment overrides are supported by
the reference config, with fallback to the root `.env` OpenAI settings; the live
app continues to use its existing configuration.

## Limits to explain

- Human review of reference labels is pending. The 115 expected-unknown cases
  were excluded; the suite does not establish full ambiguous/missing-data coverage.
- The saved profile is strict lexical retrieval, while the live demo defaults to
  semantic retrieval. Models were gateway `azure::gpt-5.4-nano` and mini retries,
  rather than the live application's default OpenAI model.
- The investigator prompt version differs between the reference experiment and
  live demo. Do not claim these are fresh scores of the unchanged live configuration.
- All saved rows rescore consistently, but some label conventions need human
  review. For example, 38 Rules extended-darkness failures concern whether an
  advisory plan should include `illumination` as its affected channel.
- On this macOS ARM64 environment, 37 overheating prefixes fail exact input-hash
  reproduction, despite matching source artifacts. New execution is Linux-only;
  numerical/input portability remains unresolved. Saved evidence was preserved,
  not relabelled or regenerated to hide this limitation.
- Programmatic citation membership and policy acceptance do not establish expert
  evidence faithfulness, physical repair or flight-command effectiveness.

The 69 main Python tests and 18 JavaScript behavior tests passed after integration.
Interactive visual browser verification was unavailable; the user should try the
tab, embedded report and download links before presentation.
