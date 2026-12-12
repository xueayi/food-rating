from django.conf import settings
from django.utils.cache import patch_cache_control


class TunnelScheme:
    """Support an HTTPS-only edge whose last tunnel hop rewrites the scheme."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.TLS_PROXY_IPS:
            trusted = request.META.get("REMOTE_ADDR") in settings.TLS_PROXY_IPS
            public = settings.SECURE_SSL_HOST
            match = public and request.get_host().lower() in (public, public + ":443")
            request.META["HTTP_X_FORWARDED_PROTO"] = (
                "https" if trusted and match else "http"
            )
        return self.get_response(request)


class PrivatePages:
    """Keep signed-in pages and form tokens out of shared proxy caches."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not response.get("Content-Type", "").startswith("image/"):
            patch_cache_control(response, private=True, no_store=True)
        return response
