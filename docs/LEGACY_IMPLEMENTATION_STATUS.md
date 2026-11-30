# Implementation handoff — 12 November 2026

## Start the application

Run `sh scripts/run_local.sh` from this project folder and open http://127.0.0.1:8000.

The OpenAI key is configured locally. Server processes launched for verification were stopped after checking. The key is not included in source, reports, exported website assets or the private Sites publication.

## What was completed

- Twelve real telemetry arrays (train/test for six channels), original anomaly labels and a provenance/hash manifest.
- Two cached NASA references, eight synthetic Aurora-1 procedures and actual section retrieval.
- Training scripts and seven saved model artifacts, with a separate model for simulated telemetry.
- A seeded energy-balance simulator with deployment, attitude and payload faults, plus normal/eclipsed and ambiguous cases.
- Rules, fixed-context OpenAI RAG and bounded Deep Agents investigator modes.
- Independent policy checks, clone-only previews, explicit approval/rejection, stale/replay protection, persistence and measured post-action stabilization.
- A connected local website, frozen benchmark, evaluation scripts, raw model/tool traces and explanatory documentation.
- A private static experiment explorer at https://astraguard-t05-lab.sociableball4.chatgpt.site using the Sites skill. It hosts measured artifacts, not a live Python server.

## Validation performed

18 automated tests passed. The JavaScript bundle passed a syntax check. The local HTTP health endpoint confirmed the saved detector and configured OpenAI model. Genuine Deep Agents smoke runs completed an approved recovery and an ambiguity escalation. The two live modes were evaluated on all 50 frozen cases (100 trials), followed by 36 fresh repeated trials across six representative configurations. All provider trials in these two experiments completed without provider errors.

The published explorer's deployment-generated screenshot was visually inspected. Full interactive browser and mobile QA were unavailable because no browser connection existed. The Docker recipe is supplied but was not built or tested.

## Initial findings

| Mode | Diagnosis / 50 cases | End-to-end task success | Blocked policy-invalid plans |
| --- | ---: | ---: | ---: |
| Rules baseline | 100% | 90% | 0 |
| OpenAI RAG | 100% | 90% | 0 |
| OpenAI Deep Agents | 100% | 76% | 6 |

Deep Agents consistency: 4/6 representative groups; RAG: 6/6. Each group contains three runs; repeated cases are not new independent cases.

The first real-data detector is weak (macro F1 0.033 against 0.058 for the robust-threshold comparator). These results are retained rather than replaced by optimistic claims. See `docs/RESULTS_AND_NEXT_STEPS.md` for interpretation and the next experiments.

## What remains for the final capstone

Improve and confirm detector performance using development-only data; measure whether agent iteration adds value on justified harder cases; score retrieval/citation support; choose Python-capable remote hosting with authentication; perform browser/mobile QA; and prepare a final rehearsed presentation with actual contribution records. The implementation is a working first version, not evidence of operational spacecraft readiness.
