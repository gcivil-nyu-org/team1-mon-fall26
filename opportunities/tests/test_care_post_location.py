"""C-08: a care post showed the owner's street address to every caregiver.
O-08: any text was accepted as a care post's location."""

from decimal import Decimal
from importlib import import_module
from unittest import mock

from django.apps import apps
from django.urls import reverse

from accounts.models import AccountProfile
from caregivers.geocoding import GeocodingUnavailable, Location
from opportunities.forms import CareOpportunityForm
from opportunities.models import CareOpportunity

from .tests import CareOpportunityTests

WASHINGTON_SQUARE = Location(
    latitude=Decimal("40.729"),
    longitude=Decimal("-73.997"),
    neighborhood="Greenwich Village",
    borough="Manhattan",
    label="70 WASHINGTON SQUARE SOUTH, New York, NY, USA",
)


class CarePostLocationTests(CareOpportunityTests):
    def location(self, text):
        form = CareOpportunityForm(data=self.form_data(location=text), owner=self.owner)
        form.is_valid()
        return form.cleaned_data.get("location"), form.errors.get("location")

    @mock.patch("opportunities.forms.geocode", return_value=WASHINGTON_SQUARE)
    def test_street_address_is_kept_as_its_neighborhood(self, geocode):
        location, errors = self.location("70 Washington Sq S")
        self.assertEqual(location, "Greenwich Village, Manhattan")
        self.assertIsNone(errors)

    def test_neighborhood_zip_code_and_borough(self):
        self.assertEqual(self.location("park slope")[0], "Park Slope, Brooklyn")
        self.assertEqual(self.location("11215")[0], "11215")
        self.assertEqual(self.location("queens")[0], "Queens")

    def test_the_bronx_and_the_state_are_understood(self):
        self.assertEqual(self.location("the Bronx")[0], "Bronx")
        self.assertEqual(self.location("Brooklyn, NY")[0], "Brooklyn")
        self.assertEqual(self.location("Staten Island, New York")[0], "Staten Island")
        self.assertEqual(
            self.location("Park Slope, Brooklyn, NY")[0], "Park Slope, Brooklyn"
        )

    def test_old_post_saved_as_the_whole_city_can_still_be_edited(self):
        self.opportunity.location = "New York City"
        form = CareOpportunityForm(
            data=self.form_data(location="New York City"),
            instance=self.opportunity,
            owner=self.owner,
        )
        self.assertTrue(form.is_valid(), form.errors)
        # A new post can't pick the whole city.
        self.assertIsNotNone(self.location("New York City")[1])

    @mock.patch("opportunities.forms.geocode")
    def test_made_up_text_is_refused_without_a_lookup(self, geocode):
        location, errors = self.location("asdfgh qwerty")
        self.assertIsNone(location)
        self.assertIn("couldn't find this place", errors[0])
        geocode.assert_not_called()

    @mock.patch("opportunities.forms.geocode", return_value=None)
    def test_address_outside_nyc_is_refused(self, geocode):
        self.assertIsNotNone(self.location("1 Hudson Pl, Hoboken")[1])

    @mock.patch("opportunities.forms.geocode", side_effect=GeocodingUnavailable)
    def test_address_is_not_saved_when_lookup_is_down(self, geocode):
        location, errors = self.location("70 Washington Sq S")
        self.assertIsNone(location)
        self.assertIn("Enter a neighborhood or ZIP code", errors[0])

    @mock.patch("opportunities.forms.geocode", return_value=WASHINGTON_SQUARE)
    def test_caregivers_never_see_the_street(self, geocode):
        self.client.force_login(self.owner)
        self.client.post(
            reverse("opportunities:create"),
            self.form_data(location="70 Washington Sq S"),
        )
        post = CareOpportunity.objects.exclude(pk=self.opportunity.pk).get()
        self.assertEqual(post.location, "Greenwich Village, Manhattan")


class HideStreetAddressesMigrationTests(CareOpportunityTests):
    def test_street_addresses_become_the_owners_neighborhood(self):
        AccountProfile.objects.update_or_create(
            user=self.owner, defaults={"neighborhood": "Park Slope, Brooklyn"}
        )
        CareOpportunity.objects.filter(pk=self.opportunity.pk).update(
            location="70 Washington Sq S, New York"
        )
        kept = CareOpportunity.objects.create(
            owner=self.owner,
            pet=self.pet,
            service_type=self.service,
            start_time=self.start,
            end_time=self.end,
            location="11215",
        )
        migration = import_module("opportunities.migrations.0003_hide_street_addresses")
        migration.hide_street_addresses(apps, None)
        self.opportunity.refresh_from_db()
        kept.refresh_from_db()
        self.assertEqual(self.opportunity.location, "Park Slope, Brooklyn")
        self.assertEqual(kept.location, "11215")

    def test_without_an_owner_neighborhood_the_borough_is_used(self):
        AccountProfile.objects.filter(user=self.owner).update(neighborhood="")
        migration = import_module("opportunities.migrations.0003_hide_street_addresses")
        for address, expected in (
            ("215 6th Ave, Brooklyn, NY", "Brooklyn"),
            ("10 E 2nd St, the Bronx", "Bronx"),
            ("70 Washington Sq S, New York", "New York City"),
        ):
            CareOpportunity.objects.filter(pk=self.opportunity.pk).update(
                location=address
            )
            migration.hide_street_addresses(apps, None)
            self.opportunity.refresh_from_db()
            self.assertEqual(self.opportunity.location, expected)
