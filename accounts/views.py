from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from .models import UserProfile


def get_role(user):
    try:
        return user.profile.role
    except:
        return "auditor"


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect("dashboard:home")
        else:
            messages.error(request, "Invalid username or password.")
    return render(request, "accounts/login.html")


def logout_view(request):
    logout(request)
    return redirect("accounts:login")


@login_required
def profile_view(request):
    return render(request, "accounts/profile.html")


@login_required
def user_list(request):
    role = get_role(request.user)
    if role not in ["admin", "partner"]:
        return redirect("dashboard:home")
    users = User.objects.all().order_by("first_name")
    return render(request, "accounts/user_list.html", {
        "users": users,
        "role": role,
    })


@login_required
def user_create(request):
    role = get_role(request.user)
    if role not in ["admin", "partner"]:
        return redirect("dashboard:home")
    if role == "admin":
        allowed_roles = UserProfile.ROLES
    else:
        allowed_roles = [
            ("advocate", "Advocate"),
            ("clerk", "Clerk"),
            ("secretary", "Secretary"),
        ]
    if request.method == "POST":
        username = request.POST.get("username")
        email = (request.POST.get("email") or "").strip()
        first_name = request.POST.get("first_name")
        last_name = request.POST.get("last_name")
        password = request.POST.get("password")
        selected_role = request.POST.get("role")
        allowed_role_keys = [r[0] for r in allowed_roles]
        if selected_role not in allowed_role_keys:
            messages.error(request, "Invalid role selected.")
        elif User.objects.filter(username=username).exists():
            messages.error(request, "Username already exists.")
        elif not _email_ok(email):
            messages.error(request, "A valid email address is required so the user can receive deadline reminders.")
        elif _user_limit_reached():
            messages.error(request, "The user limit for this plan has been reached. Please contact Sailcraft to add more users.")
        else:
            try:
                validate_password(password)
            except ValidationError as e:
                for err in e.messages:
                    messages.error(request, err)
            else:
                user = User.objects.create_user(
                    username=username, email=email,
                    first_name=first_name, last_name=last_name,
                    password=password
                )
                UserProfile.objects.create(user=user, role=selected_role)
                messages.success(request, f"User {first_name} {last_name} created successfully!")
                return redirect("accounts:user_list")
    return render(request, "accounts/user_create.html", {
        "roles": allowed_roles,
        "role": role
    })

@login_required
def user_edit(request, pk):
    role = get_role(request.user)
    if role != "admin":
        return redirect("dashboard:home")
    user = get_object_or_404(User, pk=pk)
    if not hasattr(user, "profile"):
        UserProfile.objects.create(user=user, role="advocate")
    is_self_edit = (user.pk == request.user.pk)
    if request.method == "POST":
        new_password = request.POST.get("new_password", "").strip()
        confirm_password = request.POST.get("confirm_password", "").strip()
        current_password = request.POST.get("current_password", "").strip()
        if new_password:
            if new_password != confirm_password:
                messages.error(request, "New password and confirm password do not match.")
                return render(request, "accounts/user_edit.html", {
                    "u": user,
                    "roles": UserProfile.ROLES,
                    "is_self_edit": is_self_edit,
                })
            if is_self_edit:
                if not current_password or not request.user.check_password(current_password):
                    messages.error(request, "Current password is incorrect.")
                    return render(request, "accounts/user_edit.html", {
                        "u": user,
                        "roles": UserProfile.ROLES,
                        "is_self_edit": is_self_edit,
                    })
            try:
                validate_password(new_password, user=user)
            except ValidationError as e:
                for err in e.messages:
                    messages.error(request, err)
                return render(request, "accounts/user_edit.html", {
                    "u": user,
                    "roles": UserProfile.ROLES,
                    "is_self_edit": is_self_edit,
                })
            user.set_password(new_password)
        if not _email_ok(request.POST.get("email")):
            messages.error(request, "A valid email address is required.")
            return render(request, "accounts/user_edit.html", {
                "u": user,
                "roles": UserProfile.ROLES,
                "is_self_edit": is_self_edit,
            })
        user.first_name = request.POST.get("first_name")
        user.last_name = request.POST.get("last_name")
        user.email = (request.POST.get("email") or "").strip()
        user.save()
        user.profile.role = request.POST.get("role")
        user.profile.phone = request.POST.get("phone")
        user.profile.save()
        if new_password and is_self_edit:
            update_session_auth_hash(request, user)
        if new_password:
            messages.success(request, "User updated and password reset successfully.")
        else:
            messages.success(request, "User updated successfully.")
        return redirect("accounts:user_list")
    return render(request, "accounts/user_edit.html", {
        "u": user,
        "roles": UserProfile.ROLES,
        "is_self_edit": is_self_edit,
    })


@login_required
def user_delete(request, pk):
    role = get_role(request.user)
    if role != "admin":
        return redirect("dashboard:home")
    user = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        user.delete()
        messages.success(request, "User removed.")
        return redirect("accounts:user_list")
    return render(request, "accounts/user_confirm_delete.html", {"u": user})


def _email_ok(value):
    from django.core.validators import validate_email
    from django.core.exceptions import ValidationError as _EmailError
    try:
        validate_email((value or "").strip())
        return True
    except _EmailError:
        return False


def csrf_failure(request, reason=""):
    """Shown instead of the bare 403 page when a form's security token is stale."""
    import sys
    from django.contrib import messages
    from django.shortcuts import redirect
    from django.utils.http import url_has_allowed_host_and_scheme
    sys.stderr.write("CSRF failure: %s %s - %s\n" % (request.method, request.path, reason))
    sys.stderr.flush()
    if request.user.is_authenticated:
        try:
            messages.warning(request, "That page was out of date, so nothing was saved. Please try again.")
        except Exception:
            pass
        back = request.META.get("HTTP_REFERER", "")
        if back and url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
            return redirect(back)
        return redirect("/")
    return redirect("/accounts/login/")


def _user_limit_reached():
    from django.conf import settings
    limit = getattr(settings, "MAX_USERS", None)
    return bool(limit) and User.objects.count() >= limit
