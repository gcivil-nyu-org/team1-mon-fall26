"""O-05: a photo over 10 MB got nginx's plain 413 page and the form lost
everything typed. Photo inputs say their limit, and photo_limit.js on every
page refuses a bigger photo before the form is sent."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.forms import MAX_PHOTO_MB
from accounts.models import AccountProfile
from caregivers.forms import CaregiverProfileForm
from pets.forms import PetForm


class PhotoLimitTests(TestCase):
    def test_photo_inputs_carry_the_limit(self):
        for form, name in (
            (CaregiverProfileForm(), "profile_photo"),
            (PetForm(), "photo"),
        ):
            self.assertEqual(
                str(form.fields[name].widget.attrs["data-max-mb"]), str(MAX_PHOTO_MB)
            )

    def test_pages_load_the_check(self):
        user = get_user_model().objects.create_user("kat", password="pw-12345!")
        AccountProfile.objects.create(user=user)
        self.client.force_login(user)
        response = self.client.get(reverse("edit_profile"))
        self.assertContains(response, "js/photo_limit.js")
        self.assertContains(response, f'data-max-mb="{MAX_PHOTO_MB}"')
