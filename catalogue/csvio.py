"""Bulk import of books from CSV (with cover images) and CSV exports."""
import csv
import io
import zipfile
from decimal import Decimal, InvalidOperation
from pathlib import PurePosixPath

from django.core.files.base import ContentFile
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from PIL import Image, UnidentifiedImageError

from accounts.models import Department

from .models import Book, BookCopy, Currency

COLUMNS = [
    ("title", "Yes", "Book or magazine title"),
    ("author", "Yes", "Author(s)"),
    ("edition", "Yes", "e.g. 9th, 2027, Monthly"),
    ("section", "Yes", "DEPT, MAG, EXAM or REF"),
    ("subject", "Yes", "e.g. Software Engineering"),
    ("department", "For DEPT", "Department code, e.g. ISE"),
    ("exam", "For EXAM", "e.g. GATE, UPSC"),
    ("currency", "Yes", "INR, USD, GBP, EUR …"),
    ("price", "Yes", "Price of one copy in that currency"),
    ("copies", "No", "How many RFID copies to add (default 1)"),
    ("cover_image", "No", "File name of the cover, e.g. clean-code.jpg"),
    ("publisher", "No", ""), ("isbn", "No", ""), ("volume", "No", ""), ("year", "No", ""),
    ("shelf", "No", "Rack / shelf code"), ("description", "No", ""),
]
SECTION_ALIASES = {"DEPT": "DEPT", "DEPARTMENT": "DEPT", "MAG": "MAG", "MAGAZINE": "MAG", "MAGAZINES": "MAG",
                   "EXAM": "EXAM", "COMPETITIVE": "EXAM", "COMPETITIVE EXAM": "EXAM", "REF": "REF", "REFERENCE": "REF"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_ROWS = 2000


def collect_images(files):
    """Map lower-case file name -> bytes from uploaded images and/or ZIP files."""
    images, problems = {}, []
    for upload in files:
        name = PurePosixPath(upload.name).name.lower()
        if name.endswith(".zip"):
            try:
                with zipfile.ZipFile(upload) as zf:
                    for info in zf.infolist():
                        inner = PurePosixPath(info.filename).name.lower()
                        if info.is_dir() or PurePosixPath(inner).suffix not in IMAGE_EXT:
                            continue
                        if info.file_size > MAX_IMAGE_BYTES:
                            problems.append(f"{inner}: bigger than 5 MB, skipped")
                            continue
                        images[inner] = zf.read(info)
            except zipfile.BadZipFile:
                problems.append(f"{upload.name}: not a valid ZIP file")
        elif PurePosixPath(name).suffix in IMAGE_EXT:
            if upload.size > MAX_IMAGE_BYTES:
                problems.append(f"{name}: bigger than 5 MB, skipped")
            else:
                images[name] = upload.read()
    for name in list(images):
        try:
            Image.open(io.BytesIO(images[name])).verify()
        except (UnidentifiedImageError, OSError, SyntaxError):
            problems.append(f"{name}: not a valid image, skipped")
            images.pop(name)
    return images, problems


def _clean_row(row, line, depts, currencies):
    get = lambda k: (row.get(k) or "").strip()  # noqa: E731
    errors = []
    data = {k: get(k) for k, _, _ in COLUMNS}
    for key in ("title", "author", "edition", "subject"):
        if not data[key]:
            errors.append(f"{key} is empty")
    section = SECTION_ALIASES.get(data["section"].upper())
    if not section:
        errors.append(f"section '{data['section']}' must be DEPT, MAG, EXAM or REF")
    dept = depts.get(data["department"].upper()) if data["department"] else None
    if data["department"] and not dept:
        errors.append(f"unknown department '{data['department']}'")
    if section == "DEPT" and not dept:
        errors.append("DEPT books need a department code")
    if section == "EXAM" and not data["exam"]:
        errors.append("EXAM books need an exam name")
    currency = currencies.get((data["currency"] or "INR").upper())
    if not currency:
        errors.append(f"unknown currency '{data['currency']}' (add it under Currency rates)")
    try:
        price = Decimal(data["price"].replace(",", ""))
        if price < 0:
            raise InvalidOperation
    except InvalidOperation:
        errors.append(f"price '{data['price']}' is not a number")
        price = None
    try:
        copies = int(data["copies"] or 1)
        if not 0 <= copies <= 200:
            raise ValueError
    except ValueError:
        errors.append("copies must be a whole number from 0 to 200")
        copies = 0
    year = int(data["year"]) if data["year"].isdigit() else None
    return errors, dict(
        title=data["title"][:200], author=data["author"][:150], edition=data["edition"][:30],
        volume=data["volume"][:30], section=section, department=dept, subject=data["subject"][:100],
        exam=data["exam"][:60], currency=currency, price_original=price, publisher=data["publisher"][:120],
        isbn=data["isbn"][:20], year=year, shelf=data["shelf"][:30], description=data["description"],
    ), copies, data["cover_image"].lower()


def import_books(csv_file, image_files=(), dry_run=False):
    """Validate every row first; save nothing unless all rows are valid."""
    report = {"created": 0, "updated": 0, "copies": 0, "covers": 0, "errors": [], "warnings": [], "rows": 0}
    try:
        text = csv_file.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        report["errors"].append("The CSV must be saved as UTF-8 (Excel: Save As → CSV UTF-8).")
        return report
    reader = csv.DictReader(io.StringIO(text))
    headers = {h.strip().lower() for h in (reader.fieldnames or [])}
    missing = [c for c, req, _ in COLUMNS if req == "Yes" and c not in headers]
    if missing:
        report["errors"].append(f"Missing column(s): {', '.join(missing)}")
        return report
    images, problems = collect_images(image_files)
    report["warnings"].extend(problems)
    depts = {d.code.upper(): d for d in Department.objects.all()}
    currencies = {c.code.upper(): c for c in Currency.objects.all()}

    planned = []
    for line, raw in enumerate(reader, start=2):
        if line - 1 > MAX_ROWS:
            report["errors"].append(f"Only {MAX_ROWS} rows can be imported at once.")
            break
        row = {(k or "").strip().lower(): v for k, v in raw.items()}
        if not any((v or "").strip() for v in row.values()):
            continue
        errors, fields, copies, cover_name = _clean_row(row, line, depts, currencies)
        if cover_name and cover_name not in images:
            report["warnings"].append(f"Row {line}: cover '{cover_name}' was not uploaded; book saved without it")
            cover_name = ""
        if errors:
            report["errors"].append(f"Row {line}: " + "; ".join(errors))
        planned.append((fields, copies, cover_name))
    report["rows"] = len(planned)
    if report["errors"] or dry_run:
        return report

    with transaction.atomic():
        for fields, copies, cover_name in planned:
            book = Book.objects.filter(
                title__iexact=fields["title"], edition__iexact=fields["edition"],
                volume__iexact=fields["volume"], author__iexact=fields["author"],
            ).first()
            if book:
                report["updated"] += 1
            else:
                book = Book(**fields)
                report["created"] += 1
            if cover_name:
                book.cover.save(cover_name, ContentFile(images[cover_name]), save=False)
                report["covers"] += 1
            book.save()
            for _ in range(copies):
                BookCopy.objects.create(book=book)
            if copies:
                from circulation.services import offer_available_copies
                offer_available_copies(book)
            report["copies"] += copies
    return report


def _safe(value):
    """Stop spreadsheet formula injection when the CSV is opened in Excel."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def csv_response(filename, header, rows):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    stamp = timezone.localdate().strftime("%Y%m%d")
    response["Content-Disposition"] = f'attachment; filename="{filename}_{stamp}.csv"'
    response.write("﻿")  # BOM so Excel reads ₹ and names correctly
    writer = csv.writer(response)
    writer.writerow(header)
    for row in rows:
        writer.writerow([_safe(v) for v in row])
    return response
