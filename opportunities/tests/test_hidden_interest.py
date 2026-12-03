"""Owners don't see deleted (#48) or restricted (#92) caregivers as
interested in their care posts. Deleting an account also withdraws its
interest."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.deletion import delete_account
from accounts.restriction import reinstate, restrict
from caregivers.models import CaregiverProfile, ServiceType
from opportunities.models import CareOpportunity, CareOpportunityInterest
from pets.models import Pet, PetType

User = get_user_model()


class HiddenInterestTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("kat", password="pw-12345!")
        start = timezone.now() + timedelta(days=5)
        cls.post = CareOpportunity.objects.create(
            owner=cls.owner,
            pet=Pet.objects.create(
                owner=cls.owner,
                name="Pepper",
                pet_type=PetType.objects.get_or_create(name="Rabbit")[0],
            ),
            service_type=ServiceType.objects.get_or_create(name="Feeding")[0],
            start_time=start,
            end_time=start + timedelta(hours=2),
            location="Park Slope",
        )
        cls.chloe, cls.dan = (
            CaregiverProfile.objects.create(
                user=User.objects.create_user(username, password="pw-12345!"),
                name=name,
            )
            for username, name in (("chloe", "Chloe Shih"), ("dan", "Dan Kim"))
        )
        for caregiver in (cls.chloe, cls.dan):
            CareOpportunityInterest.objects.create(
                opportunity=cls.post, caregiver=caregiver
            )

    def setUp(self):
        self.client.force_login(self.owner)

    def interested(self):
        response = self.client.get(reverse("opportunities:list"))
        post = response.context["open_posts"][0]
        caregivers = [i.caregiver for i in response.context["interested_caregivers"]]
        return post.interest_count, caregivers

    def test_everyone_interested_shows(self):
        self.assertEqual(self.interested(), (2, [self.chloe, self.dan]))

    def test_deleting_a_caregiver_withdraws_their_interest(self):
        delete_account(self.dan.user)
        self.assertFalse(
            CareOpportunityInterest.objects.get(caregiver=self.dan).is_active
        )
        self.assertEqual(self.interested(), (1, [self.chloe]))

    def test_deleted_caregivers_dont_show_even_if_still_active(self):
        # Accounts deleted before this fix still have active interest.
        User.objects.filter(pk=self.dan.user_id).update(is_active=False)
        self.assertEqual(self.interested(), (1, [self.chloe]))

    def test_restricted_caregivers_dont_show_until_reinstated(self):
        restrict(self.dan.user, "Looking into a report")
        self.assertEqual(self.interested(), (1, [self.chloe]))
        reinstate(self.dan.user)
        self.assertEqual(self.interested(), (2, [self.chloe, self.dan]))
