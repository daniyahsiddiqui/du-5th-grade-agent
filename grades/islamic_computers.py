"""Shared Islamic Studies and Computers parsers for Elementary (G1-5) and Middle School (G6-8)."""
import re
from grades.common import fetch_site_text, find_quarter_and_week_link, find_subpage_link, TEST_RE, ORDINAL


def parse_elementary_is(grade: int, ref=None):
    ord_slug = f"{ORDINAL[grade]}-grade"
    home_lines, home_links = fetch_site_text('https://sites.google.com/view/elementary-is/home')
    sublink = find_subpage_link(home_links, ord_slug, ref=ref)
    if not sublink:
        sublink, _, _ = find_quarter_and_week_link(f'https://sites.google.com/view/elementary-is/{ord_slug}', ord_slug, ref=ref)

    is_lines = []
    if sublink:
        print(f"[SCRAPER] Found {ord_slug} Islamic Studies week link: {sublink}")
        is_lines, _ = fetch_site_text(sublink)

    is_tests = []
    is_tasks = []
    is_topic = ""
    for line in is_lines:
        low = line.lower()
        if TEST_RE.search(line) and len(line) < 160:
            is_tests.append(line)
        elif any(k in low for k in ['wordwall', 'assignment', 'homework', 'project', 'worksheet', 'workbook', 'activity']):
            task = re.sub(r':?\s*click$', '', line, flags=re.IGNORECASE).strip()
            if len(task) > 4 and not task.lower().startswith('ou must') and task not in is_tasks:
                is_tasks.append(task)
        elif re.match(r'^(Belief in|Chapter|Lesson|Unit|Topic|Prophet|Pillars|Salah|Wudu)\b', line, re.IGNORECASE) and len(line) > 8 and 'presentation' not in low:
            if not is_topic:
                is_topic = line.replace('continued.', '').replace('continued', '').strip(' .:')

    dated = [t for t in is_tests if re.search(r'(monday|tuesday|wednesday|thursday|friday|\d)', t, re.IGNORECASE)]
    is_tests = dated or is_tests

    return {
        'template_type': 'is',
        'teacher': 'Mrs. Mubeen Fatima',
        'chapter_topic': is_topic,
        'subtopics': [],
        'workbook_task': '',
        'presentation_task': '',
        'tasks': is_tasks,
        'tests': is_tests,
    }


def parse_elementary_computers(grade: int, ref=None):
    ord_slug = f"{ORDINAL[grade]}-grade"
    _, home_links = fetch_site_text('https://sites.google.com/view/grade-1-5-computers/home')
    sublink = find_subpage_link(home_links, ord_slug, ref=ref)
    if not sublink:
        sublink, _, _ = find_quarter_and_week_link(f'https://sites.google.com/view/grade-1-5-computers/{ord_slug}', ord_slug, ref=ref)

    comp_lines = []
    if sublink:
        print(f"[SCRAPER] Found {ord_slug} Computers week link: {sublink}")
        comp_lines, _ = fetch_site_text(sublink)

    comp_topic = ""
    edclub_task = ""
    typing_task = ""
    comp_tests = []
    extra_tasks = []
    for idx, line in enumerate(comp_lines):
        low = line.lower()
        if low.startswith('lesson') and ':' in line:
            comp_topic = line.split(':', 1)[1].strip()
        elif low.startswith('complete lesson'):
            parts = [line] + [p for p in comp_lines[idx + 1: idx + 4] if len(p) < 10]
            area = next((l for l in comp_lines if 'digital citizenship' in l.lower()), '')
            edclub_task = ' '.join(parts)
            if area:
                edclub_task = f"Edclub: {edclub_task} ({area.replace('Click on start under', '').strip()})"
        elif 'typing' in low and not typing_task:
            typing_task = "Practice typing on TypingClub / Edclub" if low.startswith('to go to') else line
        elif TEST_RE.search(line) and len(line) < 150:
            comp_tests.append(line)

    return {
        'template_type': 'computers',
        'teacher': 'Mrs. Mubeen Fatima',
        'tech_topic': comp_topic,
        'edclub_task': edclub_task,
        'typing_task': typing_task,
        'tasks': extra_tasks,
        'tests': comp_tests,
    }


def parse_ms_islamic_studies(grade: int, ref=None):
    slug_map = {6: '6th-grade-is', 7: '7th-grade', 8: '8th-grade'}
    gp = slug_map[grade]
    base_url = f"https://sites.google.com/view/dums-islamicstudies/{gp}"
    sublink, base_lines, _ = find_quarter_and_week_link(base_url, gp, ref=ref)
    is_lines = base_lines
    if sublink:
        print(f"[SCRAPER] Found {grade}th Grade Islamic Studies week link: {sublink}")
        sub_lines, _ = fetch_site_text(sublink)
        if sub_lines:
            is_lines = sub_lines

    tasks = []
    tests = []
    topics = []
    for idx, line in enumerate(is_lines):
        low = line.lower()
        if line.strip() == 'Topic' and idx + 1 < len(is_lines):
            t_val = is_lines[idx + 1].strip()
            if t_val and len(t_val) < 60 and t_val not in topics:
                topics.append(t_val)
        elif any(k in low for k in ['project', 'homework', 'hw', 'worksheet', 'due ']) and len(line) < 140:
            if line.strip(' :.').lower() not in ('homework', 'hw', 'project', 'worksheet') and len(line.strip()) > 10 and line not in tasks:
                tasks.append(line)
        elif line.startswith(('OPTION ', 'Option ')):
            details = line
            if idx + 1 < len(is_lines) and len(is_lines[idx + 1]) < 120 and not is_lines[idx + 1].upper().startswith('OPTION'):
                details += ': ' + is_lines[idx + 1]
            if details not in tasks:
                tasks.append(details)
        elif TEST_RE.search(line) and len(line) < 140:
            if line.strip(' :.-').lower() not in ('test', 'quiz', 'exam') and line not in tests:
                tests.append(line)

    module = ', '.join(topics[:2]) if topics else 'Islamic Studies'
    return {
        'teacher': 'Ms. Mahmood',
        'module': module,
        'tasks': tasks,
        'tests': tests,
    }


def parse_ms_computers(grade: int, ref=None):
    ord_slug = f"{ORDINAL[grade]}-grade"
    base_url = f"https://sites.google.com/view/middleschoolcomputers/{ord_slug}"
    sublink, base_lines, _ = find_quarter_and_week_link(base_url, ord_slug, ref=ref)
    comp_lines = base_lines
    if sublink:
        print(f"[SCRAPER] Found {grade}th Grade Computers week link: {sublink}")
        sub_lines, _ = fetch_site_text(sublink)
        if sub_lines:
            comp_lines = sub_lines

    tasks = []
    tests = []
    module = "Computers"
    for line in comp_lines:
        low = line.lower()
        if any(kw in low for kw in ['learn by doing', 'lesson', 'google sheets', 'google docs', 'canva', 'coding']) and len(line) < 85:
            if module == "Computers":
                module = line
            continue
        if TEST_RE.search(line) and len(line) < 150:
            if line not in tests:
                tests.append(line)
        elif any(kw in low for kw in ['fast finisher', 'typing', 'nitro type', 'typing.com', 'edclub', 'complete', 'submit', 'assignment']) and len(line) < 180:
            if not low.startswith('click ') and line.strip(' :.').lower() not in ('assignment', 'assignments', 'complete', 'completed', 'submit') and line not in tasks:
                tasks.append(line)

    return {
        'teacher': 'Mrs. Mubeen Fatima',
        'module': module,
        'tasks': tasks,
        'tests': tests,
    }
