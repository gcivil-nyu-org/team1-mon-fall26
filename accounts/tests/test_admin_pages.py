"""Admins have their own pages: pet owner pages send them home (to Reports),
and they can't message caregivers or request care from a caregiver's
profile. Caregiver accounts without a profile yet can't message caregivers
either."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import AccountProfile
from caregivers.models import CaregiverProfile
from messaging.models import Conversation

User = get_user_model()

OWNER_PAGES = (
    "pets:list",
    "pets:create",
    "bookings:booking_list",
    "bookings:booking_create",
    "opportunities:list",
    "opportunities:create",
)


class AdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("ada", password="pw-12345!", is_staff=True)
        cls.caregiver = CaregiverProfile.objects.create(
            user=User.objects.create_user("chloe", password="pw-12345!"),
            name="Chloe Shih",
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def test_owner_pages_send_admins_home(self):
        for name in OWNER_PAGES:
            with self.subTest(name):
                response = self.client.get(reverse(name), follow=True)
                self.assertRedirects(response, reverse("reports:admin_list"))
                self.assertContains(
                    response, "Admin accounts don’t have pet owner pages."
                )

    def test_admins_cant_message_caregivers(self):
        response = self.client.get(
            reverse("messaging:message_caregiver", args=[self.caregiver.pk]),
            follow=True,
        )
        self.assertRedirects(response, reverse("caregiver", args=[self.caregiver.pk]))
        self.assertContains(response, "Admin accounts can’t message caregivers.")
        self.assertFalse(Conversation.objects.exists())

    def test_profile_has_no_request_card_for_admins(self):
        response = self.client.get(reverse("caregiver", args=[self.caregiver.pk]))
        self.assertContains(response, "Chloe Shih")
        self.assertNotContains(response, "Send a booking request")
        self.assertNotContains(response, "Message Chloe")


class CaregiverWithoutProfileTests(TestCase):
    def test_cant_message_caregivers(self):
        newbie = User.objects.create_user("dan", password="pw-12345!")
        AccountProfile.objects.create(user=newbie, role=AccountProfile.Role.CAREGIVER)
        caregiver = CaregiverProfile.objects.create(
            user=User.objects.create_user("chloe", password="pw-12345!"),
            name="Chloe Shih",
        )
        self.client.force_login(newbie)
        response = self.client.get(
            reverse("messaging:message_caregiver", args=[caregiver.pk])
        )
        self.assertRedirects(
            response,
            reverse("caregiver", args=[caregiver.pk]),
            fetch_redirect_response=False,
        )
        self.assertFalse(Conversation.objects.exists())
