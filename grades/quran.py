"""Unified Qur'an & Arabic parser supporting Mrs. Luteify (G5-8), Mrs. Awadallah (G2-4), and Mrs. Ghazawna (G1)."""
import re
from grades.common import fetch_site_text, ayah_range_after, find_tests, merge_fragmented_lines, TEST_RE

CANONICAL_SURAHS = {
    'jinn': 'Surah Al-Jinn',
    'muzzamil': 'Surah Al-Muzzammil',
    'muzzammil': 'Surah Al-Muzzammil',
    'muddathir': 'Surah Al-Muddaththir',
    'muddaththir': 'Surah Al-Muddaththir',
    'qiyamah': 'Surah Al-Qiyamah',
    'insan': 'Surah Al-Insan',
    'mursalat': 'Surah Al-Mursalat',
    'naba': 'Surah An-Naba',
    'nazeat': "Surah An-Nazi'at",
    'naziat': "Surah An-Nazi'at",
    'abasa': "Surah 'Abasa",
    'takwir': 'Surah At-Takwir',
    'infitar': 'Surah Al-Infitar',
    'infitaar': 'Surah Al-Infitar',
    'mutaffifin': 'Surah Al-Mutaffifin',
    'mutafifin': 'Surah Al-Mutaffifin',
    'mutafifeen': 'Surah Al-Mutaffifin',
    'inshiqaq': 'Surah Al-Inshiqaq',
    'buruj': 'Surah Al-Buruj',
    'burooj': 'Surah Al-Buruj',
    'tariq': 'Surah At-Tariq',
    'ala': "Surah Al-A'la",
    'ghashiyah': 'Surah Al-Ghashiyah',
    'ghashiah': 'Surah Al-Ghashiyah',
    'waqia': "Surah Al-Waqi'ah",
    'fajr': 'Surah Al-Fajr',
    'nuh': 'Surah Nuh',
    'maarij': 'Surah Al-Maarij',
    'mulk': 'Surah Al-Mulk',
    'qalam': 'Surah Al-Qalam',
    'haqqah': 'Surah Al-Haqqah',
    'hadid': 'Surah Al-Hadid',
    'mujadilah': 'Surah Al-Mujadilah',
    'hashr': 'Surah Al-Hashr',
    'mumtahanah': 'Surah Al-Mumtahanah',
    'saff': 'Surah As-Saff',
    'jumuah': "Surah Al-Jumu'ah",
    'munafiqun': 'Surah Al-Munafiqun',
    'taghabun': 'Surah At-Taghabun',
    'talaq': 'Surah At-Talaq',
    'tahrim': 'Surah At-Tahrim',
    'kahf': 'Surat Al-Kahf',
    'duha': 'Surah Ad-Duha',
    'dhuhaa': 'Surah Ad-Duha',
    'sharh': 'Surah Ash-Sharh',
    'asharh': 'Surah Ash-Sharh',
    'teen': 'Surah At-Tin',
    'tin': 'Surah At-Tin',
    'alaq': 'Surah Al-Alaq',
    'qadr': 'Surah Al-Qadr',
    'bayyina': 'Surah Al-Bayyinah',
    'bayyinah': 'Surah Al-Bayyinah',
    'albayinah': 'Surah Al-Bayyinah',
    'zalzalah': 'Surah Az-Zalzalah',
    'adiyat': "Surah Al-'Adiyat",
    'qariah': "Surah Al-Qari'ah",
    'takathur': 'Surah At-Takathur',
    'asr': 'Surah Al-Asr',
    'humazah': 'Surah Al-Humazah',
    'fil': 'Surah Al-Fil',
    'quraysh': 'Surah Quraysh',
    'maun': "Surah Al-Ma'un",
    'kawthar': 'Surah Al-Kawthar',
    'kafirun': 'Surah Al-Kafirun',
    'nasr': 'Surah An-Nasr',
    'masad': 'Surah Al-Masad',
    'ikhlas': 'Surah Al-Ikhlas',
    'falaq': 'Surah Al-Falaq',
    'nas': 'Surah An-Nas',
    'balad': 'Surah Al-Balad',
    'shams': 'Surah Ash-Shams',
    'layl': 'Surah Al-Layl',
}


def canonicalize_surah(text):
    low = text.lower()
    for key, can in sorted(CANONICAL_SURAHS.items(), key=lambda kv: len(kv[0]), reverse=True):
        if re.search(rf'(?:^|[^a-z]){re.escape(key)}(?:$|[^a-z])', low) or f'al{key}' in low or f'al-{key}' in low:
            return can
    return text.strip(' :,.')


def _extract_platforms(q_lines, q_links):
    platforms = []
    for l in q_links:
        low_link = l.lower()
        if 'blooket' in low_link and 'Blooket Game' not in platforms:
            platforms.append('Blooket Game')
        elif 'quizlet' in low_link and 'Quizlet Flashcards' not in platforms:
            platforms.append('Quizlet Flashcards')
        elif 'wordwall' in low_link and 'Wordwall Activity' not in platforms:
            platforms.append('Wordwall Activity')
        elif 'liveworksheets' in low_link and 'Interactive Worksheet' not in platforms:
            platforms.append('Interactive Worksheet')
    for line in q_lines:
        low = line.lower()
        if 'blooket' in low and 'Blooket Game' not in platforms:
            platforms.append('Blooket Game')
        if 'quizlet' in low and 'Quizlet Flashcards' not in platforms:
            platforms.append('Quizlet Flashcards')
        if 'wordwall' in low and 'Wordwall Activity' not in platforms:
            platforms.append('Wordwall Activity')
        if ('notebook' in low or 'book page' in low) and 'Book/Notebook Practice' not in platforms:
            platforms.append('Book/Notebook Practice')
    return platforms


def parse_quran(sublink, teacher='Mrs. Iman Luteify'):
    """Parse Mrs. Luteify's Qur'an & Arabic weekly page (Grades 5-8). Returns (subject_dict, week_title)."""
    q_lines, q_links = fetch_site_text(sublink) if sublink else ([], [])

    quran_week = ""
    for line in q_lines:
        m = re.search(r'(Q\d+\s*Week\s*\d+.*)$', line, re.IGNORECASE)
        if m:
            quran_week = m.group(1).strip()
            break

    def clean_surah_name(lines, k):
        raw = lines[k].strip(' :')
        nxt = lines[k + 1].strip(' :') if k + 1 < len(lines) else ''
        if raw.lower() in ('surah a', 'surat a') and nxt.lower().startswith('l-'):
            return canonicalize_surah(f"Surah Al-{nxt[2:]}")
        if raw.lower().endswith('-') and nxt:
            return canonicalize_surah(f"{raw}{nxt}")
        if '&' in nxt:
            left = "Surah 'Abasa" if raw.lower() in ('surah a', 'surat a') else canonicalize_surah(raw)
            latin = re.findall(r"[A-Za-z][A-Za-z'-]+", nxt.split('&', 1)[1])
            if latin:
                right = canonicalize_surah(' '.join(latin))
                return f"{left} & {right}"
        combined = f"{raw} {nxt}" if (nxt and not nxt.startswith('سُورة') and len(nxt) < 25 and re.match(r'^[A-Za-z-]+$', nxt)) else raw
        return canonicalize_surah(combined)

    def next_surah(idx, lookahead=4):
        for k in range(idx + 1, min(idx + 1 + lookahead, len(q_lines))):
            if re.match(r'^:?\s*Sura[ht]\b', q_lines[k], re.IGNORECASE):
                return k, clean_surah_name(q_lines, k)
        return None, None

    main_hifz = ""
    hifz_ranges = []
    hifz_surah = ""
    review_surahs = []
    friday_recitation = ""
    quran_tests = []
    current_day = ""
    day_names = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday')

    for idx, line in enumerate(q_lines):
        low = line.lower().strip()
        if low in day_names:
            current_day = line.strip().title()
        if line.strip() == 'حِفظ':
            k, surah = next_surah(idx)
            if surah:
                hifz_surah = surah
                rng = ayah_range_after(q_lines, k + 1, 8)
                if rng:
                    sep = '–' if '–' in rng else '-'
                    hifz_ranges.extend([int(p) for p in rng.split(sep) if p.isdigit()])
        elif 'مراجعة' in line:
            k, surah = next_surah(idx)
            if surah and surah.lower() not in ('surah', 'surat', 'surah a', 'surat a') and surah not in review_surahs:
                review_surahs.append(surah)
        elif 'unit test will be on' in low:
            nxt_part = q_lines[idx + 1].strip() if idx + 1 < len(q_lines) else ''
            quran_tests.append(f"Arabic {line.strip()} {nxt_part}".replace(' ,', ',').strip())
        elif line.strip() == 'TEST:':
            k, surah = next_surah(idx - 1)
            if surah:
                rng = ayah_range_after(q_lines, k + 1, 8)
                day = f" on {current_day}" if current_day else ""
                quran_tests.append(f"{surah}{' (Ayah ' + rng + ')' if rng else ''} Hifz Test{day}")
        elif 'kahf' in low and len(line) < 90:
            rng = ayah_range_after(q_lines, idx, 4)
            friday_recitation = f"Surat Al-Kahf{' (Ayah ' + rng + ')' if rng else ''}"

    if hifz_surah and hifz_ranges:
        main_hifz = f"{hifz_surah} (Ayah {min(hifz_ranges)}–{max(hifz_ranges)})"
    elif hifz_surah:
        main_hifz = hifz_surah

    if hifz_surah:
        hifz_base = hifz_surah.replace('Surah ', '').replace('Surat ', '').lower()
        distinct_reviews = [s for s in review_surahs if hifz_base not in s.lower()]
        if distinct_reviews:
            review_surahs = distinct_reviews

    arabic_platforms = _extract_platforms(q_lines, q_links)
    arabic_unit = ""
    arabic_topics = []
    study_guide = ""
    flashcards_list = []

    for idx, line in enumerate(q_lines):
        low = line.lower()
        if re.search(r'\bHW\b', line) and not arabic_unit:
            arabic_unit = line.replace('HW', '').strip()
        elif ('العُطْلَة' in line or 'العطلة الأسبوعية' in line) and not arabic_unit:
            arabic_unit = "العُطْلَة الأُسْبُوعِيَّة (Weekly Break / Weekend)"
        elif ('نُور الْعَرَبِيَّة' in line or 'noor al' in low) and not arabic_unit:
            # Look ahead 2 lines for unit title like '(in Classroom)' or Arabic title
            sub_parts = [p for p in q_lines[idx + 1:idx + 4] if len(p) < 40 and not p.startswith('Students')]
            arabic_unit = f"Noor Al-Arabiyyah {' '.join(sub_parts[:2])}".strip()

        if 'حَرف البَاء' in line or 'letter baa' in low:
            top = "Letter Baa (حرف الباء) Pronunciation & Reading"
            if top not in arabic_topics:
                arabic_topics.append(top)
        elif 'question words' in low or 'ادوات الاستفهام' in line:
            top = "Question Words / أدوات الاستفهام (Who, When, How, What, Why)"
            if top not in arabic_topics:
                arabic_topics.append(top)
        elif 'آداب' in line or 'food etiquettes' in low:
            top = "Arabic Lesson — آداب الطَّعَامِ (Food Etiquettes)"
            if top not in arabic_topics:
                arabic_topics.append(top)
        elif 'noon sakinah' in low:
            top = "Tajweed: Rules of Noon Sakinah and Tanween"
            if top not in arabic_topics:
                arabic_topics.append(top)

        if 'due date' in low and not study_guide:
            parts = [line]
            for k in range(idx + 1, min(idx + 5, len(q_lines))):
                parts.append(q_lines[k])
                if 'inshallah' in q_lines[k].lower():
                    break
            raw_sg = ' '.join(parts)
            raw_sg = re.sub(r'(\w)\s(y,)', r'\1\2', raw_sg)
            raw_sg = re.sub(r'(\d) (\d)(?!\d)', r'\1\2', raw_sg)
            study_guide = raw_sg

        if any(k in low for k in ['quizlet', 'wordwall', 'flashcard']) and len(line) < 100:
            if line not in flashcards_list:
                flashcards_list.append(line)

    week_title = ""
    match = re.search(r'Q(\d+)[\s_-]*Week\s*(\d+)', quran_week, re.IGNORECASE)
    if match:
        week_title = f"Quarter {match.group(1)} Week {int(match.group(2))}"

    subject = {
        'template_type': 'quran',
        'teacher': teacher,
        'week': quran_week,
        'main_hifz': main_hifz,
        'review_surahs': review_surahs,
        'friday_recitation': friday_recitation,
        'arabic_unit': arabic_unit,
        'arabic_topics': arabic_topics,
        'study_guide': study_guide,
        'arabic_platforms': arabic_platforms,
        'flashcards': flashcards_list,
        'tests': list(dict.fromkeys(quran_tests)),
    }
    return subject, week_title


def parse_elementary_quran_awadallah(sublink, teacher='Mrs. Awadallah'):
    """Parse Mrs. Awadallah's Qur'an & Arabic weekly page (Grades 2-4)."""
    q_lines, q_links = fetch_site_text(sublink) if sublink else ([], [])
    merged = merge_fragmented_lines(q_lines)

    week_label = ""
    main_hifz = ""
    arabic_topics = []
    tests = []

    joined = ' '.join(q_lines)
    m_wk = re.search(r'(Q\d+\s*Week\s*\d+)', joined, re.IGNORECASE)
    if m_wk:
        week_label = re.sub(r'\s+', ' ', m_wk.group(1)).strip()

    # Extract Surah & verse range
    m_surah = re.search(r'Sura[ht]\s+([A-Za-z\'-]+)', joined, re.IGNORECASE)
    if m_surah:
        surah = canonicalize_surah(f"Surah {m_surah.group(1)}")
        m_v = re.search(r'(?:verses?|ayahs?)\s*\(?\s*(\d+)\s*[-–]\s*(\d+)\s*\)?', joined, re.IGNORECASE)
        main_hifz = f"{surah} (Ayah {m_v.group(1)}–{m_v.group(2)})" if m_v else surah

    for idx, line in enumerate(merged):
        low = line.lower()
        if "arabic of qur'an" in low or 'arabic:' in low:
            for nxt in merged[idx + 1:idx + 4]:
                if len(nxt) > 8 and 'materials' not in nxt.lower():
                    cleaned_top = nxt.replace("Insah'Allah,", "").replace("Insha'Allah,", "").strip(' ,(:')
                    if cleaned_top:
                        arabic_topics.append(cleaned_top)
                    break
        if 'memorization quiz on' in low and idx + 1 < len(merged):
            tests.append(f"{line} {merged[idx + 1]}".strip())
        elif TEST_RE.search(line) and 'festival' not in low:
            tests.extend(find_tests([line]))

    platforms = _extract_platforms(q_lines, q_links)
    week_title = ""
    m_wt = re.search(r'Q(\d+)\s*Week\s*(\d+)', week_label, re.IGNORECASE)
    if m_wt:
        week_title = f"Quarter {m_wt.group(1)} Week {int(m_wt.group(2))}"

    return {
        'template_type': 'quran',
        'teacher': teacher,
        'week': week_label,
        'main_hifz': main_hifz,
        'review_surahs': [],
        'friday_recitation': '',
        'arabic_unit': "Arabic of Qur'an & Al-Bidaya" if arabic_topics else '',
        'arabic_topics': arabic_topics,
        'study_guide': '',
        'arabic_platforms': platforms,
        'flashcards': [],
        'tests': tests,
    }, week_title


def parse_grade1_quran_ghazawna(sublink, teacher='Mrs. Ghazawna'):
    """Parse Mrs. Ghazawna's 1st Grade Qur'an & Arabic weekly page."""
    q_lines, q_links = fetch_site_text(sublink) if sublink else ([], [])
    merged = merge_fragmented_lines(q_lines)

    week_label = ""
    main_hifz = ""
    review_surahs = []
    arabic_unit = ""
    arabic_topics = []
    tests = []

    for idx, line in enumerate(merged):
        low = line.lower()
        if not week_label and re.match(r'^(1st Grade\s+)?Week\s*\d+', line, re.IGNORECASE):
            week_label = line
        if low.startswith('arabic'):
            parts = [p for p in merged[idx + 1:idx + 4] if p.lower() not in ('quran', "qur'an") and len(p) < 60]
            if parts:
                arabic_unit = parts[0]
                if len(parts) > 1:
                    arabic_topics.append(parts[1])
        elif 'new surah' in low:
            for k in range(idx + 1, min(idx + 4, len(merged))):
                if 'sura' in merged[k].lower():
                    surah = canonicalize_surah(merged[k])
                    rng = ayah_range_after(merged, k + 1, 3)
                    main_hifz = f"{surah}{' (Ayah ' + rng + ')' if rng else ''}"
                    break
        elif 'old surah review' in low:
            review_surahs.append('Previous Surahs Review')
        elif TEST_RE.search(line) and low not in ('quizes and tests', 'quizzes and tests'):
            tests.append(line)

    platforms = _extract_platforms(q_lines, q_links)
    return {
        'template_type': 'quran',
        'teacher': teacher,
        'week': week_label,
        'main_hifz': main_hifz,
        'review_surahs': review_surahs,
        'friday_recitation': '',
        'arabic_unit': arabic_unit,
        'arabic_topics': arabic_topics,
        'study_guide': '',
        'arabic_platforms': platforms,
        'flashcards': [],
        'tests': tests,
    }, week_label
