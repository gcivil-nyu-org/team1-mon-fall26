"""Avatar initials follow a caregiver's name change (#321), found by another
team at the testing party."""

from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import AccountProfile
from caregivers.models import CaregiverProfile

from .profile_choices import required_choices
from .test_caregivers import WASHINGTON_SQUARE

User = get_user_model()


class ProfileNameTests(TestCase):
    def setUp(self):
        patcher = mock.patch("caregivers.forms.geocode", return_value=WASHINGTON_SQUARE)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.sitter = User.objects.create_user(
            "cg", password="pw-12345!", first_name="Chloe", last_name="Shih"
        )
        AccountProfile.objects.create(
            user=self.sitter, role=AccountProfile.Role.CAREGIVER
        )
        self.caregiver = CaregiverProfile.objects.create(
            user=self.sitter, name="Chloe Shih"
        )

    def test_name_change_updates_the_account(self):
        self.client.force_login(self.sitter)
        self.client.post(
            reverse("edit_caregiver_profile", args=[self.caregiver.pk]),
            {
                "first_name": "Jax",
                "last_name": "Tran",
                "years_of_experience": 2,
                "address": "70 Washington Square South",
                "service_radius_miles": 3,
                **required_choices(),
            },
        )
        self.sitter.refresh_from_db()
        self.assertEqual(
            (self.sitter.first_name, self.sitter.last_name), ("Jax", "Tran")
        )
        response = self.client.get(reverse("forum:list"))
        self.assertContains(response, ">JT</span>")
