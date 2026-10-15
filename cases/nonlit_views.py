from django.db import models
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.cache import never_cache
from django.contrib.auth.models import User
from django.contrib import messages
from django.core.paginator import Paginator
from cases.models import NonLitigation, AuditLog
from clients.models import Client


def get_role(user):
    try:
        return user.profile.role
    except:
        return "auditor"


@login_required
@never_cache
def nonlit_list(request):
    from django.db.models import Q
    role = get_role(request.user)
    items = NonLitigation.objects.order_by("-created_at")

    if role == "advocate":
        items = items.filter(
            Q(staff_responsible=request.user) | Q(collaborators__user=request.user)
        ).distinct()

    demand_letter_count = items.filter(project_type="demand_letter").count()
    items = items.exclude(project_type="demand_letter")
    open_count = items.filter(status="open").count()
    closed_count = items.filter(status="closed").count()

    query = request.GET.get("q")
    tab = request.GET.get("tab", "open")
    department = request.GET.get("department")
    priority = request.GET.get("priority")

    if tab == "demand_letter":
        return redirect("/demand-letters/")
    elif tab == "closed":
        items = items.filter(status="closed")
    else:
        items = items.filter(status="open")

    if query:
        items = items.filter(
            Q(project_title__icontains=query) |
            Q(task_brief__icontains=query) |
            Q(file_number__icontains=query) |
            Q(client__first_name__icontains=query) |
            Q(client__last_name__icontains=query)
        )
        items = items.distinct()
    if department:
        items = items.filter(department=department)
    if priority:
        items = items.filter(priority=priority)

    all_items_for_print = list(items)
    paginator = Paginator(items, 10)
    page = paginator.get_page(request.GET.get("page"))

    return render(request, "nonlit/nonlit_list.html", {
        "items": page,
        "all_items_for_print": all_items_for_print,
        "role": role,
        "can_create": role in ["admin", "partner", "advocate", "secretary"],
        "tab": tab,
        "open_count": open_count,
        "closed_count": closed_count,
        "demand_letter_count": demand_letter_count,
    })


@login_required
def nonlit_create(request):
    role = get_role(request.user)
    if role not in ["admin", "partner", "advocate", "secretary"]:
        return redirect("nonlit:nonlit_list")

    project_type_locked = request.GET.get("type") == "demand_letter" or request.POST.get("locked_type") == "demand_letter"

    clients = Client.objects.filter(is_active=True).order_by("first_name")
    advocates = User.objects.filter(
        profile__role__in=["admin", "partner", "advocate"]
    ).order_by("first_name")

    if request.method == "POST":
        item = NonLitigation()
        client_mode = request.POST.get("client_mode", "existing")
        if client_mode == "new":
            first = request.POST.get("new_client_first_name", "")
            last = request.POST.get("new_client_last_name", "")
            email = request.POST.get("new_client_email", "")
            phone = request.POST.get("new_client_phone", "")
            if first and last:
                if email:
                    client, _ = Client.objects.get_or_create(
                        email=email,
                        defaults={"first_name": first, "last_name": last, "phone": phone}
                    )
                else:
                    client = Client.objects.create(
                        first_name=first, last_name=last, phone=phone,
                        email=f"{first.lower()}.{last.lower()}@placeholder.com"
                    )
                item.client = client
        else:
            client_id = request.POST.get("client")
            if client_id:
                item.client_id = client_id
        item.project_title = request.POST.get("project_title", "")
        if project_type_locked:
            item.project_type = "demand_letter"
        else:
            item.project_type = request.POST.get("project_type", "advisory")
        item.project_type_other = request.POST.get("project_type_other", "")
        item.task_brief = request.POST.get("task_brief", "")
        item.status = request.POST.get("status", "open")
        item.priority = request.POST.get("priority", "medium")
        item.department = request.POST.get("department", "legal")
        staff_id = request.POST.get("staff_responsible")
        if staff_id:
            item.staff_responsible_id = staff_id
        doi = request.POST.get("date_of_instruction")
        if doi:
            item.date_of_instruction = doi
        dcm = request.POST.get("date_of_client_meeting")
        if dcm:
            item.date_of_client_meeting = dcm
        nm = request.POST.get("next_meeting")
        if nm:
            item.next_meeting = nm
        ad = request.POST.get("application_deadline")
        if ad:
            item.application_deadline = ad
        item.phase_1_notes = request.POST.get("phase_1_notes", "")
        item.phase_2_notes = request.POST.get("phase_2_notes", "")
        item.phase_3_notes = request.POST.get("phase_3_notes", "")
        item.activity_notes = request.POST.get("activity_notes", "")
        item.is_urgent = request.POST.get("is_urgent") == "on"
        item.save()

        AuditLog.objects.create(
            user=request.user,
            action="Created non-litigation project",
            model_name="NonLitigation",
            object_id=item.id
        )
        messages.success(request, "Project created.")
        return redirect("nonlit:nonlit_detail", pk=item.pk)

    return render(request, "nonlit/nonlit_form.html", {
        "clients": clients,
        "advocates": advocates,
        "title": "New Demand Letter" if project_type_locked else "New Non-Litigation Project",
        "project_type_locked": project_type_locked,
    })


@login_required
def nonlit_detail(request, pk):
    item = get_object_or_404(NonLitigation, pk=pk)
    role = get_role(request.user)

    if request.method == "POST" and "quick_status" in request.POST:
        if role in ["admin", "partner", "advocate", "secretary"]:
            new_status = request.POST.get("quick_status")
            if new_status in dict(NonLitigation.STATUS_CHOICES):
                item.status = new_status
                item.save()
                AuditLog.objects.create(
                    user=request.user,
                    action=f"Changed status to {item.get_status_display()}",
                    model_name="NonLitigation",
                    object_id=item.id
                )
                messages.success(request, f"Status updated to {item.get_status_display()}.")
        return redirect("nonlit:nonlit_detail", pk=pk)

    from cases.models import NonLitCollaborator
    from django.contrib.auth.models import User

    phases = [
        ("phase_1", "Phase 1", item.phase_1_notes, item.phase_1_done, "#1A365D", "#EEF4FF"),
        ("phase_2", "Phase 2", item.phase_2_notes, item.phase_2_done, "#065F46", "#F0FDF4"),
        ("phase_3", "Phase 3", item.phase_3_notes, item.phase_3_done, "#92400E", "#FEF9EE"),
        ("activity", "Latest Activity", item.activity_notes, item.activity_done, "#C5A059", "#FFFBEB"),
    ]

    collaborators = NonLitCollaborator.objects.filter(nonlit=item).select_related("user")
    collaborator_ids = collaborators.values_list("user_id", flat=True)

    # Users that can be shared with
    shareable_users = User.objects.filter(
        profile__role__in=["secretary", "clerk", "advocate"]
    ).exclude(pk=request.user.pk).exclude(pk__in=collaborator_ids).order_by("first_name")

    return render(request, "nonlit/nonlit_detail.html", {
        "item": item,
        "role": role,
        "can_edit": role in ["admin", "partner", "advocate", "secretary"],
        "can_delete": role in ["admin", "partner"],
        "phases": phases,
        "collaborators": collaborators,
        "shareable_users": shareable_users,
    })


@login_required
def nonlit_edit(request, pk):
    item = get_object_or_404(NonLitigation, pk=pk)
    role = get_role(request.user)
    if role not in ["admin", "partner", "advocate", "secretary"]:
        return redirect("nonlit:nonlit_detail", pk=pk)

    clients = Client.objects.filter(is_active=True).order_by("first_name")
    advocates = User.objects.filter(
        profile__role__in=["admin", "partner", "advocate"]
    ).order_by("first_name")

    if request.method == "POST":
        client_id = request.POST.get("client")
        if client_id:
            item.client_id = client_id
        item.project_title = request.POST.get("project_title", "")
        item.project_type = request.POST.get("project_type", "advisory")
        item.project_type_other = request.POST.get("project_type_other", "")
        item.task_brief = request.POST.get("task_brief", "")
        item.status = request.POST.get("status", "open")
        item.priority = request.POST.get("priority", "medium")
        item.department = request.POST.get("department", "legal")
        staff_id = request.POST.get("staff_responsible")
        if staff_id:
            item.staff_responsible_id = staff_id
        doi = request.POST.get("date_of_instruction")
        item.date_of_instruction = doi if doi else None
        dcm = request.POST.get("date_of_client_meeting")
        item.date_of_client_meeting = dcm if dcm else None
        nm = request.POST.get("next_meeting")
        item.next_meeting = nm if nm else None
        ad = request.POST.get("application_deadline")
        item.application_deadline = ad if ad else None
        item.phase_1_notes = request.POST.get("phase_1_notes", "")
        item.phase_2_notes = request.POST.get("phase_2_notes", "")
        item.phase_3_notes = request.POST.get("phase_3_notes", "")
        item.activity_notes = request.POST.get("activity_notes", "")
        item.is_urgent = request.POST.get("is_urgent") == "on"
        item.save()

        AuditLog.objects.create(
            user=request.user,
            action="Edited non-litigation project",
            model_name="NonLitigation",
            object_id=item.id
        )
        messages.success(request, "Project updated.")
        return redirect("nonlit:nonlit_detail", pk=item.pk)

    return render(request, "nonlit/nonlit_form.html", {
        "item": item,
        "clients": clients,
        "advocates": advocates,
        "title": "Edit Non-Litigation Project",
    })


@login_required
def nonlit_delete(request, pk):
    item = get_object_or_404(NonLitigation, pk=pk)
    role = get_role(request.user)
    if role not in ["admin", "partner"]:
        return redirect("nonlit:nonlit_detail", pk=pk)
    if request.method == "POST":
        AuditLog.objects.create(
            user=request.user,
            action="Deleted non-litigation project",
            model_name="NonLitigation",
            object_id=item.id
        )
        item.delete()
        return redirect("nonlit:nonlit_list")
    return render(request, "nonlit/nonlit_confirm_delete.html", {"item": item})


@login_required
def nonlit_add_note(request, pk):
    from django.utils import timezone
    from documents.models import Document
    from cases.models import Task
    item = get_object_or_404(NonLitigation, pk=pk)
    if request.method == "POST":
        phase = request.POST.get("phase")
        note = request.POST.get("note", "").strip()
        new_status = request.POST.get("quick_status")
        note_deadline = request.POST.get("note_deadline", "").strip()
        next_action = request.POST.get("next_action", "").strip()
        file = request.FILES.get("file")
        if note and new_status in dict(NonLitigation.STATUS_CHOICES):
            if item.status != new_status:
                old_status_display = item.get_status_display()
                item.status = new_status
                AuditLog.objects.create(
                    user=request.user,
                    action=f"Changed status from {old_status_display} to {item.get_status_display()}",
                    model_name="NonLitigation",
                    object_id=item.id
                )
            timestamp = timezone.now().strftime("%d %b %Y, %H:%M")
            entry = f"[{timestamp}] {note}"

            # Handle file upload
            if file:
                doc = Document()
                doc.nonlit = item
                doc.title = file.name
                doc.doc_type = "other"
                doc.file = file
                doc.uploaded_by = request.user
                doc.note_reference = phase
                doc.save()
                entry += f"\n?? Document: {file.name}"

            if phase == "phase_1":
                item.phase_1_notes = (item.phase_1_notes or "") + ("\n\n" if item.phase_1_notes else "") + entry
            elif phase == "phase_2":
                item.phase_2_notes = (item.phase_2_notes or "") + ("\n\n" if item.phase_2_notes else "") + entry
            elif phase == "phase_3":
                item.phase_3_notes = (item.phase_3_notes or "") + ("\n\n" if item.phase_3_notes else "") + entry
            elif phase == "activity":
                item.activity_notes = (item.activity_notes or "") + ("\n\n" if item.activity_notes else "") + entry
            item.save()

            if note_deadline and next_action:
                Task.objects.create(
                    nonlit=item,
                    description=next_action,
                    deadline=note_deadline,
                    created_by=request.user,
                )
    return redirect("nonlit:nonlit_detail", pk=pk)


@login_required
def nonlit_mark_done(request, pk):
    item = get_object_or_404(NonLitigation, pk=pk)
    if request.method == "POST":
        phase = request.POST.get("phase")
        done = request.POST.get("done") == "true"
        if phase == "phase_1":
            item.phase_1_done = done
        elif phase == "phase_2":
            item.phase_2_done = done
        elif phase == "phase_3":
            item.phase_3_done = done
        elif phase == "activity":
            item.activity_done = done
        # If all phases done update status to closed
        if item.phase_1_done and item.phase_2_done and item.phase_3_done:
            item.status = "closed"
        item.save()
    return redirect("nonlit:nonlit_detail", pk=pk)


@login_required
def nonlit_upload_doc(request, pk):
    from documents.models import Document
    from django.utils import timezone
    item = get_object_or_404(NonLitigation, pk=pk)
    role = get_role(request.user)

    # Check access
    if role in ["advocate", "secretary"]:
        if item.staff_responsible != request.user:
            return redirect("nonlit:nonlit_list")

    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        doc_type = request.POST.get("doc_type", "other")
        doc_type_other = request.POST.get("doc_type_other", "")
        note_ref = request.POST.get("note_reference", "")
        file = request.FILES.get("file")

        if title and file:
            doc = Document()
            doc.nonlit = item
            doc.title = title
            doc.doc_type = doc_type
            doc.doc_type_other = doc_type_other
            doc.file = file
            doc.uploaded_by = request.user
            doc.note_reference = note_ref
            doc.save()

            # If attached to a note phase append reference
            if note_ref:
                phase = request.POST.get("phase", "")
                timestamp = timezone.now().strftime("%d %b %Y, %H:%M")
                entry = f"[{timestamp}] ?? Document attached: {title}"
                if phase == "phase_1":
                    item.phase_1_notes = (item.phase_1_notes or "") + ("\n\n" if item.phase_1_notes else "") + entry
                elif phase == "phase_2":
                    item.phase_2_notes = (item.phase_2_notes or "") + ("\n\n" if item.phase_2_notes else "") + entry
                elif phase == "phase_3":
                    item.phase_3_notes = (item.phase_3_notes or "") + ("\n\n" if item.phase_3_notes else "") + entry
                elif phase == "activity":
                    item.activity_notes = (item.activity_notes or "") + ("\n\n" if item.activity_notes else "") + entry
                item.save()

        messages.success(request, "Document uploaded successfully.")
    return redirect("nonlit:nonlit_detail", pk=pk)


@login_required
def nonlit_quick_status(request, pk):
    item = get_object_or_404(NonLitigation, pk=pk)
    role = get_role(request.user)
    if request.method == "POST" and role in ["admin", "partner", "advocate", "secretary"]:
        new_status = request.POST.get("quick_status")
        if new_status in dict(NonLitigation.STATUS_CHOICES):
            item.status = new_status
            item.save()
            AuditLog.objects.create(
                user=request.user,
                action=f"Changed status to {item.get_status_display()}",
                model_name="NonLitigation",
                object_id=item.id
            )
            messages.success(request, f"{item.project_title or 'Project'} marked as {item.get_status_display()}.")
    referer = request.META.get("HTTP_REFERER")
    if referer:
        return redirect(referer)
    return redirect("nonlit:nonlit_list")


@login_required
@never_cache
def demand_letter_list(request):
    from django.db.models import Q
    role = get_role(request.user)
    items = NonLitigation.objects.filter(project_type="demand_letter").order_by("-created_at")

    if role == "advocate":
        items = items.filter(
            Q(staff_responsible=request.user) | Q(collaborators__user=request.user)
        ).distinct()

    open_count = items.filter(status="open").count()
    closed_count = items.filter(status="closed").count()

    query = request.GET.get("q")
    tab = "closed" if request.GET.get("tab") == "closed" else "open"
    department = request.GET.get("department")
    priority = request.GET.get("priority")

    items = items.filter(status=tab)

    if query:
        items = items.filter(
            Q(project_title__icontains=query) |
            Q(task_brief__icontains=query) |
            Q(file_number__icontains=query) |
            Q(client__first_name__icontains=query) |
            Q(client__last_name__icontains=query)
        )
        items = items.distinct()
    if department:
        items = items.filter(department=department)
    if priority:
        items = items.filter(priority=priority)

    all_items_for_print = list(items)
    paginator = Paginator(items, 10)
    page = paginator.get_page(request.GET.get("page"))

    return render(request, "nonlit/nonlit_list.html", {
        "items": page,
        "all_items_for_print": all_items_for_print,
        "role": role,
        "can_create": role in ["admin", "partner", "advocate", "secretary"],
        "tab": tab,
        "open_count": open_count,
        "closed_count": closed_count,
        "demand_page": True,
    })
