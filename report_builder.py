import os
import re
import shutil
import subprocess
from datetime import datetime


def _resolve_grade_and_week(data, grade_name=None, child_name=None):
    g_name = grade_name or data.get('grade_name') or '5th Grade'
    badge_label = f"{child_name} • {g_name}" if child_name else g_name
    date_str = data.get('scrape_date', datetime.now().strftime('%Y-%m-%d'))
    week_title = data.get('week_title') or data.get('subjects', {}).get("Qur'an & Arabic", {}).get('week') or "This Week"
    for q in ('1', '2', '3', '4'):
        if week_title.upper().startswith(f"Q{q}"):
            week_title = f"Quarter {q}" + week_title[2:]
            break
    return g_name, badge_label, date_str, week_title


def find_chrome_binary():
    candidates = [
        os.environ.get("CHROME_BIN", ""),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        shutil.which("google-chrome") or "",
        shutil.which("google-chrome-stable") or "",
        shutil.which("chromium") or "",
        shutil.which("chromium-browser") or "",
    ]
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


def generate_pdf_from_html(html_path, pdf_path):
    chrome_path = find_chrome_binary()
    if not chrome_path:
        print("[PDF GENERATION WARNING] Chrome/Chromium binary not found.")
        return None
    try:
        cmd = [
            chrome_path,
            "--headless",
            "--no-sandbox",
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--no-first-run",
            "--no-default-browser-check",
            f"--print-to-pdf={pdf_path}",
            f"file://{os.path.abspath(html_path)}",
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        print(f" Saved Printable PDF Report: {pdf_path}")
        return pdf_path
    except Exception as e:
        print(f"[PDF GENERATION WARNING] Headless Chrome PDF generation error: {e}")
        return None


def generate_png_from_html(html_path, png_path):
    chrome_path = find_chrome_binary()
    if not chrome_path:
        print("[PNG GENERATION WARNING] Chrome/Chromium binary not found.")
        return None
    try:
        cmd = [
            chrome_path,
            "--headless",
            "--no-sandbox",
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--no-first-run",
            "--no-default-browser-check",
            "--window-size=1140,1650",
            f"--screenshot={png_path}",
            f"file://{os.path.abspath(html_path)}",
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        print(f" Saved Concise 1-Page PNG Report Graphic: {png_path}")
        return png_path
    except Exception as e:
        print(f"[PNG GENERATION WARNING] Headless Chrome PNG generation error: {e}")
        return None


def generate_markdown_report(data, grade_name=None, child_name=None):
    g_name, badge_label, date_str, week_title = _resolve_grade_and_week(data, grade_name, child_name)
    subjects = data.get('subjects', {})

    md = [
        f"# 📋 DU {badge_label} Weekly Homework Digest & Student Checklist",
        f"## 🗓️ {week_title}",
        f"**Report Date:** {date_str} | **Grade:** {badge_label}\n",
        "## 🚨 Upcoming Tests & High Priority Deadlines",
    ]
    has_tests = False
    for subj_name, subj_data in subjects.items():
        for test in subj_data.get('tests', []):
            if test and len(test.strip()) > 3:
                has_tests = True
                md.append(f"- **{subj_name}**: {test.strip()}")
    if not has_tests:
        md.append("- No explicit upcoming tests flagged for this week. Check subject details below.")
    md.append("")

    md.append("## 🔲 Weekly Student Homework Checklist")
    md.append("*Print this page and check off each item as you complete it throughout the week!*\n")

    for subj_name, s in subjects.items():
        teacher = s.get('teacher', 'Subject Teacher')
        module = s.get('module') or s.get('chapter_topic') or s.get('arabic_unit') or s.get('tech_topic') or s.get('week') or ''
        md.append(f"### {subj_name} *(Teacher: {teacher})*")
        if module and module != subj_name:
            md.append(f"**Current Unit/Topic:** {module}")

        added = False
        for w in s.get('writing_tasks', []):
            md.append(f"- [ ] 📝 {w}")
            added = True
        if s.get('video_summary'):
            md.append(f"- [ ] 🎬 {s['video_summary']}")
            added = True
        if s.get('ixl_items'):
            due_str = f" ({s['ixl_due']})" if s.get('ixl_due') else ""
            md.append(f"- [ ] 🎯 **[IXL Homework - {len(s['ixl_items'])} IXL(s) Assigned{due_str}]**")
            for ixl in s['ixl_items']:
                md.append(f"  - [ ] 🎯 **[IXL]** {ixl}")
            added = True
        elif s.get('ixl_due') and s.get('ixl_due') != "No IXL homework this week":
            md.append(f"- [ ] 🎯 **[IXL]** {s['ixl_due']}")
            added = True

        if s.get('has_deltamath'):
            md.append("- [ ] 📐 **[DeltaMath Assignment]** Complete online DeltaMath module")
            added = True
        if s.get('ixl_codes'):
            md.append(f"- [ ] 🎯 **[IXL Skill Codes]** {', '.join(s['ixl_codes'])}")
            added = True

        if s.get('main_hifz'):
            md.append(f"- [ ] 🎯 **Main Hifz Assignment:** {s['main_hifz']}")
            added = True
        if s.get('review_surahs'):
            md.append(f"- [ ] 📖 **Weekly Review Surahs:** {', '.join(s['review_surahs'])}")
            added = True
        if s.get('friday_recitation'):
            md.append(f"- [ ] 🕌 **Friday Surah Practice:** {s['friday_recitation']}")
            added = True
        if s.get('arabic_unit'):
            md.append(f"- [ ] 📚 **Arabic Unit:** {s['arabic_unit']}")
            added = True
        for top in s.get('arabic_topics', []):
            md.append(f"- [ ] 📝 **Lesson Focus:** {top}")
            added = True
        if s.get('study_guide'):
            md.append(f"- [ ] 📝 **Homework:** {s['study_guide']}")
            added = True
        if s.get('arabic_platforms'):
            md.append(f"- [ ] 🎮 **Activity Platforms:** {', '.join(s['arabic_platforms'])}")
            added = True
        for fc in s.get('flashcards', []):
            md.append(f"- [ ] 🎴 {fc}")
            added = True

        for t in s.get('tasks', []):
            t_clean = t.strip()
            if t_clean:
                md.append(f"- [ ] 📝 {t_clean}")
                added = True
        for key, icon in (('workbook_task', '📝'), ('presentation_task', '💻'), ('edclub_task', '💻'), ('typing_task', '⌨️')):
            if s.get(key):
                md.append(f"- [ ] {icon} {s[key]}")
                added = True

        if not added:
            md.append("- No explicit homework items listed for this week.")
        md.append("")

    spelling = subjects.get('Language Arts', {}).get('spelling_words', [])
    if spelling:
        md.append("## 📖 Weekly Spelling & Vocabulary Words")
        md.append(", ".join([f"**{i+1}.** {w}" for i, w in enumerate(spelling)]))
        md.append("\n")

    events = data.get('upcoming_events', [])
    if events:
        md.append("## 📢 School Announcements & Upcoming Events")
        for ev in events:
            md.append(f"- 🗓️ {ev.strip()}")
        md.append("")

    md.append(f"---\n*Generated automatically by DU {g_name} Weekly Agent.*")
    return "\n".join(md)


def generate_html_report(data, grade_name=None, child_name=None):
    g_name, badge_label, date_str, week_title = _resolve_grade_and_week(data, grade_name, child_name)
    subjects = data.get('subjects', {})

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>DU {badge_label} Weekly Digest & Checklist</title>
    <style>
        body {{
            font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
            background-color: #f8fafc;
            color: #1e293b;
            margin: 0;
            padding: 20px;
        }}
        .container {{
            max-width: 820px;
            margin: 0 auto;
            background: #ffffff;
            border-radius: 12px;
            padding: 28px;
            box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
            border: 1px solid #e2e8f0;
        }}
        .header {{
            border-bottom: 3px solid #0284c7;
            padding-bottom: 14px;
            margin-bottom: 20px;
        }}
        .header h1 {{ margin: 0; color: #0f172a; font-size: 22px; }}
        .header .week-badge {{
            font-size: 15px; font-weight: 800; color: #1e3a8a; background: #e0f2fe;
            border-left: 4px solid #0284c7; padding: 4px 12px; border-radius: 4px;
            margin: 8px 0 6px 0; display: inline-block;
        }}
        .header .meta {{ color: #64748b; font-size: 13px; margin-top: 4px; }}
        .print-btn {{
            background-color: #0284c7; color: #ffffff; border: none;
            padding: 8px 14px; font-size: 13px; font-weight: 600;
            border-radius: 6px; cursor: pointer;
        }}
        .section {{ margin-bottom: 20px; }}
        .section-title {{
            font-size: 17px; font-weight: 700; color: #0f172a;
            border-bottom: 1px solid #cbd5e1; padding-bottom: 5px; margin-bottom: 12px;
        }}
        .alert-box {{
            background-color: #fef2f2; border-left: 4px solid #ef4444;
            padding: 12px 16px; border-radius: 6px; margin-bottom: 18px;
        }}
        .alert-box h3 {{ margin: 0 0 6px 0; color: #991b1b; font-size: 15px; }}
        .subject-card {{
            background: #f8fafc; border: 1px solid #e2e8f0;
            border-radius: 8px; padding: 13px 15px; margin-bottom: 12px;
            page-break-inside: avoid;
        }}
        .subject-header {{
            display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;
        }}
        .subject-name {{ font-size: 15px; font-weight: 700; color: #0284c7; }}
        .teacher-name {{ font-size: 12px; color: #64748b; font-style: italic; }}
        .topic-tag {{
            display: inline-block; background: #e0f2fe; color: #0369a1;
            font-size: 11px; font-weight: 600; padding: 3px 8px; border-radius: 4px; margin-bottom: 8px;
        }}
        .ixl-badge {{
            background: #dbeafe; color: #1e40af; font-size: 10px; font-weight: 700;
            padding: 2px 6px; border-radius: 4px; text-transform: uppercase;
        }}
        .deltamath-badge {{
            background: #fef3c7; color: #92400e; font-size: 10px; font-weight: 700;
            padding: 2px 6px; border-radius: 4px; text-transform: uppercase;
        }}
        .task-list {{ list-style: none; padding: 0; margin: 0; }}
        .task-item {{
            display: flex; align-items: flex-start; gap: 8px;
            padding: 5px 0; font-size: 13px; border-bottom: 1px dashed #e2e8f0;
        }}
        .task-item:last-child {{ border-bottom: none; }}
        .task-item input[type="checkbox"] {{
            width: 16px; height: 16px; margin-top: 2px; accent-color: #0284c7; flex-shrink: 0;
        }}
        .sub-task-list {{ padding-left: 24px; list-style: none; margin: 2px 0; }}
        .spelling-grid {{
            display: grid; grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
            gap: 6px; background: #f1f5f9; padding: 10px; border-radius: 6px;
        }}
        .spelling-word {{ font-size: 12px; font-weight: 600; color: #334155; }}
        .footer {{
            text-align: center; font-size: 11px; color: #94a3b8;
            margin-top: 20px; border-top: 1px solid #e2e8f0; padding-top: 12px;
        }}
        @media print {{
            body {{ background: white; padding: 0; }}
            .container {{ box-shadow: none; border: none; padding: 0; max-width: 100%; }}
            .subject-card {{ border: 1px solid #cbd5e1; margin-bottom: 8px; padding: 10px; }}
            .no-print, .print-btn {{ display: none !important; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div style="display: flex; justify-content: space-between; align-items: flex-start;">
                <div>
                    <h1>📋 DU {badge_label} Weekly Digest & Student Checklist</h1>
                    <div class="week-badge">🗓️ {week_title}</div>
                    <div class="meta"><strong>Report Date:</strong> {date_str} | {badge_label} Weekly Homework & Test Tracker</div>
                </div>
                <button class="print-btn no-print" onclick="window.print()" title="Print Report">🖨️ Print</button>
            </div>
        </div>

        <div class="alert-box">
            <h3>🚨 Upcoming Tests & Important Deadlines</h3>
            <ul style="margin: 0; padding-left: 20px; font-size: 13px; color: #7f1d1d;">
"""
    has_tests = False
    for subj_name, subj_data in subjects.items():
        for test in subj_data.get('tests', []):
            if test and len(test.strip()) > 3:
                has_tests = True
                html += f"<li><strong>{subj_name}:</strong> {test.strip()}</li>"
    if not has_tests:
        html += "<li>No explicit tests flagged for this week. Please review individual subject checklists below.</li>"

    html += """
            </ul>
        </div>

        <div class="section">
            <div class="section-title">🔲 Weekly Student Homework Checklist</div>
"""
    for subj_name, s in subjects.items():
        teacher = s.get('teacher', 'Subject Teacher')
        module = s.get('module') or s.get('chapter_topic') or s.get('arabic_unit') or s.get('tech_topic') or s.get('week') or ''
        html += f"""
        <div class="subject-card">
            <div class="subject-header">
                <span class="subject-name">{subj_name}</span>
                <span class="teacher-name">{teacher}</span>
            </div>
"""
        if module and module != subj_name:
            html += f'<div class="topic-tag">{module}</div>'
        html += '<ul class="task-list">'
        added = False

        for w in s.get('writing_tasks', []):
            html += f'<li class="task-item"><input type="checkbox"><div>📝 <strong>{w}</strong></div></li>'
            added = True
        if s.get('video_summary'):
            html += f'<li class="task-item"><input type="checkbox"><div>🎬 {s["video_summary"]}</div></li>'
            added = True
        if s.get('ixl_items'):
            due_str = f" ({s['ixl_due']})" if s.get('ixl_due') else ""
            html += f'<li class="task-item"><input type="checkbox"><div><span class="ixl-badge">IXL</span> <strong>{len(s["ixl_items"])} Skill(s) Assigned{due_str}</strong></div></li>'
            html += '<ul class="sub-task-list">'
            for ixl in s['ixl_items']:
                html += f'<li class="task-item"><input type="checkbox"><div><span class="ixl-badge">IXL</span> {ixl}</div></li>'
            html += '</ul>'
            added = True
        elif s.get('ixl_due') and s.get('ixl_due') != "No IXL homework this week":
            html += f'<li class="task-item"><input type="checkbox"><div><span class="ixl-badge">IXL</span> {s["ixl_due"]}</div></li>'
            added = True

        if s.get('has_deltamath'):
            html += '<li class="task-item"><input type="checkbox"><div><span class="deltamath-badge">DeltaMath</span> Complete online DeltaMath assignment</div></li>'
            added = True
        if s.get('ixl_codes'):
            html += f'<li class="task-item"><input type="checkbox"><div><span class="ixl-badge">IXL Codes</span> <strong>{", ".join(s["ixl_codes"])}</strong></div></li>'
            added = True

        if s.get('main_hifz'):
            html += f'<li class="task-item"><input type="checkbox"><div>🎯 <strong>Main Hifz:</strong> {s["main_hifz"]}</div></li>'
            added = True
        if s.get('review_surahs'):
            html += f'<li class="task-item"><input type="checkbox"><div>📖 <strong>Review Surahs:</strong> {", ".join(s["review_surahs"])}</div></li>'
            added = True
        if s.get('friday_recitation'):
            html += f'<li class="task-item"><input type="checkbox"><div>🕌 <strong>Friday Recitation:</strong> {s["friday_recitation"]}</div></li>'
            added = True
        if s.get('arabic_unit'):
            html += f'<li class="task-item"><input type="checkbox"><div>📚 <strong>Arabic Unit:</strong> {s["arabic_unit"]}</div></li>'
            added = True
        for top in s.get('arabic_topics', []):
            html += f'<li class="task-item"><input type="checkbox"><div>📝 <strong>Lesson Focus:</strong> {top}</div></li>'
            added = True
        if s.get('study_guide'):
            html += f'<li class="task-item"><input type="checkbox"><div>📝 <strong>Homework:</strong> {s["study_guide"]}</div></li>'
            added = True
        if s.get('arabic_platforms'):
            html += f'<li class="task-item"><input type="checkbox"><div>🎮 <strong>Activity Platforms:</strong> {", ".join(s["arabic_platforms"])}</div></li>'
            added = True

        for t in s.get('tasks', []):
            t_clean = t.strip()
            if t_clean:
                if 'IXL' in t_clean or 'DeltaMath' in t_clean:
                    html += f'<li class="task-item"><input type="checkbox"><div><span class="ixl-badge">ONLINE</span> {t_clean}</div></li>'
                else:
                    html += f'<li class="task-item"><input type="checkbox"><div>📝 {t_clean}</div></li>'
                added = True

        for key, icon in (('workbook_task', '📝'), ('presentation_task', '💻'), ('edclub_task', '💻'), ('typing_task', '⌨️')):
            if s.get(key):
                html += f'<li class="task-item"><input type="checkbox"><div>{icon} {s[key]}</div></li>'
                added = True

        if not added:
            html += '<li class="task-item" style="color: #94a3b8; font-style: italic;"><div>No explicit homework listed for this week.</div></li>'
        html += '</ul></div>'

    html += '</div>'

    spelling = subjects.get('Language Arts', {}).get('spelling_words', [])
    if spelling:
        html += """
        <div class="section">
            <div class="section-title">📖 Weekly Spelling & Vocabulary Words</div>
            <div class="spelling-grid">
"""
        for i, word in enumerate(spelling):
            html += f'<div class="spelling-word">{i+1}. {word}</div>'
        html += """
            </div>
        </div>
"""

    events = data.get('upcoming_events', [])
    if events:
        html += """
        <div class="section">
            <div class="section-title">📢 School Announcements & Upcoming Events</div>
            <ul style="padding-left: 20px; font-size: 13px;">
"""
        for ev in events:
            html += f"<li>🗓️ {ev.strip()}</li>"
        html += """
            </ul>
        </div>
"""

    html += f"""
        <div class="footer">
            Darul Uloom {g_name} Automated Weekly Agent • Printable Student Checklist
        </div>
    </div>
</body>
</html>
"""
    return html


def generate_dashboard_html_report(data, grade_name=None, child_name=None):
    g_name, badge_label, date_str, week_title = _resolve_grade_and_week(data, grade_name, child_name)
    subjects = data.get('subjects', {})

    all_tests = []
    for subj_name, subj_data in subjects.items():
        for test in subj_data.get('tests', []):
            if test and len(test.strip()) > 3:
                all_tests.append((subj_name, test.strip()))

    left_subjects = []
    right_subjects = []
    right_keywords = ["qur'an", "quran", "arabic", "islamic", "computer", "tech"]

    for subj_name, subj_data in subjects.items():
        is_right = any(k in subj_name.lower() for k in right_keywords)
        if is_right:
            right_subjects.append((subj_name, subj_data))
        else:
            left_subjects.append((subj_name, subj_data))

    if not left_subjects and right_subjects:
        half = (len(right_subjects) + 1) // 2
        left_subjects = right_subjects[:half]
        right_subjects = right_subjects[half:]
    elif not right_subjects and left_subjects:
        half = (len(left_subjects) + 1) // 2
        right_subjects = left_subjects[half:]
        left_subjects = left_subjects[:half]

    def get_color_accent(subj_name):
        s = subj_name.lower()
        if "lang" in s or "ela" in s or "english" in s:
            return "#2563eb", "#dbeafe", "#1e40af"
        elif "math" in s or "algebra" in s or "geom" in s:
            return "#059669", "#d1fae5", "#065f46"
        elif "sci" in s or "phys" in s or "chem" in s or "bio" in s:
            return "#7c3aed", "#ede9fe", "#5b21b6"
        elif "soc" in s or "hist" in s or "geog" in s:
            return "#0284c7", "#e0f2fe", "#075985"
        elif "qur" in s or "arab" in s:
            return "#d97706", "#fef3c7", "#92400e"
        elif "islam" in s:
            return "#4f46e5", "#e0e7ff", "#3730a3"
        elif "comp" in s or "tech" in s:
            return "#06b6d4", "#cffafe", "#155e75"
        else:
            return "#3b82f6", "#dbeafe", "#1e40af"

    def render_card(subj_name, subj_data):
        main_color, bg_light, text_dark = get_color_accent(subj_name)
        teacher = subj_data.get('teacher', 'Subject Teacher')
        module = subj_data.get('module') or subj_data.get('chapter_topic') or subj_data.get('arabic_unit') or subj_data.get('tech_topic') or subj_data.get('week') or ""

        card_html = f'''
        <div class="dash-card" style="border-top: 4px solid {main_color};">
            <div class="dash-card-header">
                <span class="dash-subj-name">{subj_name}</span>
                <span class="dash-teacher">{teacher}</span>
            </div>
        '''
        if module and module != subj_name:
            card_html += f'<div class="dash-module-pill" style="background: {bg_light}; color: {text_dark};">{module}</div>'

        card_html += '<ul class="dash-task-list">'
        has_any = False

        for w in subj_data.get('writing_tasks', []):
            card_html += f'<li class="dash-task-item"><span class="check-box">📝</span> <span>{w}</span></li>'
            has_any = True

        if subj_data.get('video_summary'):
            card_html += f'<li class="dash-task-item"><span class="check-box">🎬</span> <span>{subj_data["video_summary"]}</span></li>'
            has_any = True

        ixl_items = subj_data.get('ixl_items', [])
        if ixl_items:
            due_str = f" ({subj_data['ixl_due']})" if subj_data.get('ixl_due') else ""
            card_html += f'<li class="dash-task-item"><span class="badge badge-ixl">IXL</span> <strong>{len(ixl_items)} IXL Skill(s) Assigned{due_str}</strong></li>'
            for ixl in ixl_items:
                card_html += f'<li class="dash-task-item dash-sub-item"><span class="check-box">☐</span> <span>{ixl}</span></li>'
            has_any = True
        elif subj_data.get('ixl_due') and subj_data.get('ixl_due') != "No IXL homework this week":
            card_html += f'<li class="dash-task-item"><span class="badge badge-ixl">IXL</span> <span>{subj_data["ixl_due"]}</span></li>'
            has_any = True

        if subj_data.get('has_deltamath'):
            card_html += '<li class="dash-task-item"><span class="badge badge-deltamath">DeltaMath</span> <strong>Online DeltaMath Module Assigned</strong></li>'
            has_any = True
        if subj_data.get('ixl_codes'):
            card_html += f'<li class="dash-task-item"><span class="badge badge-ixl">IXL</span> <strong>Skill Codes: {", ".join(subj_data["ixl_codes"])}</strong></li>'
            has_any = True

        if subj_data.get('main_hifz'):
            card_html += f'<li class="dash-task-item"><span class="badge badge-hifz">Hifz</span> <strong>{subj_data["main_hifz"]}</strong></li>'
            has_any = True
        if subj_data.get('review_surahs'):
            card_html += f'<li class="dash-task-item"><span class="check-box">📖</span> <span><strong>Review:</strong> {", ".join(subj_data["review_surahs"])}</span></li>'
            has_any = True
        if subj_data.get('friday_recitation'):
            card_html += f'<li class="dash-task-item"><span class="check-box">🕌</span> <span><strong>Friday:</strong> {subj_data["friday_recitation"]}</span></li>'
            has_any = True
        if subj_data.get('arabic_unit'):
            card_html += f'<li class="dash-task-item"><span class="badge badge-arabic">Arabic</span> <span><strong>Unit:</strong> {subj_data["arabic_unit"]}</span></li>'
            has_any = True
        for top in subj_data.get('arabic_topics', []):
            card_html += f'<li class="dash-task-item dash-sub-item"><span class="check-box">📝</span> <span>{top}</span></li>'
            has_any = True
        if subj_data.get('study_guide'):
            card_html += f'<li class="dash-task-item"><span class="check-box">📝</span> <span><strong>HW:</strong> {subj_data["study_guide"]}</span></li>'
            has_any = True
        if subj_data.get('arabic_platforms'):
            card_html += f'<li class="dash-task-item"><span class="check-box">🎮</span> <span><strong>Platforms:</strong> {", ".join(subj_data["arabic_platforms"])}</span></li>'
            has_any = True

        for t in subj_data.get('tasks', []):
            t_clean = t.strip()
            if t_clean:
                if 'IXL' in t_clean:
                    card_html += f'<li class="dash-task-item"><span class="badge badge-ixl">IXL</span> <span>{t_clean}</span></li>'
                elif 'DeltaMath' in t_clean:
                    card_html += f'<li class="dash-task-item"><span class="badge badge-deltamath">DeltaMath</span> <span>{t_clean}</span></li>'
                else:
                    card_html += f'<li class="dash-task-item"><span class="check-box">📝</span> <span>{t_clean}</span></li>'
                has_any = True

        for key, icon in (('workbook_task', '📝'), ('presentation_task', '💻'), ('edclub_task', '💻'), ('typing_task', '⌨️')):
            if subj_data.get(key):
                card_html += f'<li class="dash-task-item"><span class="check-box">{icon}</span> <span>{subj_data[key]}</span></li>'
                has_any = True

        if not has_any:
            card_html += '<li class="dash-task-item" style="color: #94a3b8; font-style: italic;">No explicit homework items listed for this week.</li>'

        card_html += '</ul></div>'
        return card_html

    left_html = "".join([render_card(name, sdata) for name, sdata in left_subjects])
    right_html = "".join([render_card(name, sdata) for name, sdata in right_subjects])

    spelling = subjects.get('Language Arts', {}).get('spelling_words', [])
    spelling_html = ""
    if spelling:
        words_rendered = "".join([f'<div class="spelling-word">{i+1}. {w}</div>' for i, w in enumerate(spelling)])
        spelling_html = f'''
        <div class="spelling-box">
            <div class="spelling-title">📖 Weekly Spelling & Vocabulary Words</div>
            <div class="spelling-grid">
                {words_rendered}
            </div>
        </div>
        '''

    events = data.get('upcoming_events', [])
    events_html = ""
    if events:
        events_list = "".join([f'<li style="margin-bottom: 4px;">🗓️ {ev.strip()}</li>' for ev in events[:8]])
        events_html = f'''
        <div class="events-box">
            <div class="spelling-title">📢 School Announcements & Upcoming Events</div>
            <ul style="margin: 0; padding-left: 20px; font-size: 13px; color: #334155;">
                {events_list}
            </ul>
        </div>
        '''

    if all_tests:
        test_items = "".join([f'<li><strong>{subj}:</strong> {t}</li>' for subj, t in all_tests])
        alert_box_html = f'''
        <div class="alert-card">
            <div class="alert-title">🚨 Upcoming Tests & High Priority Deadlines</div>
            <ul class="alert-list">
                {test_items}
            </ul>
        </div>
        '''
    else:
        alert_box_html = '''
        <div class="alert-card" style="background: #f0fdf4; border-color: #bbf7d0; border-left-color: #22c55e;">
            <div class="alert-title" style="color: #15803d;">✅ Upcoming Tests & High Priority Deadlines</div>
            <div style="font-size: 13px; color: #166534; font-weight: 500;">No high priority tests flagged for this week. Great job staying on top of your studies!</div>
        </div>
        '''

    html = f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=1080">
    <title>DU {badge_label} Weekly Dashboard</title>
    <style>
        * {{ box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
            background-color: #0f172a;
            margin: 0;
            padding: 24px;
            color: #1e293b;
            width: 1080px;
        }}
        .dashboard {{
            background: #f8fafc;
            border-radius: 16px;
            padding: 24px;
            box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.3);
        }}
        .header {{
            background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%);
            color: #ffffff;
            border-radius: 12px;
            padding: 20px 24px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 20px;
            box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
        }}
        .header-title h1 {{
            margin: 0;
            font-size: 24px;
            font-weight: 800;
            letter-spacing: -0.5px;
            color: #ffffff;
        }}
        .header-title p {{
            margin: 4px 0 0 0;
            font-size: 13px;
            color: #93c5fd;
            font-weight: 500;
        }}
        .header-badge {{
            background: rgba(255, 255, 255, 0.12);
            border: 1px solid rgba(255, 255, 255, 0.25);
            padding: 8px 16px;
            border-radius: 10px;
            text-align: right;
        }}
        .header-badge .grade {{
            font-size: 16px;
            font-weight: 800;
            color: #38bdf8;
        }}
        .header-badge .date {{
            font-size: 12px;
            color: #cbd5e1;
            margin-top: 2px;
        }}
        .alert-card {{
            background: #fff1f2;
            border: 1px solid #fecdd3;
            border-left: 6px solid #e11d48;
            border-radius: 10px;
            padding: 14px 18px;
            margin-bottom: 20px;
        }}
        .alert-title {{
            color: #9f1239;
            font-weight: 800;
            font-size: 14px;
            margin-bottom: 6px;
            display: flex;
            align-items: center;
            gap: 6px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}
        .alert-list {{
            margin: 0;
            padding-left: 20px;
            color: #881337;
            font-size: 13px;
            font-weight: 600;
        }}
        .alert-list li {{ margin-bottom: 4px; }}
        .grid {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 18px;
        }}
        .dash-card {{
            background: #ffffff;
            border-radius: 10px;
            padding: 16px;
            border: 1px solid #e2e8f0;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
            break-inside: avoid;
            margin-bottom: 18px;
        }}
        .dash-card-header {{
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            margin-bottom: 6px;
        }}
        .dash-subj-name {{ font-size: 16px; font-weight: 700; color: #0f172a; }}
        .dash-teacher {{ font-size: 12px; color: #64748b; font-style: italic; }}
        .dash-module-pill {{
            font-size: 11px;
            font-weight: 600;
            padding: 3px 8px;
            border-radius: 4px;
            margin-bottom: 10px;
            display: inline-block;
            max-width: 100%;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .dash-task-list {{ list-style: none; padding: 0; margin: 0; }}
        .dash-task-item {{
            font-size: 13px;
            padding: 5px 0;
            display: flex;
            align-items: flex-start;
            gap: 8px;
            border-bottom: 1px solid #f1f5f9;
            color: #334155;
            line-height: 1.4;
        }}
        .dash-task-item:last-child {{ border-bottom: none; }}
        .dash-sub-item {{ padding-left: 20px; color: #475569; font-size: 12px; }}
        .check-box {{ color: #0284c7; font-weight: bold; font-size: 13px; flex-shrink: 0; }}
        .badge {{
            font-size: 10px;
            font-weight: 800;
            padding: 2px 6px;
            border-radius: 4px;
            text-transform: uppercase;
            letter-spacing: 0.3px;
            flex-shrink: 0;
        }}
        .badge-ixl {{ background: #dbeafe; color: #1e40af; }}
        .badge-deltamath {{ background: #fef3c7; color: #92400e; }}
        .badge-hifz {{ background: #d1fae5; color: #065f46; }}
        .badge-arabic {{ background: #fee2e2; color: #991b1b; }}
        .spelling-box {{
            background: #ffffff;
            border-radius: 10px;
            padding: 16px;
            border: 1px solid #e2e8f0;
            border-top: 4px solid #6366f1;
            margin-top: 6px;
        }}
        .spelling-title {{ font-size: 15px; font-weight: 700; color: #0f172a; margin-bottom: 10px; }}
        .spelling-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }}
        .spelling-word {{
            background: #f8fafc;
            border: 1px solid #e2e8f0;
            padding: 6px 10px;
            border-radius: 6px;
            font-size: 12px;
            font-weight: 600;
            color: #334155;
        }}
        .events-box {{
            background: #ffffff;
            border-radius: 10px;
            padding: 16px;
            border: 1px solid #e2e8f0;
            border-top: 4px solid #0ea5e9;
            margin-top: 18px;
        }}
        .footer {{
            text-align: center;
            font-size: 11px;
            color: #94a3b8;
            margin-top: 20px;
            padding-top: 10px;
            border-top: 1px solid #e2e8f0;
            font-weight: 500;
        }}
    </style>
</head>
<body>
    <div class="dashboard">
        <div class="header">
            <div class="header-title">
                <h1>📋 DU WEEKLY STUDENT DASHBOARD</h1>
                <p>Darul Uloom Academy • Weekly Digest & Homework Tracker</p>
            </div>
            <div class="header-badge">
                <div class="grade">{badge_label}</div>
                <div class="date">{week_title} | {date_str}</div>
            </div>
        </div>

        {alert_box_html}

        <div class="grid">
            <div class="column">
                {left_html}
            </div>
            <div class="column">
                {right_html}
                {spelling_html}
                {events_html}
            </div>
        </div>

        <div class="footer">
            Darul Uloom Automated Weekly Agent • 1-Page PNG Graphic Summary
        </div>
    </div>
</body>
</html>
'''
    return html
