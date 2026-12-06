"""Load and normalize parent subscriptions from a Google Form CSV URL or local CSV file."""
from __future__ import annotations
import csv
import io
import os
import re
import urllib.error
import urllib.request
from grades import SUPPORTED_GRADES


def sanitize_csv_source(raw: str) -> str:
    """
    Clean up common copy-paste artifacts in SUBSCRIBERS_CSV_URL secrets:
    - Markdown links '[url](url)', surrounding quotes/backticks, or line-wrapped URLs with embedded newlines/spaces.
    - Normal Google Sheets '/edit?gid=...' URLs -> converted automatically to '/export?format=csv&gid=...'.
    """
    s = (raw or "").strip().strip('"').strip("'").strip("`").strip()
    if not s:
        return ""

    # Unwrap Markdown link [label](https://...)
    md_match = re.search(r'\((https?://[^)\s]+)\)', s)
    if md_match:
        s = md_match.group(1)
    elif 'http://' in s or 'https://' in s:
        # Remove any accidental whitespace/newlines introduced when pasting into a multiline GitHub Secret box
        idx = s.find('https://') if 'https://' in s else s.find('http://')
        s = re.sub(r'\s+', '', s[idx:]).strip('"').strip("'").strip("`")

    if any(form_pat in s.lower() for form_pat in ('docs.google.com/forms/', 'forms.gle/')):
        raise ValueError(
            "SUBSCRIBERS_CSV_URL points to a Google Form instead of the published Google Sheet CSV. "
            "Open the linked Google Sheet -> File -> Share -> Publish to web -> CSV and use that link."
        )

    # Auto-convert Google Sheets /edit URL to /export?format=csv
    m_edit = re.match(r'^(https://docs\.google\.com/spreadsheets/d/[A-Za-z0-9_-]+)/edit(.*)$', s)
    if m_edit:
        base_sheet, tail = m_edit.group(1), m_edit.group(2)
        m_gid = re.search(r'gid=(\d+)', tail)
        gid_part = f"&gid={m_gid.group(1)}" if m_gid else ""
        s = f"{base_sheet}/export?format=csv{gid_part}"

    return s


def describe_csv_source(src: str) -> str:
    """Log-safe description of the CSV URL (masks the sheet ID) to help debug secret typos."""
    if not src.startswith(('http://', 'https://')):
        return f"local file: {src}"
    m = re.match(r'^(https?://[^/]+)(/spreadsheets/d/(?:e/)?)([^/?#]+)(/[^?#]*)?(\?[^#]*)?', src)
    if not m:
        return f"unrecognized URL shape (len={len(src)}, host={src.split('/')[2] if src.count('/') >= 2 else '?'})"
    host, pre, sheet_id, path, query = m.groups()
    return f"{host}{pre}{sheet_id[:6]}...({len(sheet_id)} chars){path or ''}{query or ''}"


def _fetch_csv_text(source: str) -> str:
    if source.startswith(('http://', 'https://')):
        req = urllib.request.Request(source, headers={'User-Agent': 'Mozilla/5.0'})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.read().decode('utf-8-sig', errors='replace')
        except urllib.error.HTTPError as e:
            hint = ""
            if e.code in (401, 403):
                hint = (
                    " The Google Sheet is not publicly published as CSV. Open the sheet -> File -> Share -> "
                    "Publish to web -> choose the responses tab + 'Comma-separated values (.csv)' -> Publish, "
                    "then copy that exact link into the SUBSCRIBERS_CSV_URL GitHub secret."
                )
            raise RuntimeError(
                f"HTTP {e.code} fetching subscriber CSV from {describe_csv_source(source)}.{hint}"
            ) from e
    with open(source, 'r', encoding='utf-8-sig') as f:
        return f.read()


def parse_grades_field(raw: str) -> list[int]:
    """Parse '3rd Grade, 5th Grade, 7th Grade' or '3, 5, 7' -> [3, 5, 7]."""
    if not raw:
        return []
    nums = [int(m) for m in re.findall(r'\b([1-8])(?:st|nd|rd|th)?\b', raw, re.IGNORECASE)]
    return sorted({n for n in nums if n in SUPPORTED_GRADES})


def parse_nicknames_field(raw: str, grades: list[int]) -> dict[int, str]:
    """
    Parse optional child nicknames:
      - Keyed format: '3: Yusuf, 5: Aisha, 7: Omar' or '5th - Aisha; 7th - Omar'
      - Positional format: 'Yusuf, Aisha, Omar' paired with sorted grades [3, 5, 7]
    """
    if not raw or not raw.strip():
        return {}
    parts = [p.strip() for p in re.split(r'[,\n;]+', raw) if p.strip()]
    mapped: dict[int, str] = {}
    positional: list[str] = []

    for part in parts:
        m = re.match(r'^(?:grade\s*)?([1-8])(?:st|nd|rd|th)?(?:\s*grade)?\s*[:=\-–]\s*(.+)$', part, re.IGNORECASE)
        if m:
            g = int(m.group(1))
            name = re.sub(r'[^A-Za-z0-9 _\'-]', '', m.group(2)).strip()
            if g in grades and name:
                mapped[g] = name
        else:
            m2 = re.match(r'^(.+?)\s*[:=\-–(]\s*(?:grade\s*)?([1-8])(?:st|nd|rd|th)?\)?$', part, re.IGNORECASE)
            if m2:
                g = int(m2.group(2))
                name = re.sub(r'[^A-Za-z0-9 _\'-]', '', m2.group(1)).strip()
                if g in grades and name:
                    mapped[g] = name
            else:
                clean_name = re.sub(r'[^A-Za-z0-9 _\'-]', '', part).strip()
                if clean_name:
                    positional.append(clean_name)

    if not mapped and positional:
        for g, name in zip(grades, positional):
            mapped[g] = name
    return mapped


def parse_frequency_field(raw: str) -> str:
    """Normalize frequency into 'weekly', 'twice_weekly', or 'unsubscribe'."""
    low = (raw or '').strip().lower()
    if any(k in low for k in ('unsub', 'stop', 'pause', 'remove', 'cancel', 'none')):
        return 'unsubscribe'
    if any(k in low for k in ('twice', 'two', '2x', 'wednesday', 'both', 'sun & wed', 'sun + wed')):
        return 'twice_weekly'
    return 'weekly'


def _find_col(headers: list[str], keywords: tuple[str, ...], exclude: set[int] | None = None) -> int | None:
    exclude = exclude or set()
    for kw in keywords:
        for idx, h in enumerate(headers):
            if idx in exclude:
                continue
            if kw in h.strip().lower():
                return idx
    return None


def load_subscribers(csv_source: str | None = None) -> list[dict]:
    """
    Load subscribers from CSV URL or file path.
    Latest row per lowercase email wins (resubmitting the Google Form updates settings or unsubscribes).
    """
    src = sanitize_csv_source(csv_source or os.environ.get('SUBSCRIBERS_CSV_URL', ''))
    if not src:
        return []

    raw_csv = _fetch_csv_text(src)
    reader = csv.reader(io.StringIO(raw_csv))
    rows = [r for r in reader if any(cell.strip() for cell in r)]
    if len(rows) < 2:
        return []

    headers = rows[0]
    freq_idx = _find_col(headers, ('frequency', 'how often', 'schedule'))
    used = {freq_idx} if freq_idx is not None else set()
    email_idx = _find_col(headers, ('email address', 'email id', 'parent email', 'email'), exclude=used)
    if email_idx is not None:
        used.add(email_idx)
    grades_idx = _find_col(headers, ('which grade', 'grades', 'grade'), exclude=used)
    if grades_idx is not None:
        used.add(grades_idx)
    nick_idx = _find_col(headers, ('nickname', 'children name', 'student name', 'kid', 'child', 'optional'), exclude=used)

    if email_idx is None or grades_idx is None:
        raise ValueError(f"Subscriber CSV must have Email and Grades columns. Found headers: {headers}")

    by_email: dict[str, dict] = {}
    for row in rows[1:]:
        def cell(i):
            return row[i].strip() if (i is not None and i < len(row)) else ''

        email = cell(email_idx).lower()
        if not email or '@' not in email:
            continue
        freq = parse_frequency_field(cell(freq_idx))
        grades = parse_grades_field(cell(grades_idx))
        nicknames = parse_nicknames_field(cell(nick_idx), grades)
        by_email[email] = {
            'email': email,
            'grades': grades,
            'nicknames': nicknames,
            'frequency': freq,
        }

    active = [
        sub for sub in by_email.values()
        if sub['frequency'] != 'unsubscribe' and len(sub['grades']) > 0
    ]
    return active


def filter_due_subscribers(subscribers: list[dict], slot: str) -> list[dict]:
    """
    slot:
      - 'sunday': both 'weekly' and 'twice_weekly'
      - 'wednesday': only 'twice_weekly'
      - 'all': every active subscriber
    """
    s = slot.lower()
    if s in ('sunday', 'all'):
        return list(subscribers)
    if s == 'wednesday':
        return [sub for sub in subscribers if sub['frequency'] == 'twice_weekly']
    raise ValueError(f"Unknown schedule slot: {slot}")
