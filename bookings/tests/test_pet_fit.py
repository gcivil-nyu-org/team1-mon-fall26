"""X-09: Dog walking could be requested for a rabbit, and a caregiver could
be asked to look after a kind of pet they don't take care of."""

from pets.models import Pet, PetType

from ..forms import BookingRequestForm, join_names
from .test_bookings import BookingTestData


class PetFitTests(BookingTestData):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        rabbit = PetType.objects.get_or_create(name="Rabbit")[0]
        cls.clover = Pet.objects.create(owner=cls.owner, name="Clover", pet_type=rabbit)

    def form(self, **overrides):
        return BookingRequestForm(data=self.form_data(**overrides), owner=self.owner)

    def test_dog_walking_only_for_dogs(self):
        form = self.form(pets=[self.clover.pk])
        self.assertFalse(form.is_valid())
        self.assertIn("only for dogs", form.errors["service_type"][0])
        self.assertIn("Clover", form.errors["service_type"][0])

    def test_dog_walking_for_a_dog_is_fine(self):
        self.assertTrue(self.form().is_valid())

    def test_pet_sitting_for_a_rabbit_is_fine(self):
        self.assertTrue(
            self.form(pets=[self.clover.pk], service_type=self.sitting.pk).is_valid()
        )

    def test_pet_type_the_caregiver_doesnt_take(self):
        self.caregiver.supported_pet_types.set([self.pet.pet_type])
        form = self.form(pets=[self.clover.pk], service_type=self.sitting.pk)
        self.assertFalse(form.is_valid())
        self.assertIn("this kind of pet: Clover (Rabbit)", form.errors["pets"][0])

    def test_pet_type_the_caregiver_takes_is_fine(self):
        self.caregiver.supported_pet_types.set([self.clover.pet_type])
        form = self.form(pets=[self.clover.pk], service_type=self.sitting.pk)
        self.assertTrue(form.is_valid(), form.errors)

    def test_names(self):
        self.assertEqual(join_names(["A"]), "A")
        self.assertEqual(join_names(["A", "B", "C"]), "A, B and C")
