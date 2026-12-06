"""#313 Draft services with no price are public: prices are optional, so an
active service without one is live (owners can find and request it). My
Services no longer calls it a Draft."""

from django.urls import reverse

from caregivers.search import listed_services

from .test_caregivers import CaregiverTestData


class NoPriceServiceTests(CaregiverTestData):
    def setUp(self):
        super().setUp()
        self.mine = self.make_caregiver(user=self.user)
        self.client.force_login(self.user)

    def services_page(self):
        return self.client.get(reverse("services", args=[self.mine.pk]))

    def test_active_service_without_a_price_is_not_a_draft(self):
        self.make_service(self.mine, price=None)
        response = self.services_page()
        self.assertNotContains(response, "Draft")
        self.assertContains(response, "service-status-active")
        self.assertContains(response, "Price not set")
        self.assertContains(
            response, "Owners can still request it. You agree on the price together."
        )

    def test_it_really_is_public(self):
        service = self.make_service(self.mine, price=None)
        self.assertIn(service, listed_services())

    def test_inactive_service_without_a_price(self):
        self.make_service(self.mine, price=None, is_active=False)
        response = self.services_page()
        self.assertContains(response, "service-status-inactive")
        self.assertNotContains(response, "Owners can still request it.")

    def test_priced_service_has_no_note(self):
        self.make_service(self.mine)
        response = self.services_page()
        self.assertContains(response, "$25.00 /")
        self.assertNotContains(response, "Price not set")
