"""Signing up with an email that already has an account looks the same as a
new sign-up; the owner gets an email about it instead (#317)."""

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from accounts.models import AccountProfile

from .test_verify_email import SENT_URL, SIGNUP, SIGNUP_URL, link_in

User = get_user_model()


class ExistingEmailTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            "katw", email="kat@example.com", password="pw-12345!", first_name="Kat"
        )
        AccountProfile.objects.create(user=self.owner, email_verified=True)

    def test_page_does_not_say_the_email_is_taken(self):
        response = self.client.post(SIGNUP_URL, {**SIGNUP, "username": "newkat"})
        self.assertRedirects(response, SENT_URL)
        response = self.client.get(SENT_URL)
        self.assertNotContains(response, "already has an account")
        self.assertFalse(User.objects.filter(username="newkat").exists())

    def test_owner_is_emailed_instead(self):
        self.client.post(SIGNUP_URL, {**SIGNUP, "username": "newkat"})
        (message,) = mail.outbox
        self.assertEqual(message.to, ["kat@example.com"])
        self.assertIn("already has an account (katw)", message.body)
        self.assertIn(reverse("password_reset"), message.body)

    def test_new_email_signs_up_as_before(self):
        response = self.client.post(
            SIGNUP_URL, {**SIGNUP, "username": "sam", "email": "sam@example.com"}
        )
        self.assertRedirects(response, SENT_URL)
        self.assertTrue(User.objects.filter(username="sam").exists())
        self.assertIn("Confirm your email", mail.outbox[0].body)

    def test_other_errors_still_show_without_mentioning_the_email(self):
        response = self.client.post(
            SIGNUP_URL, {**SIGNUP, "username": "newkat", "password2": "different"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "already has an account")
        self.assertEqual(mail.outbox, [])


class UnconfirmedEmailTests(TestCase):
    """Someone who signed up but never confirmed tries again with the same
    email: they get a new confirmation link for that account."""

    def test_new_link_for_the_unconfirmed_account(self):
        self.client.post(SIGNUP_URL, SIGNUP)
        mail.outbox.clear()
        response = self.client.post(SIGNUP_URL, {**SIGNUP, "username": "kat2"})
        self.assertRedirects(response, SENT_URL)
        self.assertFalse(User.objects.filter(username="kat2").exists())
        (message,) = mail.outbox
        self.assertIn("Confirm your email", message.body)
        self.client.get(link_in(message))
        profile = AccountProfile.objects.get(user__username="kat")
        self.assertTrue(profile.email_verified)
