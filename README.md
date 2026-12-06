# 📋 DU Family Homework Digest Agent (Grades 1–8)

Automated weekly & twice-weekly homework scraper, printable PDF checklist generator, 1-page dashboard PNG renderer, and multi-parent subscription email dispatcher for **Darul Uloom Academy (Grades 1–8)**.

---

## ✨ Features

- **Grades 1–8 Unified Scraper (`grades/`)**: Scrapes each subscribed grade **once per run** across live DU Google Sites (ELA, Math, Science, Social Studies / History / Geography, Qur'an & Arabic, Islamic Studies, and Computers).
- **Multi-Child Single Email (`send_digests.py`)**: A parent with children in multiple grades (e.g., Grades 3, 5, and 7) receives **1 combined email** with:
  - A combined **All Children's Upcoming Tests & Deadlines** alert box at the top
  - **1 separate printable PDF per child** attached (`Grade3_Yusuf_YYYY-MM-DD.pdf`, `Grade5_Aisha_YYYY-MM-DD.pdf`, `Grade7_Omar_YYYY-MM-DD.pdf`)
  - Each child's **Option 1 Modern Card Dashboard PNG** rendered inline
- **Google Form + Sheet Subscriptions (`subscribers.py`)**: Parents sign up or update preferences anytime via a Google Form; latest submission per email wins.
- **Exact Central Time Scheduling (`.github/workflows/family_digest.yml`)**: Runs automatically at **Sunday 9:00 AM Central** (weekly + twice-weekly subscribers) and **Wednesday 5:00 PM Central** (twice-weekly subscribers), handling CST/CDT daylight saving automatically.

---

## 📝 Google Form Setup (4 Questions)

Create a Google Form linked to a Google Sheet with these fields:

1. **Email Address** *(Short answer, required — or enable "Collect email addresses")*
2. **Which grade(s) are your children in?** *(Checkboxes, required)*:
   `1st Grade`, `2nd Grade`, `3rd Grade`, `4th Grade`, `5th Grade`, `6th Grade`, `7th Grade`, `8th Grade`
3. **Child Nicknames (optional)** *(Short answer, optional)*:
   Help text: `Example: 3: Yusuf, 5: Aisha, 7: Omar`
4. **Email Frequency** *(Multiple choice, required)*:
   - `Once Weekly (Sunday 9 AM CST)`
   - `Twice Weekly (Sunday 9 AM & Wednesday 5 PM CST)`
   - `Unsubscribe / Pause Emails`

Then in the linked Google Sheet:
- Click **File → Share → Publish to web**
- Choose the **Form Responses 1** tab and **Comma-separated values (.csv)**, click **Publish**, and copy the link into the `SUBSCRIBERS_CSV_URL` GitHub Secret.

---

## 🔐 GitHub Secrets

In **Settings → Secrets and variables → Actions**, configure:

| Secret | Required | Description |
| :--- | :---: | :--- |
| `SENDER_EMAIL` | Yes | Gmail address sending the digests |
| `GMAIL_APP_PASSWORD` | Yes | 16-character Google App Password |
| `SUBSCRIBERS_CSV_URL` | Yes | Published CSV URL from the Google Form response Sheet |
| `SUBSCRIPTION_FORM_URL` | Optional | Public Google Form URL (shown in email footer to update/unsubscribe) |

---

## 🚀 Local Commands

```bash
# Dry-run all 8 grades with sample multi-child subscribers (writes to outbox/)
python3 send_digests.py --slot sunday --subscribers-csv subscribers.example.csv --grades 1,2,3,4,5,6,7,8 --dry-run

# Dry-run Wednesday mid-week slot (only twice-weekly subscribers)
python3 send_digests.py --slot wednesday --subscribers-csv subscribers.example.csv --dry-run

# Run a single grade locally
python3 agent.py --grade 5 --run-now
```
