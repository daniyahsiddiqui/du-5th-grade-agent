"""Unified Middle School scraper for DU Grades 6, 7, and 8."""
import re
from datetime import datetime
from grades.common import (
    ORDINAL,
    TEST_RE,
    fetch_site_text,
    find_quarter_and_week_link,
    find_subpage_link,
    get_reference_date,
    grade_label,
    merge_fragmented_lines,
)
from grades.quran import parse_quran
from grades.islamic_computers import parse_ms_islamic_studies, parse_ms_computers


HISTORY_CONFIG = {
    6: ('World Geography', '6th-grade-world-geography', 'Ms. Sana / Ms. Anderson'),
    7: ('US History I', '7th-grade-us-history-i', 'Ms. Sana / Ms. Anderson'),
    8: ('US History II', '8th-grade-us-history-ii', 'Ms. Sana / Ms. Anderson'),
}


def _clean_ms_lines(lines):
    noise = {
        'Daarul Uloom School', 'MS ELA Classes', "Miss Sana's Website",
        '6th Grade', '7th Grade', '8th Grade', '6th - Home', '7th - Home', '8th - Home',
    }
    return [l for l in lines if l not in noise and not re.match(r'^(6th|7th|8th)\s+Grade\s+Quarter\s+\d+$', l, re.I)]


def _parse_ms_ela(grade: int, ref=None):
    ord_s = ORDINAL[grade]
    base_url = f"https://sites.google.com/view/mrsstewartselaclasses/{ord_s}-home"
    home_lines, home_links = fetch_site_text(base_url)

    # Pick latest quarter page (e.g., 6th-grade-quarter-2 over quarter-1)
    q_candidates = []
    for l in home_links:
        clean = l.split('?')[0].rstrip('/')
        m = re.search(rf'{ord_s}-grade-quarter-(\d+|one|two|three|four)', clean.lower())
        if m:
            word_to_num = {'one': 1, 'two': 2, 'three': 3, 'four': 4}
            q_num = word_to_num.get(m.group(1), int(m.group(1)) if m.group(1).isdigit() else 1)
            q_candidates.append((q_num, clean))
    ela_lines = home_lines
    if q_candidates:
        best_q_url = max(q_candidates, key=lambda x: x[0])[1]
        print(f"[SCRAPER] Found {grade}th Grade ELA quarter page: {best_q_url}")
        sub_lines, _ = fetch_site_text(best_q_url)
        if sub_lines:
            ela_lines = sub_lines

    merged = merge_fragmented_lines(_clean_ms_lines(ela_lines))

    # Extract only the topmost (newest) Week block on the quarter page
    ela_week = []
    started = False
    week_header = ""
    for l in merged:
        m_wk = re.match(r'^Week\s*(\d+)\b(.*)$', l, re.IGNORECASE)
        if m_wk:
            if started:
                break
            started = True
            week_header = f"Week {m_wk.group(1)}{m_wk.group(2)}".strip(' -—:')
            continue
        if started:
            ela_week.append(l)

    if not ela_week:
        ela_week = merged[:60]

    tasks = []
    tests = []
    day_names = {'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'}

    for idx, line in enumerate(ela_week):
        low = line.lower()
        if line in day_names or line in (':', 'Reading', 'Writing'):
            continue
        if any(kw in low for kw in ['vocab quiz', 'vocabulary quiz', 'test', 'exam', 'map testing']) and len(line) < 150:
            if line.strip(' :.-').lower() not in ('test', 'quiz', 'exam') and line not in tests:
                tests.append(line)
        elif low.startswith(('homework:', 'h.w')) or 'ixl' in low or 'due' in low or 'comprehension check' in low or 'rough draft' in low or 'final draft' in low:
            cleaned_t = line.lstrip(': ').strip()
            if len(cleaned_t) > 10 and cleaned_t.lower() not in ('due at', 'homework', 'assignment') and cleaned_t not in tasks:
                tasks.append(cleaned_t)

    return {
        'teacher': 'Mrs. Stewart / Ms. Carman',
        'module': week_header or 'Language Arts',
        'tasks': tasks,
        'tests': tests,
    }, week_header


def _parse_ms_math(grade: int, ref=None):
    ord_slug = f"{ORDINAL[grade]}-grade"
    # Check Mrs. Naffakh's du-ms-math6-7 site (covers 6th, 7th, and 8th Pre-Algebra)
    _, math_links = fetch_site_text(f"https://sites.google.com/view/du-ms-math6-7/{ord_slug}")
    if not math_links:
        _, math_links = fetch_site_text("https://sites.google.com/view/du-ms-math6-7/home")
    sublink = find_subpage_link(math_links, ord_slug, ref=ref)
    naffakh_lines = []
    if sublink:
        print(f"[SCRAPER] Found {grade}th Grade Math week link: {sublink}")
        naffakh_lines, _ = fetch_site_text(sublink)

    math_module = ""
    has_deltamath = False
    ixl_codes = []
    math_tasks = []
    math_tests = []
    for idx, line in enumerate(naffakh_lines):
        low = line.lower()
        if re.match(r'^(Module|Unit|Chapter)\s*\d+', line, re.IGNORECASE):
            math_module = line
            nxt = naffakh_lines[idx + 1] if idx + 1 < len(naffakh_lines) else ''
            if nxt and len(nxt) < 50 and not any(k in nxt for k in ['DeltaMath', 'IXL']):
                math_module = f"{line}: {nxt}"
        elif 'deltamath' in low:
            has_deltamath = True
        elif 'ixl' in low and 'leaderboard' not in low:
            code = line.replace('IXL/', '').replace('IXL', '').strip(' :-')
            if code and len(code) < 30 and code not in ixl_codes:
                ixl_codes.append(code)
        elif TEST_RE.search(line) and len(line) < 140:
            math_tests.append(line)
        elif any(k in low for k in ['homework', 'worksheet', 'workbook', 'practice']) and len(line) < 140:
            math_tasks.append(line)

    if grade < 8:
        return {
            'Mathematics': {
                'template_type': 'math',
                'teacher': 'Mrs. Hiba Naffakh',
                'module': math_module or 'Mathematics',
                'has_deltamath': has_deltamath,
                'ixl_codes': ixl_codes,
                'tasks': math_tasks,
                'tests': math_tests,
            }
        }

    # For 8th grade, also check Mrs. Cluskey's Algebra I lesson plans
    alg_lines, _ = fetch_site_text('https://sites.google.com/view/mrscluskey-classes/algebra-i/lesson-plans')
    alg_merged = merge_fragmented_lines(alg_lines)
    # Find current or latest Week block
    blocks = []
    for line in alg_merged:
        if re.match(r'^Week\s+\d+\b', line, re.IGNORECASE):
            blocks.append([line, []])
        elif blocks:
            blocks[-1][1].append(line)
    alg_tasks, alg_tests = [], []
    if blocks:
        chosen = blocks[0][1]
        for hdr, b_lines in blocks:
            joined_b = ' '.join(b_lines[:10])
            if f"{ref.month}/" in joined_b:
                chosen = b_lines
                break
        stitched = []
        idx_a = 0
        while idx_a < len(chosen):
            cur = chosen[idx_a].strip()
            if re.match(r'^\d{1,2}/\d{1,2}\b', cur):
                parts = [cur]
                idx_a += 1
                while idx_a < len(chosen) and not re.match(r'^\d{1,2}/\d{1,2}\b', chosen[idx_a].strip()):
                    parts.append(chosen[idx_a].strip())
                    idx_a += 1
                stitched.append(re.sub(r'\s+', ' ', ' '.join(parts)))
            else:
                if len(cur) > 5:
                    stitched.append(cur)
                idx_a += 1
        for l in stitched[:10]:
            if TEST_RE.search(l) and 'review' not in l.lower():
                alg_tests.append(l)
            elif len(l) > 4 and l not in alg_tasks:
                alg_tasks.append(l)

    out = {
        'Mathematics (Algebra I)': {
            'teacher': 'Mrs. Cluskey',
            'module': 'Algebra I',
            'tasks': alg_tasks,
            'tests': alg_tests,
        }
    }
    if has_deltamath or ixl_codes or math_tasks or math_tests:
        out['Mathematics (8th Grade Math)'] = {
            'template_type': 'math',
            'teacher': 'Mrs. Hiba Naffakh',
            'module': math_module or '8th Grade Math',
            'has_deltamath': has_deltamath,
            'ixl_codes': ixl_codes,
            'tasks': math_tasks,
            'tests': math_tests,
        }
    return out


def parse_middle_school_grade(grade: int):
    ref = get_reference_date()
    ord_slug = f"{ORDINAL[grade]}-grade"

    # 1. Homeroom + Science (Mrs. Maoued)
    hr_url = f"https://sites.google.com/view/daarululoomschool/home/{ord_slug}"
    hr_lines, hr_links = fetch_site_text(hr_url)
    if not hr_links:
        _, hr_links = fetch_site_text("https://sites.google.com/view/daarululoomschool/home")
    hr_sub = find_subpage_link(hr_links, ord_slug, ref=ref)
    sci_lines = []
    if hr_sub:
        print(f"[SCRAPER] Found {grade}th Grade Homeroom/Science week link: {hr_sub}")
        sci_lines, _ = fetch_site_text(hr_sub)

    events = []
    for idx, line in enumerate(_clean_ms_lines(hr_lines)):
        if any(kw in line.lower() for kw in ['picnic', 'conference', 'improvement', 'no school', 'early dismissal', 'holiday', 'pto', 'picture', 'break', 'clinic']):
            if line not in events:
                events.append(line)

    sci_tasks, sci_tests = [], []
    sci_module = "Science"
    for line in _clean_ms_lines(sci_lines):
        low = line.lower()
        if line in ('Objectives:', 'Objectives') or re.match(r'^Week of', line, re.I):
            continue
        if re.match(r'^(Unit|Module|Chapter)\s+\d+', line, re.I) and not TEST_RE.search(line) and len(line) < 100:
            sci_module = line
        elif TEST_RE.search(line) and 'review' not in low and len(line) < 150:
            if line.strip(' :.-').lower() not in ('test', 'quiz', 'exam') and line not in sci_tests:
                sci_tests.append(line)
        elif any(kw in low for kw in ['review', 'h.w', 'homework', 'ixl', 'study guide', 'workbook', 'blooket', 'pages', 'worksheet', 'complete']) and len(line) < 150:
            if line.strip(' :.').lower() not in ('workbook pages', 'homework', 'review') and not re.match(r'^Workbook pages:\s*\d{1,2}$', line) and line not in sci_tasks:
                sci_tasks.append(line)

    # 2. Language Arts
    ela_subj, ela_wk = _parse_ms_ela(grade, ref=ref)

    # 3. History / Geography (Ms. Sana)
    hist_title, hist_slug, hist_teacher = HISTORY_CONFIG[grade]
    _, hist_links = fetch_site_text('https://sites.google.com/view/miss-sanas-website/home')
    hist_sub = find_subpage_link(hist_links, hist_slug, ref=ref)
    hist_lines = []
    if hist_sub:
        print(f"[SCRAPER] Found {grade}th Grade {hist_title} week link: {hist_sub}")
        hist_lines, _ = fetch_site_text(hist_sub)

    hist_tasks, hist_tests = [], []
    hist_mod = hist_title
    for line in _clean_ms_lines(hist_lines):
        low = line.lower()
        if re.match(r'^(Module|Unit|Chapter)\s+\d+', line, re.I) and not TEST_RE.search(line) and len(line) < 60:
            hist_mod = line
        elif TEST_RE.search(line) and len(line) < 150:
            if line not in hist_tests:
                hist_tests.append(line)
        elif any(kw in low for kw in ['review', 'hw', 'homework', 'due', 'project', 'presentation', 'study guide', 'worksheet', 'workbook', 'ixl']) and len(line) < 150:
            if line not in hist_tasks:
                hist_tasks.append(line)

    # 4. Mathematics
    math_subjects = _parse_ms_math(grade, ref=ref)

    # 5. Qur'an & Arabic (Mrs. Iman Luteify)
    _, q_links = fetch_site_text(f"https://sites.google.com/view/du-quran-arabic/{ord_slug}")
    q_sub = find_subpage_link(q_links, ord_slug, ref=ref)
    if q_sub:
        print(f"[SCRAPER] Found {grade}th Grade Qur'an week link: {q_sub}")
    quran_subj, q_wt = parse_quran(q_sub)

    # 6. Islamic Studies & 7. Computers
    is_subj = parse_ms_islamic_studies(grade, ref=ref)
    comp_subj = parse_ms_computers(grade, ref=ref)

    subjects = {
        'Science': {
            'teacher': 'Mrs. Maoued',
            'module': sci_module,
            'tasks': sci_tasks,
            'tests': sci_tests,
        },
        'Language Arts': ela_subj,
        hist_title: {
            'teacher': hist_teacher,
            'module': hist_mod,
            'tasks': hist_tasks,
            'tests': hist_tests,
        },
    }
    subjects.update(math_subjects)
    subjects["Qur'an & Arabic"] = quran_subj
    subjects['Islamic Studies'] = is_subj
    subjects['Computers'] = comp_subj

    return {
        'grade': grade,
        'grade_name': grade_label(grade),
        'scrape_date': datetime.now().strftime('%Y-%m-%d %H:%M'),
        'reference_date': ref.isoformat(),
        'week_title': q_wt or ela_wk or 'This Week',
        'upcoming_events': events,
        'subjects': subjects,
    }
