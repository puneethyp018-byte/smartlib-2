from django.test import TestCase
from django.urls import reverse

from core.testutils import make_member


class LoginTests(TestCase):
    def setUp(self):
        make_member("1KS23IS901", role="STUDENT")

    def test_login_with_right_tab(self):
        r = self.client.post(reverse("accounts:login"), {"role": "STUDENT", "member_id": "1ks23is901", "password": "Pass@12345"})
        self.assertRedirects(r, reverse("core:dashboard"), fetch_redirect_response=False)

    def test_wrong_tab_rejected(self):
        r = self.client.post(reverse("accounts:login"), {"role": "LIBRARIAN", "member_id": "1KS23IS901", "password": "Pass@12345"})
        self.assertContains(r, "not a Librarian account")

    def test_wrong_password(self):
        r = self.client.post(reverse("accounts:login"), {"role": "STUDENT", "member_id": "1KS23IS901", "password": "nope"})
        self.assertContains(r, "Wrong ID or password")

    def test_open_redirect_blocked(self):
        r = self.client.post(reverse("accounts:login") + "?next=https://evil.example",
                             {"role": "STUDENT", "member_id": "1KS23IS901", "password": "Pass@12345"})
        self.assertEqual(r.url, reverse("core:dashboard"))


class StaySignedInTests(TestCase):
    def setUp(self):
        make_member("1KS23IS901", role="STUDENT")

    def test_remember_keeps_session_30_days(self):
        self.client.post(reverse("accounts:login"), {"role": "STUDENT", "member_id": "1KS23IS901",
                                                     "password": "Pass@12345", "remember": "on"})
        self.assertFalse(self.client.session.get_expire_at_browser_close())
        self.assertGreaterEqual(self.client.session.get_expiry_age(), 60 * 60 * 24 * 29)
        # Opening the login page again goes straight to the dashboard.
        self.assertRedirects(self.client.get(reverse("accounts:login")), reverse("core:dashboard"),
                             fetch_redirect_response=False)

    def test_without_remember_session_ends_with_browser(self):
        self.client.post(reverse("accounts:login"), {"role": "STUDENT", "member_id": "1KS23IS901",
                                                     "password": "Pass@12345"})
        self.assertTrue(self.client.session.get_expire_at_browser_close())
