import argparse
import json
import os
import shutil
import sys
from datetime import datetime

from email_sender import load_config, send_weekly_email
from grades import grade_label, scrape_grade
from report_builder import (
    generate_dashboard_html_report,
    generate_html_report,
    generate_markdown_report,
    generate_pdf_from_html,
    generate_png_from_html,
)

REPORTS_DIR = os.path.join(os.path.dirname(__file__), 'reports')


def build_grade_artifacts(grade=5, out_dir=None):
    """Scrape one grade (1..8) and write JSON, MD, HTML, PDF, and Dashboard PNG."""
    g = int(grade)
    g_label = grade_label(g)
    target_dir = out_dir or os.path.join(REPORTS_DIR, f"grade-{g}")
    os.makedirs(target_dir, exist_ok=True)
    os.makedirs(REPORTS_DIR, exist_ok=True)

    scraped_data = scrape_grade(g)
    md_report = generate_markdown_report(scraped_data, grade_name=g_label)
    html_report = generate_html_report(scraped_data, grade_name=g_label)
    dash_html = generate_dashboard_html_report(scraped_data, grade_name=g_label)

    date_stamp = datetime.now().strftime('%Y_%m_%d')
    json_path = os.path.join(target_dir, "latest_data.json")
    md_path = os.path.join(target_dir, f"report_{date_stamp}.md")
    html_path = os.path.join(target_dir, "latest_report.html")
    dash_path = os.path.join(target_dir, "latest_dashboard.html")
    pdf_path = os.path.join(target_dir, f"DU_Grade_{g}_{date_stamp}.pdf")
    png_path = os.path.join(target_dir, f"DU_Grade_{g}_{date_stamp}.png")
    latest_pdf = os.path.join(target_dir, "latest_report.pdf")
    latest_png = os.path.join(target_dir, "latest_report.png")

    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(scraped_data, f, indent=2, ensure_ascii=False)
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(md_report)
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html_report)
    with open(dash_path, 'w', encoding='utf-8') as f:
        f.write(dash_html)

    if generate_pdf_from_html(html_path, latest_pdf) and os.path.exists(latest_pdf):
        shutil.copyfile(latest_pdf, pdf_path)
    if generate_png_from_html(dash_path, latest_png) and os.path.exists(latest_png):
        shutil.copyfile(latest_png, png_path)

    return {
        'grade': g,
        'grade_name': g_label,
        'data': scraped_data,
        'md': md_report,
        'html': html_report,
        'dash_html': dash_html,
        'json_path': json_path,
        'md_path': md_path,
        'html_path': html_path,
        'dash_path': dash_path,
        'pdf_path': latest_pdf if os.path.exists(latest_pdf) else None,
        'png_path': latest_png if os.path.exists(latest_png) else None,
    }


def run_agent(grade=5, send_email=False, print_to_stdout=False):
    print("=" * 60)
    print(f"🤖 Starting DU {grade_label(grade)} Weekly Agent Run...")
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    bundle = build_grade_artifacts(grade=grade)

    # Keep top-level reports/latest_* backwards-compatible when running a single grade
    for src_key, dst_name in (
        ('json_path', 'latest_data.json'),
        ('html_path', 'latest_report.html'),
        ('dash_path', 'latest_dashboard.html'),
        ('pdf_path', 'latest_report.pdf'),
        ('png_path', 'latest_report.png'),
    ):
        src = bundle.get(src_key)
        if src and os.path.exists(src):
            shutil.copyfile(src, os.path.join(REPORTS_DIR, dst_name))

    if print_to_stdout:
        print("\n" + "=" * 60)
        print(bundle['md'])
        print("=" * 60 + "\n")

    attachments = [p for p in (bundle['pdf_path'], bundle['png_path']) if p] or [bundle['html_path']]
    cfg = load_config()
    if send_email or (cfg.get("sender_email") and cfg.get("recipient_email")):
        subject = f"📋 DU {bundle['grade_name']} Weekly Digest & Checklist ({bundle['data'].get('scrape_date', '')})"
        _, msg = send_weekly_email(subject, bundle['html'], bundle['md'], attachment_path=attachments)
        print(f"Email Dispatch Result: {msg}")
    else:
        print("[INFO] Email credentials not configured. Report saved locally.")

    print("\n Agent run complete!")
    return bundle['html_path'], bundle['md_path']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="DU Single-Grade Weekly Agent")
    parser.add_argument('--grade', type=int, default=5, choices=range(1, 9), help="Grade number (1-8)")
    parser.add_argument('--run-now', action='store_true', help="Run scraper and generate reports now")
    parser.add_argument('--send-email', action='store_true', help="Force sending email digest")
    parser.add_argument('--print-report', action='store_true', help="Print markdown report to terminal")
    args = parser.parse_args()
    run_agent(grade=args.grade, send_email=args.send_email, print_to_stdout=args.print_report)
