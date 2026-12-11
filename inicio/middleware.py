from django.utils import translation


class AdminPortugueseMiddleware:
    """Use Brazilian Portuguese for the Django Admin only."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        if path == "/admin" or path.startswith("/admin/"):
            with translation.override("pt-br"):
                return self.get_response(request)
        return self.get_response(request)
