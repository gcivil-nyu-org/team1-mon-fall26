"""Restricted (#92) and deleted (#48) caregivers are already left out of
search. They also can't be requested or messaged, and their profile page is
gone, except for admins."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.restriction import restrict
from bookings.forms import BookingRequestForm
from bookings.models import Booking
from bookings.tests.test_bookings import BookingTestData

from ..models import CaregiverProfile

User = get_user_model()


class HiddenCaregiverData(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("kat", password="pw-12345!")
        cls.admin = User.objects.create_user("ada", password="pw-12345!", is_staff=True)
        cls.chloe = User.objects.create_user("chloe", password="pw-12345!")
        cls.caregiver = CaregiverProfile.objects.create(
            user=cls.chloe, name="Chloe Shih", service_area="Brooklyn"
        )

    def setUp(self):
        self.client.force_login(self.owner)

    def hide(self, how):
        if how == "restricted":
            restrict(self.chloe, "Looking into a report")
        else:
            User.objects.filter(pk=self.chloe.pk).update(is_active=False)


class ProfileTests(HiddenCaregiverData):
    url = property(lambda self: reverse("caregiver", args=[self.caregiver.pk]))

    def test_profile_is_gone_once_hidden(self):
        self.assertContains(self.client.get(self.url), "Chloe Shih")
        for how in ("restricted", "deleted"):
            with self.subTest(how):
                self.hide(how)
                self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_admins_can_still_open_it(self):
        self.hide("restricted")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(self.url), "Chloe Shih")


class MessageTests(HiddenCaregiverData):
    url = property(
        lambda self: reverse("messaging:message_caregiver", args=[self.caregiver.pk])
    )

    def test_cant_message_a_hidden_caregiver(self):
        for how in ("restricted", "deleted"):
            with self.subTest(how):
                self.hide(how)
                self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_can_message_others(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)


class BookingFormTests(BookingTestData):
    def setUp(self):
        self.chloe = User.objects.create_user("chloe", password="pw-12345!")
        self.dan = CaregiverProfile.objects.create(
            user=User.objects.create_user("dan", password="pw-12345!"), name="Dan Kim"
        )

    def caregivers(self):
        return list(BookingRequestForm(owner=self.owner).fields["caregiver"].queryset)

    def test_hidden_caregivers_arent_offered(self):
        restrict(self.dan.user)
        User.objects.filter(pk=self.chloe.pk).update(is_active=False)
        self.caregiver.user = self.chloe
        self.caregiver.save()
        self.assertEqual(self.caregivers(), [])

    def test_others_still_are(self):
        self.assertEqual(self.caregivers(), [self.caregiver, self.dan])

    def test_cant_request_a_restricted_caregiver(self):
        restrict(self.dan.user)
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("bookings:booking_create"), self.form_data(caregiver=self.dan.pk)
        )
        self.assertContains(response, "This caregiver isn&#x27;t taking new bookings.")
        self.assertFalse(Booking.objects.exists())
