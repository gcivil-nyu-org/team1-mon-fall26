"""C-03: a caregiver photo over 5 MB was saved although the page says up to
5 MB. C-15: the photo couldn't be removed, and replaced photos stayed public."""

import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from ..forms import CaregiverProfileForm
from .profile_choices import required_choices
from .test_caregivers import CaregiverTestData

MEDIA = tempfile.mkdtemp()


def photo(name="photo.png", padding=0):
    buffer = io.BytesIO()
    Image.new("RGB", (10, 10), "orange").save(buffer, "PNG")
    data = buffer.getvalue() + b"\0" * padding
    return SimpleUploadedFile(name, data, content_type="image/png")


@override_settings(MEDIA_ROOT=MEDIA)
class CaregiverPhotoTests(CaregiverTestData):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        super().setUp()
        self.caregiver = self.make_caregiver(
            user=self.user, address="70 Washington Square South", latitude=40.729
        )

    def form(self, files=None, **data):
        values = {
            "first_name": "Chloe",
            "last_name": "Shih",
            "address": self.caregiver.address,
            "service_radius_miles": 3,
            "years_of_experience": 0,
            **required_choices(),
            **data,
        }
        return CaregiverProfileForm(
            data=values, files=files or {}, instance=self.caregiver
        )

    def save(self, files=None, **data):
        form = self.form(files, **data)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.caregiver.refresh_from_db()

    def test_photo_over_5_mb_is_refused(self):
        form = self.form({"profile_photo": photo(padding=6 * 1024 * 1024)})
        self.assertFalse(form.is_valid())
        self.assertIn("smaller than 5 MB", form.errors["profile_photo"][0])

    def test_replaced_photo_file_is_deleted(self):
        self.save({"profile_photo": photo("first.png")})
        storage = self.caregiver.profile_photo.storage
        first = self.caregiver.profile_photo.name
        self.save({"profile_photo": photo("second.png")})
        self.assertFalse(storage.exists(first))
        self.assertTrue(storage.exists(self.caregiver.profile_photo.name))

    def test_photo_can_be_removed(self):
        self.save({"profile_photo": photo()})
        storage = self.caregiver.profile_photo.storage
        name = self.caregiver.profile_photo.name
        self.save(remove_photo="on")
        self.assertFalse(self.caregiver.profile_photo)
        self.assertFalse(storage.exists(name))

    def test_edit_page_offers_remove_once_there_is_a_photo(self):
        self.client.force_login(self.user)
        url = f"/caregivers/{self.caregiver.pk}/edit/"
        self.assertNotContains(self.client.get(url), "Remove current photo")
        self.save({"profile_photo": photo()})
        self.assertContains(self.client.get(url), "Remove current photo")
