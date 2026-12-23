"""What a page that is not there, and a page that failed, answer with.

A person gets the site's own page (`templates/404.html`, `templates/500.html`). An
address under /api/ is read by a program, so it keeps the short answer Django gives
when there is no template."""

from django.http import HttpResponseNotFound, HttpResponseServerError
from django.views import defaults


def is_api(request):
    return request.path_info.startswith("/api/")


def not_found(request, exception):
    if is_api(request):
        return HttpResponseNotFound(defaults.ERROR_PAGE_TEMPLATE % {
            "title": "Not Found", "details": "The requested resource was not found on this server."})
    return defaults.page_not_found(request, exception)


def server_error(request):
    if is_api(request):
        return HttpResponseServerError(defaults.ERROR_PAGE_TEMPLATE % {
            "title": "Server Error (500)", "details": ""})
    return defaults.server_error(request)
