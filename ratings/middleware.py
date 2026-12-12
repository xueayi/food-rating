from django.utils.cache import patch_cache_control


class PrivatePages:
    """Keep signed-in pages and form tokens out of shared proxy caches."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not response.get("Content-Type", "").startswith("image/"):
            patch_cache_control(response, private=True, no_store=True)
        return response
