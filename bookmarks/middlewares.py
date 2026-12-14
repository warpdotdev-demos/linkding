import logging
import re
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth.middleware import RemoteUserMiddleware
from django.http import HttpResponse
from django.utils.cache import patch_vary_headers

from bookmarks.models import GlobalSettings, UserProfile

logger = logging.getLogger(__name__)

_ORIGIN_PATTERN = re.compile(
    r"[a-z][a-z0-9+.-]*://(?:\[[a-z0-9._~!$&'()+;=:-]+\]|"
    r"(?:[a-z0-9._~!$&'()+;=-]|%[a-f0-9]{2})+)(?::[0-9]+)?/?",
    re.ASCII | re.IGNORECASE,
)


def _parse_cors_origins(raw_origins):
    origins = set()
    for position, entry in enumerate(raw_origins.split(","), start=1):
        origin = entry.strip()
        if not origin:
            continue
        try:
            if _ORIGIN_PATTERN.fullmatch(origin):
                # Accessing port checks its range; splitting checks bracketed hosts.
                _ = urlsplit(origin).port
                origins.add(origin.removesuffix("/"))
                continue
        except ValueError:
            pass
        logger.warning(
            "Ignoring invalid origin at position %d in LD_CORS_ALLOWED_ORIGINS",
            position,
        )
    return origins


class ApiCorsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.allowed_origins = _parse_cors_origins(settings.LD_CORS_ALLOWED_ORIGINS)
        self.api_prefix = f"/{settings.LD_CONTEXT_PATH}api/"

    def __call__(self, request):
        if not self.allowed_origins or not request.path_info.startswith(
            self.api_prefix
        ):
            return self.get_response(request)

        origin = request.headers.get("Origin")
        preflight = (
            request.method == "OPTIONS"
            and origin
            and request.headers.get("Access-Control-Request-Method")
        )
        response = HttpResponse(status=204) if preflight else self.get_response(request)
        patch_vary_headers(response, ("Origin",))

        if origin in self.allowed_origins:
            response["Access-Control-Allow-Origin"] = origin
            if preflight:
                response["Access-Control-Allow-Methods"] = (
                    "GET, HEAD, OPTIONS, POST, PUT, PATCH, DELETE"
                )
                response["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
        return response


class CustomRemoteUserMiddleware(RemoteUserMiddleware):
    header = settings.LD_AUTH_PROXY_USERNAME_HEADER


default_global_settings = GlobalSettings()

standard_profile = UserProfile()
standard_profile.enable_favicons = True


class LinkdingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # add global settings to request
        try:
            global_settings = GlobalSettings.get()
        except Exception:
            global_settings = default_global_settings
        request.global_settings = global_settings

        # add user profile to request
        if request.user.is_authenticated:
            request.user_profile = request.user.profile
        else:
            # check if a custom profile for guests exists, otherwise use standard profile
            if global_settings.guest_profile_user:
                request.user_profile = global_settings.guest_profile_user.profile
            else:
                request.user_profile = standard_profile

        response = self.get_response(request)

        return response
