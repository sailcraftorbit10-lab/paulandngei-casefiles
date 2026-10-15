from django.utils import timezone
from django.contrib.auth import logout
from django.shortcuts import redirect

SESSION_IDLE_TIMEOUT = 25 * 60  # 25 minutes

EXEMPT_PATHS = [
    '/notifications/api/recent/',
]


class SessionIdleTimeoutMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            is_polling = any(request.path.startswith(p) for p in EXEMPT_PATHS)

            last_activity = request.session.get('last_activity')
            now = timezone.now().timestamp()

            if last_activity is not None:
                elapsed = now - last_activity
                if elapsed > SESSION_IDLE_TIMEOUT:
                    logout(request)
                    return redirect('/accounts/login/?timeout=1')

            if not is_polling:
                request.session['last_activity'] = now

        return self.get_response(request)
