"""Run once a day (cron / Task Scheduler): python manage.py send_due_alerts"""
from django.core.management.base import BaseCommand

from circulation.services import generate_due_alerts


class Command(BaseCommand):
    help = "Send due-soon, due-today and overdue alerts to members (in-app and email)."

    def handle(self, *args, **options):
        count = generate_due_alerts()
        self.stdout.write(self.style.SUCCESS(f"{count} alert(s) sent."))
