# Fixed-input presentation timing guide

Use seed **42**, start at **T+30:00**, and select the recording shown in each row. Times are recorded minutes:seconds, not wall-clock waiting times. Alerts already present at startup are listed as T+30:00.

| Experiment | Recording | First UI alert at 1× | First intended-fault label | First UI alert at 20× |
|---|---|---|---|---|
| Dead solar panel | TSURU_2021-04-20 | T+30:00 | T+30:00 | T+30:00 |
| Degraded solar panel | TSURU_2021-04-20 | T+30:00 | T+30:00 | T+30:00 |
| Frozen measurement | TSURU_2021-04-20 | T+81:00 | T+81:00 | T+83:20 |
| Panel overheating | TSURU_2021-04-20 | T+30:00 | T+30:00 | T+30:00 |
| Battery current spikes | TSURU_2021-04-20 | T+31:40 | T+31:40 | T+33:20 |
| Battery not charging | TSURU_2021-04-20 | T+30:00 | T+30:00 | T+30:00 |
| Battery undervoltage | TSURU_2021-04-20 | T+43:40 | T+43:40 | T+46:40 |
| Subtle battery temperature drift | TSURU_2021-04-20 | T+30:00 | T+30:00 | T+30:00 |
| Subtle current sensor gain error | TSURU_2021-04-20 | T+30:30 | T+30:30 | T+33:20 |
| Extended darkness | TSURU_2021-04-20 | T+66:40 | T+66:40 | T+66:40 |
| Benign partial eclipse | TSURU_2021-04-20 | T+30:00 | Not applicable | T+30:00 |
| Healthy control | TSURU_2021-04-20 | No confirmed alert in this recording | Not applicable | No confirmed alert in this recording |
| Missing evidence | TSURU_2021-04-20 | T+30:00 | Not applicable | T+30:00 |
| Original recording · advisory only | RAAVANA_2021-02-13 | T+30:00 | Not applicable | T+30:00 |

## Interpretation

- Times depend on recording, seed, detector and sample interval.
- Times start at the UI initial 30-minute prefix, not at physical fault onset.
- First general alert and first intended-fault label are separate.
- A benign-control alert is a false alarm; missing evidence is an abstention.
- Higher replay speeds can display the first alert at a later update boundary.
- No LLM, retrieval, approval or response simulation was run.
- A generic `out_of_family` alert does not establish the selected physical fault.
- Normal/benign controls are not supposed to produce an actionable anomaly.
- Original-recording analysis is advisory; it cannot authorize a simulated response.
- If no alert is found, do not promise that accelerating playback will produce one.

Full detector labels, placement exceptions and model identity are in [the JSON record](../reports/demo_timings.json). This guide is a demo rehearsal aid, not a new accuracy benchmark or a universal fault schedule.
