from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.cache import never_cache
from django.contrib.auth.models import User
from django.contrib import messages
from .models import Case, CaseNote, AuditLog, CaseCollaborator, CaseActivity
from .forms import CaseForm, CaseNoteForm
from django.core.paginator import Paginator
from documents.models import Document


def get_role(user):
    try:
        return user.profile.role
    except:
        return "auditor"


def notify(user, message, link=""):
    from notifications.models import Notification
    Notification.objects.create(user=user, message=message, link=link)


def can_access_case(user, case):
    role = get_role(user)
    if role in ["admin", "partner", "secretary", "finance", "auditor"]:
        return True
    if case.advocate == user:
        return True
    if case.collaborators.filter(user=user).exists():
        return True
    return False


def can_edit_case(user, case):
    role = get_role(user)
    if role in ["admin", "partner"]:
        return True
    if case.advocate == user:
        return True
    collab = case.collaborators.filter(user=user).first()
    if collab and collab.permission == "full":
        return True
    return False


@login_required
@never_cache
def case_list(request):
    role = get_role(request.user)
    all_cases = Case.objects.filter(is_archived=False).order_by("-created_at")

    if role in ["admin", "partner", "secretary", "finance", "auditor"]:
        pass
    elif role == "advocate":
        collab_ids = CaseCollaborator.objects.filter(
            user=request.user
        ).values_list("case_id", flat=True)
        all_cases = all_cases.filter(
            id__in=list(collab_ids)
        ) | all_cases.filter(advocate=request.user)
        all_cases = all_cases.distinct()
    elif role == "clerk":
        doc_case_ids = Document.objects.filter(
            uploaded_by=request.user
        ).values_list("case_id", flat=True)
        all_cases = all_cases.filter(id__in=doc_case_ids)

    # Count for tabs
    open_count = all_cases.filter(status="open").count()
    closed_count = all_cases.filter(status="closed").count()
    execution_count = all_cases.filter(status="execution").count()

    query = request.GET.get("q")
    status = request.GET.get("status", "open")
    department = request.GET.get("department")
    priority = request.GET.get("priority")

    # Filter by status tab
    all_cases = all_cases.filter(status=status)

    if query:
        all_cases = all_cases.filter(title__icontains=query) | \
                    all_cases.filter(case_number__icontains=query) | \
                    all_cases.filter(client__first_name__icontains=query) | \
                    all_cases.filter(client__last_name__icontains=query)
        all_cases = all_cases.distinct()
    if department:
        all_cases = all_cases.filter(department=department)
    if priority:
        all_cases = all_cases.filter(priority=priority)

    all_cases_for_print = list(all_cases)
    paginator = Paginator(all_cases, 10)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "cases/case_list.html", {
        "cases": page,
        "all_cases_for_print": all_cases_for_print,
        "status": status,
        "status_choices": Case.STATUS_CHOICES,
        "category_choices": Case.CATEGORY_CHOICES,
        "role": role,
        "can_create": role in ["admin", "partner", "advocate"],
        "open_count": open_count,
        "closed_count": closed_count,
        "execution_count": execution_count,
    })


@login_required
def case_detail(request, pk):
    case = get_object_or_404(Case, pk=pk)
    role = get_role(request.user)

    if not can_access_case(request.user, case):
        return redirect("cases:case_list")

    notes = case.case_notes.order_by("-created_at")
    activities = case.activities.order_by("-activity_date")
    documents = case.documents.all()
    note_form = CaseNoteForm()
    collaborators = case.get_collaborators()

    is_owner = case.advocate == request.user
    user_can_edit = can_edit_case(request.user, case)

    advocates = User.objects.filter(
        profile__role__in=["admin", "partner", "advocate", "secretary", "clerk"]
    ).exclude(pk=request.user.pk).exclude(
        id__in=collaborators.values_list("user_id", flat=True)
    )
    if case.advocate:
        advocates = advocates.exclude(pk=case.advocate.pk)

    return render(request, "cases/case_detail.html", {
        "case": case,
        "notes": notes,
        "documents": documents,
        "note_form": note_form,
        "role": role,
        "collaborators": collaborators,
        "activities": activities,
        "advocates": advocates,
        "is_owner": is_owner,
        "can_edit": user_can_edit,
        "can_delete": role in ["admin", "partner"],
        "can_share": is_owner or role in ["admin", "partner"],
        "can_add_note": role in ["admin", "partner", "advocate", "clerk", "secretary"],
        "can_upload_doc": role in ["admin", "partner", "advocate", "clerk", "secretary"],
        "can_delete_doc": role in ["admin", "partner"],
    })


@login_required
def case_create(request):
    role = get_role(request.user)
    if role not in ["admin", "partner", "advocate"]:
        return redirect("cases:case_list")
    if request.method == "POST":
        form = CaseForm(request.POST)
        if form.is_valid():
            case = form.save(commit=False)
            client = form.get_or_create_client()
            case.client = client
            # Save date of instruction FIRST so case number uses correct year
            doi = request.POST.get("date_of_instruction", "")
            if doi:
                from datetime import date
                case.date_of_instruction = doi
            # Save extra fields from POST
            case.court = request.POST.get("court", "")
            case.court_rank = request.POST.get("court_rank", "")
            case.court_rank_other = request.POST.get("court_rank_other", "")
            case.judiciary_case_number = request.POST.get("judiciary_case_number", "")
            case.upcoming_activity = request.POST.get("upcoming_activity", "")
            case.upcoming_activity_other = request.POST.get("upcoming_activity_other", "")
            activity_date = request.POST.get("upcoming_activity_date", "")
            if activity_date:
                case.upcoming_activity_date = activity_date
            else:
                case.upcoming_activity_date = None
            filing_date = request.POST.get("filing_date", "")
            if filing_date:
                case.filing_date = filing_date
            case.save()
            AuditLog.objects.create(
                user=request.user,
                action="Created case",
                model_name="Case",
                object_id=case.id
            )
            if case.advocate and case.advocate != request.user:
                notify(
                    case.advocate,
                    f"You have been assigned to case {case.case_number} - {case.title}",
                    f"/cases/{case.pk}/"
                )
            messages.success(request, f"Case {case.case_number} created.")
            return redirect("cases:case_detail", pk=case.pk)
    else:
        form = CaseForm()
    return render(request, "cases/case_form.html", {
        "form": form,
        "title": "Create New Case"
    })


@login_required
def case_edit(request, pk):
    case = get_object_or_404(Case, pk=pk)
    role = get_role(request.user)
    old_advocate = case.advocate

    if not can_edit_case(request.user, case) and role not in ["admin", "partner"]:
        return redirect("cases:case_detail", pk=pk)

    if request.method == "POST":
        form = CaseForm(request.POST, instance=case)
        if form.is_valid():
            case = form.save(commit=False)
            client = form.get_or_create_client()
            case.client = client
            # Save date of instruction FIRST so case number uses correct year
            doi = request.POST.get("date_of_instruction", "")
            if doi:
                from datetime import date
                case.date_of_instruction = doi
            # Save extra fields from POST
            case.court = request.POST.get("court", "")
            case.court_rank = request.POST.get("court_rank", "")
            case.court_rank_other = request.POST.get("court_rank_other", "")
            case.judiciary_case_number = request.POST.get("judiciary_case_number", "")
            case.upcoming_activity = request.POST.get("upcoming_activity", "")
            case.upcoming_activity_other = request.POST.get("upcoming_activity_other", "")
            activity_date = request.POST.get("upcoming_activity_date", "")
            if activity_date:
                case.upcoming_activity_date = activity_date
            else:
                case.upcoming_activity_date = None
            filing_date = request.POST.get("filing_date", "")
            if filing_date:
                case.filing_date = filing_date
            case.save()
            AuditLog.objects.create(
                user=request.user,
                action="Edited case",
                model_name="Case",
                object_id=case.id
            )
            if case.advocate and case.advocate != old_advocate:
                notify(
                    case.advocate,
                    f"You have been assigned to case {case.case_number} - {case.title}",
                    f"/cases/{case.pk}/"
                )
            messages.success(request, f"Case {case.case_number} updated.")
            return redirect("cases:case_detail", pk=case.pk)
    else:
        form = CaseForm(instance=case)
        if case.client:
            form.fields["existing_client"].initial = case.client
    return render(request, "cases/case_form.html", {
        "form": form,
        "title": "Edit Case",
        "case": case
    })


@login_required
def case_delete(request, pk):
    case = get_object_or_404(Case, pk=pk)
    role = get_role(request.user)
    if role not in ["admin", "partner"]:
        return redirect("cases:case_detail", pk=pk)
    if request.method == "POST":
        AuditLog.objects.create(
            user=request.user,
            action="Deleted case",
            model_name="Case",
            object_id=case.id
        )
        case.delete()
        return redirect("cases:case_list")
    return render(request, "cases/case_confirm_delete.html", {"case": case})


@login_required
def add_note(request, pk):
    case = get_object_or_404(Case, pk=pk)
    role = get_role(request.user)
    if not can_access_case(request.user, case):
        return redirect("cases:case_list")
    if role not in ["admin", "partner", "advocate", "clerk", "secretary"]:
        return redirect("cases:case_detail", pk=pk)
    if request.method == "POST":
        form = CaseNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.case = case
            note.author = request.user
            next_action = request.POST.get("next_action", "").strip()
            note_deadline = request.POST.get("note_deadline", "").strip()
            if next_action and note_deadline:
                note.next_action = next_action
                note.deadline = note_deadline
            note.save()
            AuditLog.objects.create(
                user=request.user,
                action="Added note",
                model_name="Case",
                object_id=case.id
            )
            if case.advocate and case.advocate != request.user:
                notify(
                    case.advocate,
                    f"New note added to case {case.case_number}",
                    f"/cases/{case.pk}/"
                )
    return redirect("cases:case_detail", pk=case.pk)


@login_required
def share_case(request, pk):
    case = get_object_or_404(Case, pk=pk)
    role = get_role(request.user)
    is_owner = case.advocate == request.user

    if not is_owner and role not in ["admin", "partner"]:
        return redirect("cases:case_detail", pk=pk)

    if request.method == "POST":
        user_id = request.POST.get("user_id")
        permission = request.POST.get("permission", "view")
        try:
            target_user = User.objects.get(pk=user_id)
            collab, created = CaseCollaborator.objects.get_or_create(
                case=case,
                user=target_user,
                defaults={
                    "permission": permission,
                    "added_by": request.user
                }
            )
            if not created:
                collab.permission = permission
                collab.save()
            AuditLog.objects.create(
                user=request.user,
                action=f"Shared case with {target_user.get_full_name() or target_user.username}",
                model_name="Case",
                object_id=case.id
            )
            notify(
                target_user,
                f"{request.user.get_full_name() or request.user.username} shared case {case.case_number} - {case.title} with you",
                f"/cases/{case.pk}/"
            )
            messages.success(request, f"Case shared with {target_user.get_full_name() or target_user.username}.")
        except User.DoesNotExist:
            pass

    return redirect("cases:case_detail", pk=pk)


@login_required
def remove_collaborator(request, pk, user_id):
    case = get_object_or_404(Case, pk=pk)
    role = get_role(request.user)
    is_owner = case.advocate == request.user

    if not is_owner and role not in ["admin", "partner"]:
        return redirect("cases:case_detail", pk=pk)

    if request.method == "POST":
        collab = CaseCollaborator.objects.filter(case=case, user_id=user_id).first()
        if collab:
            removed_name = collab.user.get_full_name() or collab.user.username
            collab.delete()
            AuditLog.objects.create(
                user=request.user,
                action=f"Removed {removed_name} from case",
                model_name="Case",
                object_id=case.id
            )

    return redirect("cases:case_detail", pk=pk)


@login_required
def audit_log(request):
    role = get_role(request.user)
    if role != "admin":
        return redirect("dashboard:home")
    logs = AuditLog.objects.order_by("-timestamp")
    paginator = Paginator(logs, 20)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "cases/audit_log.html", {"logs": page})


@login_required
def add_activity(request, pk):
    case = get_object_or_404(Case, pk=pk)
    if not can_access_case(request.user, case):
        return redirect("cases:case_list")
    if request.method == "POST":
        activity = CaseActivity()
        activity.case = case
        activity.activity_type = request.POST.get("activity_type", "")
        activity.activity_type_other = request.POST.get("activity_type_other", "")
        activity.court_orders = request.POST.get("court_orders", "")
        activity.next_action = request.POST.get("next_action", "")
        activity.recorded_by = request.user

        activity.court_name = request.POST.get("court_name", "")
        activity.parties_present = request.POST.get("parties_present", "")

        next_action_type = request.POST.get("next_action_type", "")
        next_court_activity = request.POST.get("next_court_activity", "")
        next_court_activity_desc = request.POST.get("next_court_activity_desc", "")

        # Combine next action info
        action_labels = {
            "submissions": "Submissions",
            "responses": "Responses",
            "client_meeting": "Client Meeting",
            "consultation": "Consultation Meeting",
            "notice_to_issue": "Notice to Issue"
        }
        if next_action_type:
            base_action = action_labels.get(next_action_type, next_action_type)
            desc = request.POST.get("next_action", "")
            if desc:
                activity.next_action = base_action + " - " + desc
            else:
                activity.next_action = base_action

        if next_court_activity:
            activity_labels = {
                "hearing": "Hearing",
                "mention": "Mention",
                "ruling": "Ruling",
                "judgement": "Judgement",
                "interparties": "Interparties Hearing",
                "notice_to_issue": "Notice to Issue"
            }
            next_label = activity_labels.get(next_court_activity, next_court_activity)
            if next_court_activity_desc:
                next_label += " - " + next_court_activity_desc
            activity.court_orders = (activity.court_orders or "") + "\n\nNext Court Activity: " + next_label

        next_date = request.POST.get("next_date", "")
        deadline = request.POST.get("deadline", "")
        if next_date:
            activity.next_date = next_date
        if deadline:
            activity.deadline = deadline
        activity_date = request.POST.get("activity_date", "")
        if activity_date:
            activity.activity_date = activity_date
        if next_action_type == "notice_to_issue" and not deadline:
            messages.error(request, "Please enter a Deadline for the Notice to Issue.")
            return redirect("cases:case_detail", pk=pk)
        activity.save()

        if next_action_type == "notice_to_issue":
            from django.utils import timezone
            notice_desc = request.POST.get("next_action", "")
            CaseActivity.objects.create(
                case=case,
                activity_type="notices",
                activity_date=deadline or activity_date or timezone.now().date(),
                next_action="Notice to Issue" + (" - " + notice_desc if notice_desc else ""),
                recorded_by=request.user,
            )
        # Update case upcoming activity and status
        if next_date:
            case.upcoming_activity_date = next_date
            case.upcoming_activity = next_court_activity or request.POST.get("activity_type", "")
            case.upcoming_activity_other = next_court_activity_desc
        case_status = request.POST.get("case_status", "")
        if case_status:
            case.status = case_status

        # Save execution fields if status is execution
        if case_status == "execution" or case.status == "execution":
            decretal = request.POST.get("decretal_sum", "")
            paid = request.POST.get("paid_amount", "")
            costs = request.POST.get("execution_costs", "")
            if decretal:
                case.decretal_sum = float(decretal)
            if paid:
                case.paid_amount = float(paid)
            if costs:
                case.execution_costs = float(costs)
        case.save()

        AuditLog.objects.create(
            user=request.user,
            action="Added activity to case",
            model_name="Case",
            object_id=case.id
        )
        messages.success(request, "Activity recorded.")
    return redirect("cases:case_detail", pk=pk)


@login_required
def delete_activity(request, pk, activity_id):
    case = get_object_or_404(Case, pk=pk)
    role = get_role(request.user)
    if role not in ["admin", "partner"]:
        return redirect("cases:case_detail", pk=pk)
    activity = get_object_or_404(CaseActivity, pk=activity_id, case=case)
    activity.delete()
    messages.success(request, "Activity deleted.")
    return redirect("cases:case_detail", pk=pk)


@login_required
def pending_tasks(request):
    from django.utils import timezone
    from django.db.models import Q
    from cases.models import CaseActivity, Task, NonLitigation, CaseNote

    role = get_role(request.user)
    today = timezone.now().date()

    activities = CaseActivity.objects.filter(
        deadline__isnull=False,
        is_done=False,
        case__is_archived=False,
    ).select_related("case")

    tasks = Task.objects.filter(
        is_done=False,
    ).select_related("nonlit")

    case_notes = CaseNote.objects.filter(
        deadline__isnull=False,
        is_done=False,
        case__is_archived=False,
    ).select_related("case")

    if role == "advocate":
        activities = activities.filter(
            Q(case__advocate=request.user) | Q(case__collaborators__user=request.user)
        ).distinct()
        tasks = tasks.filter(
            Q(nonlit__staff_responsible=request.user) | Q(nonlit__collaborators__user=request.user)
        ).distinct()
        case_notes = case_notes.filter(
            Q(case__advocate=request.user) | Q(case__collaborators__user=request.user)
        ).distinct()
    elif role not in ["admin", "partner", "secretary", "finance", "auditor"]:
        activities = CaseActivity.objects.none()
        tasks = Task.objects.none()
        case_notes = CaseNote.objects.none()

    combined = []
    for a in activities:
        combined.append({
            "type": "activity",
            "id": a.id,
            "label": a.case.case_number,
            "description": a.next_action or a.get_activity_type_display(),
            "deadline": a.deadline,
            "url": f"/cases/{a.case.pk}/",
            "is_overdue": a.deadline < today,
        })
    for t in tasks:
        combined.append({
            "type": "task",
            "id": t.id,
            "label": t.nonlit.file_number or "Non-Litigation",
            "description": t.description,
            "deadline": t.deadline,
            "url": f"/non-litigation/{t.nonlit.pk}/",
            "is_overdue": t.deadline < today,
        })
    for n in case_notes:
        combined.append({
            "type": "note",
            "id": n.id,
            "label": n.case.case_number,
            "description": n.next_action,
            "deadline": n.deadline,
            "url": f"/cases/{n.case.pk}/",
            "is_overdue": n.deadline < today,
        })

    combined.sort(key=lambda x: x["deadline"])

    return render(request, "cases/pending_tasks.html", {
        "tasks": combined,
        "role": role,
    })


@login_required
def toggle_activity_done(request, activity_id):
    from django.utils import timezone
    from cases.models import CaseActivity

    activity = get_object_or_404(CaseActivity, pk=activity_id)
    if request.method == "POST":
        activity.is_done = not activity.is_done
        activity.done_at = timezone.now() if activity.is_done else None
        activity.done_by = request.user if activity.is_done else None
        activity.save()
        messages.success(request, "Task updated.")
    referer = request.META.get("HTTP_REFERER")
    if referer:
        return redirect(referer)
    return redirect("cases:pending_tasks")


@login_required
def toggle_task_done(request, task_id):
    from django.utils import timezone
    from cases.models import Task

    task = get_object_or_404(Task, pk=task_id)
    if request.method == "POST":
        task.is_done = not task.is_done
        task.done_at = timezone.now() if task.is_done else None
        task.done_by = request.user if task.is_done else None
        task.save()
        messages.success(request, "Task updated.")
    return redirect("cases:pending_tasks")


@login_required
def toggle_note_done(request, note_id):
    from django.utils import timezone
    from cases.models import CaseNote

    note = get_object_or_404(CaseNote, pk=note_id)
    if request.method == "POST":
        note.is_done = not note.is_done
        note.done_at = timezone.now() if note.is_done else None
        note.done_by = request.user if note.is_done else None
        note.save()
        messages.success(request, "Task updated.")
    return redirect("cases:pending_tasks")

@login_required
def notices(request):
    from django.db.models import Q
    from cases.models import CaseActivity

    role = get_role(request.user)

    activities = CaseActivity.objects.filter(
        activity_type="notices",
        case__is_archived=False,
    ).select_related("case").order_by("-activity_date")

    if role == "advocate":
        activities = activities.filter(
            Q(case__advocate=request.user) | Q(case__collaborators__user=request.user)
        ).distinct()
    elif role not in ["admin", "partner", "secretary", "finance", "auditor"]:
        activities = CaseActivity.objects.none()

    combined = []
    for a in activities:
        combined.append({
            "id": a.id,
            "label": a.case.case_number,
            "description": a.next_action or a.get_activity_type_display(),
            "activity_date": a.activity_date,
            "url": f"/cases/{a.case.pk}/",
            "is_done": a.is_done,
        })

    return render(request, "cases/notices.html", {
        "notices": combined,
        "role": role,
    })
