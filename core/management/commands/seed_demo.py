"""Fill the database with realistic demo data: python manage.py seed_demo"""
import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.utils.text import slugify
from django.db import transaction
from django.utils import timezone

from accounts.models import Department, Profile
from core.covers import make_cover
from catalogue.models import Book, BookCopy, BookRequest, Currency, Recommendation
from circulation.models import Loan, Notification
from circulation.services import generate_due_alerts
from digital.models import EResource
from finance.models import Expense, FinancialYear, Purchase
from finance.services import record_purchase
from stockaudit.models import AuditFinding, StockAudit

User = get_user_model()

DEPARTMENTS = [
    ("CSE", "Computer Science & Engineering", "Block A, 1st floor"),
    ("ISE", "Information Science & Engineering", "Block A, 1st floor"),
    ("ECE", "Electronics & Communication", "Block B, 2nd floor"),
    ("EEE", "Electrical & Electronics", "Block B, 2nd floor"),
    ("ME", "Mechanical Engineering", "Block C, ground floor"),
    ("CV", "Civil Engineering", "Block C, ground floor"),
    ("MBA", "Business Administration", "Block D, 1st floor"),
]
CURRENCIES = [
    ("INR", "Indian Rupee", "₹", "1"), ("USD", "US Dollar", "$", "84.65"),
    ("GBP", "British Pound", "£", "107.20"), ("EUR", "Euro", "€", "89.10"),
]
# title, author, publisher, edition, volume, year, section, dept, subject, exam, currency, price
BOOKS = [
    ("Software Engineering: A Practitioner's Approach", "Roger S. Pressman", "McGraw Hill", "9th", "", 2019, "DEPT", "ISE", "Software Engineering", "", "USD", "95.00"),
    ("Software Engineering", "Ian Sommerville", "Pearson", "10th", "", 2015, "DEPT", "ISE", "Software Engineering", "", "GBP", "64.99"),
    ("Clean Code", "Robert C. Martin", "Prentice Hall", "1st", "", 2008, "DEPT", "ISE", "Software Engineering", "", "USD", "49.99"),
    ("Design Patterns", "Erich Gamma et al.", "Addison-Wesley", "1st", "", 1994, "DEPT", "ISE", "Software Engineering", "", "EUR", "45.00"),
    ("Database System Concepts", "Abraham Silberschatz", "McGraw Hill", "7th", "", 2019, "DEPT", "ISE", "Database Management", "", "INR", "995.00"),
    ("Fundamentals of Database Systems", "Elmasri & Navathe", "Pearson", "7th", "", 2016, "DEPT", "ISE", "Database Management", "", "INR", "899.00"),
    ("Hands-On Machine Learning", "Aurelien Geron", "O'Reilly", "3rd", "", 2022, "DEPT", "ISE", "Machine Learning", "", "USD", "79.99"),
    ("Python Crash Course", "Eric Matthes", "No Starch Press", "3rd", "", 2023, "DEPT", "ISE", "Programming", "", "USD", "49.99"),
    ("Introduction to Algorithms", "Cormen, Leiserson, Rivest, Stein", "MIT Press", "4th", "", 2022, "DEPT", "CSE", "Algorithms", "", "USD", "110.00"),
    ("Operating System Concepts", "Abraham Silberschatz", "Wiley", "10th", "", 2018, "DEPT", "CSE", "Operating Systems", "", "USD", "89.00"),
    ("Operating System Concepts", "Abraham Silberschatz", "Wiley India", "9th", "", 2014, "DEPT", "CSE", "Operating Systems", "", "INR", "875.00"),
    ("Computer Networks", "Andrew S. Tanenbaum", "Pearson", "6th", "", 2021, "DEPT", "CSE", "Computer Networks", "", "INR", "950.00"),
    ("Computer Networking: A Top-Down Approach", "Kurose & Ross", "Pearson", "8th", "", 2021, "DEPT", "CSE", "Computer Networks", "", "USD", "120.00"),
    ("Artificial Intelligence: A Modern Approach", "Russell & Norvig", "Pearson", "4th", "", 2020, "DEPT", "CSE", "Artificial Intelligence", "", "USD", "135.00"),
    ("The C Programming Language", "Kernighan & Ritchie", "PHI Learning", "2nd", "", 2015, "DEPT", "CSE", "Programming", "", "INR", "450.00"),
    ("Let Us C", "Yashavant Kanetkar", "BPB Publications", "19th", "", 2022, "DEPT", "CSE", "Programming", "", "INR", "399.00"),
    ("Data Structures Using C", "Reema Thareja", "Oxford", "2nd", "", 2014, "DEPT", "CSE", "Data Structures", "", "INR", "595.00"),
    ("Introduction to the Theory of Computation", "Michael Sipser", "Cengage", "3rd", "", 2014, "DEPT", "CSE", "Theory of Computation", "", "INR", "750.00"),
    ("Compilers: Principles, Techniques and Tools", "Aho, Lam, Sethi, Ullman", "Pearson", "2nd", "", 2013, "DEPT", "CSE", "Compiler Design", "", "INR", "899.00"),
    ("Electronic Devices and Circuit Theory", "Robert Boylestad", "Pearson", "11th", "", 2015, "DEPT", "ECE", "Analog Electronics", "", "INR", "925.00"),
    ("Microelectronic Circuits", "Sedra & Smith", "Oxford", "8th", "", 2019, "DEPT", "ECE", "Analog Electronics", "", "USD", "150.00"),
    ("Digital Design", "M. Morris Mano", "Pearson", "6th", "", 2018, "DEPT", "ECE", "Digital Electronics", "", "INR", "750.00"),
    ("Signals and Systems", "Alan V. Oppenheim", "Pearson", "2nd", "", 2015, "DEPT", "ECE", "Signals and Systems", "", "INR", "795.00"),
    ("Electrical Machinery", "P. S. Bimbhra", "Khanna Publishers", "7th", "", 2021, "DEPT", "EEE", "Electrical Machines", "", "INR", "650.00"),
    ("Power System Engineering", "Nagrath & Kothari", "McGraw Hill", "3rd", "", 2019, "DEPT", "EEE", "Power Systems", "", "INR", "895.00"),
    ("Engineering Thermodynamics", "P. K. Nag", "McGraw Hill", "6th", "", 2017, "DEPT", "ME", "Thermodynamics", "", "INR", "725.00"),
    ("Theory of Machines", "S. S. Rattan", "McGraw Hill", "5th", "", 2019, "DEPT", "ME", "Theory of Machines", "", "INR", "680.00"),
    ("Shigley's Mechanical Engineering Design", "Budynas & Nisbett", "McGraw Hill", "11th", "", 2020, "DEPT", "ME", "Machine Design", "", "USD", "175.00"),
    ("Strength of Materials", "R. K. Bansal", "Laxmi Publications", "6th", "", 2018, "DEPT", "CV", "Structural Engineering", "", "INR", "595.00"),
    ("Surveying", "B. C. Punmia", "Laxmi Publications", "17th", "Vol 1", 2016, "DEPT", "CV", "Surveying", "", "INR", "475.00"),
    ("Surveying", "B. C. Punmia", "Laxmi Publications", "16th", "Vol 2", 2016, "DEPT", "CV", "Surveying", "", "INR", "495.00"),
    ("Marketing Management", "Philip Kotler", "Pearson", "16th", "", 2022, "DEPT", "MBA", "Marketing", "", "INR", "899.00"),
    ("Principles of Corporate Finance", "Brealey, Myers, Allen", "McGraw Hill", "13th", "", 2019, "DEPT", "MBA", "Finance", "", "USD", "120.00"),
    ("IEEE Spectrum", "IEEE", "IEEE", "Monthly", "Vol 63, Dec 2026", 2026, "MAG", "", "Technology", "", "USD", "12.00"),
    ("Digit", "9.9 Group", "9.9 Group", "Monthly", "Dec 2026", 2026, "MAG", "", "Technology", "", "INR", "150.00"),
    ("Electronics For You", "EFY Group", "EFY Enterprises", "Monthly", "Dec 2026", 2026, "MAG", "", "Electronics", "", "INR", "120.00"),
    ("Competition Success Review", "CSR Editorial", "CSR Publications", "Monthly", "Dec 2026", 2026, "MAG", "", "General Knowledge", "", "INR", "90.00"),
    ("The Economist", "The Economist Group", "The Economist", "Weekly", "13 Dec 2026", 2026, "MAG", "", "Business", "", "GBP", "7.99"),
    ("Science Reporter", "CSIR-NIScPR", "CSIR", "Monthly", "Dec 2026", 2026, "MAG", "", "Science", "", "INR", "30.00"),
    ("GATE Computer Science & IT 2027", "MADE EASY Team", "MADE EASY Publications", "2027", "", 2026, "EXAM", "", "GATE Preparation", "GATE", "INR", "1150.00"),
    ("GATE Electronics & Communication 2027", "MADE EASY Team", "MADE EASY Publications", "2027", "", 2026, "EXAM", "", "GATE Preparation", "GATE", "INR", "1095.00"),
    ("Indian Polity", "M. Laxmikanth", "McGraw Hill", "7th", "", 2023, "EXAM", "", "Civil Services", "UPSC", "INR", "845.00"),
    ("Quantitative Aptitude for Competitive Examinations", "R. S. Aggarwal", "S. Chand", "2023", "", 2023, "EXAM", "", "Aptitude", "Placements", "INR", "695.00"),
    ("How to Prepare for Quantitative Aptitude for CAT", "Arun Sharma", "McGraw Hill", "10th", "", 2022, "EXAM", "", "Aptitude", "CAT", "INR", "799.00"),
    ("The Official Guide to the GRE General Test", "ETS", "McGraw Hill", "3rd", "", 2021, "EXAM", "", "Higher Studies Abroad", "GRE", "USD", "40.00"),
    ("Word Power Made Easy", "Norman Lewis", "Penguin", "2020", "", 2020, "EXAM", "", "Verbal Ability", "CAT / GRE", "INR", "199.00"),
    ("Oxford Advanced Learner's Dictionary", "A. S. Hornby", "Oxford", "10th", "", 2020, "REF", "", "English", "", "INR", "795.00"),
    ("Higher Engineering Mathematics", "B. S. Grewal", "Khanna Publishers", "44th", "", 2020, "REF", "", "Mathematics", "", "INR", "795.00"),
    ("IS 456: Plain and Reinforced Concrete Code", "Bureau of Indian Standards", "BIS", "4th", "", 2000, "REF", "CV", "Structural Engineering", "", "INR", "450.00"),
]
STAFF = [
    ("STF001", "Anil", "Sharma", "ISE", "Professor"),
    ("STF002", "Meera", "Iyer", "CSE", "Associate Professor"),
    ("STF003", "Ramesh", "Gowda", "ECE", "Assistant Professor"),
    ("STF004", "Farah", "Khan", "ME", "Assistant Professor"),
    ("STF005", "Deepa", "Nair", "MBA", "Professor"),
]
FIRST = ["Aarav", "Diya", "Rohan", "Ananya", "Karthik", "Sneha", "Vikram", "Pooja", "Arjun", "Kavya", "Nikhil",
         "Shreya", "Rahul", "Bhavana", "Siddharth", "Lakshmi", "Manoj", "Ishita", "Harsha", "Divya", "Pranav",
         "Sahana", "Tejas", "Nandini"]
LAST = ["Reddy", "Shetty", "Kumar", "Rao", "Hegde", "Patil", "Joshi", "Bhat", "Naidu", "Menon", "Kulkarni", "Gupta"]
STUDENT_DEPTS = [("IS", "ISE"), ("CS", "CSE"), ("EC", "ECE"), ("EE", "EEE"), ("ME", "ME"), ("CV", "CV")]
VENDORS = ["Sapna Book House, Bengaluru", "Higginbothams", "Prism Books Pvt Ltd", "Allied Book Imports", "Amazon Business"]
ERESOURCES = [
    ("NPTEL Video Courses", "VIDEO", "IIT Madras / NPTEL", "Engineering (all)", "", "https://nptel.ac.in", "OPEN", "Free video lectures from IIT and IISc faculty for every engineering branch."),
    ("National Digital Library of India", "DATABASE", "IIT Kharagpur", "All subjects", "", "https://ndl.iitkgp.ac.in", "OPEN", "Millions of books, theses and question papers in one search."),
    ("IEEE Xplore Digital Library", "EJOURNAL", "IEEE", "Electronics", "", "https://ieeexplore.ieee.org", "CAMPUS", "IEEE journals, magazines and conference papers. College subscription."),
    ("ACM Digital Library", "EJOURNAL", "ACM", "Software Engineering", "", "https://dl.acm.org", "CAMPUS", "Computing journals and proceedings, including ICSE and FSE papers."),
    ("Directory of Open Access Journals", "EJOURNAL", "DOAJ", "All subjects", "", "https://doaj.org", "OPEN", "Free, peer-reviewed open access journals."),
    ("arXiv", "EJOURNAL", "Cornell University", "Machine Learning", "", "https://arxiv.org", "OPEN", "Pre-prints in computer science, physics and mathematics."),
    ("Springer Link", "DATABASE", "Springer Nature", "All subjects", "", "https://link.springer.com", "CAMPUS", "E-books and journals from Springer."),
    ("O'Reilly Learning: Hands-On Machine Learning", "EBOOK", "O'Reilly", "Machine Learning", "9781098125974", "https://learning.oreilly.com", "CAMPUS", "Read the e-book edition on the O'Reilly platform."),
    ("Pro Git", "EBOOK", "Apress (open licence)", "Software Engineering", "9781484200773", "https://git-scm.com/book/en/v2", "OPEN", "The complete Git book, free to read."),
    ("Think Python 2e", "EBOOK", "Green Tea Press", "Programming", "9781491939369", "https://greenteapress.com/wp/think-python-2e/", "OPEN", "Beginner-friendly Python e-book."),
    ("Open Data Structures", "EBOOK", "AU Press", "Data Structures", "9781927356388", "https://opendatastructures.org", "OPEN", "Free textbook on data structures with code."),
    ("Project Gutenberg", "EBOOK", "Project Gutenberg", "Literature", "", "https://www.gutenberg.org", "OPEN", "Over 70,000 free classic e-books."),
]


def aware(day, hour=10):
    return timezone.make_aware(datetime.combine(day, time(hour, random.randint(0, 59))))


class Command(BaseCommand):
    help = "Load demo departments, users, books with RFID copies, loans, budget and e-resources."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Delete existing library data first")

    @transaction.atomic
    def handle(self, *args, **opts):
        if Book.objects.exists():
            if not opts["force"]:
                self.stdout.write(self.style.WARNING("Demo data already exists. Use --force to rebuild it."))
                return
            for model in (AuditFinding, StockAudit, Notification, Loan, Recommendation, BookRequest, EResource,
                          BookCopy, Purchase, Expense, Book, FinancialYear, Currency, Profile, Department):
                model.objects.all().delete()
            User.objects.filter(is_superuser=False).delete()
        random.seed(2026)
        today = timezone.localdate()

        depts = {c: Department.objects.create(code=c, name=n, block=b) for c, n, b in DEPARTMENTS}
        cur = {c: Currency.objects.create(code=c, name=n, symbol=s, rate_to_inr=Decimal(r)) for c, n, s, r in CURRENCIES}

        def make_user(member_id, first, last, role, password, dept=None, **extra):
            user = User.objects.create_user(username=member_id, password=password, first_name=first,
                                            last_name=last, email=f"{member_id.lower()}@college.edu.in")
            profile = Profile(user=user, role=role, member_id=member_id, department=dept, **extra)
            if role != "LIBRARIAN":
                profile.set_pin("2580")  # demo kiosk PIN
            profile.save()
            return user

        make_user("LIB001", "Kavitha", "Rao", "LIBRARIAN", "Library@123", designation="Chief Librarian")
        make_user("LIB002", "Suresh", "Kumar", "LIBRARIAN", "Library@123", designation="Assistant Librarian")
        staff = [make_user(i, f, l, "STAFF", "Staff@123", depts[d], designation=des) for i, f, l, d, des in STAFF]
        students = []
        for n in range(24):
            code, dcode = STUDENT_DEPTS[n % len(STUDENT_DEPTS)] if n else ("IS", "ISE")
            usn = f"1KS23{code}{n // len(STUDENT_DEPTS) + 1:03d}"
            first, last = FIRST[n], LAST[n % len(LAST)]
            students.append(make_user(usn, first, last, "STUDENT", "Student@123", depts[dcode],
                                      semester=random.choice([3, 5, 7])))

        fy_prev = FinancialYear.objects.create(name="2025-26", start_date=date(2025, 4, 1), end_date=date(2026, 3, 31),
                                               budget=Decimal("600000"))
        fy_now = FinancialYear.objects.create(name="2026-27", start_date=date(2026, 4, 1), end_date=date(2027, 3, 31),
                                              budget=Decimal("800000"))
        librarian = User.objects.get(username="LIB001")

        books = []
        for i, (title, author, pub, ed, vol, year, sec, dept, subj, exam, ccy, price) in enumerate(BOOKS):
            book = Book.objects.create(
                title=title, author=author, publisher=pub, edition=ed, volume=vol, year=year, section=sec,
                department=depts.get(dept), subject=subj, exam=exam, currency=cur[ccy], price_original=Decimal(price),
                isbn=f"978{random.randint(1000000000, 9999999999)}" if sec != "MAG" else f"{random.randint(1000, 9999)}-{random.randint(1000, 9999)}",
                shelf=f"{dept or sec}-R{random.randint(1, 8)}-S{random.randint(1, 5)}",
            )
            label = {"MAG": "Magazine", "EXAM": f"{exam} preparation", "REF": "Reference"}.get(sec, pub)
            book.cover.save(f"{slugify(title)[:40]}-{book.pk}.png",
                            ContentFile(make_cover(title, author, ed, label, key=subj + title)), save=True)
            Book.objects.filter(pk=book.pk).update(created_on=timezone.now() - timedelta(days=200 - i * 3))
            qty = 2 if sec in ("MAG", "REF") else random.choice([3, 4, 4, 5, 6])
            first_year = i % 3 != 0  # most stock bought last year, some this year
            day = (date(2025, random.randint(6, 12), random.randint(1, 28)) if first_year
                   else date(2026, random.randint(4, 11), random.randint(1, 28)))
            if day > today:
                day = today - timedelta(days=3)
            record_purchase(date=day, vendor="Allied Book Imports" if ccy != "INR" else random.choice(VENDORS[:3]),
                            invoice_no=f"INV/{day:%y%m}/{100 + i}", book=book, quantity=qty, currency=cur[ccy],
                            unit_price=book.price_original, user=librarian)
            books.append(book)

        for fy, items in ((fy_prev, [("DELNET membership", "SUBSCRIPTION", "25000"), ("Book binding", "MAINTENANCE", "8000")]),
                          (fy_now, [("IEEE Xplore annual subscription", "SUBSCRIPTION", "120000"),
                                    ("ACM Digital Library subscription", "SUBSCRIPTION", "65000"),
                                    ("RFID labels (2,000) and kiosk reader", "EQUIPMENT", "63000")])):
            for title, cat, amt in items:
                Expense.objects.create(financial_year=fy, date=fy.start_date + timedelta(days=random.randint(30, 200)),
                                       title=title, category=cat, amount_inr=Decimal(amt))

        # ---- Loans: history, overdue and current ----
        lendable = [b for b in books if b.section != "REF"]
        weights = [5 if b.subject in ("Software Engineering", "Machine Learning", "Programming", "GATE Preparation",
                                      "Database Management", "Algorithms") else 1 for b in lendable]
        demo = students[0]
        members = students[1:] + staff  # the demo student gets a planned history below

        def lend(member, book, issued_day, returned_day=None, channel=None, paid=False):
            copy = book.copies.filter(status=BookCopy.AVAILABLE).first()
            if copy is None:
                return None
            prof = member.profile
            loan = Loan.objects.create(
                copy=copy, member=member, issued_on=aware(issued_day), due_on=issued_day + timedelta(days=prof.loan_days),
                channel=channel or random.choice([Loan.KIOSK, Loan.KIOSK, Loan.DESK]), fine_per_day=prof.fine_per_day,
                issued_by=None if channel == Loan.KIOSK else librarian,
            )
            if returned_day:
                loan.returned_on = aware(returned_day, 15)
                loan.fine_amount = loan.fine_per_day * max((returned_day - loan.due_on).days, 0)
                if paid and loan.fine_amount:
                    loan.fine_paid_on = loan.returned_on
                loan.save()
            else:
                copy.status = BookCopy.ISSUED
                copy.save(update_fields=["status"])
            return loan

        by_title = {b.title: b for b in books}
        lend(demo, by_title["Software Engineering: A Practitioner's Approach"], today - timedelta(days=12), channel=Loan.KIOSK)
        lend(demo, by_title["Hands-On Machine Learning"], today - timedelta(days=4), channel=Loan.KIOSK)
        lend(demo, by_title["Clean Code"], today - timedelta(days=40), today - timedelta(days=22))
        lend(staff[0], by_title["Design Patterns"], today - timedelta(days=6), channel=Loan.DESK)

        for _ in range(150):  # returned loans over the last 4 months
            member = random.choice(members)
            issued = today - timedelta(days=random.randint(20, 130))
            late = random.random() < 0.25
            back = issued + timedelta(days=member.profile.loan_days + (random.randint(1, 9) if late else -random.randint(0, 10)))
            back = min(back, today - timedelta(days=1))
            lend(member, random.choices(lendable, weights)[0], issued, back, paid=random.random() < 0.6)

        for d in range(7):  # this week's activity for the chart
            for _ in range(random.randint(2, 6)):
                member = random.choice(members)
                lend(member, random.choices(lendable, weights)[0], today - timedelta(days=d))
        for _ in range(8):  # overdue now
            member = random.choice(students[1:])
            lend(member, random.choices(lendable, weights)[0], today - timedelta(days=random.randint(16, 24)))

        # ---- Recommendations, requests, e-resources ----
        picks = [
            (0, "Software Engineering: A Practitioner's Approach", "Follow chapters 3 to 9 for the SE mini project"),
            (0, "Clean Code", "Read before you write your project code"),
            (0, "Design Patterns", "Good for the UML and design lab"),
            (0, "Hands-On Machine Learning", "Best practical ML book"),
            (1, "Introduction to Algorithms", "The standard text for DAA"),
            (1, "Operating System Concepts", "Use the 10th edition"),
            (1, "GATE Computer Science & IT 2027", "Start in 3rd year"),
            (2, "Microelectronic Circuits", "Covers the full analog syllabus"),
            (3, "Engineering Thermodynamics", "Clear solved examples"),
            (4, "Marketing Management", "Core text for MBA 1st year"),
        ]
        for idx, title, note in picks:
            book = Book.objects.filter(title=title).order_by("-year").first()
            Recommendation.objects.create(staff=staff[idx], book=book, subject=book.subject, note=note)

        for who, title, author, copies, reason, status in [
            (0, "Software Architecture in Practice", "Len Bass", 3, "For the 7th sem SA elective", "PENDING"),
            (1, "Deep Learning", "Ian Goodfellow", 2, "Students ask for it every semester", "PENDING"),
            (2, "VLSI Design", "Neil Weste", 3, "New syllabus 2026", "APPROVED"),
            (4, "Consumer Behaviour", "Schiffman", 2, "MBA elective", "PENDING"),
        ]:
            BookRequest.objects.create(requested_by=staff[who], title=title, author=author, copies=copies,
                                       reason=reason, status=status)

        for title, kind, pub, subj, ident, url, access, desc in ERESOURCES:
            EResource.objects.create(
                title=title, kind=kind, publisher=pub, subject=subj, identifier=ident, url=url, access=access,
                description=desc, views=random.randint(40, 900),
                book=by_title["Hands-On Machine Learning"] if "Hands-On" in title else None,
                department=depts["ISE"] if subj in ("Software Engineering", "Machine Learning") else None,
            )

        # ---- Last year's closed stock audit with two missing books ----
        audit = StockAudit.objects.create(academic_year="2025-26", started_by=librarian, status=StockAudit.CLOSED,
                                          started_on=aware(date(2026, 6, 2)), closed_on=aware(date(2026, 6, 6)))
        missing = list(BookCopy.objects.filter(status=BookCopy.AVAILABLE).order_by("?")[:2])
        for copy in missing:
            AuditFinding.objects.create(audit=audit, copy=copy, previous_status=copy.status)
            copy.status = BookCopy.MISSING
            copy.save(update_fields=["status"])
        total = BookCopy.objects.count()
        audit.expected_count, audit.found_count, audit.on_loan_count, audit.missing_count = total - 30, total - 32, 30, 2
        audit.save()

        # ---- Reservations: queues on fully issued books, and one copy on hold for the demo student ----
        from circulation.models import Reservation
        from circulation.services import reserve_book
        waiting = [b for b in books if b.section != "REF" and b.copies.exists()
                   and not b.copies.filter(status=BookCopy.AVAILABLE).exists()]
        for book in waiting[:3]:
            for member in random.sample(students[1:], 2):
                if not member.loans.filter(copy__book=book, returned_on__isnull=True).exists():
                    reserve_book(member, book)
        algo = by_title["Introduction to Algorithms"]
        copy = algo.copies.filter(status=BookCopy.AVAILABLE).first()
        if copy:
            copy.status = BookCopy.ON_HOLD
            copy.save(update_fields=["status"])
            Reservation.objects.create(book=algo, member=demo, status=Reservation.READY, held_copy=copy,
                                       ready_on=timezone.now(), hold_until=today + timedelta(days=2))

        alerts = generate_due_alerts()
        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready: {Book.objects.count()} titles, {BookCopy.objects.count()} RFID copies, "
            f"{Loan.objects.count()} loans, {Profile.objects.count()} members, {alerts} alerts."))
        self.stdout.write("Logins  Librarian LIB001 / Library@123   Staff STF001 / Staff@123   Student 1KS23IS001 / Student@123"
                          "   Kiosk PIN for every demo member: 2580")
