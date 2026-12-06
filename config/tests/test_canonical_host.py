"""Visitors who open the Elastic Beanstalk address are sent to the CloudFront
address, which serves the site over HTTPS."""

from django.test import TestCase, override_settings

CLOUDFRONT = "d123abc.cloudfront.net"
EB = "pawpal-env.eba-x2trrt2m.us-east-2.elasticbeanstalk.com"


@override_settings(
    CANONICAL_HOST=CLOUDFRONT, HTTPS=True, ALLOWED_HOSTS=[EB, CLOUDFRONT, "testserver"]
)
class CanonicalHostTests(TestCase):
    def test_other_address_redirects_with_the_path(self):
        response = self.client.get("/accounts/login/?next=/pets/", HTTP_HOST=EB)
        self.assertEqual(response.status_code, 301)
        self.assertEqual(
            response["Location"],
            f"https://{CLOUDFRONT}/accounts/login/?next=/pets/",
        )

    def test_the_canonical_address_is_served(self):
        response = self.client.get(
            "/accounts/login/",
            HTTP_HOST=CLOUDFRONT,
            HTTP_CLOUDFRONT_FORWARDED_PROTO="https",
            secure=True,
        )
        self.assertEqual(response.status_code, 200)

    def test_requests_from_the_server_itself_are_not_redirected(self):
        response = self.client.get("/accounts/login/", HTTP_HOST="localhost")
        self.assertNotEqual(response.status_code, 301)


class NoCanonicalHostTests(TestCase):
    def test_nothing_changes_without_it(self):
        response = self.client.get("/accounts/login/")
        self.assertEqual(response.status_code, 200)
