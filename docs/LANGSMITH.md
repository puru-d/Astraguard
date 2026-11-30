# LangSmith observability

Tracing is optional and off by default. The LangSmith SDK is already in the tested dependency lock. The application remains local; LangSmith receives observation traces when explicitly enabled. No additional OpenAI key is needed beyond the existing one.

## Configure

1. Sign in to https://smith.langchain.com. In the agent menu, choose **Connect an existing agent**, name it **AstraGuard EPS**, and set its Agent ID to `astraguard-eps`. Use its `local` environment. If a team agent already exists, reuse its actual Agent ID (the example below uses `astraguard-eps`) instead of creating a duplicate. This registers a tracing destination; it does not deploy or replace our application.
2. In **Settings → API Keys**, create a tracing key for that workspace, or a suitable personal/service key. Copy the key directly into the project's local `.env`.
3. Add these fields to `.env` without replacing the existing OpenAI settings:

```dotenv
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your_private_langsmith_key
LANGSMITH_AGENT_ID=astraguard-eps
LANGSMITH_AGENT_ENVIRONMENT=local
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
```

The endpoint above is the US default. For another region, copy the API endpoint from your LangSmith setup. Set `LANGSMITH_WORKSPACE_ID` when your key is organization-scoped or spans multiple workspaces. Use the selected workspace's ID.

For an existing project-based tracing setup, set `LANGSMITH_PROJECT` instead of `LANGSMITH_AGENT_ID` / `LANGSMITH_AGENT_ENVIRONMENT`. Do not combine the two destination configurations. The SDK supports the existing project-based destination, while the current recommended setup uses an agent and environment.

Restart the Python server after changing `.env`:

```bash
sh scripts/run_local.sh
```

Start a recording and click **Investigate incident**. Deterministic mode can verify custom tracing without an OpenAI call. OpenAI RAG and Deep Agents additionally record their LangChain model/agent calls. Find **AstraGuard EPS investigation** in the destination's traces and expand its children. The returned investigation JSON also includes `langsmith_trace_id` when a local tracing span was created.

`GET /api/health` includes a `langsmith` block with configuration status and destination, but no key value. This confirms local configuration, not successful cloud ingestion. Actual delivery and credentials must be verified by seeing a new trace in LangSmith. A tracing-only key cannot read stored traces through the API; view them in your signed-in browser.

## Trace contents

Each parent investigation has its mode, pipeline/prompt version, configured retrieval method, observed current telemetry and detector summary. Query-embedding spans record cache status/dimensions and token usage for uncached requests; retrieved chunks identify the actual method and embedding model. Custom child spans record telemetry/trend tools, search queries, retrieved chunks, response previews and final independent plan validation. LangChain records the actual OpenAI invocations under the parent. The final output includes the plan, citations, policy result, token usage and local tool trace. Rules mode contains no LLM spans.

Tracing does not send the replay object, injected scenario configuration, seed, hidden ground truth or clean counterfactual recording. These objects are deliberately excluded by explicit input construction. It does send the observed readings, prompts, retrieved text and model responses that are useful for debugging. Do not place credentials in prompts or documents.

Automatic graph playback/detector refreshes are not independently traced by this integration. An investigation creates the parent trace; operator approval and recovery remain in the application's SQLite audit log rather than being presented as part of the model's work.

## Disable and troubleshooting

Set `LANGSMITH_TRACING=false` and restart to disable tracing. Missing keys and conflicting agent/project settings disable our spans and are reported by the health endpoint. Logging setup/output failures are handled separately from the investigation result; cloud export errors can appear in the server's SDK logs. A local trace ID does not prove upload succeeded. An explicit outer `tracing_context(enabled=False)` also suppresses our nested custom spans, which keeps offline benchmark runs out of the application trace stream.

If no trace appears, check the tracing flag, destination spelling, selected environment, regional API endpoint and workspace scope. Keep keys out of chat and version control. `.env` is already ignored.

Sources: [LangChain tracing](https://docs.langchain.com/langsmith/trace-with-langchain), [create an external agent](https://docs.langchain.com/langsmith/create-an-agent), [API key setup](https://docs.langchain.com/langsmith/create-account-api-key), and [input/output controls](https://docs.langchain.com/langsmith/mask-inputs-outputs).

## Recorded verification

`reports/langsmith_verification.json` records cloud-read verification of a deterministic investigation and an OpenAI RAG investigation using the locally configured destination. No key value is included. The current semantic integration smoke also records its trace IDs in `reports/retrieval_integration_v3.json`. Agent IDs, workspace/project IDs and trace URLs in those reports are identifiers rather than access credentials; access remains subject to the workspace permissions.
