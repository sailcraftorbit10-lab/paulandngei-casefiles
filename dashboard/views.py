from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from cases.models import Case
from clients.models import Client
from documents.models import Document
from django.db.models import Sum, Q


def get_role(user):
    try:
        return user.profile.role
    except:
        return "auditor"


@login_required
def home(request):
    from cases.models import NonLitigation

    role = get_role(request.user)

    if role in ["admin", "partner", "secretary", "finance", "auditor"]:
        all_cases = Case.objects.filter(is_archived=False)
    elif role == "advocate":
        all_cases = Case.objects.filter(is_archived=False).filter(
            Q(advocate=request.user) | Q(collaborators__user=request.user)
        ).distinct()
    elif role == "clerk":
        doc_case_ids = Document.objects.filter(uploaded_by=request.user).values_list("case_id", flat=True)
        all_cases = Case.objects.filter(is_archived=False, id__in=doc_case_ids)
    else:
        all_cases = Case.objects.none()

    total_clients = Client.objects.count() if role in ["admin", "partner", "secretary"] else None
    open_cases = all_cases.filter(status="open").count()
    closed_cases = all_cases.filter(status="closed").count()
    execution_cases = all_cases.filter(status="execution").count()
    total_cases = all_cases.count()

    if role in ["admin", "partner", "secretary", "finance", "auditor"]:
        all_nonlit = NonLitigation.objects.all()
    elif role == "advocate":
        all_nonlit = NonLitigation.objects.filter(
            Q(staff_responsible=request.user) | Q(collaborators__user=request.user)
        ).distinct()
    else:
        all_nonlit = NonLitigation.objects.none()

    open_nonlit = all_nonlit.exclude(project_type="demand_letter").filter(status="open").count()
    closed_nonlit = all_nonlit.exclude(project_type="demand_letter").filter(status="closed").count()
    total_nonlit = all_nonlit.exclude(project_type="demand_letter").count()
    total_projects = total_cases + total_nonlit
    open_projects = open_cases + open_nonlit
    closed_projects = closed_cases + closed_nonlit

    execution_qs = all_cases.filter(status="execution")
    total_decretal = float(execution_qs.aggregate(Sum("decretal_sum"))["decretal_sum__sum"] or 0)
    total_paid = float(execution_qs.aggregate(Sum("paid_amount"))["paid_amount__sum"] or 0)
    total_uncollected = total_decretal - total_paid
    total_execution_costs = float(execution_qs.aggregate(Sum("execution_costs"))["execution_costs__sum"] or 0)

    status_items = [
        ("Open", open_cases, "#FFC000"),
        ("Closed", closed_cases, "#92D050"),
        ("Execution", execution_cases, "#1E40AF"),
    ]

    context = {
        "role": role,
        "total_cases": total_cases,
        "open_cases": open_cases,
        "closed_cases": closed_cases,
        "pending_cases": execution_cases,
        "total_clients": total_clients,
        "status_items": status_items,
        "total_projects": total_projects,
        "open_projects": open_projects,
        "closed_projects": closed_projects,
        "execution_projects": execution_cases,
        "total_decretal": total_decretal,
        "total_paid": total_paid,
        "total_uncollected": total_uncollected,
        "total_execution_costs": total_execution_costs,
        "civil_cases": all_cases.filter(category="civil").count(),
        "criminal_cases": all_cases.filter(category="criminal").count(),
        "succession_cases": all_cases.filter(category="succession").count(),
        "commercial_cases": all_cases.filter(category="commercial").count(),
        "land_cases": all_cases.filter(category="land").count(),
        "family_cases": all_cases.filter(category="family").count(),
        "employment_cases": all_cases.filter(category="employment").count(),
        "constitutional_cases": all_cases.filter(category="constitutional").count(),
        "recent_cases": all_cases.order_by("-created_at")[:5],
    }

    from datetime import date, timedelta
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    if today.weekday() >= 5:
        monday = monday + timedelta(days=7)
    friday = monday + timedelta(days=4)

    week_matters = []
    week_cases = all_cases.filter(
        upcoming_activity_date__range=[monday, friday],
        status__in=["open", "execution"]
    )
    for case in week_cases:
        week_matters.append({
            "label": case.case_number,
            "subtitle": case.title,
            "date": case.upcoming_activity_date,
            "url": f"/cases/{case.pk}/",
            "is_past": case.upcoming_activity_date < today,
        })

    week_nonlit = all_nonlit.filter(
        application_deadline__range=[monday, friday],
    )
    for item in week_nonlit:
        week_matters.append({
            "label": item.file_number or "Non-Litigation",
            "subtitle": item.project_title or item.task_brief[:30],
            "date": item.application_deadline,
            "url": f"/non-litigation/{item.pk}/",
            "is_past": item.application_deadline < today,
        })

    week_matters.sort(key=lambda m: (m["is_past"], m["date"]))

    context["week_matters"] = week_matters
    context["week_start"] = monday
    context["week_end"] = friday

    return render(request, "dashboard/home.html", context)


@login_required
def calendar_view(request):
    from cases.models import CaseActivity, NonLitigation
    import json

    role = get_role(request.user)

    if role in ["admin", "partner", "secretary", "finance", "auditor"]:
        cases = Case.objects.filter(is_archived=False)
        nonlit = NonLitigation.objects.all()
        activities = CaseActivity.objects.all()
    elif role == "advocate":
        cases = Case.objects.filter(is_archived=False).filter(
            Q(advocate=request.user) | Q(collaborators__user=request.user)
        ).distinct()
        nonlit = NonLitigation.objects.filter(
            Q(staff_responsible=request.user) | Q(collaborators__user=request.user)
        ).distinct()
        activities = CaseActivity.objects.filter(
            Q(case__advocate=request.user) | Q(case__collaborators__user=request.user)
        ).distinct()
    else:
        cases = Case.objects.none()
        nonlit = NonLitigation.objects.none()
        activities = CaseActivity.objects.none()

    events = []

    for case in cases:
        if case.upcoming_activity_date:
            activity_label = case.get_upcoming_activity_display() if case.upcoming_activity else "Activity"
            if case.upcoming_activity == "other":
                activity_label = case.upcoming_activity_other or "Activity"
            events.append({
                "date": case.upcoming_activity_date.strftime("%Y-%m-%d"),
                "title": f"{activity_label} - {case.case_number}",
                "subtitle": case.title,
                "type": "litigation",
                "color": "#1E40AF",
                "url": f"/cases/{case.pk}/",
            })

    for activity in activities:
        if activity.next_date and activity.next_date != activity.case.upcoming_activity_date:
            events.append({
                "date": activity.next_date.strftime("%Y-%m-%d"),
                "title": f"Next Date - {activity.case.case_number}",
                "subtitle": activity.case.title,
                "type": "diary",
                "color": "#065F46",
                "url": f"/cases/{activity.case.pk}/",
            })
        if activity.deadline:
            events.append({
                "date": activity.deadline.strftime("%Y-%m-%d"),
                "title": f"Deadline - {activity.case.case_number}",
                "subtitle": activity.next_action or activity.case.title,
                "type": "deadline",
                "color": "#991B1B",
                "url": f"/cases/{activity.case.pk}/",
            })

    for item in nonlit:
        if item.next_meeting:
            events.append({
                "date": item.next_meeting.strftime("%Y-%m-%d"),
                "title": f"Meeting - {item.project_title or 'Non-Lit Project'}",
                "subtitle": item.client.get_full_name() if item.client else "",
                "type": "meeting",
                "color": "#C9A84C",
                "url": f"/non-litigation/{item.pk}/",
            })
        if item.application_deadline:
            events.append({
                "date": item.application_deadline.strftime("%Y-%m-%d"),
                "title": f"Deadline - {item.project_title or 'Non-Lit Project'}",
                "subtitle": item.client.get_full_name() if item.client else "",
                "type": "deadline",
                "color": "#991B1B",
                "url": f"/non-litigation/{item.pk}/",
            })

    return render(request, "dashboard/calendar.html", {
        "events_json": json.dumps(events),
        "role": role,
    })


@login_required
def calendar_events_api(request):
    from cases.models import CaseActivity, NonLitigation
    from django.http import JsonResponse

    role = get_role(request.user)

    if role in ["admin", "partner", "secretary", "finance", "auditor"]:
        cases = Case.objects.filter(is_archived=False)
        nonlit = NonLitigation.objects.all()
        activities = CaseActivity.objects.all()
    elif role == "advocate":
        cases = Case.objects.filter(is_archived=False).filter(
            Q(advocate=request.user) | Q(collaborators__user=request.user)
        ).distinct()
        nonlit = NonLitigation.objects.filter(
            Q(staff_responsible=request.user) | Q(collaborators__user=request.user)
        ).distinct()
        activities = CaseActivity.objects.filter(
            Q(case__advocate=request.user) | Q(case__collaborators__user=request.user)
        ).distinct()
    else:
        cases = Case.objects.none()
        nonlit = NonLitigation.objects.none()
        activities = CaseActivity.objects.none()

    events = []

    for case in cases:
        if case.upcoming_activity_date:
            label = case.get_upcoming_activity_display() if case.upcoming_activity else "Activity"
            if case.upcoming_activity == "other":
                label = case.upcoming_activity_other or "Activity"
            events.append({"date": case.upcoming_activity_date.strftime("%Y-%m-%d"), "title": label + " - " + case.case_number, "color": "#1E40AF", "url": "/cases/" + str(case.pk) + "/"})

    for activity in activities:
        if activity.next_date and activity.next_date != activity.case.upcoming_activity_date:
            events.append({"date": activity.next_date.strftime("%Y-%m-%d"), "title": "Next Date - " + activity.case.case_number, "color": "#065F46", "url": "/cases/" + str(activity.case.pk) + "/"})
        if activity.deadline:
            events.append({"date": activity.deadline.strftime("%Y-%m-%d"), "title": "Deadline - " + activity.case.case_number, "color": "#991B1B", "url": "/cases/" + str(activity.case.pk) + "/"})

    for item in nonlit:
        if item.next_meeting:
            events.append({"date": item.next_meeting.strftime("%Y-%m-%d"), "title": "Meeting - " + (item.project_title or "Project"), "color": "#C9A84C", "url": "/non-litigation/" + str(item.pk) + "/"})
        if item.application_deadline:
            events.append({"date": item.application_deadline.strftime("%Y-%m-%d"), "title": "Deadline - " + (item.project_title or "Project"), "color": "#991B1B", "url": "/non-litigation/" + str(item.pk) + "/"})

    return JsonResponse(events, safe=False)
