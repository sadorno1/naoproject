"""Self-contained, responsive HTML report. No web libraries or remote assets."""
from html import escape

CSS = """
:root{color-scheme:light;--ink:#16283f;--muted:#4b6078;--line:#dce4ed;--blue:#235bc6}
*{box-sizing:border-box}body{margin:0;background:#f2f5f9;color:var(--ink);font:16px/1.65 system-ui,-apple-system,'Segoe UI',sans-serif}
header{background:#14283f;color:white;padding:42px max(24px,calc((100vw - 1160px)/2)) 34px}header p{color:#dbe6f4;max-width:760px;margin:10px 0 0}
h1{font-size:36px;line-height:1.2;margin:8px 0}h2{font-size:27px;margin:0}h3{font-size:19px;margin:26px 0 12px}
.eyebrow{font-size:12px;font-weight:750;letter-spacing:2px;text-transform:uppercase}main{max-width:1208px;margin:auto;padding:28px 24px 60px}
.toolbar,nav{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:22px}a{color:#174ea8;text-underline-offset:3px}.button,nav a{background:white;border:1px solid #cad7e8;padding:9px 16px;border-radius:9px;text-decoration:none;font-weight:650}
.note{background:#e8f0fe;border-left:4px solid var(--blue);border-radius:8px;padding:16px 20px;margin:0 0 26px;color:#203f68}
.participant{background:white;border:1px solid var(--line);border-radius:16px;padding:28px;margin:24px 0;box-shadow:0 3px 12px #15294206;scroll-margin-top:18px}
.participant-head{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}.tag{background:#eaf0f8;color:#314d72;border-radius:30px;padding:5px 12px;font-size:13px;font-weight:650}
.cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin:22px 0}.stat{border:1px solid var(--line);background:#f8fafc;padding:16px;border-radius:11px}.stat strong{display:block;font-size:28px;line-height:1.4}.stat span{font-size:13px;color:var(--muted)}
.scroll{max-width:100%;overflow:auto;border:1px solid var(--line);border-radius:10px}table{width:100%;border-collapse:collapse;font-size:14px}th,td{padding:12px 15px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}th{background:#edf2f8;font-size:12px;letter-spacing:.25px;white-space:nowrap;color:#354e6d}tbody tr:last-child td{border-bottom:0}tbody tr:nth-child(even){background:#f8fafc}td{min-width:75px}td.excerpt{min-width:300px;max-width:620px;white-space:normal;overflow-wrap:anywhere}
details{border:1px solid var(--line);border-radius:10px;margin-top:16px;padding:0 16px}summary{cursor:pointer;font-weight:650;padding:15px 0}details .scroll{margin-bottom:16px}.warnings{font-size:14px;color:var(--muted);margin-top:16px}.warnings li{margin:5px 0}.metadata th{white-space:normal;width:42%}.metadata td{overflow-wrap:anywhere;max-width:600px}
.section-label{color:var(--muted);font-size:13px;margin:0 0 12px}.empty{color:var(--muted);padding:15px;border:1px dashed #b8c8db;border-radius:9px}footer{font-size:13px;color:var(--muted);margin-top:30px}
@media(max-width:800px){.cards{grid-template-columns:repeat(2,minmax(0,1fr))}.participant{padding:20px}h1{font-size:30px}}@media(max-width:480px){main{padding:18px 12px}.cards{grid-template-columns:1fr}header{padding:30px 20px}}
@media print{body{background:white}.toolbar,nav{display:none}.participant{box-shadow:none;break-inside:avoid}header{background:white;color:black}header p{color:#333}}
"""


def esc(value):
    return escape(str(value))


def table(items, columns):
    if not items:
        return '<p class="empty">No records available for this section.</p>'
    heads = ''.join('<th scope="col">' + esc(label) + '</th>' for key, label in columns)
    rows = []
    names = {"robot_log": "Robot log", "post_study_interview": "Post-study interview"}
    for item in items:
        cells = []
        for key, label in columns:
            value = item.get(key)
            if value is None:
                value = "—"
            if key == "source":
                value = names.get(value, value)
            if key == "role":
                value = str(value).capitalize()
            cells.append('<td' + (' class="excerpt"' if key == "excerpt" else '') + '>' + esc(value) + '</td>')
        rows.append('<tr>' + ''.join(cells) + '</tr>')
    return '<div class="scroll"><table><thead><tr>' + heads + '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>'


def render_report(results, version):
    sections, navigation = [], []
    language_cols = [("role", "Speaker"), ("utterances", "Turns"), ("words", "Words"),
                     ("phrases_please", "Please"), ("phrases_thank_you", "Thank you"),
                     ("phrases_thanks", "Thanks"), ("phrases_sorry", "Sorry")]
    for index, result in enumerate(results):
        s = result["summary"]
        participant = esc(s["participant_id"])
        navigation.append(f'<a href="#record-{index}">{participant}</a>')
        cards = []
        for key, label in (("construction_checks", "Construction checks"), ("unique_construction_steps_passed", "Distinct steps passed"),
                           ("check_presses_accepted", "Accepted check presses"), ("observed_speech_utterances", "Recorded participant turns")):
            value = s.get(key)
            cards.append(f'<div class="stat"><strong>{esc(value if value is not None else "—")}</strong><span>{label}</span></div>')
        trial = [r for r in result["speech"] if r["source"] == "robot_log"]
        interview = [r for r in result["speech"] if r["source"] == "post_study_interview"]
        evidence = table(result["matches"][:1000], [("source", "Source"), ("role", "Speaker"), ("record", "Record"),
                         ("category", "Keyword category"), ("matched_text", "Match"), ("excerpt", "Full utterance")])
        warnings = ''.join('<li>' + esc(w) + '</li>' for w in result["warnings"])
        metadata = ''.join('<tr><th scope="row">' + esc(k.replace('_', ' ').capitalize()) + '</th><td>' + esc(v if v is not None else 'Not available') + '</td></tr>' for k, v in s.items())
        condition = 'Condition: ' + str(s.get('condition', 'unknown'))
        sections.append(f'<section class="participant" id="record-{index}"><div class="participant-head">'
                        f'<div class="eyebrow">Participant record</div><span class="tag">{esc(condition)}</span></div><h2>{participant}</h2>'
                        '<div class="cards">' + ''.join(cards) + '</div>'
                        '<h3>Participant language during the trial</h3><p class="section-label">Only participant speech captured through TALK. Robot dialogue is excluded.</p>' + table(trial, language_cols) +
                        '<h3>Post-study interview language</h3><p class="section-label">Statements made after the session. Interviewer speech is separate from participant responses.</p>' + table(interview, language_cols) +
                        '<details><summary>Review keyword matches and excerpts</summary><p class="section-label">Up to 1,000 matches shown. The complete list is in matches.csv.</p>' + evidence + '</details>'
                        '<details><summary>Data notes and limitations</summary><ul class="warnings">' + warnings + '</ul></details>'
                        '<details><summary>All session metrics and source fingerprints</summary><div class="scroll"><table class="metadata">' + metadata + '</table></div></details></section>')
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>NAO Research Report</title><style>' + CSS + '</style></head><body><header><div class="eyebrow">NAO · Research analysis</div>'
            '<h1>Research results</h1><p>Recorded trial behavior and post-study interviews, organized into separate, reviewable results.</p></header><main>'
            '<div class="toolbar"><a class="button" href="session_summary.csv">Session summary CSV</a><a class="button" href="speech.csv">Language counts CSV</a>'
            '<a class="button" href="matches.csv">Matched excerpts CSV</a><a class="button" href="utterances.csv">All utterances CSV</a></div>'
            '<p class="note"><strong>Keep the sources separate.</strong> Interview comments are self-reports, not observed trial actions. '
            'Keyword matches are passages for review—not validated themes or inferred attitudes. A dash means the measure is unavailable.</p><nav aria-label="Participant records">' + ''.join(navigation) + '</nav>' + ''.join(sections) +
            '<footer>Generated locally · Analyzer ' + esc(version) + ' · Exact source hashes and coding settings are retained in analysis.json. No interview timestamps are aligned to trial timestamps.</footer></main></body></html>')
