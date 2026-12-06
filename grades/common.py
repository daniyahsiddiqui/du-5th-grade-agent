"""Shared HTML fetching, date/week matching, and text normalization helpers for DU Grades 1-8."""
import os
import re
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from html.parser import HTMLParser


ORDINAL = {1: '1st', 2: '2nd', 3: '3rd', 4: '4th', 5: '5th', 6: '6th', 7: '7th', 8: '8th'}


def grade_label(grade: int) -> str:
    return f"{ORDINAL[int(grade)]} Grade"


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs_dict = dict(attrs)
        if tag == 'a' and 'href' in attrs_dict:
            href = attrs_dict['href']
            if href.startswith('/'):
                href = 'https://sites.google.com' + href
            elif 'google.com/url?' in href:
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
                if qs.get('q'):
                    href = qs['q'][0]
            self.links.append(href)

    def handle_data(self, data):
        cleaned = data.strip()
        if cleaned and not cleaned.startswith('{') and not cleaned.startswith('var ') and len(cleaned) < 500:
            self.text.append(cleaned)


NAV_NOISE = {
    'Search this site', 'Skip to main content', 'Skip to navigation',
    'Home', 'More', 'Google Sites', 'Report abuse', 'Page details',
    'Page updated', 'Embedded Files', 'Welcome Page', 'Class Websites',
    'Tardy Policy', 'DU Parent/Student Handbook', 'Parent-Student Handbook',
}


def fetch_site_text(url):
    """Fetch a Google Sites URL and return (filtered_lines, unwrapped_links, auth_blocked)."""
    res = fetch_site_page(url)
    return res['lines'], res['links']


def fetch_site_page(url):
    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)'}
        cookie_str = os.environ.get('DU_SITES_COOKIE', '').strip()
        if not cookie_str:
            cookie_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'cookies.txt')
            if os.path.exists(cookie_path):
                try:
                    with open(cookie_path, 'r', encoding='utf-8') as cf:
                        cookie_str = cf.read().strip()
                except Exception:
                    pass
        if cookie_str:
            headers['Cookie'] = cookie_str

        req = urllib.request.Request(url, headers=headers)
        resp = urllib.request.urlopen(req, timeout=15)
        final_url = resp.geturl()
        html = resp.read().decode('utf-8', errors='ignore')
        if 'accounts.google.com' in final_url or 'ServiceLogin' in final_url:
            return {'lines': [], 'links': [], 'auth_required': True}

        parser = TextExtractor()
        parser.feed(html)
        if any('accounts.google.com' in l for l in parser.links) and any('Sign in' in t for t in parser.text[:15]):
            return {'lines': [], 'links': [], 'auth_required': True}

        filtered = [
            t.replace('\xa0', ' ').strip()
            for t in parser.text
            if t not in NAV_NOISE
            and not t.startswith('DOCS_timing')
            and 'globals.header' not in t
            and 'function _DumpException' not in t
            and not t.startswith('window.WIZ')
            and not t.startswith('(function')
            and not t.startswith('.rrJNTc')
            and not t.startswith('@media')
        ]
        return {'lines': [f for f in filtered if f], 'links': parser.links, 'auth_required': False}
    except Exception as e:
        print(f"[SCRAPE WARNING] Failed to fetch {url}: {e}")
        return {'lines': [], 'links': [], 'auth_required': False}


MONTHS = {
    'jan': 1, 'january': 1, 'feb': 2, 'february': 2, 'mar': 3, 'march': 3,
    'apr': 4, 'april': 4, 'may': 5, 'jun': 6, 'june': 6, 'jul': 7, 'july': 7,
    'aug': 8, 'august': 8, 'sep': 9, 'sept': 9, 'september': 9,
    'oct': 10, 'october': 10, 'nov': 11, 'november': 11, 'dec': 12, 'december': 12,
}


def get_reference_date(today=None):
    """The date the report is 'for'. On weekends (Saturday/Sunday) look ahead to upcoming Monday."""
    if today is None:
        override = os.environ.get('DU_REFERENCE_DATE', '').strip()
        if override:
            today = date.fromisoformat(override)
        else:
            today = date.today()
    if today.weekday() >= 5:
        today = today + timedelta(days=7 - today.weekday())
    return today


def _school_year_for_month(month, ref):
    school_start_year = ref.year if ref.month >= 7 else ref.year - 1
    return school_start_year if month >= 7 else school_start_year + 1


def parse_week_range(text, ref=None):
    """
    Extract (start_date, end_date) from week labels / URL slugs such as:
      'W9 OCTOBER 5 - OCTOBER 9', 'q2-week-17-nov-30-dec-04', 'nov-30th-dec-4th',
      'week-of-11302026', 'week-of-113026', 'Week of 10/05/2026'
    """
    ref = ref or get_reference_date()
    t = text.lower()
    dates = []

    # Numeric dates: 10/05/2026, 10-05-26
    for m in re.finditer(r'(?<!\d)(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})(?!\d)', t):
        mo, d, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y = y + 2000 if y < 100 else y
        try:
            dates.append(date(y, mo, d))
        except ValueError:
            pass

    # Compact mmddyyyy (week-of-11302026)
    for m in re.finditer(r'(?<!\d)(\d{2})(\d{2})(20\d{2})(?!\d)', t):
        try:
            dates.append(date(int(m.group(3)), int(m.group(1)), int(m.group(2))))
        except ValueError:
            pass

    # Compact mmddyy (week-of-113026)
    if not dates:
        for m in re.finditer(r'week-of-(\d{2})(\d{2})(\d{2})(?!\d)', t):
            try:
                dates.append(date(2000 + int(m.group(3)), int(m.group(1)), int(m.group(2))))
            except ValueError:
                pass

    # Month-name dates: 'nov 30 - dec 4', 'oct-5th-9th'
    month_pat = '|'.join(sorted(MONTHS, key=len, reverse=True))
    last_month = None
    pos = 0
    for m in re.finditer(rf'\b({month_pat})\.?\s*[-_]?\s*(\d{{1,2}})(?:st|nd|rd|th)?\b', t):
        mo = MONTHS[m.group(1)]
        d = int(m.group(2))
        try:
            dates.append(date(_school_year_for_month(mo, ref), mo, d))
            last_month = mo
            pos = m.end()
        except ValueError:
            pass
    if len(dates) == 1 and last_month:
        tail = re.match(r'\s*(?:[-–]|to)\s*(\d{1,2})(?:st|nd|rd|th)?\b', t[pos:])
        if tail:
            d2 = int(tail.group(1))
            mo2 = last_month if d2 >= dates[0].day else (last_month % 12) + 1
            try:
                dates.append(date(_school_year_for_month(mo2, ref), mo2, d2))
            except ValueError:
                pass

    if not dates:
        return None
    start = min(dates)
    end = max(dates) if len(dates) > 1 else start + timedelta(days=4)
    if (end - start).days < 2:
        end = start + timedelta(days=4)
    if (end - start).days > 14:
        end = start + timedelta(days=6)
    return (start, end)


def pick_current(candidates, ref=None):
    """
    candidates: list of (label_text, payload).
    Picks the candidate whose date range contains ref; else if a week starts within 3 days ahead;
    else the most recent week that started on/before ref; else highest week number.
    """
    ref = ref or get_reference_date()
    dated = []
    for label, payload in candidates:
        rng = parse_week_range(label, ref)
        if rng:
            dated.append((rng, label, payload))

    for (start, end), label, payload in dated:
        if start <= ref <= end:
            return payload, label

    upcoming = [d for d in dated if 0 < (d[0][0] - ref).days <= 3]
    if upcoming:
        best = min(upcoming, key=lambda d: d[0][0])
        return best[2], best[1]

    past = [d for d in dated if d[0][0] <= ref]
    if past:
        best = max(past, key=lambda d: d[0][0])
        return best[2], best[1]

    # Fallback: pick highest week number in slug/label (use last match so 'Week-4/week-18' -> 18)
    numbered = []
    for label, payload in candidates:
        matches = re.findall(r'week[-_\s]*(\d+)', label, re.IGNORECASE)
        if matches:
            q_m = re.search(r'q(?:uarter)?[-_\s]*(\d+)', label, re.IGNORECASE)
            q_num = int(q_m.group(1)) if q_m else 0
            numbered.append(((q_num, int(matches[-1])), label, payload))
    if numbered:
        best = max(numbered, key=lambda x: x[0])
        return best[2], best[1]

    if candidates:
        return candidates[-1][1], candidates[-1][0]
    return None, None


def find_subpage_link(links, grade_pattern='5th-grade', ref=None):
    """Pick the weekly sub-page link matching grade_pattern and ref date (or highest week number)."""
    candidates = []
    seen = set()
    gp = grade_pattern.lower()
    for link in links:
        clean = link.split('?')[0].rstrip('/')
        low = clean.lower()
        if gp and gp not in low:
            continue
        if low in seen:
            continue
        if low.endswith('/' + gp) or low.endswith('/' + gp + '/home'):
            continue
        slug = low.split(gp, 1)[1] if gp else low
        if parse_week_range(slug, ref=ref) or re.search(r'week[-_]?\d+', slug):
            seen.add(low)
            candidates.append((slug, clean))
    link, _ = pick_current(candidates, ref=ref)
    return link


def find_quarter_and_week_link(base_url, grade_pattern, ref=None):
    """
    Some teacher sites nest weekly pages under a quarter subpage (e.g., /6th-grade/quarter-2/nov-30th-dec-4th)
    and only expose the quarter link on the grade landing page. Follow quarter links if needed.
    """
    lines, links = fetch_site_text(base_url)
    direct = find_subpage_link(links, grade_pattern, ref=ref)
    if direct:
        return direct, lines, links
    # Look for quarter subpages under grade_pattern
    gp = grade_pattern.lower()
    q_links = []
    for l in links:
        clean = l.split('?')[0].rstrip('/')
        low = clean.lower()
        if gp in low and re.search(r'q(?:uarter|urater)[-_]?\d+', low):
            q_links.append(clean)
    all_sub_links = list(links)
    for ql in sorted(set(q_links), reverse=True):
        _, sub_l = fetch_site_text(ql)
        all_sub_links.extend(sub_l)
    return find_subpage_link(all_sub_links, grade_pattern, ref=ref), lines, all_sub_links


TEST_RE = re.compile(r'\b(test|quiz|checkpoint|exam|assessment)\b', re.IGNORECASE)


BARE_TEST_HEADERS = {
    'test', 'tests', 'quiz', 'quizzes', 'upcoming test', 'upcoming tests',
    'upcoming quiz', 'spelling test', 'exam', 'assessment', 'assessments',
}


def find_tests(lines):
    out = []
    for l in lines:
        s = l.strip(' :.-*')
        low = s.lower()
        if not s or low in BARE_TEST_HEADERS or len(s) < 8:
            continue
        if TEST_RE.search(s) and len(s) < 165:
            if any(skip in low for skip in ['map testing practice', 'map growth testing', 'test  schedule', 'test schedule', 'each module will have two assessment', 'his test will cover', 'this test will cover']):
                continue
            if l.strip() not in out:
                out.append(l.strip())
    return out


def ayah_range_after(lines, idx, lookahead=6):
    chunk = ''.join(lines[idx:idx + lookahead])
    m = re.search(r'\(?\s*(\d+)\s*[-–]\s*(\d+)\s*\)?', chunk)
    if m:
        a, b = sorted([int(m.group(1)), int(m.group(2))])
        return f"{a}–{b}"
    return ''


def merge_fragmented_lines(lines):
    """Join lines where Google Sites split dates, numbers, or punctuation mid-phrase."""
    merged = []
    i = 0
    while i < len(lines):
        cur = lines[i].strip()
        while i + 1 < len(lines):
            nxt = lines[i + 1].strip()
            # e.g. '12/' + '04' + '/26' or 'Week 1' + '8' or '202' + '6'
            if (cur.endswith('/') or cur.endswith('(') or re.search(r'\b(Due|due|on|Week|week|Module)\s+\d*$', cur)) and re.match(r'^[\d/):-]+(\s|$)', nxt) and len(nxt) < 25:
                sep = '' if (cur.endswith('/') or cur.endswith('(') or nxt.startswith('/') or nxt.startswith(')') or (cur[-1:].isdigit() and nxt[:1].isdigit() and len(cur.split()[-1]) <= 3)) else ' '
                cur = f"{cur}{sep}{nxt}"
                i += 1
            elif nxt in ('.', ',', ')', ':'):
                cur = f"{cur}{nxt}"
                i += 1
            else:
                break
        merged.append(cur)
        i += 1
    return merged
