"""
Multi-parent, multi-grade digest orchestrator for Darul Uloom (Grades 1-8).

Key features:
- Scrape once per grade, send personalized multi-child emails to each due parent.
- Attaches 1 separate PDF per child (e.g. Grade3_Yusuf_2026-12-06.pdf, Grade5_Aisha_2026-12-06.pdf)
  and displays each child's Option 1 Dashboard PNG inline in the email body.
- Supports Sunday 9:00 AM America/Chicago (weekly + twice_weekly) and
  Wednesday 5:00 PM America/Chicago (twice_weekly only), handling CST/CDT automatically.
"""
from __future__ import annotations
import argparse
import os
import re
import shutil
from datetime import datetime
from zoneinfo import ZoneInfo

from agent import REPORTS_DIR, build_grade_artifacts
from email_sender import load_config, send_weekly_email
from grades import ORDINAL, SUPPORTED_GRADES, grade_label
from report_builder import generate_html_report, generate_pdf_from_html
from subscribers import filter_due_subscribers, load_subscribers

CHICAGO_TZ = ZoneInfo("America/Chicago")
OUTBOX_DIR = os.path.join(os.path.dirname(__file__), "outbox")


def detect_chicago_slot(now_cst: datetime | None = None) -> str | None:
    """
    Return 'sunday' if Sunday 9 AM Central, 'wednesday' if Wednesday 5 PM Central, else None.
    GitHub Actions triggers at both UTC offsets (14/15 UTC on Sun, 22/23 UTC on Wed) so
    this check guarantees exact CST/CDT firing once per window year-round.
    """
    now_cst = now_cst or datetime.now(CHICAGO_TZ)
    if now_cst.weekday() == 6 and now_cst.hour == 9:
        return "sunday"
    if now_cst.weekday() == 2 and now_cst.hour == 17:
        return "wednesday"
    return None


def _safe_slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text.strip()).strip("_")


def compose_parent_email(
    sub: dict,
    grade_bundles: dict[int, dict],
    grade_errors: dict[int, str],
    slot: str,
    date_iso: str,
    form_url: str = "",
    personal_dir: str | None = None,
):
    """
    Build (subject, html_body, text_body, attachments, inline_images) for one parent.
    Each child gets their own separate PDF attachment + inline dashboard PNG.
    """
    grades = sub["grades"]
    nicknames: dict[int, str] = sub.get("nicknames", {})
    is_midweek = slot == "wednesday"
    cadence_tag = "Mid-Week Update" if is_midweek else "Weekly Digest"

    kid_labels = [
        f"{nicknames[g]} ({ORDINAL[g]})" if nicknames.get(g) else grade_label(g)
        for g in grades
    ]
    subject = f"📋 DU {cadence_tag} — {', '.join(kid_labels)} ({date_iso})"

    # Collect combined tests across all subscribed kids
    combined_tests = []
    week_titles = []
    for g in grades:
        bundle = grade_bundles.get(g)
        if not bundle:
            continue
        wt = bundle["data"].get("week_title")
        if wt and wt not in week_titles:
            week_titles.append(wt)
        who = f"{nicknames[g]} ({grade_label(g)})" if nicknames.get(g) else grade_label(g)
        for s_name, s_data in bundle["data"].get("subjects", {}).items():
            for t in s_data.get("tests", []):
                if t and len(t.strip()) > 3:
                    combined_tests.append((who, s_name, t.strip()))

    attachments: list[tuple[str, str]] = []
    inline_images: list[dict] = []
    text_sections = [
        f"DU {cadence_tag} ({date_iso})",
        f"Subscribed Grades: {', '.join(kid_labels)}",
        "",
    ]

    if combined_tests:
        alert_rows = "".join(
            f'<li style="margin-bottom:4px;"><strong>{who} — {subj}:</strong> {t}</li>'
            for who, subj, t in combined_tests
        )
        alert_html = f"""
        <div style="background:#fff1f2;border:1px solid #fecdd3;border-left:6px solid #e11d48;border-radius:10px;padding:14px 18px;margin-bottom:22px;">
            <div style="color:#9f1239;font-weight:800;font-size:14px;margin-bottom:6px;text-transform:uppercase;">
                🚨 Upcoming Tests &amp; High Priority Deadlines Across Your Children
            </div>
            <ul style="margin:0;padding-left:20px;color:#881337;font-size:13px;font-weight:600;">
                {alert_rows}
            </ul>
        </div>
        """
        text_sections.append("UPCOMING TESTS & DEADLINES:")
        for who, subj, t in combined_tests:
            text_sections.append(f"  * [{who}] {subj}: {t}")
        text_sections.append("")
    else:
        alert_html = """
        <div style="background:#f0fdf4;border:1px solid #bbf7d0;border-left:6px solid #22c55e;border-radius:10px;padding:14px 18px;margin-bottom:22px;">
            <div style="color:#15803d;font-weight:800;font-size:14px;">✅ Upcoming Tests &amp; Deadlines</div>
            <div style="color:#166534;font-size:13px;margin-top:4px;">No explicit tests flagged across your subscribed grades right now.</div>
        </div>
        """

    child_cards_html = []
    for g in grades:
        c_name = nicknames.get(g, "")
        heading = f"{c_name} — {grade_label(g)}" if c_name else grade_label(g)
        if g in grade_errors or g not in grade_bundles:
            err_note = grade_errors.get(g, "Unable to fetch live site right now.")
            child_cards_html.append(
                f'<div style="padding:14px;border:1px solid #fde68a;background:#fffbeb;border-radius:8px;margin-bottom:18px;color:#92400e;">'
                f'<strong>{heading}:</strong> Could not generate report this run ({err_note}).</div>'
            )
            text_sections.append(f"=== {heading} ===\nReport unavailable this run: {err_note}\n")
            continue

        bundle = grade_bundles[g]
        text_sections.append(bundle["md"])
        text_sections.append("")

        # Determine PDF attachment for this child (1 separate PDF per child!)
        name_part = f"_{_safe_slug(c_name)}" if c_name else ""
        pdf_attach_name = f"Grade{g}{name_part}_{date_iso}.pdf"

        pdf_disk_path = bundle.get("pdf_path")
        if c_name and personal_dir:
            os.makedirs(personal_dir, exist_ok=True)
            p_html_path = os.path.join(personal_dir, f"grade_{g}_{_safe_slug(c_name)}.html")
            p_pdf_path = os.path.join(personal_dir, pdf_attach_name)
            p_html = generate_html_report(bundle["data"], grade_name=bundle["grade_name"], child_name=c_name)
            with open(p_html_path, "w", encoding="utf-8") as f:
                f.write(p_html)
            if generate_pdf_from_html(p_html_path, p_pdf_path) and os.path.exists(p_pdf_path):
                pdf_disk_path = p_pdf_path

        if pdf_disk_path and os.path.exists(pdf_disk_path):
            attachments.append((pdf_disk_path, pdf_attach_name))

        png_disk_path = bundle.get("png_path")
        cid = f"dashboard_grade_{g}"
        if png_disk_path and os.path.exists(png_disk_path):
            inline_images.append({
                "cid": cid,
                "path": png_disk_path,
                "filename": f"Grade{g}{name_part}_Dashboard.png",
            })
            child_cards_html.append(f"""
            <div style="margin-bottom:28px;">
                <div style="font-size:17px;font-weight:800;color:#0f172a;margin-bottom:8px;padding-bottom:6px;border-bottom:2px solid #0284c7;">
                    🎒 {heading} • Printable PDF Attached ({pdf_attach_name})
                </div>
                <img src="cid:{cid}" alt="{heading} Weekly Dashboard" style="max-width:100%;height:auto;border-radius:12px;border:1px solid #cbd5e1;" />
            </div>
            """)
        else:
            child_cards_html.append(f"""
            <div style="margin-bottom:24px;">
                <div style="font-size:17px;font-weight:800;color:#0f172a;margin-bottom:8px;">
                    🎒 {heading} • Printable PDF Attached ({pdf_attach_name})
                </div>
                {bundle["html"]}
            </div>
            """)

    footer_links = (
        f'<a href="{form_url}" style="color:#0284c7;font-weight:600;">Update grades, frequency, or unsubscribe</a>'
        if form_url
        else "Reply or resubmit the sign-up form anytime to update your grades, change frequency, or unsubscribe."
    )

    freq_human = "Twice Weekly (Sun 9 AM & Wed 5 PM CST)" if sub["frequency"] == "twice_weekly" else "Once Weekly (Sun 9 AM CST)"
    html_body = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>{subject}</title></head>
<body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#f1f5f9;margin:0;padding:20px;color:#1e293b;">
    <div style="max-width:860px;margin:0 auto;background:#ffffff;border-radius:14px;padding:26px;border:1px solid #e2e8f0;">
        <div style="background:linear-gradient(135deg,#0f172a 0%,#1e3a8a 100%);color:#ffffff;border-radius:12px;padding:18px 22px;margin-bottom:20px;">
            <h1 style="margin:0;font-size:22px;color:#ffffff;">📋 Darul Uloom Family Homework Digest</h1>
            <p style="margin:6px 0 0 0;font-size:13px;color:#93c5fd;">
                {cadence_tag} • {', '.join(kid_labels)} • {len(attachments)} Printable PDF(s) Attached
            </p>
        </div>

        {alert_html}

        {''.join(child_cards_html)}

        <div style="text-align:center;font-size:12px;color:#64748b;margin-top:24px;padding-top:14px;border-top:1px solid #e2e8f0;">
            <div><strong>Your delivery preference:</strong> {freq_human}</div>
            <div style="margin-top:6px;">{footer_links}</div>
        </div>
    </div>
</body>
</html>
"""
    return subject, html_body, "\n".join(text_sections), attachments, inline_images


def run_digest_dispatch(
    slot: str = "auto",
    subscribers_csv: str | None = None,
    grades_override: list[int] | None = None,
    dry_run: bool = False,
):
    now_cst = datetime.now(CHICAGO_TZ)
    print("=" * 68)
    print(f"📬 DU Multi-Parent Digest Runner • Chicago Time: {now_cst.strftime('%Y-%m-%d %H:%M %Z')}")
    print("=" * 68)

    if slot == "auto":
        detected = detect_chicago_slot(now_cst)
        if not detected:
            print("[SCHEDULE] Current Chicago time is outside Sunday 9 AM / Wednesday 5 PM window. Exiting cleanly.")
            return 0
        slot = detected
    print(f"[SCHEDULE] Active delivery slot: {slot.upper()}")

    cfg = load_config()
    csv_env_set = bool((subscribers_csv or os.environ.get("SUBSCRIBERS_CSV_URL", "")).strip())
    print(
        f"[CONFIG] SENDER_EMAIL={'SET' if cfg.get('sender_email') else 'MISSING'} | "
        f"GMAIL_APP_PASSWORD={'SET' if cfg.get('sender_password') else 'MISSING'} | "
        f"SUBSCRIBERS_CSV_URL={'SET' if csv_env_set else 'MISSING'}"
    )
    all_subs = load_subscribers(subscribers_csv)

    # Backwards-compatible fallback if no subscriber sheet is configured yet
    if not all_subs and cfg.get("recipient_email") and not subscribers_csv:
        fallback_emails = [e.strip() for e in cfg["recipient_email"].split(",") if e.strip()]
        all_subs = [
            {"email": em.lower(), "grades": [5], "nicknames": {}, "frequency": "weekly"}
            for em in fallback_emails
        ]
        print(f"[SUBSCRIBERS] No CSV configured; using fallback RECIPIENT_EMAIL ({len(all_subs)} recipient(s), Grade 5).")

    due_subs = filter_due_subscribers(all_subs, slot)
    print(f"[SUBSCRIBERS] Loaded {len(all_subs)} active subscriber(s); {len(due_subs)} due for '{slot}' slot.")

    needed_grades = set(grades_override or [])
    for sub in due_subs:
        needed_grades.update(sub["grades"])

    if not needed_grades:
        print("[INFO] No grades needed for this slot. Nothing to scrape or send.")
        return 0

    sorted_grades = sorted(needed_grades)
    print(f"[SCRAPER] Scraping {len(sorted_grades)} unique grade(s) once: {sorted_grades}")

    grade_bundles: dict[int, dict] = {}
    grade_errors: dict[int, str] = {}
    for g in sorted_grades:
        try:
            print(f"\n--- Building Grade {g} ({grade_label(g)}) ---")
            grade_bundles[g] = build_grade_artifacts(grade=g)
        except Exception as e:
            print(f"[ERROR] Grade {g} scrape/build failed: {e}")
            grade_errors[g] = str(e)

    date_iso = now_cst.strftime("%Y-%m-%d")
    sent_count = 0

    for sub in due_subs:
        email_addr = sub["email"]
        email_slug = _safe_slug(email_addr)
        personal_dir = os.path.join(OUTBOX_DIR if dry_run else REPORTS_DIR, "personalized", email_slug)

        subject, html_body, text_body, attachments, inline_images = compose_parent_email(
            sub=sub,
            grade_bundles=grade_bundles,
            grade_errors=grade_errors,
            slot=slot,
            date_iso=date_iso,
            form_url=cfg.get("form_url", ""),
            personal_dir=personal_dir,
        )

        if dry_run:
            parent_out = os.path.join(OUTBOX_DIR, slot, email_slug)
            os.makedirs(parent_out, exist_ok=True)
            with open(os.path.join(parent_out, "email.html"), "w", encoding="utf-8") as f:
                f.write(html_body)
            with open(os.path.join(parent_out, "email.txt"), "w", encoding="utf-8") as f:
                f.write(text_body)
            copied_pdfs = []
            for src_path, attach_name in attachments:
                dst_path = os.path.join(parent_out, attach_name)
                if os.path.abspath(src_path) != os.path.abspath(dst_path):
                    shutil.copyfile(src_path, dst_path)
                copied_pdfs.append(attach_name)
            print(f"[DRY-RUN] Prepared email for {email_addr} -> {parent_out} | PDFs: {copied_pdfs}")
            sent_count += 1
        else:
            ok, _ = send_weekly_email(
                subject=subject,
                html_content=html_body,
                text_content=text_body,
                recipient_override=email_addr,
                attachment_path=attachments,
                inline_images=inline_images,
            )
            if ok:
                sent_count += 1

    print(f"\n✅ Digest run complete ({'DRY-RUN' if dry_run else 'LIVE'}): {sent_count}/{len(due_subs)} parent email(s) processed.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="DU Multi-Parent Subscription Digest Sender")
    parser.add_argument(
        "--slot",
        choices=("auto", "sunday", "wednesday", "all"),
        default="auto",
        help="Schedule slot ('auto' checks Chicago time for Sun 9 AM / Wed 5 PM)",
    )
    parser.add_argument("--subscribers-csv", default=None, help="Path or URL to Google Form responses CSV")
    parser.add_argument("--grades", default="", help="Optional comma-separated grades to force build (e.g. 1,2,3,4,5,6,7,8)")
    parser.add_argument("--dry-run", action="store_true", help="Write emails and PDFs to outbox/ without sending")
    args = parser.parse_args()

    forced_grades = [int(x) for x in re.findall(r"[1-8]", args.grades)] if args.grades else None
    raise SystemExit(
        run_digest_dispatch(
            slot=args.slot,
            subscribers_csv=args.subscribers_csv,
            grades_override=forced_grades,
            dry_run=args.dry_run,
        )
    )
