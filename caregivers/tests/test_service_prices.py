"""#303 No way to set a price on a caregiver service. Prices aren't shown to
pet owners yet, so the Services & prices links are hidden for now. The My
Services page still works, and prices set there are kept."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.models import AccountProfile

from .test_caregivers import CaregiverTestData


class ServicePricesHiddenTests(CaregiverTestData):
    def setUp(self):
        super().setUp()
        self.mine = self.make_caregiver(user=self.user)
        self.make_service(self.mine, price=Decimal("25.00"))
        self.services_url = reverse("services", args=[self.mine.pk])
        self.client.force_login(self.user)

    def test_own_profile_has_no_prices_link(self):
        response = self.client.get(reverse("caregiver", args=[self.mine.pk]))
        self.assertContains(response, "<h2>Services</h2>")
        self.assertNotContains(response, f'href="{self.services_url}"')
        self.assertNotContains(response, "Services &amp; prices")
        self.assertNotContains(response, "$25.00")

    def test_other_people_dont_see_prices(self):
        other = get_user_model().objects.create_user("kat", password="pw-12345!")
        self.client.force_login(other)
        response = self.client.get(reverse("caregiver", args=[self.mine.pk]))
        self.assertNotContains(response, self.services_url)
        self.assertNotContains(response, "$25.00")

    def test_edit_profile_doesnt_mention_prices(self):
        response = self.client.get(
            reverse("edit_caregiver_profile", args=[self.mine.pk])
        )
        self.assertContains(response, "Owners can only request these.")
        self.assertNotContains(response, "Set a price for each one on")
        self.assertNotContains(response, f'href="{self.services_url}"')

    def test_create_profile_doesnt_mention_prices(self):
        new = get_user_model().objects.create_user("new", password="pw-12345!")
        # Only caregiver accounts can open the create page (#359).
        AccountProfile.objects.create(user=new, role=AccountProfile.Role.CAREGIVER)
        self.client.force_login(new)
        response = self.client.get(reverse("create_caregiver_profile"))
        self.assertNotContains(response, "Set a price for each one on")


class SetPriceTests(CaregiverTestData):
    def setUp(self):
        super().setUp()
        self.mine = self.make_caregiver(user=self.user)
        # Picked on the profile form, so it has no price yet.
        self.service = self.make_service(self.mine, price=None)
        self.client.force_login(self.user)

    def test_service_without_a_price_says_so(self):
        response = self.client.get(reverse("services", args=[self.mine.pk]))
        self.assertContains(response, "Price not set")
        self.assertContains(
            response,
            reverse("edit_caregiver_service", args=[self.mine.pk, self.service.pk]),
        )

    def test_setting_a_price(self):
        url = reverse("edit_caregiver_service", args=[self.mine.pk, self.service.pk])
        page = self.client.get(url)
        self.assertContains(page, "Edit Dog walking")
        self.assertContains(page, 'name="price"')
        response = self.client.post(
            url, self.service_data(price="30.00", price_unit="walk"), follow=True
        )
        self.assertRedirects(response, reverse("services", args=[self.mine.pk]))
        self.assertContains(response, "$30.00 /")
        self.assertContains(response, "Per Walk")
        self.service.refresh_from_db()
        self.assertEqual(self.service.price, Decimal("30.00"))
        self.assertEqual(self.service.price_unit, "walk")

    def test_changing_a_price(self):
        self.service.price = Decimal("20.00")
        self.service.save()
        url = reverse("edit_caregiver_service", args=[self.mine.pk, self.service.pk])
        self.client.post(url, self.service_data(price="22.50"))
        self.service.refresh_from_db()
        self.assertEqual(self.service.price, Decimal("22.50"))
