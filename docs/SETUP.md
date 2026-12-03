# Setup and troubleshooting

## Fresh checkout

Use Python 3.13. The repository includes the current EPS model, processed BIRDS data, source workbooks, NASA PDFs and semantic index. A first launch does not require retraining or downloading the corpus. Git LFS is only needed if large recordings or archives are added later; the current application files do not require it.

```bash
git clone https://github.com/puru-d/Astraguard.git
cd Astraguard
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock.txt
.venv/bin/python -m pip install --no-build-isolation --no-deps -e .
cp .env.example .env
sh scripts/run_local.sh
```

Open http://127.0.0.1:8000. The shell script runs from the repository root. The root project installs `eps_guard` directly from `eps_guard_v/src/eps_guard`; the contributor's copied virtual environment is ignored and should not be used.

On Windows, create the environment with `py -3.13 -m venv .venv`, replace `.venv/bin/python` with `.venv\Scripts\python.exe`, create `.env` from the example, and launch with:

```powershell
.venv\Scripts\python.exe -m uvicorn astraguard.api:app --host 127.0.0.1 --port 8000
```

Windows commands have not been verified in this macOS workspace. Node is only needed for the optional replay-control tests; the website itself has no Node build step.

## Existing checkout

Pull updates when your local work is committed or otherwise preserved. Keep the existing `.env`; compare it with `.env.example` and add new fields. After dependencies change, reinstall the lock file and the editable project. Stop the old server with Ctrl+C, restart, and refresh the browser. Environment changes do not update an already-running Python process.

Do not run `cp .env.example .env` over a configured environment. Do not use Git reset or discard teammates' changes to resolve a pull conflict without reviewing them.

## Service configuration

The primary configuration loader reads `.env` in the repository root. Existing shell environment variables take precedence.

```dotenv
OPENAI_API_KEY=your_private_openai_key
OPENAI_MODEL=gpt-4.1-mini
EPS_RETRIEVAL_MODE=
```

A blank retrieval override uses `knowledge/eps/retrieval_config.json`, currently `semantic`. `lexical` selects the preserved BM25 + TF-IDF baseline. `hybrid` selects BM25 + embeddings. The Knowledge library's selector changes only that manual search, not the global investigation setting.

The semantic index is included, but a previously unseen query must be embedded using OpenAI. Identical model/dimension/query requests reuse an ignored local cache. Without a key or usable embedding service, production retrieval clearly reports `lexical_fallback`. Deterministic investigation can operate with this fallback; OpenAI RAG and Deep Agents require the OpenAI key.

LangSmith is optional; follow [LANGSMITH.md](LANGSMITH.md). Set tracing false for no exports. Tests force tracing off by default even when the personal environment enables it. Never paste keys into chat, source, reports or browser configuration.

## Verify the runtime

- `/api/health` reports detector/corpus availability, retrieval method/index status and LangSmith configuration booleans. It never returns a key.
- Start the default dead-panel replay and investigate with deterministic mode.
- Check that automatic playback pauses before investigation and during operator approval.
- In Knowledge library, search the same text with each method and inspect source/chunk IDs.
- For OpenAI or LangSmith verification, run a new investigation after restarting. Prior stored traces cannot establish that a new configuration is connected.

## Common failures

| Symptom | What to check |
|---|---|
| `No module named eps_guard` | Install the root editable package after the requirements: `python -m pip install --no-build-isolation --no-deps -e .`, using the project environment |
| Python syntax/dependency errors | Confirm `.venv/bin/python --version`; the verified environment is Python 3.13, not macOS's older default interpreter |
| Model version or checksum mismatch | Install the pinned requirements, or deliberately rebuild using `python -m scripts.prepare_eps`; do not edit the checksum to accept an unrelated model |
| Index stale or unavailable | Confirm corpus/vector files are present; rebuild with `python -m scripts.build_embeddings` after intentional corpus changes |
| Embedding fallback | Inspect returned method/reason; check OpenAI key/network/model access. Repeated known queries may work from cache while new queries need the provider |
| Strict retrieval benchmark fails after corpus edits | The benchmark binds the original corpus fingerprint. Version the new corpus/benchmark instead of changing frozen labels to fit the result |
| Run reaches end of recording | Start a fresh replay; available captures have finite duration |
| Fault cannot fit a recording | Choose a recording with enough sunlit/eclipse coverage for the selected injection |
| Replay pauses after an error | Read the error; resume only after resolving it. Requests are serialized and do not silently catch up |
| Approve unavailable | Inspect plan status and independent policy verdict. Real recordings are advisory-only; invalid/escalated plans cannot execute |
| Stale plan/state | New telemetry or a replacement investigation invalidated the old plan; investigate the current state again |
| Port 8000 in use | Stop the earlier server you started, or use an alternate port; do not terminate unrelated processes |
| LangSmith key works in a fresh script but website is not tracing | Restart the server so it reloads `.env`; check its own `/api/health` response |

Runtime state is stored in `data/runtime/eps_incidents.sqlite`; earlier Aurora state uses a different database. These are excluded from Git. The API currently provides no delete-incident endpoint.

## Optional container

```bash
docker build -t astraguard-eps .
docker run --rm --env-file .env -p 127.0.0.1:8000:8000 astraguard-eps
```

The Dockerfile includes required data and artifacts and excludes local secrets, caches and copied Git metadata. The image build has not been verified in this workspace because the Docker daemon was unavailable. Without a mounted runtime volume, container incident history and query caches are ephemeral. Runtime model compatibility still follows the pinned scikit-learn version.

## Legacy application

To inspect the preserved Aurora application independently:

```bash
.venv/bin/python -m uvicorn astraguard.legacy_api:app --host 127.0.0.1 --port 8001
```

Its detector, procedures, UI and evaluations describe a different experiment. `scripts.train_models`, `scripts.evaluate`, `scripts.compare_live` and `scripts.export_explorer` remain legacy utilities. The EPS paths are `prepare_eps`, `evaluate_eps` and `evaluate_retrieval`.
