import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout

from analyze import analyze_session, export, load_settings, main, read_log


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.log = self.root / "events_example.jsonl"
        self.events = [
            dict(event="session_start", participant_id="P01", condition="ai", t_rel=0,
                 config={"fake_secret": "DO_NOT_EXPORT"}, workflow_steps=[{"completion": "talk"}, {"instruction": "place"}]),
            dict(event="step_start", activity="tutorial", step_id="step_01", t_rel=1),
            dict(event="participant_utterance", text="Please help, please. Thank you! Thanks.", t_rel=2),
            dict(event="robot_utterance", text="Please press check. Thank you!", t_rel=3),
            dict(event="bumper", action="press", accepted=True, robot_state="idle", t_rel=4),
            dict(event="bumper", action="release", t_rel=4.1),
            dict(event="bumper", action="press", accepted=False, robot_state="speaking", t_rel=5),
            dict(event="talk_sensor", action="touch", accepted=True, robot_state="idle", t_rel=6),
            dict(event="step_check_result", activity="tutorial", step_id="step_02", result={"verdict": "yes"},
                 vision={"mode": "controls_tutorial"}, t_rel=7),
            dict(event="step_start", activity="tutorial", step_id="step_03", t_rel=8),
            dict(event="step_check_result", activity="tutorial", step_id="step_03", result={"verdict": "no"}, t_rel=9),
            dict(event="step_check_result", activity="tutorial", step_id="step_03", result={"verdict": "uncertain"}, t_rel=10),
            dict(event="step_check_result", activity="tutorial", step_id="step_03", result={"verdict": "yes"}, t_rel=11),
            dict(event="session_end", end_reason="workflow_complete", session_duration_s=12, t_rel=12),
        ]
        self.write_log()

    def write_log(self):
        self.log.write_text("\n".join(json.dumps(e) for e in self.events), encoding="utf-8")

    def test_participant_phrases_exclude_robot_and_word_boundaries(self):
        result = analyze_session(self.log)
        s = result["summary"]
        self.assertEqual(s["observed_speech_please"], 2)
        self.assertEqual(s["observed_speech_thank_you"], 1)
        self.assertEqual(s["observed_speech_thanks"], 1)
        self.assertIsNone(s["interview_speech_please"])
        self.assertTrue(any(m["excerpt"].startswith("Please help") for m in result["matches"]))
        self.assertFalse(any(r["role"] == "robot" for name in ("utterances", "speech", "matches") for r in result[name]))
        self.events[2]["text"] = "displeased thanksgiving"
        self.write_log()
        self.assertEqual(analyze_session(self.log)["summary"]["observed_speech_please"], 0)

    def test_interview_is_separate_and_researcher_not_counted_as_participant(self):
        interview = self.root / "interview.txt"
        interview.write_text("Researcher: Please tell me more.\nParticipant: Thank you.\nI enjoyed it.\nNAO: Please.\nSpeaker X: Thanks.\n", encoding="utf-8")
        result = analyze_session(self.log, interview)
        self.assertFalse(any(r["role"] == "robot" for r in result["utterances"]))
        self.assertEqual(result["summary"]["interview_speech_please"], 0)
        self.assertEqual(result["summary"]["interview_speech_thank_you"], 1)
        self.assertEqual(result["summary"]["observed_speech_please"], 2)
        self.assertTrue(any("Speaker X" in w for w in result["warnings"]))
        self.assertTrue(all(u["activity"] == "post_study_interview" for u in result["utterances"] if u["source"] == "post_study_interview"))

    def test_checks_distinguish_control_practice_and_construction(self):
        s = analyze_session(self.log)["summary"]
        self.assertEqual(s["control_practice_checks"], 1)
        self.assertEqual(s["construction_checks"], 3)
        self.assertEqual(s["unique_construction_steps_passed"], 1)
        self.assertEqual(s["planned_construction_steps"], 1)
        self.assertEqual(s["check_presses_total"], 2)
        self.assertEqual(s["check_presses_ignored"], 1)

    def test_missing_end_is_unknown_not_false_completion(self):
        self.events.pop()
        self.write_log()
        result = analyze_session(self.log)
        self.assertIsNone(result["summary"]["completed"])
        self.assertIsNone(result["summary"]["session_duration_s"])

    def test_json_array_and_wrapped_events(self):
        for content in (self.events, {"events": self.events}):
            self.log.write_text(json.dumps(content), encoding="utf-8")
            self.assertEqual(len(read_log(self.log)[0]), len(self.events))

    def test_malformed_records_are_strict_unless_explicitly_skipped(self):
        with self.log.open("a") as f:
            f.write("\n{broken")
        with self.assertRaises(ValueError):
            analyze_session(self.log)
        self.assertTrue(any("Skipped invalid" in w for w in analyze_session(self.log, skip_invalid=True)["warnings"]))

    def test_csv_export_escapes_formulas_and_html_and_excludes_config(self):
        self.events[2]["text"] = '=HYPERLINK("bad") <script>alert(1)</script> please'
        self.write_log()
        result = analyze_session(self.log)
        export([result], self.root / "out", load_settings())
        with (self.root / "out/utterances.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertTrue(rows[0]["text"].startswith("'="))
        self.assertNotIn("DO_NOT_EXPORT", (self.root / "out/analysis.json").read_text())
        report = (self.root / "out/report.html").read_text()
        self.assertNotIn("<script>", report)
        self.assertIn("&lt;script&gt;", report)

    def test_manifest_paths_relative_to_manifest_and_duplicate_detection(self):
        manifest = self.root / "sessions.csv"
        manifest.write_text("log,interview\nevents_example.jsonl,\n", encoding="utf-8")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--manifest", str(manifest), "--out", str(self.root / "manifest_out")]), 0)
            self.assertEqual(main([str(self.log), str(self.log), "--out", str(self.root / "duplicate_out")]), 1)

    def test_output_is_not_overwritten(self):
        result = analyze_session(self.log)
        export([result], self.root / "out", load_settings())
        with self.assertRaises(ValueError):
            export([result], self.root / "out", load_settings())

    def test_robot_dialogue_is_absent_from_every_export(self):
        self.events[3]["text"] = "RobotOnlyPhrase7832 please thanks"
        self.write_log()
        result = analyze_session(self.log)
        export([result], self.root / "participant_only", load_settings())
        for path in (self.root / "participant_only").iterdir():
            self.assertNotIn("RobotOnlyPhrase7832", path.read_text(encoding="utf-8-sig"))

    def test_duplicate_results_are_rejected_for_gui_and_cli(self):
        result = analyze_session(self.log)
        with self.assertRaisesRegex(ValueError, "Duplicate session"):
            export([result, result], self.root / "duplicate_export", load_settings())

    def test_custom_speaker_alias_and_timestamp(self):
        settings = load_settings()
        settings["speaker_aliases"]["Speaker 2"] = "participant"
        interview = self.root / "interview.txt"
        interview.write_text("[00:04] Speaker 2: Please help.\n", encoding="utf-8")
        result = analyze_session(self.log, interview, settings)
        self.assertEqual(result["summary"]["interview_speech_please"], 1)
        self.assertEqual(result["utterances"][-1]["timestamp"], "00:04")

    def test_interview_zip_selects_matching_participant_without_extracting(self):
        archive = self.root / "interviews.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("participant01.txt", "Interviewer: Thanks.\nParticipant: Please.\n")
            z.writestr("participant02.txt", "Participant: Thanks.\n")
        result = analyze_session(self.log, archive)
        self.assertEqual(result["summary"]["interview_file"], "participant01.txt")
        self.assertEqual(result["summary"]["interview_speech_please"], 1)
        self.assertFalse((self.root / "participant01.txt").exists())
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--interview", str(archive), "--out", str(self.root / "interviews_out")]), 0)
        report = json.loads((self.root / "interviews_out/analysis.json").read_text())
        self.assertEqual(len(report["sessions"]), 2)
        for session in report["sessions"]:
            self.assertFalse(session["summary"]["trial_log_available"])
            self.assertIsNone(session["summary"]["construction_checks"])
            self.assertIsNone(session["summary"]["observed_speech_please"])

    def test_mismatched_interview_id_is_rejected(self):
        path = self.root / "participant02.txt"
        path.write_text("Participant: Please.")
        with self.assertRaisesRegex(ValueError, "identifies P02"):
            analyze_session(self.log, path)


if __name__ == "__main__":
    unittest.main()
