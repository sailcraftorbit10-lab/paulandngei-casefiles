import hashlib
import hmac
import json
import os
import re
import time
from datetime import datetime

from django.conf import settings
from django.http import HttpResponse, HttpResponseNotFound
from django.utils.html import escape
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt

STATES = ("active", "grace", "read_only", "suspended")
LABELS = {
    "active": "Active (normal use)",
    "grace": "Grace (warning banner, full access)",
    "read_only": "Read-only (view and print only)",
    "suspended": "Suspended (no access)",
}
DEFAULT_MESSAGES = {
    "grace": "Your subscription payment is due. Please arrange payment to avoid any interruption to your service.",
    "read_only": "Your subscription payment is overdue, so the system is now in view-only mode. Everyone can view and print, but changes cannot be saved until payment is received.",
    "suspended": "This service is temporarily paused. Your data is safe. Please contact your firm's administrator or Sailcraft Solutions.",
}
NEUTRAL_READ_ONLY = "The system is temporarily in view-only mode, so nothing was saved. Please contact your firm's administrator."
NOTICE_ROLES = ("admin", "partner")


def _file(name):
    return os.path.join(str(settings.BASE_DIR), name)


def load_state():
    """Read the billing state. Any problem means 'active', so a fault never locks anyone out."""
    try:
        with open(_file(".billing_state.json"), encoding="utf-8") as f:
            data = json.load(f)
        if data.get("status") in STATES:
            return data
    except Exception:
        pass
    return {"status": "active"}


def save_state(data):
    tmp = _file(".billing_state.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, _file(".billing_state.json"))


def _token():
    try:
        with open(_file(".billing_token"), encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""


def _log(old, new, note, request):
    try:
        ip = (request.META.get("HTTP_X_FORWARDED_FOR") or request.META.get("REMOTE_ADDR") or "").split(",")[0].strip()
        with open(_file(".billing_log.txt"), "a", encoding="utf-8") as f:
            f.write("%s | %s -> %s | %s | %s\n" % (datetime.now().isoformat(timespec="seconds"), old, new, note.replace("\n", " ")[:200], ip))
    except Exception:
        pass


def _page(title, body, status=200):
    html = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>%s</title><style>"
        "body{font-family:Arial,sans-serif;background:#F8F7F3;color:#2F3846;margin:0;padding:40px 16px}"
        ".box{max-width:560px;margin:0 auto;background:#fff;border:1px solid #E4E1DA;border-radius:12px;padding:28px}"
        "h1{font-size:1.3rem;margin:0 0 12px}p{line-height:1.6}"
        "label{display:block;font-size:.8rem;font-weight:bold;margin:14px 0 4px}"
        "input,select,textarea{width:100%%;padding:10px;border:1px solid #CFCBC2;border-radius:8px;font-size:.95rem;box-sizing:border-box}"
        "button{margin:18px 8px 0 0;padding:11px 18px;border:0;border-radius:8px;background:#44546A;color:#fff;font-size:.95rem;cursor:pointer}"
        "button.light{background:#E9E7E1;color:#2F3846}"
        ".err{color:#8A1C1C}.ok{color:#1E6B3A}.muted{color:#6B7280;font-size:.85rem}"
        ".state{background:#F3F1EB;border-radius:8px;padding:12px 14px;margin:12px 0}"
        "</style></head><body><div class='box'>%s</div></body></html>"
    ) % (escape(title), body)
    response = HttpResponse(html, status=status)
    response["Cache-Control"] = "no-store"
    return response


def _is_notice_user(user):
    """Only partners and admin (and superusers) are shown payment notices."""
    try:
        if getattr(user, "is_superuser", False):
            return True
        return user.profile.role in NOTICE_ROLES
    except Exception:
        return False


def _notice_html(request, state, status):
    message = state.get("message") or DEFAULT_MESSAGES[status]
    paid = state.get("paid_until")
    title = "Payment due" if status == "grace" else "View-only mode"
    chip = "Payment notice" if status == "grace" else "View-only mode"
    uid = str(request.user.pk)
    login = hashlib.sha256((request.session.session_key or "").encode()).hexdigest()[:12]
    paid_line = ("<p style='margin:0 0 14px;color:#6B7280;font-size:13px'>Paid until %s</p>" % escape(paid)) if paid else ""
    return (
        "<div id='bp-modal' style='display:none;position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(20,24,32,.55);"
        "z-index:99999;align-items:center;justify-content:center;font-family:Arial,sans-serif'>"
        "<div style='background:#fff;border-radius:14px;max-width:460px;width:90%%;padding:26px 28px;box-shadow:0 20px 50px rgba(0,0,0,.3)'>"
        "<h3 style='margin:0 0 10px;font-size:18px;color:#2B3340'>%s</h3>"
        "<p style='margin:0 0 12px;line-height:1.6;color:#374151;font-size:14px'>%s</p>%s"
        "<button id='bp-ok' type='button' style='background:#44546A;color:#fff;border:0;border-radius:8px;padding:10px 26px;"
        "font-size:14px;cursor:pointer'>OK</button></div></div>"
        "<div id='bp-chip' style='display:none;position:fixed;right:16px;bottom:16px;z-index:9998;background:#FFF3CD;color:#7A5200;"
        "border:1px solid #F0D98C;border-radius:99px;padding:6px 14px;font:12px Arial,sans-serif;cursor:pointer'>%s</div>"
        "<script>(function(){"
        "var u=%s,s=%s,l=%s;"
        "var store=null;"
        "try{localStorage.setItem('bp_t','1');localStorage.removeItem('bp_t');store=localStorage;}"
        "catch(e){try{sessionStorage.setItem('bp_t','1');sessionStorage.removeItem('bp_t');store=sessionStorage;}catch(e2){}}"
        "var modal=document.getElementById('bp-modal'),chip=document.getElementById('bp-chip'),ok=document.getElementById('bp-ok');"
        "chip.style.display='block';"
        "chip.onclick=function(){modal.style.display='flex';};"
        "var key='bp_notice_'+u,rec={};"
        "try{rec=JSON.parse(store.getItem(key)||'{}');}catch(e){rec={};}"
        "var now=Date.now(),today=new Date().toDateString(),show;"
        "if(s==='grace'){show=rec.s!=='grace'||rec.d!==today;}"
        "else{show=rec.s!=='read_only'||rec.l!==l||(now-(rec.t||0))>3600000;}"
        "ok.onclick=function(){modal.style.display='none';"
        "try{store.setItem(key,JSON.stringify({s:s,l:l,t:Date.now(),d:today}));}catch(e){}};"
        "if(store&&show){modal.style.display='flex';}"
        "})();</script>"
    ) % (escape(title), escape(message), paid_line, escape(chip), json.dumps(uid), json.dumps(status), json.dumps(login))


class BillingMiddleware:
    SAFE = ("GET", "HEAD", "OPTIONS")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            state = load_state()
            status = state.get("status", "active")
        except Exception:
            return self.get_response(request)
        path = request.path
        if status == "active" or path.startswith("/_billing"):
            return self.get_response(request)
        if path == "/_auth":
            if status == "suspended":
                return HttpResponse(status=401)
            return self.get_response(request)
        if status == "suspended":
            message = state.get("message") or DEFAULT_MESSAGES["suspended"]
            return _page("Service paused", "<h1>Service paused</h1><p>%s</p>" % escape(message), status=503)
        if status == "read_only" and request.method not in self.SAFE:
            allowed = (
                path in ("/accounts/login/", "/accounts/logout/")
                or path.startswith("/notifications/")
                or "password" in path
                or "reset" in path
            )
            if not allowed:
                body = ("<h1>View-only mode</h1><p>%s</p>"
                        "<p><a href='javascript:history.back()'>Go back</a></p>") % escape(NEUTRAL_READ_ONLY)
                return _page("View-only mode", body, status=403)
        response = self.get_response(request)
        try:
            if (status in ("grace", "read_only") and request.method == "GET" and response.status_code == 200
                    and "text/html" in response.get("Content-Type", "") and not response.streaming
                    and request.user.is_authenticated and _is_notice_user(request.user)):
                charset = response.charset or "utf-8"
                html = response.content.decode(charset)
                position = html.rfind("</body>")
                if position != -1:
                    html = html[:position] + _notice_html(request, state, status) + html[position:]
                    response.content = html.encode(charset)
                    if response.has_header("Content-Length"):
                        response["Content-Length"] = str(len(response.content))
        except Exception:
            pass
        return response


@csrf_exempt
@never_cache
def billing_control(request):
    token = _token()
    if not token:
        return HttpResponseNotFound("Not found")
    error = ok = ""
    state = None
    if request.method == "POST":
        given = request.POST.get("token", "")
        if not hmac.compare_digest(given.encode(), token.encode()):
            time.sleep(1)
            error = "That token is not correct."
        else:
            state = load_state()
            if request.POST.get("action") == "apply":
                new_status = request.POST.get("status", "")
                if new_status not in STATES:
                    error = "Please choose a status."
                else:
                    old = state.get("status", "active")
                    state = {
                        "status": new_status,
                        "message": request.POST.get("message", "").strip()[:500],
                        "paid_until": request.POST.get("paid_until", "").strip()[:10],
                        "updated": datetime.now().isoformat(timespec="seconds"),
                    }
                    save_state(state)
                    _log(old, new_status, request.POST.get("note", ""), request)
                    ok = "Saved. The new status is live now."
    body = "<h1>Subscription control</h1>"
    if error:
        body += "<p class='err'>%s</p>" % escape(error)
    if ok:
        body += "<p class='ok'>%s</p>" % escape(ok)
    if state is not None:
        body += ("<div class='state'><b>Current status:</b> %s<br><b>Message:</b> %s<br><b>Paid until:</b> %s<br>"
                 "<span class='muted'>Last changed: %s</span></div>") % (
            escape(LABELS.get(state.get("status", "active"), "")),
            escape(state.get("message") or "(standard message)"),
            escape(state.get("paid_until") or "-"),
            escape(state.get("updated") or "-"))
    options = "".join("<option value='%s'%s>%s</option>" % (
        s, " selected" if state is not None and state.get("status") == s else "", escape(LABELS[s])) for s in STATES)
    body += (
        "<form method='post'>"
        "<label>Access token</label><input type='password' name='token' autocomplete='off' required>"
        "<label>New status</label><select name='status'>%s</select>"
        "<label>Message shown to the firm (optional, leave empty for the standard message)</label>"
        "<textarea name='message' rows='3'></textarea>"
        "<label>Paid until (optional, shown in the warning banner)</label><input type='date' name='paid_until'>"
        "<label>Note for the log (optional)</label><input type='text' name='note' maxlength='200'>"
        "<button type='submit' name='action' value='apply'>Apply</button>"
        "<button type='submit' name='action' value='view' class='light'>Just show the current status</button>"
        "</form>"
    ) % options
    return _page("Subscription control", body)


# ---- machine interface, used by the control site (never by people) ----
from django.http import JsonResponse


def _allowed_ips():
    try:
        with open(_file(".billing_api_allow"), encoding="utf-8") as f:
            return [l.strip() for l in f if l.strip() and not l.startswith("#")]
    except Exception:
        return []


@csrf_exempt
@never_cache
def billing_api(request):
    token = _token()
    if not token:
        return JsonResponse({"error": "not found"}, status=404)
    allowed = _allowed_ips()
    ip = request.META.get("HTTP_X_REAL_IP", "")
    if not allowed or ip not in allowed:
        return JsonResponse({"error": "forbidden"}, status=403)
    given = request.META.get("HTTP_X_BILLING_TOKEN", "")
    if not hmac.compare_digest(given.encode(), token.encode()):
        time.sleep(1)
        return JsonResponse({"error": "forbidden"}, status=403)
    state = load_state()
    if request.method == "GET":
        return JsonResponse(state)
    if request.method != "POST":
        return JsonResponse({"error": "method not allowed"}, status=405)
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except ValueError:
        return JsonResponse({"error": "bad json"}, status=400)
    status = data.get("status")
    if status not in STATES:
        return JsonResponse({"error": "bad status"}, status=400)
    paid = str(data.get("paid_until") or "")[:10]
    if paid and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", paid):
        return JsonResponse({"error": "bad date"}, status=400)
    old = state.get("status", "active")
    new = {
        "status": status,
        "message": str(data.get("message") or "").strip()[:500],
        "paid_until": paid,
        "updated": datetime.now().isoformat(timespec="seconds"),
    }
    save_state(new)
    actor = str(data.get("actor") or "control")[:40]
    _log(old, status, "by %s via the control site: %s" % (actor, str(data.get("note") or "")), request)
    return JsonResponse(new)
