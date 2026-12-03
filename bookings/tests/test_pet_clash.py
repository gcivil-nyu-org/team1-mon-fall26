"""A pet can't be booked with two caregivers at the same time: a request is
refused while the pet already has accepted care then, and a caregiver can't
accept a request once another caregiver accepted the same pet for that time."""

from datetime import time, timedelta

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from caregivers.models import CaregiverAvailability, CaregiverProfile, CaregiverService
from pets.models import Pet

from ..models import Booking
from .test_bookings import BookingTestData, times

CREATE_URL = reverse("bookings:booking_create")


class PetClashData(BookingTestData):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        User = get_user_model()
        cls.chloe = User.objects.create_user("chloe", password="pw-12345!")
        cls.dan = User.objects.create_user("dan", password="pw-12345!")
        cls.caregiver.user = cls.chloe
        cls.caregiver.save()
        cls.other_caregiver = CaregiverProfile.objects.create(
            user=cls.dan, name="Dan Kim", service_area="Queens"
        )
        cls.start = (timezone.localtime() + timedelta(days=3)).replace(
            hour=10, minute=0, second=0, microsecond=0
        )
        cls.end = cls.start + timedelta(hours=1)
        # Both list walks and are open that day, so the request itself is fine.
        for caregiver in (cls.caregiver, cls.other_caregiver):
            CaregiverService.objects.get_or_create(
                caregiver=caregiver, service_type=cls.walk
            )
            CaregiverAvailability.objects.get_or_create(
                caregiver=caregiver,
                date=cls.start.date(),
                defaults={"start_time": time(8), "end_time": time(18)},
            )
        cls.coco = Pet.objects.create(
            owner=cls.owner, name="Coco", pet_type=cls.pet.pet_type
        )

    def setUp(self):
        self.client.force_login(self.owner)

    def book(self, caregiver, status, start=None, end=None, pets=None):
        pets = pets or [self.pet]
        booking = self.make_booking(
            pet=pets[0],
            caregiver=caregiver,
            status=status,
            start_time=start or self.start,
            end_time=end or self.end,
        )
        booking.pets.set(pets)
        return booking

    def request_data(self, caregiver, start=None, end=None, pets=None):
        return self.form_data(
            caregiver=caregiver.pk,
            pets=[p.pk for p in (pets or [self.pet])],
            **times(start or self.start, end or self.end),
        )


class RequestTests(PetClashData):
    def test_cant_request_while_the_pet_has_accepted_care(self):
        self.book(self.caregiver, Booking.Status.ACCEPTED)
        response = self.client.post(CREATE_URL, self.request_data(self.other_caregiver))
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Biscuit already has care booked then with Chloe Shih. "
            "Pick another time, or cancel that booking first.",
        )
        self.assertFalse(
            Booking.objects.filter(caregiver=self.other_caregiver).exists()
        )

    def test_overlapping_part_of_the_time_counts(self):
        self.book(self.caregiver, Booking.Status.ACCEPTED)
        later = self.start + timedelta(minutes=30)
        response = self.client.post(
            CREATE_URL,
            self.request_data(self.other_caregiver, later, later + timedelta(hours=1)),
        )
        self.assertContains(response, "already has care booked then")

    def test_any_of_the_pets_counts(self):
        self.book(self.caregiver, Booking.Status.ACCEPTED, pets=[self.coco])
        response = self.client.post(
            CREATE_URL,
            self.request_data(self.other_caregiver, pets=[self.pet, self.coco]),
        )
        self.assertContains(response, "Coco already has care booked then")

    def test_pending_requests_elsewhere_are_fine(self):
        # Owners can ask a few caregivers; whoever accepts first takes it.
        self.book(self.caregiver, Booking.Status.PENDING)
        response = self.client.post(CREATE_URL, self.request_data(self.other_caregiver))
        self.assertEqual(response.status_code, 302)

    def test_other_times_other_pets_and_old_bookings_are_fine(self):
        self.book(self.caregiver, Booking.Status.ACCEPTED, pets=[self.coco])
        self.book(
            self.caregiver,
            Booking.Status.ACCEPTED,
            start=self.start - timedelta(hours=2),
            end=self.start,
        )
        for status in (Booking.Status.CANCELLED, Booking.Status.DECLINED):
            self.book(self.caregiver, status)
        response = self.client.post(CREATE_URL, self.request_data(self.other_caregiver))
        self.assertEqual(response.status_code, 302)


class AcceptTests(PetClashData):
    def accept(self, user, booking):
        self.client.force_login(user)
        return self.client.post(
            reverse("bookings:booking_respond", args=[booking.pk]),
            {"action": "accept"},
            follow=True,
        )

    def test_second_caregiver_cant_accept(self):
        first = self.book(self.caregiver, Booking.Status.PENDING)
        second = self.book(self.other_caregiver, Booking.Status.PENDING)
        self.accept(self.chloe, first)
        response = self.accept(self.dan, second)
        self.assertContains(
            response,
            "Biscuit already has care booked then with Chloe Shih. "
            "This request can&#x27;t be accepted, so you can decline it.",
        )
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.status, Booking.Status.ACCEPTED)
        self.assertEqual(second.status, Booking.Status.PENDING)

    def test_accepting_without_a_clash_still_works(self):
        booking = self.book(self.other_caregiver, Booking.Status.PENDING)
        self.accept(self.dan, booking)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.ACCEPTED)
