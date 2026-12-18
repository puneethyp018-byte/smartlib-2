# SmartLib – Library Management System

A complete college library system built with Django. It has **three separate logins**:
**Librarian**, **Staff** and **Student**. Each one gets its own dashboard and menu.

## Run it (5 minutes)

You need Python 3.10 or newer.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo          # demo books, members, loans, budget
python manage.py runserver
```

Open http://127.0.0.1:8000 and sign in. Pick the right tab first.

| Role | ID | Password |
|---|---|---|
| Librarian | `LIB001` | `Library@123` |
| Staff | `STF001` | `Staff@123` |
| Student | `1KS23IS001` | `Student@123` |

Kiosk PIN for every demo member: **2580** (members change it under *My profile*).

The login page has buttons that fill these in for you.

**Stay signed in:** after you sign in once, you stay signed in for 30 days on that device (renewed each time you use it), even after closing the browser. Untick *Keep me signed in* on shared computers. Use the sign-out button to end the session.
To rebuild the demo data later: `python manage.py seed_demo --force`.
Admin panel (optional): `python manage.py createsuperuser`, then open `/admin/`.

## Requirements covered

| Requirement (from our list) | Where it is |
|---|---|
| Imported books: foreign price converted to Indian Rupees automatically | Books have a currency. The Rupee price is worked out on save. **Currency rates** page: edit a rate or click *Get today's rates*; all books in that currency are re-priced. Purchases keep the rate of the purchase day. |
| Department-wise book arrangement | **Department shelves** page, department filter, shelf code on every book |
| Magazine section | *Magazines* section (issue / volume shown) |
| Competitive exam section | *Competitive exams* section with exam filter (GATE, UPSC, CAT, GRE, placements) |
| RFID for each book | Every copy has its own RFID tag and accession number. Tags are generated or scanned in. |
| Book names with available volumes and edition | Every book card and page shows edition, volume and “3 of 5 available”. Other editions are listed. |
| Issue date, due date, due amount calculation | Due date by role (students 14 days, staff 30). Fine = days late × rate (₹2 students, ₹1 staff). |
| Due alert messages | Alerts for *due soon*, *due today* and *overdue*, in the app and by email. Sent daily and by the *Send due alerts* button. Also `python manage.py send_due_alerts` for a daily scheduled job. |
| Financial year management (books bought, amount spent, balance) | **Financial year** page: budget, spent, balance, books bought, spend by department, purchases and other expenses. |
| Stock auditing after every academic year | **Stock audit**: start, scan all shelf tags, close. Unscanned copies are marked missing and listed for printing. |
| Popular book recommendation by subject | **Recommended** page: most borrowed per subject, trending list and faculty picks. |
| E-resources, e-journals, digital library, e-book availability | **Digital library** with e-books, e-journals, databases and video lectures. Books with an e-book show “E-book available”. |
| Automated system without librarian approval | **Self-service kiosk**: student scans ID card (USN), then scans the book. It is issued or returned and saved in the database at once. |

## Cover images and CSV import / export

- **Cover images**: upload a JPG/PNG/WebP cover on *Add book* / *Edit*. Demo books get clean generated covers; replace them with real photos.
- **Import from CSV** (librarian menu): upload a CSV plus cover images (many files or one ZIP). Tick *Check only* first to test the file; nothing is saved if any row has an error. Every copy gets its own RFID tag.
- Try it with the files in `sample_import/` (`books_sample.csv` + 4 covers). *Download template* gives an empty CSV with all columns.
- **Export CSV**: catalogue, all loans and each year's purchases open straight in Excel (₹ symbols kept, formula injection blocked).

## The three roles

- **Librarian**: dashboard with charts, issue and return desk, all loans, fines, members, catalogue, add books and RFID copies, purchase requests, digital library, financial year, currency rates, stock audit, opening the kiosk.
- **Staff**: search, department shelves, magazines, exam books, recommend books to students, request the library to buy books, own loans and alerts. 10 books for 30 days.
- **Student**: search, recommendations, e-library, own loans with renew, fines and alerts. 4 books for 14 days.

## Kiosk (self-checkout)

1. Sign in as librarian and click **Open kiosk** (bottom left). This signs the librarian out, so students cannot reach librarian pages from that computer.
2. Members scan their ID card, then type their **4-digit kiosk PIN** (so a lost or borrowed card cannot be misused). 3 wrong PINs lock that card at the kiosk for 5 minutes. PINs are stored hashed, like passwords; the librarian can reset a PIN from the member's page.
3. They tap each book. A new book is issued; a book they already have is returned. A book kept for their reservation is issued to them only.
4. The screen resets after 3 minutes of no use, or when they press **I'm done**.

## Reservations

When every copy of a book is out, students and staff can press **Reserve this book** (up to 3 at a time).
When a copy comes back it is put **on hold** for the first person in the queue for 3 days, and they get an alert and email.
If they do not collect it, the hold passes to the next person automatically. Librarians see all queues under **Reservations**.

## Real email alerts (Gmail)

By default emails are printed in the terminal. To send real emails:

1. Copy `.env.example` to `.env` (same folder as `manage.py`).
2. In the Gmail account, turn on 2-Step Verification, then create an **App Password** at https://myaccount.google.com/apppasswords.
3. Put the address and the 16-letter App Password in `.env`, then restart the server.
4. Check it: `python3 manage.py send_test_email you@gmail.com`

Members need an email address on their profile to receive alerts.

## PDF report

Librarian dashboard or Financial year page → **PDF report**: budget, spending, books issued per month, most borrowed titles, stock by department, overdue list and member summary for the financial year.

A USB RFID or barcode reader works like a keyboard (it types the number and presses Enter), so it works in every scan box. With no reader, type the number.

## Rules you can change

In `config/settings.py`: `LOAN_RULES` (days, book limit, fine per day for each role), `FINE_BLOCK_LIMIT` (₹100) and `DUE_SOON_DAYS` (2).

## Going live

```bash
pip install -r requirements-prod.txt          # adds Gunicorn, WhiteNoise, PostgreSQL driver
```

Set these in `.env` (see `.env.example`):

```
SMARTLIB_DEBUG=0
SMARTLIB_SECRET_KEY=<long random text>
SMARTLIB_ALLOWED_HOSTS=library.yourcollege.edu
SMARTLIB_DB_NAME=smartlib      # plus SMARTLIB_DB_USER / _PASSWORD / _HOST → uses PostgreSQL
```

Then `python manage.py check --deploy` (passes), `python manage.py migrate`, `python manage.py collectstatic`,
and start with `gunicorn config.wsgi` behind HTTPS (the `Procfile` does this on Render, Railway or Heroku).
Schedule `python manage.py send_due_alerts` once a day (cron or Task Scheduler); it also passes on expired holds.

## Project structure

```
config/        settings and main URLs
accounts/      departments, member profiles, login with role tabs, members
catalogue/     books, covers, RFID copies, CSV import/export (csvio.py), currencies, recommendations
circulation/   loans, fines, alerts, issue/return desk, kiosk (services.py has the rules)
finance/       financial years, purchases, other expenses
stockaudit/    yearly RFID stock audit
digital/       e-books, e-journals, databases
core/          dashboards, SVG charts, cover generator, role checks, demo data command
sample_import/ example CSV and cover images to try the importer
templates/     all pages      static/   CSS, JS and fonts (works offline)
```

## Tests

```bash
python manage.py test
```

48 tests cover issuing, limits, fines, renewals, alerts, the kiosk flow with PIN and lockout, reservations
and holds, currency conversion, purchases and budget balance, stock audit, CSV import/export, the PDF report,
staying signed in and role access.

Font: Inter (SIL Open Font Licence), bundled for offline use. Icons: Lucide (ISC licence). Charts and illustrations are plain SVG, no external libraries.
