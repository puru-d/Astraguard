"""Every assumption the project makes, grouped by the stage of the pipeline where it is made.

Each item records what we assume, why we believe it, and what would go wrong if it is false,
plus how well it is supported:

* ``checked``  ✅  verified against the data or the dataset paper
* ``judgement`` 🟡 a reasonable engineering choice, not verified
* ``risk``     ⚠️  a known weakness that limits how far the results can be trusted

The app's Assumptions page and the Markdown export are generated from this list, so it is
the single place to keep up to date.
"""

from __future__ import annotations

from dataclasses import dataclass

STATUS = {"checked": ("✅", "Checked"), "judgement": ("🟡", "Judgement"), "risk": ("⚠️", "Risk")}


@dataclass(frozen=True)
class Stage:
    code: str
    title: str
    question: str        # the question this stage answers, in plain words


@dataclass(frozen=True)
class Assumption:
    id: str
    text: str
    why: str
    if_wrong: str
    status: str          # key of STATUS

    @property
    def stage(self) -> str:
        return self.id.rstrip("0123456789")


STAGES: list[Stage] = [
    Stage("P", "Data & processing", "How we turn the spreadsheets into clean telemetry"),
    Stage("L", "Labels & what counts as normal", "Which data we treat as healthy, and how normal ranges are learned"),
    Stage("D", "Detection rules", "When a reading or pattern is called a problem"),
    Stage("M", "Machine learning", "What the ML model learns and when it is trusted"),
    Stage("V", "5-minute verdicts", "How each window becomes normal / eclipse-related / anomaly"),
    Stage("T", "Testing & scores", "Why the scores mean what we say they mean"),
    Stage("G", "Diagnosis", "How alarms are grouped, explained and given a confidence"),
    Stage("S", "Solutions & evidence", "Where the suggested fixes and their citations come from"),
    Stage("I", "Instant (live) detection", "What changes when data is processed as it arrives"),
    Stage("R", "Response & recovery", "How the fix after an alarm is simulated"),
]

A = Assumption
ASSUMPTIONS: list[Assumption] = [
    # ---------------------------------------------------------------- P: data & processing
    A("P1", "Each spreadsheet sheet is one continuous recording (about one orbit; a few are shorter or ~2 orbits).",
      "Sheets have a running sample counter and a regular 5 s (BIRDS-3) or ~10 s (Tsuru) spacing; every sheet "
      "shows at most one or two eclipse cycles.",
      "Gaps inside a sheet would look like sudden jumps and could raise false alarms; we would need to split sheets.",
      "checked"),
    A("P2", "The dataset's conversion from raw sensor codes to volts, mA and °C is correct.",
      "It is the conversion published with the dataset; converted values sit in physically sensible ranges "
      "(bus ~4.5–5.7 V, NiMH battery 3.9–4.2 V).",
      "All thresholds would be shifted by the same error; relative patterns (dead panel, eclipse) would still work.",
      "judgement"),
    A("P3", "The raw hex column is the source of truth: a blank raw cell means the reading is missing, even if "
            "the converted column shows 0.",
      "Blank raw cells were converted to 0 by the spreadsheet formulas, which would otherwise look like a dead "
      "panel or a 0 °C battery.",
      "Thousands of fake zeros would create false 'dead panel' and 'cold battery' alarms.",
      "checked"),
    A("P4", "Battery codes FF and 00 are 'no valid reading' markers, not real values.",
      "FF converts to −22.68 °C and 00 to 0 °C, both appearing as isolated single samples between normal values.",
      "We would miss a real reading at exactly those values (very unlikely) or, if kept, raise false cold alarms.",
      "judgement"),
    A("P5", "Values outside physical limits are telemetry errors, not EPS faults (battery 3.0–4.35 V, panel "
            "0–6.5 V, panel current 0–1000 mA, battery temperature −40–60 °C, panel −60–110 °C).",
      "A 3S2P NiMH pack cannot exceed ~4.35 V; 1U panels can't deliver amps. Such values are isolated glitches.",
      "A true extreme event would be hidden as 'bad data' instead of raising an alarm.",
      "judgement"),
    A("P6", "A single sample that jumps away from both neighbours (battery voltage > 0.3 V, battery temperature "
            "> 5 °C) is a glitch and is removed.",
      "A battery can't change that fast and come straight back 5–10 s later; real changes are smooth.",
      "A genuine one-sample event would be lost (only current spikes are physically that fast, and they are kept).",
      "judgement"),
    A("P7", "Timestamps can be rebuilt from the sample counter and spacing where the clock column is broken "
            "(734 readings).",
      "The counter is continuous and the spacing is fixed per mission.",
      "Durations near the broken stretches could be slightly off; durations drive the confirmation times.",
      "checked"),
    A("P8", "Tsuru sheet names like 'March 28' are in 2021.",
      "Tsuru (BIRDS-4) was deployed in 2021; sheets are in calendar order.",
      "Only the dates shown change; detection uses relative time and is not affected.",
      "judgement"),
    A("P9", "The two Tsuru sheets 'Test1 w batt' and 'Test2 wo batt' are ground tests, not orbit data.",
      "Names, no eclipse cycle, and a missing battery in Test2.",
      "They are excluded from learning and scoring; if they were orbit data we'd lose 2 recordings, nothing more.",
      "checked"),
    A("P10", "Negative battery current means charging; positive means discharging.",
       "Current is negative whenever the panels are lit and the voltage is rising, and positive in eclipse.",
       "Every charging/discharging rule would be inverted.",
       "checked"),
    A("P11", "Sunlit = at least 2 panels above 2 V; anything else is eclipse (flicker shorter than 3 samples is "
             "smoothed out).",
       "Dark panels sit at ~1.3 V and lit ones at the 4.5–5.7 V bus; 2 panels tolerates one dead plus one stuck "
       "panel. Agrees with the battery charging in 99.75 % of sunlit readings.",
       "Sunlit/eclipse labels drive almost every threshold; mislabelled readings give wrong normal ranges.",
       "checked"),
    A("P12", "Panel current comes in steps of about 4.66 mA (one sensor step), so tiny differences are noise.",
       "Every panel current value is a multiple of ~4.66 mA.",
       "Tolerances set below one step would flag normal readings as frozen or changed.",
       "checked"),

    # ---------------------------------------------------------------- L: labels & normal
    A("L1", "The faulty panel on Raavana (open circuit) and Uguisu (degraded) is +Y.",
      "The paper reports one faulty panel each but doesn't name it; +Y is the only face that never reaches bus "
      "voltage on those satellites.",
      "Only the panel name in the messages would change; the fault is still detected from the data.",
      "judgement"),
    A("L2", "Apart from those two known faults, every on-orbit recording is healthy.",
      "No other faults are reported in the dataset paper, and the data shows no obvious problems.",
      "An unreported fault would be learned as 'normal', widening ranges and hiding similar faults.",
      "risk"),
    A("L3", "Four Tsuru recordings have an unclear operating mode (no eclipse, no charge cycle, or very short) "
            "and are left out of the normal ranges.",
      "They behave differently from all other recordings (flat battery temperature, no charge/discharge).",
      "If they were normal we lose a little data; if kept and abnormal they would distort the ranges.",
      "judgement"),
    A("L4", "Spikes and odd readings found during exploration are candidates for review, not confirmed faults.",
      "There are no fault labels in the dataset.",
      "Treating them as faults would inflate apparent detections on real recordings.",
      "judgement"),
    A("L5", "Normal ranges differ per satellite and per sunlit/eclipse, so they are learned for each combination "
            "(fleet-wide fallback when a group has < 500 readings).",
      "Panel temperature and current differ clearly between satellites and between sun and shadow.",
      "One shared range would be too wide for some satellites (missed faults) and too narrow for others.",
      "checked"),
    A("L6", "Normal range = the 0.1–99.9 % spread (+5 % margin) for stepped channels; median ± 4 × MAD for "
            "temperatures. Temperatures and battery voltage use one range for sun and shadow.",
      "Stepped current values break the MAD method; temperatures are smooth. Panels stay warm for minutes into "
      "eclipse, so regime-specific temperature ranges would false-alarm at every sunset.",
      "Too tight: false alarms. Too wide: missed slow drifts. The margin was tuned on training data only.",
      "judgement"),
    A("L7", "Readings within 60 s of entering or leaving eclipse are ignored by sun/shadow-sensitive rules.",
      "Panels and battery take a minute to settle at each transition.",
      "A fault starting exactly at sunset or sunrise is caught up to a minute later.",
      "judgement"),

    # ---------------------------------------------------------------- D: detection
    A("D1", "The satellites spin, so every face sees the Sun within 10–15 minutes of sunlight.",
      "In every healthy recording each panel reaches bus voltage within a 10-minute window.",
      "A satellite pointed steadily would make a shaded face look dead (false 'dead panel').",
      "checked"),
    A("D2", "Dead panel = it never reaches 2 V for 10 min of sunlight while others exceed 4 V (lasting ≥ 2 min). "
            "Weak panel = its peak stays below 80 % of the others' (≥ 5 min).",
      "Matches the two real faults: Raavana +Y ~0 V, Uguisu +Y capped ~3.1 V.",
      "A softer degradation (e.g. 90 %) would not be flagged by the rule (ML may still see it).",
      "judgement"),
    A("D3", "Frozen sensor = the reading barely changes over 15 min of sunlight (spread < 10 mA or 0.05 V) while "
            "the other panels swing; flat-at-dark readings don't count.",
      "Healthy panels swing by hundreds of mA as the satellite spins.",
      "A sensor frozen at a plausible value for less than ~15 min is not caught.",
      "judgement"),
    A("D4", "Battery and current limits: discharge > 700 mA, charge < −800 mA, voltage < 3.85 V (critical "
            "3.70 V), battery temperature > 40 °C or charging below 0 °C, panel > 55 °C (critical 80 °C).",
      "Set from NiMH data-sheet practice and the healthy data (eclipse load ~250 mA, charge peaks ~−650 mA, "
      "panels peak ~50 °C).",
      "These are not the mission's official limits; real limits could be tighter or looser.",
      "risk"),
    A("D5", "Battery current ≈ load − 1.14 × panel supply; if more than 150 mA is missing for 2 min in "
            "sunlight, the charge path is faulty.",
      "Fitted on healthy recordings (ratio 1.13–1.16, error p99 ~110–136 mA).",
      "A satellite whose load changes a lot (e.g. a radio transmitting) could trigger it.",
      "judgement"),
    A("D6", "An eclipse longer than 38 minutes is abnormal.",
      "Longest possible eclipse at ~400 km is ~36 min; healthy ones reach ~35.4 min.",
      "A lower orbit late in life would have slightly longer eclipses.",
      "checked"),
    A("D7", "A recording with no eclipse is information only, not an alarm.",
      "At high Sun angle (beta) a satellite can stay in sunlight for a whole orbit.",
      "A real 'no shadow' sensing failure is only reported as info.",
      "judgement"),
    A("D8", "Problems must last a minimum time to count (from 10 s for low voltage up to 5 min for a weak panel); "
            "short blips are ignored, except current spikes.",
      "Avoids alarms from single noisy readings.",
      "Brief real faults (an intermittent connector) can be missed.",
      "risk"),
    A("D9", "Hits closer than 60 s (120 s for current pulses) are merged into one event, and a broad alarm is "
            "dropped when a more specific rule explains the same data.",
      "One fault should give one alarm, not dozens.",
      "Two different faults close together could be shown as one.",
      "judgement"),

    # ---------------------------------------------------------------- M: ML
    A("M1", "The ML model (virtual sensors: each channel predicted from the others) learns normal behaviour from "
            "the 20 training recordings only.",
      "Keeping test recordings out means scores are measured on data the model never saw.",
      "18 of the 20 are Tsuru, so the model knows BIRDS-3 satellites less well.",
      "risk"),
    A("M2", "ML alarms are only added where no rule already fired (hybrid).",
      "Rules are explainable and more precise; ML fills gaps (slow drifts, subtle changes).",
      "If ML is right and a rule is wrong at the same spot, the ML signal is hidden.",
      "judgement"),
    A("M3", "The ML alarm threshold is set from out-of-fold errors on training data, smoothed and scaled per channel.",
      "In-sample errors are too small (too many alarms); one global threshold was too loose.",
      "On a satellite unlike the training ones, normal errors are larger and false alarms rise.",
      "judgement"),
    A("M4", "Small sensor gain errors and slow battery-temperature drifts are partly undetectable.",
      "A 5–10 % gain change sits inside normal variation; caught live in only ~61–64 % of runs.",
      "These faults would go unnoticed for longer in operation.",
      "risk"),

    # ---------------------------------------------------------------- V: verdicts
    A("V1", "Each 5-minute window gets one verdict: anomaly if any alarm overlaps it; otherwise eclipse-related "
            "if ≥ 50 % is in shadow or the panels are dimmed; otherwise normal.",
      "5 minutes is short enough to locate a fault and long enough to judge shadow.",
      "A window that is half fault and half normal counts fully as anomaly.",
      "judgement"),
    A("V2", "Dimming = the 3-minute average panel supply falls below 65 % of the recording's sunlit median.",
      "Healthy recordings never drop below ~71 %; a partial shadow (penumbra) or tumbling causes dimming.",
      "A degraded panel could be read as dimming (and called eclipse-related) instead of an anomaly.",
      "judgement"),
    A("V3", "A dead or weak panel stays an anomaly for the rest of the recording once detected (latched).",
      "Hardware doesn't repair itself; in shadow the panel can't be judged, but it is still broken.",
      "A panel that genuinely recovered would keep being shown as faulty.",
      "judgement"),
    A("V4", "The true 'eclipse' answer comes from the same sunlit/eclipse rule the system uses.",
      "The dataset has no independent eclipse times (no absolute timestamps).",
      "The eclipse score is partly circular: it shows we don't call shadow a fault, not that shadow is found "
      "exactly.",
      "risk"),

    # ---------------------------------------------------------------- T: testing
    A("T1", "Inserted faults resemble real faults.",
      "Each one copies the physics of a known failure (open circuit, latch-up, stuck ADC, …) with random size, "
      "time and place.",
      "We designed both the faults and the detectors, so scores are likely optimistic.",
      "risk"),
    A("T2", "The 14 test recordings are all Tsuru.",
      "Tsuru has by far the most clean recordings; BIRDS-3 clean recordings were needed for training.",
      "Scores mostly describe Tsuru; BIRDS-3 performance is less certain.",
      "risk"),
    A("T3", "Training and testing are split by whole recording, never by row.",
      "Rows from the same orbit are nearly identical; mixing them would leak answers into training.",
      "-",
      "checked"),
    A("T4", "Every threshold and margin was tuned on training recordings only.",
      "Tuning on test data would make test scores meaningless.",
      "-",
      "checked"),
    A("T5", "Only 2 real faults exist (both +Y panels), seen in 5 recordings.",
      "That is what the dataset contains.",
      "Real-fault performance rests on very little evidence.",
      "risk"),
    A("T6", "Harmless events (partial shadow, tumbling, small noise) are inserted to test false alarms.",
      "A good detector must stay quiet when nothing is wrong.",
      "Real harmless events we didn't think of could still cause false alarms.",
      "judgement"),

    A("T7", "The clean recordings are split at random (fixed seed 7): 40 % for testing, the rest for learning. "
            "That gave 20 learning and 14 test recordings.",
      "A random split avoids picking easy test cases; the fixed seed makes every result reproducible.",
      "One split only (no cross-validation): another random split would give somewhat different scores.",
      "judgement"),
    A("T8", "A recording counts as clean only if it is from orbit, not suspect, not from a satellite with a known "
            "fault (Raavana, Uguisu) and has no real alarm.",
      "Only clean recordings can teach 'normal' and serve as a fault-free base for inserted faults.",
      "This removes all Raavana and Uguisu data from learning, so their behaviour is learned less well; it is "
      "also why the test set ended up all Tsuru.",
      "judgement"),

    # ---------------------------------------------------------------- G: diagnosis
    A("G1", "Alarms close in time and on related channels belong to one problem (incident).",
      "One fault usually shows on several channels (e.g. a dead panel and less charging).",
      "Two unrelated problems at the same time would be grouped together.",
      "judgement"),
    A("G2", "Evidence checks (e.g. 'other panels fine', 'battery still charges') are physics-based tests of the "
            "suspected cause.",
      "They mirror what an engineer would check first.",
      "They are hypotheses, not proof; an unusual fault can pass the wrong checks.",
      "judgement"),
    A("G3", "Confidence (high/medium/low) is a heuristic: how many checks passed and how consistent the alarms are.",
      "There are no labelled real incidents to calibrate it against.",
      "'High' does not mean a measured probability.",
      "risk"),
    A("G4", "Repeating current pulses at regular intervals suggest a scheduled load (radio, payload), not a fault.",
      "Operations often run on fixed schedules.",
      "A real periodic fault could be explained away.",
      "judgement"),
    A("G5", "The 'likely cause' is right for inserted faults largely by construction.",
      "The cause rules know the shapes of the faults we insert.",
      "Cause accuracy on real, unseen faults is unknown.",
      "risk"),

    # ---------------------------------------------------------------- S: solutions
    A("S1", "The knowledge base is written by the project (handbook, system facts, eclipse notes), based on "
            "public EPS practice.",
      "No mission operations manual is available.",
      "Suggested actions are generic good practice, not the mission's approved procedures.",
      "judgement"),
    A("S2", "Every suggested solution must cite passages from the knowledge base and the evidence checks.",
      "Keeps suggestions grounded; uncited claims are removed.",
      "-",
      "checked"),
    A("S3", "Without an API key, an offline generator builds the solution from the playbook and evidence only.",
      "The app must work without internet access.",
      "Offline suggestions are less tailored but use the same sources.",
      "checked"),
    A("S4", "A human approves every action; the system only suggests.",
      "Commands to a spacecraft need operator review.",
      "-",
      "checked"),
    A("S5", "The files have no absolute start times, so exact eclipse timing (or a lunar eclipse) can't be "
            "computed; lunar eclipses barely change sunlight in low orbit.",
      "Only relative time is stored per sheet.",
      "We can't cross-check eclipses with an orbit calculator.",
      "checked"),

    # ---------------------------------------------------------------- I: live
    A("I1", "Live mode replays recorded data in order as if it were arriving now.",
      "The real satellites store data on board and send it at ground-station passes; true live detection would "
      "run on board or on each download.",
      "Real alarm times on the ground also include the wait for the next pass.",
      "judgement"),
    A("I2", "At each update the system uses only the data received so far; the normal ranges were learned "
            "beforehand.",
      "That is all a real system would have.",
      "-",
      "checked"),
    A("I3", "An alarm is raised only once a problem is confirmed: it lasts the rule's minimum time and at least 2 "
            "consecutive readings. Before that it is shown as 'watching'.",
      "Avoids alarming on a single noisy reading.",
      "The confirmation wait adds delay (by design).",
      "checked"),
    A("I4", "Time to alarm is counted from when the fault started and rounded up to the next update (default "
            "60 s).",
      "Updates arrive in steps.",
      "Faster updates would show slightly shorter times.",
      "checked"),
    A("I5", "Live mode uses the rules only; the ML model runs on complete recordings.",
      "The ML smoothing needs data on both sides of a reading.",
      "Slow drifts that only ML sees are caught later (or only in whole-orbit analysis).",
      "judgement"),
    A("I6", "For the newest readings, sunlit/eclipse can't use future readings, so the first minute after sunrise "
            "or sunset is less certain.",
      "Smoothing normally looks at neighbours on both sides.",
      "A brief wrong regime label can delay or briefly change a status.",
      "judgement"),
    A("I7", "Before the first eclipse is seen, the satellite's normal load is assumed to be 250 mA.",
      "The load is measured in eclipse; 250 mA is the healthy fleet value.",
      "A satellite with a very different load could get an early charge-path alarm or miss one.",
      "judgement"),

    # ---------------------------------------------------------------- R: response & recovery
    A("R1", "The fix is simulated: from the moment of the response, the inserted fault is removed from the data, "
            "at once or gradually.",
      "For inserted faults we know exactly what the healthy data would have been.",
      "Real recoveries can be partial, slower, or cause side effects; the simulation is the best case.",
      "risk"),
    A("R2", "Who responds follows common spacecraft practice (FDIR): on board for fast, simple, reversible "
            "actions (current limiter, load shedding, heater thermostat, sensor watchdog); ground operator for "
            "anything needing judgement or a command.",
      "That is how small satellites are typically designed.",
      "BIRDS satellites may not have all these on-board protections; the real split is mission-specific.",
      "judgement"),
    A("R3", "On-board responses act at the next update after the alarm.",
      "Automatic protections react in seconds.",
      "-",
      "judgement"),
    A("R4", "The operator's command reaches the satellite at a chosen 'next ground pass' 2–20 minutes after the "
            "alarm, instead of the real wait for a pass.",
      "Real passes are hours apart; that wouldn't fit in one recording.",
      "Real recovery times on the ground are much longer than shown.",
      "risk"),
    A("R5", "Gradual recoveries: panel temperature τ ≈ 6 min, battery voltage after load shedding τ ≈ 3 min, "
            "battery temperature τ ≈ 8 min.",
      "Typical thermal and electrochemical time constants for a 1U CubeSat.",
      "Real recovery could be faster or slower; 'resolved' would come at a different time.",
      "judgement"),
    A("R6", "The problem counts as resolved after 3 updates in a row with no active alarm after the response.",
      "One clean reading is not enough; 3 minutes of normal data is a reasonable confirmation.",
      "A fault that comes back later is reported as resolved and then alarms again.",
      "judgement"),
    A("R7", "Hardware faults (dead or weak panel, longer eclipse) can't be repaired in orbit: they are mitigated "
            "(acknowledged, power budget re-planned) and the data stays faulty.",
      "There is no way to repair a panel in space.",
      "-",
      "checked"),
    A("R8", "If the response doesn't clear the alarm within 3 updates, the problem is escalated. If the fault "
            "stops by itself, it is shown as 'cleared', not 'resolved'.",
      "We must not give the fix credit it didn't earn.",
      "-",
      "judgement"),
    A("R10", "The live mission runs 60 times faster than real time (1 second = 1 minute) and never waits for "
             "the operator. A ticket with no response before the recording ends counts as not resolved.",
      "A real satellite keeps flying whatever the ground does; 60× makes a ~90-minute orbit fit in ~90 seconds.",
      "Real operators have hours, not seconds, between passes; the demo puts them under much more time "
      "pressure than real operations.",
      "judgement"),
    A("R13", "In the live mission, faults the ground operator fixes (overheating, frozen sensor, broken charge "
             "path) last until they are fixed instead of ending by themselves. A command that arrives after the "
             "problem has stopped gets no credit (shown as 'cleared by itself').",
      "A real fault doesn't go away because the operator is slow; the benchmark keeps its short faults so its "
      "scores are unchanged.",
      "The live mission and the benchmark insert slightly different versions of these three faults.",
      "judgement"),
    A("R11", "The diagnosis and suggested fix sent to the operator use only the data received up to the alarm "
             "(rule alarms, evidence checks on that data, knowledge-base search).",
      "That is all a real operator would have at that moment.",
      "Evidence that only appears later (e.g. a dead panel confirmed after an out-of-range alarm) is not in "
      "the first ticket.",
      "checked"),
    A("R12", "Notifications appear in the app only (a badge on the Ground operator menu entry and a pop-up); no "
             "email or phone message is sent.",
      "Keeps the demo self-contained and offline.",
      "A real operations centre would page the on-call operator.",
      "judgement"),
    A("R9", "Real recordings can only be watched and acknowledged; no fix is simulated.",
      "We don't know what the healthy data would have been.",
      "-",
      "checked"),
]


def by_stage() -> dict[str, list[Assumption]]:
    out: dict[str, list[Assumption]] = {s.code: [] for s in STAGES}
    for a in ASSUMPTIONS:
        out[a.stage].append(a)
    return out


def to_markdown() -> str:
    lines = ["# EPS Guard: assumptions", "",
             "✅ checked against the data or the dataset paper · 🟡 our judgement · ⚠️ a real risk", ""]
    groups = by_stage()
    for s in STAGES:
        lines += [f"## {s.code}. {s.title}", f"_{s.question}_", ""]
        for a in groups[s.code]:
            icon = STATUS[a.status][0]
            lines += [f"### {icon} {a.id}. {a.text}", f"- **Why:** {a.why}"]
            if a.if_wrong and a.if_wrong != "-":
                lines.append(f"- **If wrong:** {a.if_wrong}")
            lines.append("")
    return "\n".join(lines)
