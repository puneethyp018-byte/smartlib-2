"""Check email settings: python manage.py send_test_email you@example.com"""
from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Send one test email to check that due alerts can reach members."

    def add_arguments(self, parser):
        parser.add_argument("to", help="Address to send the test to")

    def handle(self, *args, **opts):
        backend = settings.EMAIL_BACKEND.rsplit(".", 2)[-2]
        if backend == "console":
            self.stdout.write(self.style.WARNING(
                "Email is in console mode (no SMARTLIB_EMAIL_USER / SMARTLIB_EMAIL_PASSWORD in .env). "
                "The message is printed below instead of being sent."))
        try:
            send_mail("SmartLib test email", "Email alerts are working.", None, [opts["to"]], fail_silently=False)
        except Exception as exc:  # noqa: BLE001 - show the real SMTP problem to the user
            raise CommandError(f"Could not send: {exc}. For Gmail use an App Password, not your normal password.")
        self.stdout.write(self.style.SUCCESS(f"Test email sent to {opts['to']} via {backend}."))
