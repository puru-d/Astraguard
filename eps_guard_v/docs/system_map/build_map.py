"""Generate the EPS Guard system map (HTML with inline SVG flow charts).

Writes app/assets/system_map.html, shown on the app's "How we built it → System map" page and
published as a shareable page. Run:  .venv/bin/python docs/system_map/build_map.py
"""
from html import escape as e
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "app" / "assets" / "system_map.html"


def node(x, y, w, h, title, sub, letter=None, cls="box"):
    s = [f'<rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="6"/>']
    if letter:
        s.append(f'<text class="t-letter" x="{x + 12}" y="{y + 16}">{e(letter)}</text>')
        s.append(f'<text class="t-title" x="{x + 12}" y="{y + 33}">{e(title)}</text>')
        s.append(f'<text class="t-sub" x="{x + 12}" y="{y + 49}">{e(sub)}</text>')
    else:
        s.append(f'<text class="t-title" x="{x + 10}" y="{y + 25}">{e(title)}</text>')
        s.append(f'<text class="t-sub" x="{x + 10}" y="{y + 43}">{e(sub)}</text>')
    return "".join(s)


def edge(d, mid, label=None, lx=0, ly=0, anchor="middle"):
    s = f'<path class="edge" d="{d}" marker-end="url(#{mid})"/>'
    if label:
        s += f'<text class="t-edge" x="{lx}" y="{ly}" text-anchor="{anchor}">{e(label)}</text>'
    return s


def marker(mid):
    return (f'<defs><marker id="{mid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="currentColor"/></marker></defs>')


def rowlab(text, cy):
    return f'<text class="t-row" transform="translate(22,{cy}) rotate(-90)" text-anchor="middle">{e(text)}</text>'


# ------------------------------------------------------------------ figure: the system
C = [48, 264, 480, 696, 912]          # column x; width 180; gap 36
W, H = 180, 60
sys = [marker("ah2"), rowlab("PREPARE", 50), rowlab("LEARN + DETECT", 218), rowlab("EXPLAIN + FIX", 378)]
row1 = [("A", "Raw workbooks", "4 CubeSats · 50 sheets"), ("B", "Load & decode", "raw hex is the truth"),
        ("C", "Quality checks", "fake zeros & glitches out"), ("D", "Sun or shadow", "sunlit = ≥2 panels > 2 V"),
        ("E", "Clean telemetry", "33,565 rows · 18 channels")]
for i, (l, t, s) in enumerate(row1):
    sys.append(node(C[i], 20, W, H, t, s, l))
for i in range(4):
    sys.append(edge(f"M{C[i] + W},50 H{C[i + 1] - 1}", "ah2"))
sys.append(edge("M1002,80 V108 H138 V187", "ah2", "same table feeds learning and detection", 786, 101))
sys.append(edge("M570,108 V135", "ah2"))
# row 2
sys.append(node(C[0], 190, W, H, "Split recordings", "20 learn · 14 test", "F"))
for x, lab in ((C[1], "LEARN NORMAL"), (C[2], "DETECT")):
    sys.append(f'<rect class="frame" x="{x}" y="136" width="{W}" height="164" rx="8"/>')
    sys.append(f'<text class="t-group" x="{x + 10}" y="152">{lab}</text>')
sys.append(node(C[1] + 10, 160, 160, H, "Normal ranges", "per satellite & regime", "G"))
sys.append(node(C[1] + 10, 230, 160, H, "ML model", "virtual sensors", "H"))
sys.append(node(C[2] + 10, 160, 160, H, "Rule engine", "11 rules, confirmed", "I"))
sys.append(node(C[2] + 10, 230, 160, H, "ML detector", "adds what rules miss", "J"))
sys.append(edge(f"M{C[0] + W},220 H{C[1] - 1}", "ah2"))
sys.append(edge("M434,190 H489", "ah2", "limits", 462, 184))
sys.append(edge("M434,260 H489", "ah2", "model", 462, 254))
sys.append(node(C[3], 190, W, H, "Alarms", "86 on the real data", "K"))
sys.append(node(C[4], 190, W, H, "5-min verdicts", "normal · eclipse · anomaly", "L", "box accent"))
sys.append(edge(f"M{C[2] + W},220 H{C[3] - 1}", "ah2"))
sys.append(edge(f"M{C[3] + W},220 H{C[4] - 1}", "ah2"))
sys.append(edge("M786,250 V326 H138 V347", "ah2", "each recording's alarms", 462, 320))
row3 = [("M", "Incidents", "grouped + evidence checks"), ("N", "Knowledge search", "33 passages · BM25 + tags"),
        ("O", "Advisor", "Claude, Gemini or offline"), ("P", "Suggested fix", "every claim cited"),
        ("Q", "Operator decides", "the system only suggests")]
for i, (l, t, s) in enumerate(row3):
    sys.append(node(C[i], 348, W, H, t, s, l))
for i in range(4):
    sys.append(edge(f"M{C[i] + W},378 H{C[i + 1] - 1}", "ah2"))
SVG_SYS = ('<svg viewBox="0 0 1112 428" role="img" aria-label="Pipeline: raw workbooks are loaded, cleaned and '
           'labelled sunlit or eclipse into one telemetry table. That table trains normal ranges and an ML model '
           'from 20 recordings and is checked by the rule engine and ML detector. Alarms become 5-minute verdicts '
           'and incidents; incidents drive a knowledge search and an advisor that suggests a cited fix for an '
           'operator to approve.">' + "".join(sys) + "</svg>")

# ------------------------------------------------------------------ figure: testing loop
tst = [marker("ah3")]
steps = [("T1", "Held-out recordings", "14 healthy, never learned"), ("T2", "Insert a fault", "10 types + harmless"),
         ("T3", "Run the detector", "same as section 2"), ("T4", "Check the answer", "run and window level"),
         ("T5", "Scores", "308 runs · 6,410 windows")]
for i, (l, t, s) in enumerate(steps):
    tst.append(node(C[i], 20, W, H, t, s, l, "box accent" if l == "T5" else "box"))
for i in range(4):
    tst.append(edge(f"M{C[i] + W},50 H{C[i + 1] - 1}", "ah3"))
tst.append(edge("M354,80 V122 H786 V82", "ah3", "answer key: which fault, which channel, start, end", 570, 115))
SVG_TEST = ('<svg viewBox="0 0 1112 138" role="img" aria-label="Testing loop: a fault is inserted into a held-out '
            'healthy recording, the detector runs, and its output is compared with the answer key recorded at '
            'insertion time to produce scores.">' + "".join(tst) + "</svg>")

# ------------------------------------------------------------------ figure: live states
X = [48, 238, 428, 618, 808]
lv = [marker("ah4")]
main = [("Normal / eclipse", "expected behaviour", "s-ok"), ("Watching", "possible problem", "s-warn"),
        ("ALARM", "confirmed, stays up", "s-bad"), ("Response", "on board / operator", "s-neutral"),
        ("Recovering", "fix being checked", "s-orange")]
for x, (t, s, c) in zip(X, main):
    lv.append(node(x, 100, 130, 60, t, s, cls=c))
for i, lab in enumerate(["looks off", "confirmed", "acted on", "fix on"]):
    lv.append(edge(f"M{X[i] + 130},130 H{X[i + 1] - 1}", "ah4", lab, X[i] + 160, 123))
lv.append(edge("M303,100 V72 H113 V99", "ah4", "blip ended, no alarm", 208, 66))
outs = [(30, "Resolved", "3 clean updates", "s-ok"), (100, "Cleared", "stopped by itself", "s-gray"),
        (170, "Escalate", "no fix / no reply", "s-bad")]
for y, t, s, c in outs:
    lv.append(node(990, y, 112, 60, t, s, cls=c))
lv.append(edge("M938,130 H962 V60 H989", "ah4"))
lv.append(edge("M938,130 H989", "ah4"))
lv.append(edge("M938,130 H962 V200 H989", "ah4"))
lv.append(node(618, 222, 130, 60, "Mitigated", "can't repair in orbit", cls="s-info"))
lv.append(edge("M683,160 V221", "ah4", "hardware fault", 692, 196, "start"))
SVG_LIVE = ('<svg viewBox="0 0 1112 292" role="img" aria-label="Live states: normal or eclipse, watching, a '
            'confirmed alarm that stays up until a response, then recovering and finally resolved, cleared or '
            'escalated; hardware faults go from the response to mitigated.">' + "".join(lv) + "</svg>")

# ------------------------------------------------------------------ content
TIMELINE = [
    ("Phase 1", "Understand and clean the data",
     "The four workbooks had no fault labels, two sets of numbers (raw hex and converted), fake zeros where data "
     "was missing, and 734 broken timestamps.",
     "Loader with raw hex as the source of truth, quality checks, sunlit/eclipse labels, EDA notebook, and the "
     "processed tables (Parquet + CSV).", "A–E"),
    ("Phase 2", "Rules from the data",
     "Thresholds had to come from what healthy orbits actually look like, per satellite and per sun/shadow.",
     "172 learned normal limits, 11 physics rules with minimum durations and merging, and a fault catalogue. "
     "Both real faults (+Y panel on Raavana and Uguisu) are found.", "G, I, K"),
    ("Phase 3", "Make our own answer key",
     "Without labels nothing can be scored, so we insert realistic faults into healthy recordings where we know "
     "exactly what changed.",
     "10 fault types plus harmless look-alikes, a 20 / 14 split by recording, rules tuned on the 20 only. Rules "
     "catch 92 % of faults with no false alarms on harmless runs.", "F, T1–T5"),
    ("Phase 4", "Try machine learning",
     "Rules miss slow drifts and subtle sensor errors.",
     "Compared Isolation Forest (6 % caught alone), PCA (51 %) and virtual sensors (73 %). Used as a gap-filler "
     "beside the rules, virtual sensors lift detection to 94 %.", "H, J"),
    ("Phase 5", "From alarms to incidents",
     "An operator needs one problem with reasons, not a list of alarms.",
     "Alarms grouped into incidents with physics evidence checks, a likely cause and a confidence. 23 incidents "
     "on the real data.", "M"),
    ("Phase 6", "Suggested fixes with evidence",
     "Suggestions must be grounded, not invented.",
     "Knowledge base of 33 passages, keyword + fault-type search, and an advisor (Claude, or offline without an "
     "API key) whose every claim cites a passage. We also checked the lunar-eclipse idea: the files have no "
     "absolute times, and a lunar eclipse barely dims sunlight in low orbit.", "N–Q"),
    ("Refocus", "Normal, eclipse or anomaly?",
     "The question that really matters: can the system tell a fault from ordinary Earth shadow?",
     "Every 5-minute window gets a verdict, scored on 6,410 test windows. Only 0.2 % of shadow windows are "
     "wrongly called a fault. Added the Try-a-fault demo.", "L"),
    ("App", "A cleaner app",
     "Too many tabs, mixed live and background content, and Streamlit errors.",
     "Side menu with Live demo / Results / Background work, Data and Solutions tabs, and headless tests that "
     "render every page.", "—"),
    ("Live", "Instant detection",
     "In operations nobody waits 90 minutes for a whole orbit.",
     "Data replayed a minute at a time using only what has arrived. A problem is watched first and alarmed only "
     "once confirmed: 92 % caught live, median 9.8 min from fault start to alarm, 0 alarms on harmless runs.",
     "Live states"),
    ("Response", "Close the loop, write down every assumption",
     "Someone has to act on the alarm, and the team needs to know what all of this rests on.",
     "On-board vs ground-operator responses with a simulated fix (resolved, mitigated, escalate, cleared), and 68 "
     "assumptions in 10 stages, each with why and what breaks if it is wrong.", "Live states"),
    ("Ops", "A live mission with a ground operator",
     "A real spacecraft doesn't wait for the ground: an alarm has to reach a person while the satellite keeps flying.",
     "Mission clock at 1 second = 1 minute, tickets with diagnosis and suggested fix on a Ground operator page, "
     "fix / mitigate / escalate, 'not resolved' when nobody answers in time, and charts that update in place.",
     "Live states"),
    ("Story", "Structured for presenting",
     "The team needs to see every step with its evidence and assumptions.",
     "A results summary and test results, and eight step pages with evidence, metrics (precision, recall, F1, "
     "accuracy, an ablation) and their own assumptions: 74 in total.", "all"),
    ("AI", "Gemini, and AI that never blocks",
     "Use a Google AI Studio key, and make sure a slow or failing AI can't freeze the monitoring.",
     "Gemini next to Claude and offline, clear error messages, time limits with automatic retries, and the AI "
     "writing in a background thread while monitoring continues.", "O"),
]

PARTS = {
    "Prepare the data": [
        ("A", "Raw workbooks", "Four Excel files from the BIRDS CubeSat project: Nepalisat, Raavana and Uguisu "
         "(BIRDS-3, 5 s sampling) and Tsuru (BIRDS-4, ~10 s). 50 sheets: 48 on-orbit recordings of about one "
         "92.6-minute orbit, and 2 ground tests. 18 channels: voltage, current and temperature of 5 solar panels, "
         "plus the battery.", "raw/*.xlsx"),
        ("B", "Load & decode", "Reads every sheet into one table with standard channel names. The raw hex codes "
         "are the source of truth: a blank raw cell is missing data, even when the converted column shows 0.",
         "loader.py · schema.py"),
        ("C", "Quality checks", "Masks impossible values, the battery codes FF and 00 (sensor errors), and "
         "single-sample glitches, and rebuilds broken timestamps. Bad readings become missing, so they can't "
         "raise alarms.", "quality.py"),
        ("D", "Sun or shadow", "Labels every reading sunlit (at least 2 panels above 2 V) or eclipse, and adds "
         "power, battery mode (negative current = charging) and rates of change.", "features.py"),
        ("E", "Clean telemetry", "One tidy table (33,565 rows) plus one row per recording. Everything after this "
         "point reads it.", "data/processed/telemetry.*, orbits.*"),
    ],
    "Learn what normal is, then detect": [
        ("F", "Split recordings", "Healthy recordings are split whole, never row by row: 20 to learn from, 14 "
         "held back for testing. Recordings with the real faults and 4 suspect ones never teach 'normal'.",
         "injected/split.json"),
        ("G", "Normal ranges", "For every satellite × sunlit/eclipse × channel, a normal band: the 0.1–99.9 % "
         "spread for stepped currents, median ± 4 MAD for temperatures. 172 limits.", "thresholds.py"),
        ("H", "ML model", "Virtual sensors: each channel is predicted from the others. When measured and "
         "predicted values drift apart, the channels no longer fit together.", "ml.py"),
        ("I", "Rule engine", "11 physics rules: dead or weak panel, frozen sensor, overcurrent, not charging in "
         "sunlight (energy balance), low battery voltage, panel and battery temperature, eclipse too long, no "
         "eclipse, out of normal range. A hit must last the rule's minimum time; nearby hits merge into one.",
         "rules.py · config/eps.yaml"),
        ("J", "ML detector", "Adds an alarm only where no rule already explains the data. That is where it "
         "helps: slow drifts and subtle sensor errors.", "ml.py"),
        ("K", "Alarms", "Each alarm has a fault type, channel, start, end and severity. 86 on the 50 real "
         "recordings.", "events.*"),
        ("L", "5-minute verdicts", "Each window becomes Normal, Normal: eclipse-related (in shadow or panels "
         "dimmed) or Anomaly. This is the headline score: telling faults apart from ordinary shadow.",
         "verdict.py · scorecard/"),
    ],
    "Explain and suggest a fix": [
        ("M", "Incidents", "Groups related alarms into one problem, runs physics evidence checks (for example "
         "'the other panels are fine'), and gives a likely cause and a confidence. 23 on the real data.",
         "incidents.py"),
        ("N", "Knowledge search", "33 passages from our fault handbook, system facts, eclipse notes and the fault "
         "playbook, searched by words (BM25) and by fault type.", "kb.py · knowledge/"),
        ("O", "Advisor", "Writes the suggestion from the incident and the passages: Claude (Anthropic key) or "
         "Gemini (Google AI Studio key), each checked for the expected structure, or an offline generator from "
         "the playbook. In live mode the offline suggestion comes first and the AI writes in the background, with "
         "a time limit and automatic retries.", "advisor.py"),
        ("P", "Suggested fix", "Immediate actions, checks and longer-term steps. Each one cites a passage or an "
         "evidence check; uncited claims are dropped.", "solutions/"),
        ("Q", "Operator decides", "The system never commands the spacecraft. A person reviews the evidence and "
         "the suggestion.", ""),
    ],
}

RESULTS = [
    ("78.9 → 94.0 %", "faults caught as the parts are added", "Physics rules alone 78.9 %, + learned normal "
     "ranges 92.1 %, + ML 94.0 %."),
    ("94.0 %", "of inserted faults caught by rules + ML", "Rules alone: 92.1 %. 266 fault runs on the 14 test "
     "recordings."),
    ("0 of 42", "harmless runs raised an alarm (rules)", "Rules + ML: 1 of 42. Harmless = partial shadow, "
     "tumbling, small noise."),
    ("0.2 %", "of eclipse windows wrongly called a fault", "Normal windows: 0.18 %. 6,410 five-minute windows."),
    ("99.6 %", "of 'anomaly' verdicts were real faults", "When the system says anomaly, it is almost always "
     "right."),
    ("81.6 %", "of fault windows caught (clear faults)", "62.5 % including the two subtle faults; windows before "
     "the alarm is confirmed also count as missed."),
    ("9.8 min", "median time to a confirmed live alarm", "92 % of faults caught live; minutes to seconds for "
     "spikes and dead panels, longer for slow drifts."),
    ("100 %", "right likely cause when an incident was found", "Partly by construction: the cause rules know the "
     "shapes of the faults we insert."),
    ("100 %", "of incidents had the right playbook passage", "In the top 6 search results, on all 23 real "
     "incidents."),
]

APP = [
    ("Live demo", "Instant detection", "Live states: a mission at 1 s = 1 min, alarm, ticket, response, recovery"),
    ("Live demo", "Ground operator", "Tickets with diagnosis and suggested fix; send the fix, mitigate or escalate"),
    ("Results", "Summary", "Key numbers, ablation, limitations and next steps"),
    ("Results", "Test results", "T1–T5: per fault type, verdicts, live time to alarm, diagnosis and search"),
    ("Results", "Detection scorecard", "L: normal vs eclipse vs anomaly, confusion matrix"),
    ("Results", "Real recordings / Incidents & fixes", "K and M–Q on the 50 real recordings"),
    ("How we built it", "System map", "This page"),
    ("How we built it", "1 · Data", "A–E: columns, processing, created columns"),
    ("How we built it", "2 · Normal behaviour", "D, G: what healthy data looks like"),
    ("How we built it", "3 · Training & testing split", "F: 20 learn / 14 test, plus the Whole-orbit test"),
    ("How we built it", "4 · Detection rules", "I: conditions and the evidence behind each limit"),
    ("How we built it", "5 · ML models", "H, J: three models compared with precision, recall, F1"),
    ("How we built it", "6 · Diagnosis & evidence", "M"),
    ("How we built it", "7 · Knowledge base & solutions", "N–P"),
    ("How we built it", "8 · Live detection & response", "Live states"),
    ("How we built it", "Assumptions (all)", "74 assumptions in 10 stages"),
]

RESPONDERS = [
    ("On board, automatic", "Battery current spikes", "Current limiter power-cycles the unit", "immediate"),
    ("On board, automatic", "Battery voltage too low", "Load shedding switches off non-essential loads",
     "gradual, τ ≈ 3 min"),
    ("On board, automatic", "Battery temperature drift", "Thermostat switches the heater off", "gradual, τ ≈ 8 min"),
    ("Ground operator", "Frozen sensor", "Power-cycle the sensor / reset the channel", "immediate"),
    ("Ground operator", "Panel overheating", "Change attitude or spin", "gradual, τ ≈ 6 min"),
    ("Ground operator", "Battery not charging", "Reset the charge regulator or switch path", "immediate"),
    ("Ground operator", "Sensor gain error", "Recalibrate on the ground", "immediate"),
    ("Ground operator", "Dead or weak panel, long eclipse", "Re-plan the power budget around it",
     "mitigated, data stays faulty"),
]

RISKS = [
    "Only two real faults exist, both on a +Y panel, so real-fault performance rests on little evidence.",
    "We designed both the inserted faults and the detectors, so the scores are likely optimistic.",
    "All 14 test recordings are Tsuru; BIRDS-3 performance is less certain.",
    "Battery and current limits follow NiMH practice, not the mission's official values.",
    "The simulated fix is the best case, and the operator delay is minutes instead of hours to the next pass.",
]


def timeline_html():
    out = []
    for i, (tag, title, why, built, parts) in enumerate(TIMELINE, 1):
        out.append(f'''<li class="step"><div class="step-n">{i:02d}</div><div class="step-body">
<div class="step-head"><span class="tag">{e(tag)}</span><h3>{e(title)}</h3></div>
<p><span class="k">Why</span>{e(why)}</p><p><span class="k">Built</span>{e(built)}</p>
<p class="parts">Diagram parts: <b>{e(parts)}</b></p></div></li>''')
    return "\n".join(out)


def parts_html():
    out = []
    for group, items in PARTS.items():
        out.append(f'<h3 class="group-h">{e(group)}</h3><div class="parts-grid">')
        for l, t, d, f in items:
            src = f'<code>{e(f)}</code>' if f else ""
            out.append(f'<div class="part"><div class="part-h"><span class="letter">{l}</span>'
                       f'<h4>{e(t)}</h4></div><p>{e(d)}</p>{src}</div>')
        out.append("</div>")
    return "\n".join(out)


def results_html():
    return "\n".join(f'<div class="res"><div class="res-n">{e(n)}</div><div class="res-t">{e(t)}</div>'
                     f'<p>{e(d)}</p></div>' for n, t, d in RESULTS)


def table(head, rows):
    h = "".join(f"<th>{e(x)}</th>" for x in head)
    b = "".join("<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="tbl"><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'


CSS = """
/* Layout: one reading column (72ch) with full-width figure bands that scroll sideways on phones. */
:root{
  --bg:#F2F4F5; --surface:#FFFFFF; --ink:#14212B; --muted:#56636E; --line:#CBD3D9; --node:#FFFFFF; --node-line:#8C99A3;
  --accent:#A85A06; --accent-soft:#FBEAD3;
  --ok:#2E7D4F; --ok-soft:#E1F1E6; --warn:#9A6200; --warn-soft:#FAEFD6; --bad:#B3261E; --bad-soft:#F8E0DD;
  --info:#2C68B0; --info-soft:#E0EBF8; --gray:#62686E; --gray-soft:#E9ECEE; --orange:#B9501C; --orange-soft:#FBE4D8;
  --f-body:"IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif;
  --f-head:"IBM Plex Sans Condensed","Arial Narrow",system-ui,sans-serif;
  --f-mono:"IBM Plex Mono",ui-monospace,Menlo,Consolas,monospace;
}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){
  --bg:#0E151B; --surface:#152029; --ink:#E4EAEE; --muted:#9AA7B1; --line:#2B3944; --node:#18242E; --node-line:#5E6F7C;
  --accent:#F0A23B; --accent-soft:#3A2913;
  --ok:#5CC08A; --ok-soft:#14301F; --warn:#E8B04A; --warn-soft:#33280E; --bad:#F27A70; --bad-soft:#3B1B19;
  --info:#72AAEA; --info-soft:#152A41; --gray:#A6ADB3; --gray-soft:#242B31; --orange:#F08C5E; --orange-soft:#3B2117;
  color-scheme:dark}}
:root[data-theme="dark"]{
  --bg:#0E151B; --surface:#152029; --ink:#E4EAEE; --muted:#9AA7B1; --line:#2B3944; --node:#18242E; --node-line:#5E6F7C;
  --accent:#F0A23B; --accent-soft:#3A2913;
  --ok:#5CC08A; --ok-soft:#14301F; --warn:#E8B04A; --warn-soft:#33280E; --bad:#F27A70; --bad-soft:#3B1B19;
  --info:#72AAEA; --info-soft:#152A41; --gray:#A6ADB3; --gray-soft:#242B31; --orange:#F08C5E; --orange-soft:#3B2117;
  color-scheme:dark}
*{box-sizing:border-box}
body{background:var(--bg);color:var(--ink);font-family:var(--f-body);font-size:16px;line-height:1.6;
  padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));
  padding-block:0 64px}
.wrap{max-width:1120px;margin:0 auto}
.col{max-width:72ch}
header{padding-block:48px 24px;border-bottom:1px solid var(--line)}
.eyebrow{font-family:var(--f-mono);font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--accent)}
h1{font-family:var(--f-head);font-weight:600;font-size:clamp(34px,6vw,54px);line-height:1.05;margin:10px 0 14px;
  text-wrap:balance;letter-spacing:-.01em}
h2{font-family:var(--f-head);font-weight:600;font-size:30px;line-height:1.15;margin:0 0 8px;text-wrap:balance}
h3{font-family:var(--f-head);font-weight:600;font-size:20px;margin:0;text-wrap:balance}
h4{font-size:15px;font-weight:600;margin:0}
p{margin:0}
.lede{font-size:18px;color:var(--ink);max-width:68ch}
.facts{display:flex;flex-wrap:wrap;gap:8px 28px;margin-top:22px;font-family:var(--f-mono);font-size:13px;color:var(--muted)}
.facts b{color:var(--ink);font-weight:500}
nav{display:flex;flex-wrap:wrap;gap:6px 18px;padding-block:14px;font-size:14px;border-bottom:1px solid var(--line)}
nav a{color:var(--muted);text-decoration:none}
nav a:hover,nav a:focus-visible{color:var(--accent);text-decoration:underline}
a:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
section{padding-block:48px 8px;display:grid;gap:20px}
.sec-n{font-family:var(--f-mono);font-size:12px;color:var(--accent);letter-spacing:.08em}
.intro{color:var(--muted)}
/* timeline */
ol.timeline{list-style:none;margin:0;padding:0;display:grid;gap:0}
.step{display:grid;grid-template-columns:52px minmax(0,1fr);gap:16px;position:relative;padding-bottom:22px}
.step::before{content:"";position:absolute;left:21px;top:40px;bottom:0;width:1px;background:var(--line)}
.step:last-child::before{display:none}
.step-n{width:44px;height:44px;border:1px solid var(--node-line);border-radius:50%;display:grid;place-items:center;
  font-family:var(--f-mono);font-size:14px;background:var(--surface)}
.step-body{display:grid;gap:6px;padding-top:8px;min-width:0}
.step-head{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 12px}
.tag{font-family:var(--f-mono);font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--accent);
  border:1px solid var(--accent);border-radius:3px;padding:1px 6px}
.k{display:inline-block;min-width:52px;font-family:var(--f-mono);font-size:12px;color:var(--muted);text-transform:uppercase;
  letter-spacing:.05em}
.parts{font-size:13px;color:var(--muted)}
.parts b{font-family:var(--f-mono);font-weight:500;color:var(--ink)}
/* figures */
figure{margin:0;background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:18px 18px 14px;
  display:grid;gap:12px}
.figscroll{overflow-x:auto}
.figscroll svg{display:block;width:100%;min-width:880px;height:auto;color:var(--ink)}
figcaption{font-size:14px;color:var(--muted);max-width:90ch}
figcaption b{color:var(--ink);font-weight:600}
.box{fill:var(--node);stroke:var(--node-line);stroke-width:1}
.box.accent{fill:var(--accent-soft);stroke:var(--accent);stroke-width:1.5}
.frame{fill:none;stroke:var(--node-line);stroke-dasharray:4 4}
.edge{fill:none;stroke:currentColor;stroke-width:1.3;opacity:.75}
.t-letter{font-family:var(--f-mono);font-size:10.5px;fill:var(--accent);font-weight:500}
.t-title{font-family:var(--f-body);font-size:13px;font-weight:600;fill:var(--ink)}
.t-sub{font-family:var(--f-body);font-size:11px;fill:var(--muted)}
.t-edge{font-family:var(--f-body);font-size:11px;fill:var(--muted);font-style:italic}
.t-row,.t-group{font-family:var(--f-mono);font-size:10px;letter-spacing:.1em;fill:var(--muted)}
.s-ok{fill:var(--ok-soft);stroke:var(--ok);stroke-width:1.3}
.s-warn{fill:var(--warn-soft);stroke:var(--warn);stroke-width:1.3}
.s-bad{fill:var(--bad-soft);stroke:var(--bad);stroke-width:1.3}
.s-info{fill:var(--info-soft);stroke:var(--info);stroke-width:1.3}
.s-gray{fill:var(--gray-soft);stroke:var(--gray);stroke-width:1.3}
.s-orange{fill:var(--orange-soft);stroke:var(--orange);stroke-width:1.3}
.s-neutral{fill:var(--node);stroke:var(--ink);stroke-width:1.3}
/* parts */
.group-h{font-size:16px;font-family:var(--f-mono);font-weight:500;letter-spacing:.06em;text-transform:uppercase;
  color:var(--muted);margin-top:10px}
.parts-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr));gap:12px}
.part{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:14px 16px;display:grid;
  gap:8px;align-content:start;min-width:0}
.part-h{display:flex;align-items:center;gap:10px}
.letter{font-family:var(--f-mono);font-size:13px;font-weight:500;color:var(--accent);border:1px solid var(--accent);
  border-radius:4px;width:26px;height:26px;display:grid;place-items:center;flex:none}
.part p{font-size:14.5px;line-height:1.55}
code{font-family:var(--f-mono);font-size:12px;color:var(--muted);overflow-wrap:anywhere}
/* results */
.results{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,240px),1fr));gap:1px;
  background:var(--line);border:1px solid var(--line);border-radius:10px;overflow:hidden}
.res{background:var(--surface);padding:16px;display:grid;gap:4px;align-content:start}
.res-n{font-family:var(--f-head);font-size:30px;font-weight:600;font-variant-numeric:tabular-nums;color:var(--accent)}
.res-t{font-weight:600;font-size:14.5px;line-height:1.35}
.res p{font-size:13px;color:var(--muted);line-height:1.45}
/* tables */
.tbl{overflow-x:auto;border:1px solid var(--line);border-radius:8px;background:var(--surface)}
table{border-collapse:collapse;width:100%;font-size:14px;min-width:560px}
th,td{text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-family:var(--f-mono);font-size:11.5px;font-weight:500;letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}
tbody tr:last-child td{border-bottom:none}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:20px;align-items:start}
.prose{display:grid;gap:12px}
ul.risks{margin:0;padding-left:20px;display:grid;gap:8px}
footer{margin-top:48px;padding-top:18px;border-top:1px solid var(--line);font-size:13px;color:var(--muted)}
@media (prefers-reduced-motion: reduce){*{scroll-behavior:auto}}
html{scroll-behavior:smooth}
"""

PAGE = f"""<title>EPS Guard System Map</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans+Condensed:wght@600&family=IBM+Plex+Sans:wght@400;600&display=swap">
<style>{CSS}</style>
<div class="wrap">
<header>
  <div class="eyebrow">BIRDS CubeSats · Electrical Power System</div>
  <h1>EPS Guard System Map</h1>
  <p class="lede">EPS Guard reads the power-system telemetry of four small satellites and answers one question every
  few minutes: is this <b>normal</b>, is it just the satellite <b>passing through Earth's shadow</b>, or is it a real
  <b>fault</b>? When it is a fault, it says which part, shows the evidence, and suggests a fix for an operator to
  approve. This page shows how we built it, step by step, and how every part fits together.</p>
  <div class="facts"><span><b>50</b> recordings</span><span><b>33,565</b> readings</span><span><b>18</b> channels
  (5 panels + battery, V · mA · °C)</span><span><b>~92.6 min</b> orbit</span><span><b>10</b> fault types tested</span></div>
</header>
<nav aria-label="Sections"><a href="#progress">1 · How we got here</a><a href="#system">2 · How it works</a>
<a href="#testing">3 · How we test it</a><a href="#live">4 · Live and response</a><a href="#results">5 · Results</a>
<a href="#app">6 · In the app</a><a href="#limits">7 · Limits</a></nav>

<section id="progress">
  <div class="sec-n">SECTION 1</div>
  <h2>How we got here</h2>
  <p class="intro col">Thirteen steps, in the order we took them. Each one started from a problem the previous step
  exposed. The letters point to parts of the diagram in section 2.</p>
  <ol class="timeline">{timeline_html()}</ol>
</section>

<section id="system">
  <div class="sec-n">SECTION 2</div>
  <h2>How the system works</h2>
  <p class="intro col">Three stages, left to right and top to bottom. Every box has a letter; the cards below
  explain each one and name the code file behind it.</p>
  <figure>
    <div class="figscroll">{SVG_SYS}</div>
    <figcaption><b>One clean table feeds both learning and detection.</b> Normal ranges and the ML model learn only
    from the 20 learning recordings (F → G, H); the rule engine and ML detector then check any telemetry against
    them. Alarms branch two ways: into <b>5-minute verdicts</b> (L, highlighted), which measure how well we tell
    faults from shadow, and into <b>incidents</b> (M), which lead to a cited fix that a person approves.</figcaption>
  </figure>
  {parts_html()}
</section>

<section id="testing">
  <div class="sec-n">SECTION 3</div>
  <h2>How we know it works</h2>
  <div class="two">
    <div class="prose">
      <p>The dataset has no fault labels, only two known faults, both on a +Y solar panel. So we built our own
      answer key: take a healthy recording the system never learned from, insert a realistic fault (a dead panel,
      a frozen sensor, current spikes, a failing charge path, a battery running too low or too warm, and others),
      and record exactly where and when it was inserted.</p>
      <p>We also insert <b>harmless</b> events (partial shadow, tumbling, small noise) to check that the system
      stays quiet when nothing is wrong. Every threshold was tuned on the 20 learning recordings only; the 14 test
      recordings are touched only for scoring.</p>
    </div>
    <div class="prose">
      <p><b>Two levels of scoring.</b> Per run: was the fault caught, on the right channel, and how fast? Per
      5-minute window: was the verdict (normal, eclipse-related, anomaly) correct?</p>
      <p><b>Why split by whole recording?</b> Neighbouring readings from the same orbit are nearly identical;
      mixing them between learning and testing would leak the answers.</p>
    </div>
  </div>
  <figure>
    <div class="figscroll">{SVG_TEST}</div>
    <figcaption><b>The answer key is written at insertion time</b> (T2 → T4), so the detector never sees it.
    308 test runs: 266 with a fault and 42 harmless.</figcaption>
  </figure>
</section>

<section id="live">
  <div class="sec-n">SECTION 4</div>
  <h2>Live detection and the response</h2>
  <p class="intro col">In operations nobody waits for a whole orbit. Instant detection plays a recording as a live
  mission at 1 second = 1 minute and only ever looks at the data received so far. When an alarm is confirmed, a
  ticket with the diagnosis and a suggested fix goes to the Ground operator page; the satellite keeps flying while
  the operator decides, and a ticket nobody answers before the recording ends counts as not resolved.</p>
  <figure>
    <div class="figscroll">{SVG_LIVE}</div>
    <figcaption><b>Nothing alarms on a single reading.</b> A suspicious pattern is first <i>watched</i>; it becomes
    an alarm only after it lasts the rule's minimum time and at least 2 consecutive readings. The alarm stays up
    until someone responds, then the system checks the fix: 3 clean updates in a row means resolved. Hardware that
    can't be repaired in orbit is mitigated instead, a fix that doesn't clear the alarm is escalated, and a fault
    that stops on its own is shown as cleared so the fix gets no false credit.</figcaption>
  </figure>
  <div class="two">
    <div class="prose">
      <h3>Who responds</h3>
      <p>Real spacecraft handle faults in two layers. <b>On board, automatic:</b> the satellite's own protection
      logic does simple, reversible things that can't wait, within seconds. <b>Ground operator:</b> the mission
      team commands anything that needs judgement, during the next ground-station pass. The app picks the realistic
      responder for each fault, or you can force one.</p>
      <p>For inserted faults the fix is simulated: from the response time on, the inserted change is removed, at
      once or gradually (temperatures and battery voltage take minutes to settle). Real recordings are only watched
      and acknowledged, because we can't know what a real fix would have done to the data.</p>
    </div>
    {table(["Responder", "Problem", "Action", "Recovery"], RESPONDERS)}
  </div>
</section>

<section id="results">
  <div class="sec-n">SECTION 5</div>
  <h2>Results</h2>
  <p class="intro col">Measured on the 14 held-out test recordings with inserted faults, except the last card,
  which uses the real data.</p>
  <div class="results">{results_html()}</div>
</section>

<section id="app">
  <div class="sec-n">SECTION 6</div>
  <h2>Where each part shows up in the app</h2>
  {table(["Menu", "Page", "What it shows"], APP)}
  <p class="intro col">Run it with <code>.venv/bin/python -m streamlit run app/streamlit_app.py</code>. The command
  line rebuilds each stage: <code>eps-guard build · detect · inject · ml · incidents · scorecard · live · kb ·
  advise</code>.</p>
</section>

<section id="limits">
  <div class="sec-n">SECTION 7</div>
  <h2>What to keep in mind</h2>
  <p class="intro col">The app's Assumptions page lists all 74 assumptions; 13 are flagged as real risks. The ones
  that matter most:</p>
  <ul class="risks col">{"".join(f"<li>{e(r)}</li>" for r in RISKS)}</ul>
</section>

<footer>EPS Guard · data: Kyutech BIRDS CubeSat telemetry (Nepalisat, Raavana, Uguisu, Tsuru) · code in
<code>src/eps_guard/</code> and <code>app/</code></footer>
</div>
"""

OUT.write_text(PAGE)
print(OUT, len(PAGE))
