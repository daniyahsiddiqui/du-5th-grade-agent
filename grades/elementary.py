"""Elementary scrapers for DU Grades 1, 2, 3, and 4."""
import os
import re
from datetime import datetime
from grades.common import (
    fetch_site_page,
    fetch_site_text,
    find_subpage_link,
    find_tests,
    get_reference_date,
    merge_fragmented_lines,
    TEST_RE,
)
from grades.quran import parse_elementary_quran_awadallah, parse_grade1_quran_ghazawna
from grades.islamic_computers import parse_elementary_is, parse_elementary_computers


def parse_grade_1():
    ref = get_reference_date()
    home_url = os.environ.get('GRADE_1_HOMEROOM_URL', 'https://sites.google.com/view/du-1st-grade/home')
    home_lines, home_links = fetch_site_text(home_url)
    week_link = find_subpage_link(home_links, 'du-1st-grade', ref=ref)
    wk_lines = []
    if week_link:
        print(f"[SCRAPER] Found 1st Grade week link: {week_link}")
        wk_lines, _ = fetch_site_text(week_link)
    else:
        wk_lines = home_lines

    merged = merge_fragmented_lines(wk_lines)
    week_title = ""
    for l in merged:
        m = re.search(r'(Week\s*\d+)', l, re.IGNORECASE)
        if m and 'welcome' not in l.lower():
            week_title = m.group(1).title()
            break

    # Split into ELA (before Math Module) and Math (starting at Math Module)
    math_idx = next((i for i, l in enumerate(merged) if re.match(r'^Module\s+\d+\s*:\s*(Understand|Add|Subtract|Place|Measure|Count|Data|Shape)', l, re.I)), len(merged))
    ela_lines = merged[:math_idx]
    math_lines = merged[math_idx:]

    ela_module = next((l for l in ela_lines if re.match(r'^Module\s+\d+', l, re.I)), "Language Arts")
    ela_tasks = []
    ela_tests = []
    spelling_words = []
    in_spelling = False
    for l in ela_lines:
        low = l.lower()
        if 'high-frequency question words' in low or 'spelling words' in low:
            in_spelling = True
            continue
        if in_spelling:
            if len(l) <= 18 and re.match(r'^[A-Za-z\'-]+$', l) and low not in ('challenge', 'writing', 'own'):
                if l not in spelling_words:
                    spelling_words.append(l)
                continue
            elif 'challenge words' in low:
                continue
            else:
                in_spelling = False

        if TEST_RE.search(l) and len(l) < 120 and 'moving forward' not in low and 'each module' not in low:
            if l not in ela_tests:
                ela_tests.append(l)
        elif 'reading logs are due' in low or '400 minutes of reading' in low:
            ela_tasks.append(l)
        elif 'personal narratives' in low or 'writing' in low and 'work on' in low:
            ela_tasks.append(l)

    math_module = math_lines[0] if math_lines else "Mathematics"
    math_tasks = []
    math_tests = []
    for l in math_lines:
        low = l.lower()
        if 'practice worksheet will be assigned as homework' in low:
            math_tasks.append("Complete daily lesson practice worksheet and return next day")
        elif 'form a' in low and 'homework' in low:
            math_tasks.append("Module Form A review homework (when sent home)")
        elif TEST_RE.search(l) and len(l) < 110 and 'each module' not in low and l not in ('test', 'Assessment:'):
            math_tests.append(l)

    # Qur'an & Arabic (Mrs. Ghazawna)
    _, q_home_links = fetch_site_text('https://sites.google.com/view/arabic-quran-kg-g1-g3/1st-grade')
    q_sub = find_subpage_link(q_home_links, '1st-grade', ref=ref)
    if q_sub:
        print(f"[SCRAPER] Found 1st Grade Qur'an week link: {q_sub}")
    quran_subj, q_wt = parse_grade1_quran_ghazawna(q_sub)

    return {
        'grade': 1,
        'grade_name': '1st Grade',
        'scrape_date': datetime.now().strftime('%Y-%m-%d %H:%M'),
        'reference_date': ref.isoformat(),
        'week_title': week_title or q_wt or 'This Week',
        'upcoming_events': [],
        'subjects': {
            'Language Arts': {
                'teacher': 'Mrs. Farooqui',
                'module': ela_module,
                'writing_tasks': list(dict.fromkeys(ela_tasks)),
                'spelling_words': spelling_words[:18],
                'tests': ela_tests,
            },
            'Mathematics': {
                'teacher': 'Mrs. Farooqui',
                'module': math_module,
                'tasks': list(dict.fromkeys(math_tasks)),
                'tests': math_tests,
            },
            "Qur'an & Arabic": quran_subj,
            'Islamic Studies': parse_elementary_is(1, ref=ref),
            'Computers': parse_elementary_computers(1, ref=ref),
        },
    }


def parse_grade_2():
    ref = get_reference_date()
    base = os.environ.get('GRADE_2_HOMEROOM_URL', 'https://sites.google.com/view/du-2nd-grade/home')

    def parse_2nd_subpage(url, subj_label):
        lines, _ = fetch_site_text(url)
        merged = merge_fragmented_lines(lines)
        wk = ""
        mod = subj_label
        ixls = []
        ixl_due = ""
        tasks = []
        tests = []
        in_ixl = False
        for idx, l in enumerate(merged):
            low = l.lower()
            if not wk and re.search(r'\bweek\s*\d+', low):
                wk = l
            if 'module' in low or 'unit' in low or 'chapter' in low:
                m_mod = re.search(r'((?:Module|Unit|Chapter)\s*\d+[^.,]*)', l, re.I)
                if m_mod and mod == subj_label:
                    mod = m_mod.group(1).strip()
            if 'ixl assignment' in low:
                in_ixl = True
                if 'additional practice' in low or 'optional' in low:
                    in_ixl = False
                continue
            if in_ixl:
                if low.startswith('due date'):
                    parts = [l] + [p for p in merged[idx + 1:idx + 4] if len(p) < 30 and not p.lower().startswith('at home')]
                    ixl_due = ' '.join(parts)
                    in_ixl = False
                elif re.match(r'^[A-Z]{1,3}\.\d+\b', l):
                    ixls.append(l)
            if 'read for' in low and 'minutes' in low:
                tasks.append("Independent Reading: 15–20 minutes daily (complete monthly Reading Log)")
            if TEST_RE.search(l) and 'map growth' not in low and len(l) < 130:
                tests.extend(find_tests([l]))
        return {
            'teacher': 'Ms. Ayesha Umer',
            'module': mod,
            'ixl_due': ixl_due,
            'ixl_items': ixls,
            'tasks': list(dict.fromkeys(tasks)),
            'tests': list(dict.fromkeys(tests)),
            '_wk': wk,
        }

    ela = parse_2nd_subpage(f"{base}/language-arts", "Language Arts")
    math = parse_2nd_subpage(f"{base}/math", "Mathematics")
    sci = parse_2nd_subpage(f"{base}/science", "Science")
    ss = parse_2nd_subpage(f"{base}/social-studies", "Social Studies")
    wk_hint = ela.pop('_wk', '') or math.pop('_wk', '')
    sci.pop('_wk', None)
    ss.pop('_wk', None)

    _, q_links = fetch_site_text('https://sites.google.com/view/arabic-quran-g4-g2/2nd-grade')
    q_sub = find_subpage_link(q_links, '2nd-grade', ref=ref)
    if q_sub:
        print(f"[SCRAPER] Found 2nd Grade Qur'an week link: {q_sub}")
    quran_subj, q_wt = parse_elementary_quran_awadallah(q_sub)

    return {
        'grade': 2,
        'grade_name': '2nd Grade',
        'scrape_date': datetime.now().strftime('%Y-%m-%d %H:%M'),
        'reference_date': ref.isoformat(),
        'week_title': q_wt or wk_hint or 'This Week',
        'upcoming_events': [],
        'subjects': {
            'Language Arts': ela,
            'Mathematics': math,
            'Science': sci,
            'Social Studies': ss,
            "Qur'an & Arabic": quran_subj,
            'Islamic Studies': parse_elementary_is(2, ref=ref),
            'Computers': parse_elementary_computers(2, ref=ref),
        },
    }


def parse_grade_3():
    ref = get_reference_date()
    home_url = os.environ.get('GRADE_3_HOMEROOM_URL', 'https://sites.google.com/view/du-3rd-grade/home')
    page = fetch_site_page(home_url)

    subjects = {}
    if page.get('auth_required') or not page['lines']:
        subjects['Homeroom (ELA / Math / Science / SS)'] = {
            'teacher': '3rd Grade Homeroom Teacher',
            'module': 'Restricted Google Site',
            'tasks': ['3rd Grade homeroom Google Site requires a school Google login; public subjects are listed on the right.'],
            'tests': [],
        }
    else:
        merged = merge_fragmented_lines(page['lines'])
        tasks = [l for l in merged if any(k in l.lower() for k in ['homework', 'ixl', 'due', 'reading', 'worksheet']) and len(l) < 140]
        subjects['Homeroom (Core Subjects)'] = {
            'teacher': '3rd Grade Homeroom Teacher',
            'module': 'Core Subjects',
            'tasks': tasks[:10],
            'tests': find_tests(merged),
        }

    _, q_links = fetch_site_text('https://sites.google.com/view/arabic-quran-g4-g2/3rd-grade')
    q_sub = find_subpage_link(q_links, '3rd-grade', ref=ref)
    if q_sub:
        print(f"[SCRAPER] Found 3rd Grade Qur'an week link: {q_sub}")
    quran_subj, q_wt = parse_elementary_quran_awadallah(q_sub)

    subjects["Qur'an & Arabic"] = quran_subj
    subjects['Islamic Studies'] = parse_elementary_is(3, ref=ref)
    subjects['Computers'] = parse_elementary_computers(3, ref=ref)

    return {
        'grade': 3,
        'grade_name': '3rd Grade',
        'scrape_date': datetime.now().strftime('%Y-%m-%d %H:%M'),
        'reference_date': ref.isoformat(),
        'week_title': q_wt or 'This Week',
        'upcoming_events': [],
        'subjects': subjects,
    }


def parse_grade_4():
    ref = get_reference_date()
    hw_lines, _ = fetch_site_text('https://sites.google.com/view/du-4th-grade/homework')
    sched_lines, _ = fetch_site_text('https://sites.google.com/view/du-4th-grade/class-work-and-test-schedule')

    # Keep only active block BEFORE 'Archive'
    active_hw = []
    for l in hw_lines:
        if l.lower().startswith('archive'):
            break
        active_hw.append(l)
    merged_hw = merge_fragmented_lines(active_hw)

    active_sched = []
    for l in sched_lines:
        if l.lower().startswith('archive'):
            break
        active_sched.append(l)
    merged_sched = merge_fragmented_lines(active_sched)

    math_ixls, ela_ixls, sci_ixls, ss_ixls = [], [], [], []
    math_tasks = []
    ela_tasks = ["Daily Reading Log: 20 minutes daily (parent signature required; due Monday)"]
    math_due = ""
    ela_due = ""

    for idx, l in enumerate(merged_hw):
        up = l.upper()
        low = l.lower()
        if 'hmh-' in low:
            parts = [l] + [p for p in merged_hw[idx + 1:idx + 5] if 'math(' not in p.lower() and not p.lower().startswith('due') and len(p) < 70]
            joined_hmh = re.sub(r'Lesson\s+0\s+(\d)', r'Lesson 0\1', ' '.join(parts))
            joined_hmh = re.sub(r'\s+,', ',', joined_hmh)
            math_tasks.append(joined_hmh)
        elif up.startswith('MATH - IXL') or up.startswith('MATH IXL'):
            math_ixls.append(l.split('IXL', 1)[1].strip(' -:'))
        elif up.startswith('ELA') and 'IXL' in up:
            ela_ixls.append(l.split('IXL', 1)[1].strip(' -:'))
        elif up.startswith('SCIENCE') and 'IXL' in up:
            sci_ixls.append(l.split('IXL', 1)[1].strip(' -:'))
        elif (up.startswith('SS') or 'SOCIAL STUDIES' in up) and 'IXL' in up:
            ss_ixls.append(l.split('IXL', 1)[1].strip(' -:'))
        elif low.startswith('due ') and not math_due:
            math_due = l
        elif low.startswith('due ') and not ela_due:
            ela_due = l

    sched_tests = [l for l in find_tests(merged_sched) if 'schedule' not in l.lower()]

    _, q_links = fetch_site_text('https://sites.google.com/view/arabic-quran-g4-g2/4th-grade')
    q_sub = find_subpage_link(q_links, '4th-grade', ref=ref)
    if q_sub:
        print(f"[SCRAPER] Found 4th Grade Qur'an week link: {q_sub}")
    quran_subj, q_wt = parse_elementary_quran_awadallah(q_sub)

    return {
        'grade': 4,
        'grade_name': '4th Grade',
        'scrape_date': datetime.now().strftime('%Y-%m-%d %H:%M'),
        'reference_date': ref.isoformat(),
        'week_title': q_wt or 'This Week',
        'upcoming_events': [],
        'subjects': {
            'Language Arts': {
                'teacher': '4th Grade Homeroom Teacher',
                'module': 'Language Arts',
                'writing_tasks': ela_tasks,
                'ixl_due': ela_due or math_due,
                'ixl_items': [f"IXL Skill {c}" for c in ela_ixls],
                'tests': sched_tests,
            },
            'Mathematics': {
                'teacher': '4th Grade Homeroom Teacher',
                'module': 'HMH Mathematics',
                'tasks': math_tasks,
                'ixl_codes': math_ixls,
                'tests': [],
            },
            'Science': {
                'teacher': '4th Grade Homeroom Teacher',
                'module': 'Science',
                'ixl_due': math_due,
                'ixl_items': [f"IXL Skill {c}" for c in sci_ixls],
                'tasks': [],
                'tests': [],
            },
            'Social Studies': {
                'teacher': '4th Grade Homeroom Teacher',
                'module': 'Social Studies',
                'ixl_due': math_due,
                'ixl_items': [f"IXL Skill {c}" for c in ss_ixls],
                'tasks': [],
                'tests': [],
            },
            "Qur'an & Arabic": quran_subj,
            'Islamic Studies': parse_elementary_is(4, ref=ref),
            'Computers': parse_elementary_computers(4, ref=ref),
        },
    }
