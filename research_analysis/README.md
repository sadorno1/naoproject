# NAO Research Analyzer

A portable, offline tool for NAO robot event logs and **post-study interview transcripts**. It runs separately from the robot program on Windows, Linux and macOS. It uses Python 3.10+ and the standard library: no pip installation, robot, NAOqi package, API key or cloud service is needed.

Copy this entire folder to another researcher's computer, or share the distribution ZIP. Keep actual research inputs and generated results in your chosen research-data location; they are not part of the distribution.

## What the two sources mean

- **Robot event log:** recorded behavior during the trial: TALK/check inputs, accepted/ignored presses, photo-check outcomes, recorded participant speech, completion and timing. Robot dialogue is omitted.
- **Post-study interview:** what participants said afterward. The tool counts participant interview language separately from interviewer language and from recorded trial speech. An interview account of an action is not counted as an observed trial action.

The tool does not align interview timestamps to trial timestamps. Never add the trial and interview counts together as if they measured the same interaction.

## File-picker interface

For a new checkout, install Git and Python 3.10+, then run:

```bash
git clone --branch main --single-branch https://github.com/sadorno1/naoproject.git
cd naoproject/research_analysis
```

For an existing checkout, open a terminal in its repository root and run:

```bash
git switch main
git pull --ff-only origin main
cd research_analysis
```

Participant logs and interview transcripts are supplied separately; GitHub contains the program and fictional examples. No `pip install` command is needed for this analyzer.

From this folder:

```bash
python gui.py
```

On Windows you can use `py gui.py`; on Linux/macOS use `python3 gui.py` if `python` is not available. Some Python builds omit Tkinter: use the command-line interface below if the window cannot open.

1. Select a robot event log (optional).
2. Select an optional post-study interview `.txt` or `.zip`.
3. Optionally expand **Customize coding settings** to select your own patterns and speaker aliases.
4. Choose where to save results and click **Analyze files**. The report opens in your browser; **Open latest report** reopens it afterward.

The desktop interface uses larger high-contrast text, spacious file-selection cards and a scrollable layout for smaller displays. Reports show key metrics first, with separate participant-trial and post-study language tables. Excerpts, data notes and source fingerprints can be expanded when needed.

**Robot dialogue is excluded** from the language tables, utterance exports and keyword matches. Button use, check outcomes and timing remain available. Interviewer language is kept separate from participant language and never included in participant counts.

At least one log or interview is required. With a log plus interview ZIP, the tool selects the single transcript whose filename matches the log's participant ID: `P07` maps to `participant07.txt`. Ambiguous or mismatched IDs stop processing rather than pairing arbitrarily. With no log, all text interviews in the ZIP are analyzed and trial measures remain blank/unknown. The ZIP is read in memory; no files are extracted.

## Command-line examples

From this folder, analyze one robot log before the interview is available:

```bash
python analyze.py /path/to/events_20261130_161223.jsonl --out results/P07_log_only
```

Attach a speaker-labeled post-study interview:

```bash
python analyze.py /path/to/events_20261130_161223.jsonl --interview /path/to/participant07.txt --out results/P07_paired
```

Or select P07's interview from a ZIP:

```bash
python analyze.py /path/to/events_20261130_161223.jsonl --interview /path/to/participant_transcripts.zip --out results/P07_paired_zip
```

Analyze all interviews in a ZIP without robot logs:

```bash
python analyze.py --interview /path/to/participant_transcripts.zip --out results/interviews_only
```

Analyze a directory of robot logs:

```bash
python analyze.py /path/to/data --out results/all_logs
```

Directory discovery includes `events_*.jsonl` recursively. Other JSON/JSONL filenames can be supplied explicitly. Supported JSON structures are one event object, an array of events, or `{"events": [...]}`; JSONL has one event object per line. Each event must have an `event` field. One session per log is required. Malformed input stops by default; `--skip-invalid` explicitly allows skipping malformed records and adds completeness warnings.

### Batch pairing with a manifest

Make a CSV like this, using paths relative to that CSV:

```csv
log,interview
logs/P07/events_20261130_161223.jsonl,interviews/participant07.txt
logs/P08/events_20261130_170000.jsonl,interviews/participant08.txt
logs/P14/events_20261130_180000.jsonl,
```

```bash
python analyze.py --manifest /path/to/sessions.csv --out results/batch
```

The log and interview association is explicit. Duplicate log contents or the same interview attached more than once are rejected to prevent accidental double counting. Different sessions with the same participant ID remain separate via a content-derived `session_id`. Attach a post-study interview to only one session in a batch. A directory of interviews is not automatically paired with logs.

## Interview format

```text
Interviewer: What did you notice about the robot?
Participant: It was easy to follow, but I was confused at first.

Interviewer: Thank you. Anything else?
Participant: Thanks for explaining the controls.
```

Blank lines are fine; subsequent unlabeled lines continue the preceding speaker's turn. Optional leading timestamps such as `[00:14] Participant: ...` are retained as interview timestamps only. UTF-8 text is supported. Default participant labels include Participant, User, Subject, Interviewee, P07 and Participant07. Interviewer, Researcher and Experimenter map to researcher. NAO/Robot labels are recognized so those turns can be omitted. Unknown labels and unlabeled opening text stay **unknown** and are excluded from participant counts, with a warning. Review the exported utterances before interpreting results.

For names such as Speaker 1/Speaker 2, configure them explicitly. Do not assume which speaker is the participant. `settings.example.json` demonstrates overrides; edit its mappings for your interviews before using:

```bash
python analyze.py /path/to/events.jsonl --interview /path/to/interview.txt --settings settings.example.json --out results/custom
```

## Exports

| File | Contents |
|---|---|
| `report.html` | Offline human-readable report, separated language counts and matched excerpts |
| `session_summary.csv` | One row per log/interview-only record; metadata, trial behavior and separate participant language counts |
| `speech.csv` | Phrase/topic occurrences and word counts by source and speaker role |
| `utterances.csv` | Text, source, role, record number, timing and trial activity where recorded |
| `matches.csv` | Every phrase/topic hit with exact matched text, character offsets and full utterance for review |
| `checks.csv` | Individual check outcomes and model reasons; tutorial control practice is distinct from construction |
| `activities.csv` | Construction check totals and distinct passed steps per activity |
| `analysis.json` | Results, warnings, complete coding settings, tool version and input SHA-256 hashes |

Open CSVs in Excel, LibreOffice, R, SPSS or Python. They are UTF-8 with a BOM. Spreadsheet-looking text beginning with `=`, `+`, `-` or `@` is prefixed with an apostrophe in CSV to prevent formula execution. `analysis.json` preserves the original text. HTML content is escaped. No original robot configuration, credentials, raw images or API settings are exported.

Output folders must be new or empty; existing results are never overwritten. Use another `--out` name when rerunning. In the GUI, every run makes a timestamped subfolder.

## Coding definitions and interpretation

The defaults count **literal occurrences**, case-insensitively with word boundaries:

- `please`: the word please.
- `thank_you`: the two-word phrase thank you (whitespace can vary).
- `thanks`: the word thanks, separate from thank_you. Their sum is a simple gratitude-expression count.
- `sorry`: sorry or I apologize/I apologise.
- `greeting`: hello, hi or hey.

Repeated expressions count separately. Words such as “displeased” or “thanksgiving” do not match please/thanks. Rates in `speech.csv` are occurrences per 100 words within that source and speaker role. Tokens are Unicode word sequences with optional apostrophes; this is a reproducible word-count convention, not a linguistic tokenizer.

Topic expressions flag candidate passages about help, confusion, ease/difficulty, trust/accuracy, emotion/enjoyment and human/robot identity. They are **not validated thematic codes, sentiment scores, attitude measurements or evidence of politeness intent**. Negation, quotes, sarcasm, reported speech and synonyms need researcher review. Overlapping categories are possible. Interview mentions of “thanks” describe interview language even when the participant quotes what they said during the trial. The tool never turns those mentions into observed trial counts.

`matches.csv` is an audit trail for manual checking and agreement between researchers. Customize `phrases`, `topics` and `speaker_aliases` in settings; overrides merge with defaults. Keep the exported settings/version/hash when reporting results, and use the same coding settings across participants.

### Observed trial metrics

- `check_presses_*` count logged bumper **presses**, not releases; accepted, ignored and unknown-status presses remain distinct.
- `talk_presses_*` count logged TALK touches, independent of which foot was configured at the time.
- `check_requests` counts `check_start` events. These may include the tutorial's control exercise.
- `construction_yes/no/uncertain` count the model's construction judgments, not independently verified participant correctness. Tutorial control captures are excluded.
- `unique_construction_steps_passed` counts distinct activity/step pairs with yes, not the number of retries. `planned_construction_steps` comes from the log's loaded plan when present.
- Session/task durations are copied from `session_end`. Missing end events leave duration/completion unknown; the last timestamp is not substituted.
- Latency medians use the stages already recorded by the robot software. They are cumulative from each logged stage timer's origin, not differences between adjacent stages or guaranteed user-perceived response times.
- `feedback_errors` count text-generation/fallback errors, not incorrect participant placements.
- Robot `robot_utterance` and `workflow_feedback` text are omitted from the language analysis. This does not remove the recorded interaction measures such as button presses, construction checks and latency.

The robot records only speech captured through TALK. A log with one utterance does not prove the participant said nothing else. Missing interviews, missing logs and unknown speakers are not silently coded as zero. Interview-only runs leave trial fields blank and condition unknown. No trial/interview time alignment or self-report-as-behavior inference is performed.

## Tests

From this folder:

```bash
python -m unittest -v test_analyze.py
```

Tests use fictional data and cover speaker separation, post-study/trial separation, phrase boundaries, malformed records, partial logs, check types, ZIP matching, duplicate selection and export behavior. The real input data and generated participant reports are not included in the portable ZIP or source control.
