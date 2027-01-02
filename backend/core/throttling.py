from django.contrib import admin
from django.http import HttpResponse
from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle


class AdminLoginThrottle(SimpleRateThrottle):
    """Limit prób logowania do panelu admina na adres IP (widok Django, więc poza DRF)."""

    scope = "admin_login"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


def admin_login(request):
    if request.method == "POST":
        throttle = AdminLoginThrottle()
        if not throttle.allow_request(request, None):
            response = HttpResponse(
                "Zbyt wiele prób logowania. Spróbuj ponownie za chwilę.",
                status=429, content_type="text/plain; charset=utf-8",
            )
            response["Retry-After"] = str(int(throttle.wait() or 60) + 1)
            return response
    return admin.site.login(request)


# Kosztowne akcje: osobne limity na konto, stosowane obok ogólnego UserRateThrottle
class PdfThrottle(UserRateThrottle):
    scope = "pdf"


class GusThrottle(UserRateThrottle):
    scope = "gus"


class KsefThrottle(UserRateThrottle):
    scope = "ksef"
