"""C-09 / O-01: an address with a borough was placed in another borough.
GeoSearch answered "215 6th Ave, Brooklyn" with 215 6 Avenue in SoHo."""

from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.test import SimpleTestCase

from ..geocoding import geocode, typed_borough
from .test_geocoding import feature, geosearch_response


def hit(label, neighbourhood, borough):
    return feature(-73.98, 40.67, neighbourhood, borough, label)


SOHO = hit("215 6 AVENUE, New York, NY, USA", "SoHo", "Manhattan")
WILLIAMSBURG = hit("215 NORTH 6 STREET, Brooklyn, NY, USA", "Williamsburg", "Brooklyn")
PARK_SLOPE = hit("217 6 AVENUE, Brooklyn, NY, USA", "Park Slope", "Brooklyn")


class TypedBoroughTests(SimpleTestCase):
    def test_borough_after_the_street(self):
        self.assertEqual(typed_borough("215 6th Ave, Brooklyn"), "Brooklyn")
        self.assertEqual(typed_borough("250 6 Avenue Brooklyn"), "Brooklyn")
        self.assertEqual(typed_borough("1 Main St, Staten Island, NY"), "Staten Island")
        self.assertEqual(typed_borough("10 E 2nd St, The Bronx NY 10451"), "Bronx")

    def test_no_borough(self):
        self.assertEqual(typed_borough("70 Washington Square South"), "")
        self.assertEqual(typed_borough("100 Queens Blvd"), "")
        self.assertEqual(typed_borough("Queens"), "")


@mock.patch("caregivers.geocoding.urlopen")
class GeocodeBoroughTests(SimpleTestCase):
    def test_match_in_another_borough_is_skipped(self, urlopen):
        urlopen.return_value = geosearch_response([SOHO, PARK_SLOPE])
        location = geocode("217 6th Ave, Brooklyn")
        self.assertEqual(location.neighborhood, "Park Slope")
        query = parse_qs(urlparse(urlopen.call_args.args[0].full_url).query)
        self.assertEqual(query["size"], ["10"])

    def test_same_number_on_another_street_is_not_found(self, urlopen):
        urlopen.return_value = geosearch_response([SOHO, WILLIAMSBURG])
        self.assertIsNone(geocode("215 6th Ave, Brooklyn"))

    def test_place_name_in_a_borough(self, urlopen):
        zoo = hit("QUEENS ZOO, Flushing Meadows, NY, USA", "Flushing Meadows", "Queens")
        urlopen.return_value = geosearch_response([SOHO, zoo])
        self.assertEqual(geocode("Zoo, Queens").neighborhood, "Flushing Meadows")

    def test_without_a_borough_the_first_match_is_used(self, urlopen):
        urlopen.return_value = geosearch_response([SOHO])
        self.assertEqual(geocode("215 6th Ave").neighborhood, "SoHo")

    def test_wrong_house_number_is_skipped_for_the_right_one(self, urlopen):
        # Both on 6 Avenue in Brooklyn; only the second has the typed number.
        right = hit("215 6 AVENUE, Brooklyn, NY, USA", "Park Slope", "Brooklyn")
        urlopen.return_value = geosearch_response([PARK_SLOPE, right])
        location = geocode("215 6th Ave, Brooklyn")
        self.assertEqual(location.neighborhood, "Park Slope")
        self.assertEqual(location.borough, "Brooklyn")
