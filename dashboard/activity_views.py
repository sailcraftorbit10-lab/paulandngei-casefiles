from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from cases.models import CaseActivity, Case
from django.core.paginator import Paginator


def get_role(user):
    try:
        return user.profile.role
    except:
        return "auditor"


def get_activity_cases(request, action_type):
    role = get_role(request.user)
    activities = CaseActivity.objects.filter(
        next_action__icontains=action_type
    ).select_related("case", "case__client", "recorded_by").order_by("-activity_date")

    if role == "advocate":
        activities = activities.filter(case__advocate=request.user)

    return activities


@login_required
def submissions(request):
    activities = get_activity_cases(request, "Submissions")
    paginator = Paginator(activities, 10)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "activity/activity_list.html", {
        "activities": page,
        "title": "Submissions",
        "icon": "fas fa-file-alt",
        "action_type": "submissions",
    })


@login_required
def responses(request):
    activities = get_activity_cases(request, "Responses")
    paginator = Paginator(activities, 10)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "activity/activity_list.html", {
        "activities": page,
        "title": "Responses",
        "icon": "fas fa-reply",
        "action_type": "responses",
    })


@login_required
def client_meeting(request):
    activities = get_activity_cases(request, "Client Meeting")
    paginator = Paginator(activities, 10)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "activity/activity_list.html", {
        "activities": page,
        "title": "Client Meeting",
        "icon": "fas fa-handshake",
        "action_type": "client_meeting",
    })


@login_required
def consultation(request):
    activities = get_activity_cases(request, "Consultation Meeting")
    paginator = Paginator(activities, 10)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "activity/activity_list.html", {
        "activities": page,
        "title": "Consultation Meeting",
        "icon": "fas fa-comments",
        "action_type": "consultation",
    })
