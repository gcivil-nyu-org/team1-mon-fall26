"""Send visitors to the site's own address (settings.CANONICAL_HOST).

The live site is served over HTTPS by CloudFront (https://<id>.cloudfront.net),
which passes requests on to Elastic Beanstalk over plain HTTP. Someone who
opens the Elastic Beanstalk address directly is redirected to the CloudFront
address, keeping the path and query, so they don't stay on HTTP.
"""

from django.conf import settings
from django.http import HttpResponsePermanentRedirect

# Requests from the server itself (health checks, curl on the instance).
LOCAL_HOSTS = {"127.0.0.1", "localhost"}


class CanonicalHostMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        canonical = getattr(settings, "CANONICAL_HOST", "")
        host = request.get_host().split(":")[0].lower()
        if canonical and host != canonical.lower() and host not in LOCAL_HOSTS:
            scheme = "https" if settings.HTTPS else "http"
            return HttpResponsePermanentRedirect(
                f"{scheme}://{canonical}{request.get_full_path()}"
            )
        return self.get_response(request)
