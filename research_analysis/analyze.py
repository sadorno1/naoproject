"""Offline NAO log and post-study interview analyzer. Python 3.10+, standard library only."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
from dataclasses import dataclass
import hashlib
import html
import json
from pathlib import Path
import re
import statistics
import zipfile

VERSION = "1.0.0"
PHRASES = {
    "please": r"\bplease\b",
    "thank_you": r"\bthank\s+you\b",
    "thanks": r"\bthanks\b",
    "sorry": r"\bsorry\b|\bi\s+apologi[sz]e\b",
    "greeting": r"\b(?:hello|hi|hey)\b",
}
TOPICS = {
    "request_for_help": r"\bhelp\b|\b(?:could|can|would) you\b",
    "confusion": r"\bconfus\w*\b|\bdon['’]?t understand\b|\bunclear\b",
    "ease_or_difficulty": r"\beasy\b|\beasier\b|\bdifficult\b|\bhard\b",
    "trust_or_accuracy": r"\btrust\w*\b|\baccura\w*\b|\bwrong\b|\bcorrect\b",
    "emotion_or_enjoyment": r"\bfrustrat\w*\b|\benjoy\w*\b|\bfun\b|\bannoy\w*\b",
    "human_or_robot_identity": r"\bhuman\b|\bperson\b|\balive\b|\brobot\b|\bartificial intelligence\b",
}
ALIASES = {
    "participant": "participant", "user": "participant", "subject": "participant",
    "interviewee": "participant", "robot": "robot", "nao": "robot",
    "interviewer": "researcher", "researcher": "researcher", "experimenter": "researcher",
}
BASE = ("session_id", "participant_id", "condition")


@dataclass
class InterviewText:
    name: str
    text: str
    sha256: str


def participant_key(value):
    match = re.fullmatch(r"(?:participant|p)[ _-]*0*(\d+)", value, re.I)
    return "P" + str(int(match.group(1))).zfill(2) if match else None


def interview_sources(path):
    if isinstance(path, InterviewText):
        return [path]
    path = Path(path)
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            members = [m for m in archive.infolist() if not m.is_dir() and m.filename.lower().endswith(".txt") and "__MACOSX" not in m.filename]
            if not members or any(m.file_size > 10_000_000 for m in members) or sum(m.file_size for m in members) > 50_000_000:
                raise ValueError("Interview ZIP needs text files totaling no more than 50 MB (10 MB per file)")
            return [InterviewText(Path(m.filename).name, data.decode("utf-8-sig"), hashlib.sha256(data).hexdigest())
                    for m in members for data in [archive.read(m)]]
    data = path.read_bytes()
    return [InterviewText(path.name, data.decode("utf-8-sig"), hashlib.sha256(data).hexdigest())]


def digest(path):
    if isinstance(path, InterviewText):
        return path.sha256
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_settings(path=None):
    settings = {"phrases": dict(PHRASES), "topics": dict(TOPICS), "speaker_aliases": dict(ALIASES)}
    if path:
        custom = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        for name in settings:
            if name in custom:
                if not isinstance(custom[name], dict):
                    raise ValueError(f"{name} must be an object")
                settings[name].update(custom[name])
    for group in ("phrases", "topics"):
        for name, pattern in settings[group].items():
            rx = re.compile(pattern, re.I)
            if rx.search(""):
                raise ValueError(f"Pattern {name} matches empty text")
    if any(role not in ("participant", "researcher", "robot", "unknown")
           for role in settings["speaker_aliases"].values()):
        raise ValueError("Speaker roles must be participant/researcher/robot/unknown")
    return settings


def read_log(path, skip_invalid=False):
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    warnings = []
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        records = []
        for line_number, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                records.append((line_number, json.loads(line)))
            except json.JSONDecodeError as e:
                if not skip_invalid:
                    raise ValueError(f"{path.name}, line {line_number}: invalid JSON") from e
                warnings.append(f"Skipped invalid JSON at line {line_number}; counts may be incomplete.")
    else:
        if isinstance(obj, dict) and isinstance(obj.get("events"), list):
            obj = obj["events"]
        records = list(enumerate(obj, 1)) if isinstance(obj, list) else [(1, obj)]
    events = []
    for line, record in records:
        if not isinstance(record, dict) or not isinstance(record.get("event"), str):
            if skip_invalid:
                warnings.append(f"Skipped non-event record {line}; counts may be incomplete.")
                continue
            raise ValueError(f"{path.name}, record {line}: expected an event object with an event field")
        events.append({**record, "_record": line})
    if not events:
        raise ValueError(f"{path.name}: no usable events")
    if sum(e["event"] == "session_start" for e in events) > 1:
        raise ValueError(f"{path.name}: contains multiple sessions; split it into one log per session")
    times = [e["t_rel"] for e in events if isinstance(e.get("t_rel"), (int, float))]
    if any(a > b for a, b in zip(times, times[1:])):
        warnings.append("Event times decrease in places; activity attribution follows file order.")
    return events, warnings


def speaker_role(label, settings):
    label = label.strip().casefold()
    aliases = {k.strip().casefold(): v for k, v in settings["speaker_aliases"].items()}
    if label in aliases:
        return aliases[label]
    if re.fullmatch(r"(?:participant|p)\s*0*\d+", label):
        return "participant"
    return "unknown"


def read_interview(path, settings):
    """Labeled text only; unlabeled or unrecognized speakers stay unknown, never guessed."""
    entries = []
    current = None
    source = interview_sources(path)[0]
    for number, raw in enumerate(source.text.splitlines(), 1):
        if not raw.strip():
            continue
        line = raw.strip()
        stamp = re.match(r"^\[?((?:\d{1,2}:)?\d{1,2}:\d{2}(?:[.,]\d+)?)\]?\s*", line)
        timestamp = stamp.group(1) if stamp else ""
        if stamp:
            line = line[stamp.end():]
        label = re.match(r"^([A-Za-z][A-Za-z0-9 _-]{0,50}):\s*(.*)$", line)
        if label:
            current = dict(record=number, speaker=label.group(1), role=speaker_role(label.group(1), settings),
                           text=label.group(2), timestamp=timestamp)
            entries.append(current)
        elif current is not None:
            current["text"] += " " + line
        else:
            entries.append(dict(record=number, speaker="unlabeled", role="unknown", text=line, timestamp=timestamp))
    return entries


def words(text):
    return len(re.findall(r"\b\w+(?:['’]\w+)*\b", text, re.UNICODE))


def analyze_session(log_path, interview=None, settings=None, skip_invalid=False):
    settings = settings or load_settings()
    events, warnings = read_log(log_path, skip_invalid) if log_path else ([], ["No robot log supplied; observed trial behavior is unavailable."])
    start = next((e for e in events if e["event"] == "session_start"), {})
    end = next((e for e in reversed(events) if e["event"] == "session_end"), {})
    if interview:
        sources = interview_sources(interview)
        zipped = not isinstance(interview, InterviewText) and Path(interview).suffix.lower() == ".zip"
        if len(sources) > 1 or (zipped and log_path):
            target = participant_key(str(start.get("participant_id", "")))
            sources = [s for s in sources if target and participant_key(Path(s.name).stem) == target]
            if len(sources) != 1:
                raise ValueError("Interview ZIP must contain exactly one filename matching this log's participant ID; use participant07.txt for P07")
        interview = sources[0]
        named_id = participant_key(Path(interview.name).stem)
        log_id = participant_key(str(start.get("participant_id", "")))
        if log_path and named_id and log_id and named_id != log_id:
            raise ValueError(f"Interview filename identifies {named_id}, but this log identifies {log_id}")
    identity = dict(session_id=digest(log_path or interview)[:16], participant_id=start.get("participant_id", participant_key(Path(interview.name).stem) if interview else None) or "unknown",
                    condition=start.get("condition", "unknown"))
    if log_path and not start:
        warnings.append("Missing session_start: participant and planned-step information may be unavailable.")
    if log_path and not end:
        warnings.append("Missing session_end: session may be interrupted; completion and duration are unknown.")
    summary = {**identity, "log_file": Path(log_path).name if log_path else "", "log_sha256": digest(log_path) if log_path else "",
               "interview_file": interview.name if interview else "",
               "interview_sha256": digest(interview) if interview else "", "event_count": len(events),
               "end_reason": end.get("end_reason", "not_recorded"),
               "session_duration_s": end.get("session_duration_s"),
               "task_duration_s": end.get("task_completion_time_s"), "dry_run": start.get("dry_run"),
               "completed": end.get("end_reason") in ("workflow_complete", "build_complete") if end else None,
               "trial_log_available": bool(log_path)}
    counts = Counter(e["event"] for e in events)
    summary.update({"check_requests": counts["check_start"], "check_errors": counts["check_error"],
                    "short_recordings_discarded": counts["recording_discarded"],
                    "feedback_errors": counts["feedback_error"], "logged_identity_questions": counts["identity_question"]})
    for name, event, action in (("check", "bumper", "press"), ("talk", "talk_sensor", "touch")):
        presses = [e for e in events if e["event"] == event and e.get("action") == action]
        summary[name + "_presses_total"] = len(presses)
        summary[name + "_presses_accepted"] = sum(e.get("accepted") is True for e in presses)
        summary[name + "_presses_ignored"] = sum(e.get("accepted") is False for e in presses)
        summary[name + "_presses_unknown_status"] = sum(e.get("accepted") is not True and e.get("accepted") is not False for e in presses)
        summary[name + "_presses_while_robot_speaking"] = sum(e.get("robot_state") == "speaking" for e in presses)
    holds = [e["held_s"] for e in events if e["event"] == "recording_stop" and isinstance(e.get("held_s"), (int, float))]
    summary["median_recording_hold_s"] = statistics.median(holds) if holds else None
    checks, utterances = [], []
    activity, step_id = "unknown", ""
    for e in events:
        if e["event"] == "step_start":
            activity, step_id = e.get("activity", activity), e.get("step_id", "")
        if e["event"] == "step_check_result":
            controls = (e.get("vision") or {}).get("mode") == "controls_tutorial"
            checks.append({**identity, "record": e["_record"], "time_s": e.get("t_rel"),
                           "activity": e.get("activity", activity), "step_id": e.get("step_id", step_id),
                           "check_number": e.get("check"), "check_type": "control_practice" if controls else "construction",
                           "verdict": (e.get("result") or {}).get("verdict", "unknown"),
                           "reason": (e.get("result") or {}).get("reason", "")})
        elif e["event"] == "check_result":
            checks.append({**identity, "record": e["_record"], "time_s": e.get("t_rel"),
                           "activity": "legacy", "step_id": "", "check_number": e.get("check"),
                           "check_type": "legacy", "verdict": "yes" if e.get("match") is True else "no",
                           "reason": "Legacy non-match can include uncertainty; inspect original diff."})
        if e["event"] in ("participant_utterance", "robot_utterance"):
            text = e.get("text") or ""
            if not isinstance(text, str):
                warnings.append(f"Record {e['_record']}: non-text utterance omitted.")
                continue
            utterances.append({**identity, "source": "robot_log", "record": e["_record"],
                               "time_s": e.get("t_rel"), "timestamp": e.get("t_wall", ""),
                               "role": "participant" if e["event"] == "participant_utterance" else "robot",
                               "speaker": "participant" if e["event"] == "participant_utterance" else "robot",
                               "activity": activity, "step_id": step_id, "text": text,
                               "cancelled": e.get("cancelled", False), "word_count": words(text)})
    if interview:
        for entry in read_interview(interview, settings):
            utterances.append({**identity, "source": "post_study_interview", "record": entry["record"],
                               "time_s": None, "timestamp": entry["timestamp"], "role": entry["role"],
                               "speaker": entry["speaker"], "activity": "post_study_interview", "step_id": "",
                               "text": entry["text"], "cancelled": False, "word_count": words(entry["text"])})
    construction = [c for c in checks if c["check_type"] == "construction"]
    summary["construction_checks"] = len(construction)
    summary["control_practice_checks"] = sum(c["check_type"] == "control_practice" for c in checks)
    for verdict in ("yes", "no", "uncertain"):
        summary["construction_" + verdict] = sum(c["verdict"] == verdict for c in construction)
    summary["unique_construction_steps_passed"] = len({(c["activity"], c["step_id"]) for c in construction if c["verdict"] == "yes"})
    summary["planned_construction_steps"] = sum(not s.get("completion") for s in start.get("workflow_steps", [])) if "workflow_steps" in start else None
    for stage in ("transcription", "playback_start", "vision_done"):
        values = [e["stages_s"][stage] for e in events if e["event"] == "latency"
                  and isinstance((e.get("stages_s") or {}).get(stage), (int, float))]
        summary["median_logged_latency_" + stage + "_s"] = statistics.median(values) if values else None
    if not log_path:
        metadata = {*BASE, "log_file", "log_sha256", "interview_file", "interview_sha256", "trial_log_available"}
        for key in set(summary) - metadata:
            summary[key] = None
    matches, speech_rows = [], []
    for source in ("robot_log", "post_study_interview"):
        for role in ("participant", "robot", "researcher", "unknown"):
            rows = [u for u in utterances if u["source"] == source and u["role"] == role]
            if not rows:
                continue
            total_words = sum(u["word_count"] for u in rows)
            speech = {**identity, "source": source, "role": role, "utterances": len(rows), "words": total_words}
            for group in ("phrases", "topics"):
                for name, pattern in settings[group].items():
                    hit_count = 0
                    for u in rows:
                        for match in re.finditer(pattern, u["text"], re.I):
                            hit_count += 1
                            matches.append({**identity, "source": source, "role": role, "record": u["record"],
                                            "group": group, "category": name, "matched_text": match.group(),
                                            "start_char": match.start(), "end_char": match.end(),
                                            "activity": u["activity"], "step_id": u["step_id"], "excerpt": u["text"]})
                    speech[group + "_" + name] = hit_count
                    if group == "phrases":
                        speech[name + "_per_100_words"] = round(100 * hit_count / total_words, 4) if total_words else None
            speech_rows.append(speech)
    for source, prefix in (("robot_log", "observed_speech"), ("post_study_interview", "interview_speech")):
        row = next((r for r in speech_rows if r["source"] == source and r["role"] == "participant"), None)
        summary[prefix + "_utterances"] = row["utterances"] if row else (0 if source == "robot_log" and log_path else None)
        for name in settings["phrases"]:
            summary[prefix + "_" + name] = row["phrases_" + name] if row else (0 if source == "robot_log" and log_path else None)
    unknown = sorted({u["speaker"] for u in utterances if u["source"] == "post_study_interview" and u["role"] == "unknown"})
    if unknown:
        warnings.append("Unassigned interview speakers excluded from participant counts: " + ", ".join(unknown))
    if not interview:
        warnings.append("No post-study interview provided. Interview measures are missing, not zero.")
    elif "\ufffd" in interview.text:
        warnings.append("The interview contains replacement characters; review the original transcript for encoding artifacts.")
    if log_path:
        warnings.append("Robot logs capture only recorded TALK speech, not everything said during the trial.")
    activity_rows = []
    for name in dict.fromkeys(c["activity"] for c in checks):
        rows = [c for c in construction if c["activity"] == name]
        activity_rows.append({**identity, "activity": name, "construction_checks": len(rows),
                              "yes": sum(c["verdict"] == "yes" for c in rows),
                              "no": sum(c["verdict"] == "no" for c in rows),
                              "uncertain": sum(c["verdict"] == "uncertain" for c in rows),
                              "unique_steps_passed": len({c["step_id"] for c in rows if c["verdict"] == "yes"})})
    return dict(summary=summary, speech=speech_rows, utterances=utterances, matches=matches,
                checks=checks, activities=activity_rows, warnings=warnings)


def csv_safe(value):
    #Keep spreadsheet programs from interpreting participant text as formulas.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_csv(path, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row)) or ["no_records"]
    with Path(path).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows({k: csv_safe(v) for k, v in row.items()} for row in rows)


def export(results, output, settings):
    ids = [r["summary"]["session_id"] for r in results]
    interviews = [r["summary"]["interview_sha256"] for r in results if r["summary"]["interview_sha256"]]
    if len(ids) != len(set(ids)) or len(interviews) != len(set(interviews)):
        raise ValueError("Duplicate session or interview in results; remove duplicate inputs before exporting")
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("Output folder is not empty; choose a new folder to preserve earlier results")
    output.mkdir(parents=True, exist_ok=True)
    tables = {"session_summary": [r["summary"] for r in results]}
    for key in ("speech", "utterances", "matches", "checks", "activities"):
        tables[key] = [row for result in results for row in result[key]]
    for name, rows in tables.items():
        write_csv(output / (name + ".csv"), rows)
    payload = dict(tool_version=VERSION, generated_at=datetime.now().astimezone().isoformat(),
                   settings=settings, sessions=results)
    (output / "analysis.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    sections = []
    def html_table(items, fields):
        header = "".join("<th>" + html.escape(k.replace("_", " ")) + "</th>" for k in fields)
        body = "".join("<tr>" + "".join("<td>" + html.escape(str(item.get(k, ""))) + "</td>" for k in fields) + "</tr>" for item in items)
        return "<table><thead><tr>" + header + "</tr></thead><tbody>" + body + "</tbody></table>"
    for result in results:
        s = result["summary"]
        rows = "".join(f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>" for k, v in s.items())
        warnings = "".join("<li>" + html.escape(w) + "</li>" for w in result["warnings"])
        language = html_table(result["speech"], ["source", "role", "utterances", "words", "phrases_please", "phrases_thank_you", "phrases_thanks", "phrases_sorry"])
        evidence = html_table(result["matches"][:1000], ["source", "role", "record", "group", "category", "matched_text", "excerpt"])
        sections.append(f"<h2>{html.escape(str(s['participant_id']))}</h2><ul>{warnings}</ul>"
                        f"<h3>Language by source and speaker</h3>{language}"
                        f"<details><summary>Review matched excerpts (up to 1,000; full list in matches.csv)</summary>{evidence}</details>"
                        f"<details><summary>Session metrics and provenance</summary><table>{rows}</table></details>")
    (output / "report.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>NAO research analysis</title>'
        '<style>body{font:16px system-ui;max-width:1100px;margin:40px auto;padding:20px}table{border-collapse:collapse;width:100%}'
        'th,td{padding:7px;border-bottom:1px solid #ddd;text-align:left;overflow-wrap:anywhere}th{width:45%}</style>'
        '<h1>NAO research analysis</h1><p>Observed trial behavior and post-study interview language are separate. '
        'Topic matches are review candidates, not validated qualitative codes or inferred attitudes. '
        'Open the CSV files for utterances and matched excerpts. No interviews are aligned to trial timestamps.</p>' + "".join(sections),
        encoding="utf-8")
    return output / "report.html"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="*", help="JSON/JSONL event files or folders of events_*.jsonl")
    parser.add_argument("--interview", help="speaker-labeled interview TXT or ZIP; with one log or alone for interview-only analysis")
    parser.add_argument("--manifest", help="CSV with log and optional interview columns; paths relative to the CSV")
    parser.add_argument("--settings", help="optional JSON phrase/topic patterns and speaker aliases")
    parser.add_argument("--out", default="results_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    parser.add_argument("--skip-invalid", action="store_true", help="skip malformed log records with warnings (default: stop)")
    args = parser.parse_args(argv)
    try:
        settings = load_settings(args.settings)
        jobs = []
        if args.manifest:
            if args.logs or args.interview:
                raise ValueError("Use either a manifest or log arguments, not both")
            base = Path(args.manifest).resolve().parent
            with open(args.manifest, encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    if not row.get("log"):
                        raise ValueError("Manifest needs a nonempty log column")
                    jobs.append((base / row["log"], base / row["interview"] if row.get("interview") else None))
        else:
            for item in args.logs:
                path = Path(item)
                if path.is_dir():
                    jobs.extend((p, None) for p in sorted(path.rglob("events_*.jsonl")))
                else:
                    jobs.append((path, None))
            if args.interview:
                if not jobs:
                    jobs = [(None, source) for source in interview_sources(args.interview)]
                elif len(jobs) != 1:
                    raise ValueError("--interview requires exactly one log; use a manifest for multiple sessions")
                else:
                    jobs[0] = (jobs[0][0], Path(args.interview))
        if not jobs:
            raise ValueError("No logs selected; supply a log, folder or --manifest")
        seen, seen_interviews, results = set(), set(), []
        for log, interview in jobs:
            key = digest(log or interview)
            if key in seen:
                raise ValueError("Duplicate log contents selected; remove the duplicate session entry")
            seen.add(key)
            result = analyze_session(log, interview, settings, args.skip_invalid)
            interview_hash = result["summary"]["interview_sha256"]
            if interview_hash and interview_hash in seen_interviews:
                raise ValueError("The same interview was attached more than once; attach it to one session only to avoid double counting")
            if interview_hash:
                seen_interviews.add(interview_hash)
            results.append(result)
        report = export(results, args.out, settings)
        print(f"Analyzed {len(results)} session(s). Open: {report.resolve()}")
        print("Participant counts from robot logs and post-study interviews are exported separately.")
        return 0
    except (OSError, ValueError, TypeError, KeyError, re.error, zipfile.BadZipFile) as e:
        print(f"Analysis stopped: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
