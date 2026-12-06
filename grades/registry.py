"""Grade registry and unified scrape_grade(grade) entry point for DU Grades 1-8."""
from grades.common import ORDINAL, grade_label
from grades.elementary import parse_grade_1, parse_grade_2, parse_grade_3, parse_grade_4
from grades.middle_school import parse_middle_school_grade
from scraper import parse_all_subjects as parse_grade_5

SUPPORTED_GRADES = (1, 2, 3, 4, 5, 6, 7, 8)


def scrape_grade(grade: int) -> dict:
    """Scrape all live weekly subjects for a single grade (1..8) and return structured dict."""
    g = int(grade)
    if g == 1:
        return parse_grade_1()
    if g == 2:
        return parse_grade_2()
    if g == 3:
        return parse_grade_3()
    if g == 4:
        return parse_grade_4()
    if g == 5:
        return parse_grade_5()
    if g in (6, 7, 8):
        return parse_middle_school_grade(g)
    raise ValueError(f"Unsupported grade: {grade}. Expected 1..8.")
