from django.http import HttpResponse


def media_auth(request):
    """Used by nginx: 200 if the person is logged in, 401 if not."""
    return HttpResponse(status=200 if request.user.is_authenticated else 401)
