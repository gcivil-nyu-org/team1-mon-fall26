"""Care posts from deleted (#48) or restricted (#92) owners don't show on
Find Pets, and caregivers can't show interest in them or message the owner.
Deleting an account also closes its open care posts."""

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
BROWSE_URL = reverse("opportunities:browse")


class HiddenOwnerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("kat", password="pw-12345!")
        cls.caregiver_user = User.objects.create_user("chloe", password="pw-12345!")
        CaregiverProfile.objects.create(user=cls.caregiver_user, name="Chloe Shih")
        start = timezone.now() + timedelta(days=5)
        cls.opportunity = CareOpportunity.objects.create(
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

    def setUp(self):
        self.client.force_login(self.caregiver_user)

    def posts(self):
        return self.client.get(BROWSE_URL).context["posts"]

    def interest(self):
        return self.client.post(
            reverse("opportunities:interest", args=[self.opportunity.pk])
        )

    def message_owner(self):
        return self.client.get(
            reverse("opportunities:message_owner", args=[self.opportunity.pk])
        )

    def test_deleting_an_account_closes_its_open_posts(self):
        delete_account(self.owner)
        self.opportunity.refresh_from_db()
        self.assertEqual(self.opportunity.status, CareOpportunity.Status.CLOSED)
        self.assertEqual(self.posts(), [])

    def test_deleted_owners_posts_are_hidden_even_if_still_open(self):
        # Accounts deleted before this fix still have open posts.
        User.objects.filter(pk=self.owner.pk).update(is_active=False)
        self.assertEqual(self.posts(), [])
        self.assertEqual(self.interest().status_code, 404)
        self.assertEqual(self.message_owner().status_code, 404)

    def test_restricted_owners_posts_are_hidden_until_reinstated(self):
        restrict(self.owner, "Looking into a report")
        self.assertEqual(self.posts(), [])
        self.assertEqual(self.interest().status_code, 404)
        self.assertEqual(self.message_owner().status_code, 404)
        self.assertFalse(CareOpportunityInterest.objects.exists())

        # Restricting doesn't close the post, so it's back once reinstated.
        reinstate(self.owner)
        self.assertEqual(self.posts(), [self.opportunity])
        self.assertEqual(self.interest().status_code, 302)
        self.assertTrue(CareOpportunityInterest.objects.exists())
