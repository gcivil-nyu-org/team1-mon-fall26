"""C-04: editing a caregiver profile split the name at the first space, so
"[QA] Cara" + "Giver" came back as "[QA]" + "Cara Giver"."""

from ..forms import CaregiverProfileForm, split_name
from .test_caregivers import CaregiverTestData


class NameSplitTests(CaregiverTestData):
    def test_account_names_are_used(self):
        self.user.first_name, self.user.last_name = "[QA] Cara", "Giver"
        self.user.save()
        caregiver = self.make_caregiver(user=self.user, name="[QA] Cara Giver")
        form = CaregiverProfileForm(instance=caregiver)
        self.assertEqual(form.initial["first_name"], "[QA] Cara")
        self.assertEqual(form.initial["last_name"], "Giver")

    def test_last_name_with_a_space_from_the_account(self):
        self.user.first_name, self.user.last_name = "Ana", "de la Cruz"
        self.user.save()
        caregiver = self.make_caregiver(user=self.user, name="Ana de la Cruz")
        self.assertEqual(split_name(caregiver), ("Ana", "de la Cruz"))

    def test_account_names_that_dont_match_are_ignored(self):
        self.user.first_name, self.user.last_name = "Old", "Name"
        self.user.save()
        caregiver = self.make_caregiver(user=self.user, name="Chloe Shih")
        self.assertEqual(split_name(caregiver), ("Chloe", "Shih"))

    def test_saving_twice_keeps_the_name(self):
        self.user.first_name, self.user.last_name = "[QA] Cara", "Giver"
        self.user.save()
        caregiver = self.make_caregiver(user=self.user, name="[QA] Cara Giver")
        form = CaregiverProfileForm(instance=caregiver)
        first, last = form.initial["first_name"], form.initial["last_name"]
        self.assertEqual(f"{first} {last}", caregiver.name)
