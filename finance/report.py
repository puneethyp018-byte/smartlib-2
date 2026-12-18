"""Printable PDF report of library activity for one financial year (reportlab)."""
import io
from collections import Counter
from datetime import date

from django.db.models import Count, Sum
from django.utils import timezone
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from accounts.models import Department, Profile
from catalogue.models import Book, BookCopy
from circulation.models import Loan, Reservation

NAVY = colors.HexColor("#0B1F3A")
BLUE = colors.HexColor("#1D4ED8")
GREY = colors.HexColor("#667085")
LINE = colors.HexColor("#E4E7EC")
SOFT = colors.HexColor("#F5F7FA")


def rupees(value):
    value = float(value or 0)
    whole = f"{abs(value):.0f}"
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        whole = ",".join(([head] if head else []) + parts + [tail])
    return ("-" if value < 0 else "") + "Rs. " + whole


def _styles():
    ss = getSampleStyleSheet()
    return {
        "h1": ParagraphStyle("h1", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=20, textColor=NAVY,
                             alignment=0, spaceAfter=2),
        "sub": ParagraphStyle("sub", parent=ss["Normal"], fontSize=9.5, textColor=GREY, spaceAfter=10),
        "h2": ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=12.5,
                             textColor=NAVY, spaceBefore=12, spaceAfter=6),
        "body": ParagraphStyle("body", parent=ss["Normal"], fontSize=9.5, leading=13),
        "cell": ParagraphStyle("cell", parent=ss["Normal"], fontSize=8.8, leading=11),
        "num": ParagraphStyle("num", parent=ss["Normal"], fontSize=8.8, leading=11, alignment=TA_RIGHT),
    }


def _table(rows, widths, header=True, num_cols=()):
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("FONT", (0, 0), (-1, -1), "Helvetica", 8.8),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), SOFT), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5),
                  ("TEXTCOLOR", (0, 0), (-1, 0), GREY)]
    for c in num_cols:
        style.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
    t.setStyle(TableStyle(style))
    return t


def _kpis(items, width):
    cells = [[Paragraph(f'<font size="8.5" color="#667085">{label}</font><br/>'
                        f'<font size="15"><b>{value}</b></font>', ParagraphStyle("k", leading=19))
              for label, value in items]]
    t = Table(cells, colWidths=[width / len(items)] * len(items), rowHeights=[16 * mm])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, LINE), ("INNERGRID", (0, 0), (-1, -1), 0.6, LINE),
                           ("BACKGROUND", (0, 0), (-1, -1), SOFT), ("LEFTPADDING", (0, 0), (-1, -1), 8),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    return t


def _monthly_chart(year, width):
    months, counts = [], Counter()
    for loan in Loan.objects.filter(issued_on__date__gte=year.start_date, issued_on__date__lte=year.end_date):
        d = timezone.localtime(loan.issued_on)
        counts[(d.year, d.month)] += 1
    y, m = year.start_date.year, year.start_date.month
    for _ in range(12):
        months.append((y, m))
        m, y = (1, y + 1) if m == 12 else (m + 1, y)
    drawing = Drawing(width, 150)
    chart = VerticalBarChart()
    chart.x, chart.y, chart.width, chart.height = 30, 25, width - 40, 110
    chart.data = [[counts[k] for k in months]]
    chart.categoryAxis.categoryNames = [date(k[0], k[1], 1).strftime("%b") for k in months]
    chart.categoryAxis.labels.fontSize = 7.5
    chart.categoryAxis.labels.fontName = "Helvetica"
    chart.valueAxis.labels.fontName = "Helvetica"
    chart.valueAxis.labels.fontSize = 7.5
    chart.valueAxis.valueMin = 0
    chart.valueAxis.gridStrokeColor = LINE
    chart.valueAxis.visibleGrid = True
    chart.bars[0].fillColor = BLUE
    chart.bars[0].strokeColor = None
    chart.barWidth = 6
    drawing.add(chart)
    return drawing


def build_report(year, generated_by=""):
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"SmartLib annual report FY {year.name}", author="SmartLib")
    st = _styles()
    W = doc.width
    today = timezone.localdate()
    loans = Loan.objects.filter(issued_on__date__gte=year.start_date, issued_on__date__lte=year.end_date)
    open_loans = Loan.objects.filter(returned_on__isnull=True)
    overdue = open_loans.filter(due_on__lt=today).select_related("copy__book", "member__profile").order_by("due_on")
    story = [
        Paragraph("SmartLib — Library Report", st["h1"]),
        Paragraph(f"Financial year {year.name} ({year.start_date:%d %b %Y} to {year.end_date:%d %b %Y}) · "
                  f"Generated {timezone.localtime():%d %b %Y, %H:%M}"
                  + (f" by {generated_by}" if generated_by else ""), st["sub"]),
        _kpis([("Budget", rupees(year.budget)), ("Spent", rupees(year.total_spent)),
               ("Balance", rupees(year.balance)), ("Copies bought", year.books_bought)], W),
        Spacer(1, 6),
        _kpis([("Books issued", loans.count()), ("Via kiosk", loans.filter(channel=Loan.KIOSK).count()),
               ("On loan now", open_loans.count()), ("Overdue now", overdue.count())], W),
        Paragraph("Books issued per month", st["h2"]),
        _monthly_chart(year, W),
    ]

    story.append(Paragraph("Most borrowed titles", st["h2"]))
    top = (Book.objects.filter(copies__loans__in=loans).annotate(n=Count("copies__loans"))
           .order_by("-n", "title")[:10])
    rows = [["#", "Title", "Edition", "Section", "Loans"]] + [
        [i, Paragraph(b.title, st["cell"]), b.edition, b.department.code if b.department else b.get_section_display(), b.n]
        for i, b in enumerate(top, 1)]
    story.append(_table(rows, [8 * mm, W - 78 * mm, 22 * mm, 30 * mm, 18 * mm], num_cols=(4,)))

    story.append(Paragraph("Spending", st["h2"]))
    by_dept = (year.purchases.values("book__department__code").annotate(q=Sum("quantity"), t=Sum("total_inr"))
               .order_by("-t"))
    rows = [["Department", "Copies", "Amount"]] + [[r["book__department__code"] or "Magazines / exams / reference",
                                                    r["q"], rupees(r["t"])] for r in by_dept]
    for e in year.expenses.all():
        rows.append([f"{e.title} ({e.get_category_display()})", "—", rupees(e.amount_inr)])
    rows.append(["Total", year.books_bought, rupees(year.total_spent)])
    t = _table(rows, [W - 60 * mm, 22 * mm, 38 * mm], num_cols=(1, 2))
    t.setStyle(TableStyle([("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 8.8)]))
    story.append(t)

    story.append(Paragraph("Stock by department", st["h2"]))
    rows = [["Department", "Titles", "Copies", "Available", "Issued"]]
    for d in Department.objects.all():
        copies = BookCopy.objects.filter(book__department=d)
        rows.append([d.name, Book.objects.filter(department=d).count(), copies.count(),
                     copies.filter(status=BookCopy.AVAILABLE).count(), copies.filter(status=BookCopy.ISSUED).count()])
    story.append(_table(rows, [W - 88 * mm, 22 * mm, 22 * mm, 22 * mm, 22 * mm], num_cols=(1, 2, 3, 4)))

    story.append(Paragraph(f"Overdue books on {today:%d %b %Y}", st["h2"]))
    if overdue:
        rows = [["Book", "Member", "Member ID", "Due", "Fine so far"]] + [
            [Paragraph(l.copy.book.title, st["cell"]), l.member.profile.display_name, l.member.profile.member_id,
             f"{l.due_on:%d %b}", rupees(l.current_fine)] for l in overdue[:40]]  # noqa: E741
        story.append(_table(rows, [W - 108 * mm, 36 * mm, 28 * mm, 18 * mm, 26 * mm], num_cols=(4,)))
    else:
        story.append(Paragraph("No overdue books.", st["body"]))

    members = Profile.objects.values("role").annotate(n=Count("id"))
    counts = {m["role"]: m["n"] for m in members}
    story += [
        Paragraph("Members and services", st["h2"]),
        Paragraph(f"{counts.get('STUDENT', 0)} students, {counts.get('STAFF', 0)} staff and "
                  f"{counts.get('LIBRARIAN', 0)} librarians. Fines collected this year: {rupees(year.fines_collected)}. "
                  f"Active reservations: {Reservation.objects.filter(status__in=Reservation.ACTIVE).count()}. "
                  f"Copies marked missing: {BookCopy.objects.filter(status=BookCopy.MISSING).count()}.", st["body"]),
    ]

    def footer(canvas, _doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(GREY)
        canvas.drawString(16 * mm, 9 * mm, f"SmartLib · Library report FY {year.name}")
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"Page {_doc.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
