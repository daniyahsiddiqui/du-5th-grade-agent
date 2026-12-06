"""Automated unit tests for subscriber parsing, CST/CDT schedule slots, Surah normalization, and multi-child email composition."""
from __future__ import annotations

import os
import tempfile
import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

from grades.common import find_tests, parse_week_range, pick_current
from grades.quran import canonicalize_surah
from report_builder import generate_dashboard_html_report, generate_html_report, generate_markdown_report
from send_digests import compose_parent_email, detect_chicago_slot
from subscribers import (
    filter_due_subscribers,
    load_subscribers,
    parse_frequency_field,
    parse_grades_field,
    parse_nicknames_field,
    sanitize_csv_source,
)


class TestSubscribers(unittest.TestCase):
    def test_parse_grades_and_nicknames(self):
        grades = parse_grades_field("3rd Grade, 5th Grade, 7th Grade")
        self.assertEqual(grades, [3, 5, 7])
        self.assertEqual(
            parse_nicknames_field("3: Yusuf, 5: Aisha, 7: Omar", grades),
            {3: "Yusuf", 5: "Aisha", 7: "Omar"},
        )
        self.assertEqual(
            parse_nicknames_field("Yusuf, Aisha, Omar", grades),
            {3: "Yusuf", 5: "Aisha", 7: "Omar"},
        )

    def test_latest_submission_wins_and_unsubscribe(self):
        csv_text = (
            "Timestamp,Email Address,Which grade(s) are your children in?,Child Nicknames (optional),Email Frequency\n"
            '2026-12-01,MomA@gmail.com,"3rd Grade, 5th Grade","3: Yusuf, 5: Aisha",Once Weekly\n'
            '2026-12-02,moma@gmail.com,"3rd Grade, 5th Grade, 7th Grade","3: Yusuf, 5: Aisha, 7: Omar",Twice Weekly\n'
            "2026-12-01,momb@gmail.com,8th Grade,8: Zayd,Once Weekly\n"
            "2026-12-03,momb@gmail.com,8th Grade,8: Zayd,Unsubscribe\n"
            "2026-12-03,momc@gmail.com,2nd Grade,2: Lina,Once Weekly\n"
        )
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as f:
            f.write(csv_text)
            tmp_path = f.name
        try:
            subs = load_subscribers(tmp_path)
            self.assertEqual(len(subs), 2)
            by_email = {s["email"]: s for s in subs}
            self.assertNotIn("momb@gmail.com", by_email)
            self.assertEqual(by_email["moma@gmail.com"]["grades"], [3, 5, 7])
            self.assertEqual(by_email["moma@gmail.com"]["frequency"], "twice_weekly")
            self.assertEqual(by_email["moma@gmail.com"]["nicknames"][7], "Omar")

            sun_due = filter_due_subscribers(subs, "sunday")
            wed_due = filter_due_subscribers(subs, "wednesday")
            self.assertEqual(len(sun_due), 2)
            self.assertEqual([s["email"] for s in wed_due], ["moma@gmail.com"])
        finally:
            os.remove(tmp_path)

    def test_sanitize_csv_source(self):
        self.assertEqual(
            sanitize_csv_source("`https://docs.google.com/spreadsheets/d/e/ABC/pub?\ngid=1&output=csv`"),
            "https://docs.google.com/spreadsheets/d/e/ABC/pub?gid=1&output=csv",
        )
        self.assertEqual(
            sanitize_csv_source("[url](https://docs.google.com/spreadsheets/d/e/ABC/pub?output=csv)"),
            "https://docs.google.com/spreadsheets/d/e/ABC/pub?output=csv",
        )
        self.assertEqual(
            sanitize_csv_source("https://docs.google.com/spreadsheets/d/SHEET123/edit?gid=456#gid=456"),
            "https://docs.google.com/spreadsheets/d/SHEET123/export?format=csv&gid=456",
        )
        with self.assertRaises(ValueError):
            sanitize_csv_source("https://docs.google.com/forms/d/e/FORM123/viewform")

    def test_frequency_variants(self):
        self.assertEqual(parse_frequency_field("Twice Weekly (Sunday 9 AM & Wednesday 5 PM CST)"), "twice_weekly")
        self.assertEqual(parse_frequency_field("Once Weekly"), "weekly")
        self.assertEqual(parse_frequency_field("Pause / Unsubscribe"), "unsubscribe")

    def test_exact_live_google_form_headers(self):
        csv_text = (
            'Timestamp,Parent email id ,Which grades are your children in ?,Reminder email Frequency ,"Optional : Children name & class. (Example :   3: Yusuf, 5: Aisha, 7: Omar)"\n'
            '12/5/2026 20:30:00,parent1@gmail.com,"3rd Grade, 5th Grade, 7th Grade",Twice Weekly,"3: Yusuf, 5: Aisha, 7: Omar"\n'
        )
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as f:
            f.write(csv_text)
            tmp_path = f.name
        try:
            subs = load_subscribers(tmp_path)
            self.assertEqual(len(subs), 1)
            self.assertEqual(subs[0]["email"], "parent1@gmail.com")
            self.assertEqual(subs[0]["grades"], [3, 5, 7])
            self.assertEqual(subs[0]["frequency"], "twice_weekly")
            self.assertEqual(subs[0]["nicknames"], {3: "Yusuf", 5: "Aisha", 7: "Omar"})
        finally:
            os.remove(tmp_path)


class TestScheduleAndScrapers(unittest.TestCase):
    def test_chicago_slot_cst_and_cdt(self):
        tz = ZoneInfo("America/Chicago")
        # Winter CST (UTC-6)
        self.assertEqual(detect_chicago_slot(datetime(2026, 12, 6, 9, 0, tzinfo=tz)), "sunday")
        self.assertIsNone(detect_chicago_slot(datetime(2026, 12, 6, 8, 0, tzinfo=tz)))
        self.assertEqual(detect_chicago_slot(datetime(2026, 12, 9, 17, 15, tzinfo=tz)), "wednesday")
        self.assertIsNone(detect_chicago_slot(datetime(2026, 12, 9, 18, 0, tzinfo=tz)))
        # Summer CDT (UTC-5)
        self.assertEqual(detect_chicago_slot(datetime(2026, 7, 5, 9, 0, tzinfo=tz)), "sunday")
        self.assertEqual(detect_chicago_slot(datetime(2026, 7, 8, 17, 0, tzinfo=tz)), "wednesday")

    def test_week_range_and_pick_current(self):
        ref = date(2026, 12, 7)
        self.assertEqual(parse_week_range("week-of-120726", ref=ref), (date(2026, 12, 7), date(2026, 12, 11)))
        self.assertEqual(parse_week_range("q2-week-18-dec-07-11", ref=ref), (date(2026, 12, 7), date(2026, 12, 11)))
        chosen, _ = pick_current([("/Week-4", "old"), ("/Week-4/week-18", "new")], ref=ref)
        self.assertEqual(chosen, "new")

    def test_surah_canonicalization_and_bare_test_filter(self):
        self.assertEqual(canonicalize_surah("Surah Al-Mutafifeen"), "Surah Al-Mutaffifin")
        self.assertEqual(canonicalize_surah("Surat Albayinah"), "Surah Al-Bayyinah")
        self.assertEqual(find_tests(["Test", "Quiz:", "Unit 4 Science Test on Wednesday"]), ["Unit 4 Science Test on Wednesday"])


class TestMultiChildEmailComposition(unittest.TestCase):
    def test_three_kids_produce_three_separate_pdfs(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundles = {}
            for g in (3, 5, 7):
                fake_pdf = os.path.join(tmp, f"g{g}.pdf")
                fake_png = os.path.join(tmp, f"g{g}.png")
                with open(fake_pdf, "wb") as fp:
                    fp.write(b"%PDF-1.4 mock")
                with open(fake_png, "wb") as fp:
                    fp.write(b"\x89PNG mock")
                sample_data = {
                    "grade": g,
                    "grade_name": f"{g}th Grade" if g > 3 else "3rd Grade",
                    "scrape_date": "2026-12-06",
                    "week_title": "Quarter 2 Week 18",
                    "upcoming_events": [],
                    "subjects": {
                        "Mathematics": {
                            "teacher": "Teacher",
                            "module": "Module 6",
                            "ixl_codes": ["A-1"],
                            "tests": [f"Grade {g} Math Quiz Friday"],
                        }
                    },
                }
                bundles[g] = {
                    "grade": g,
                    "grade_name": sample_data["grade_name"],
                    "data": sample_data,
                    "md": generate_markdown_report(sample_data),
                    "html": generate_html_report(sample_data),
                    "dash_html": generate_dashboard_html_report(sample_data),
                    "pdf_path": fake_pdf,
                    "png_path": fake_png,
                }

            sub = {
                "email": "mom@example.com",
                "grades": [3, 5, 7],
                "nicknames": {3: "Yusuf", 5: "Aisha", 7: "Omar"},
                "frequency": "twice_weekly",
            }
            subj, html_body, _, attachments, inline_imgs = compose_parent_email(
                sub=sub,
                grade_bundles=bundles,
                grade_errors={},
                slot="sunday",
                date_iso="2026-12-06",
                form_url="https://forms.gle/example",
                personal_dir=None,
            )
            self.assertIn("Yusuf (3rd)", subj)
            self.assertIn("Aisha (5th)", subj)
            self.assertIn("Omar (7th)", subj)
            self.assertEqual(
                [name for _, name in attachments],
                [
                    "Grade3_Yusuf_2026-12-06.pdf",
                    "Grade5_Aisha_2026-12-06.pdf",
                    "Grade7_Omar_2026-12-06.pdf",
                ],
            )
            self.assertEqual(len(inline_imgs), 3)
            self.assertIn("Grade 5 Math Quiz Friday", html_body)


if __name__ == "__main__":
    unittest.main()
