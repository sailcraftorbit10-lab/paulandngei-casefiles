from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import Document
from .forms import DocumentForm
from cases.models import Case


def get_role(user):
    try:
        return user.profile.role
    except:
        return "auditor"


@login_required
def document_list(request):
    role = get_role(request.user)
    documents = Document.objects.filter(is_firm_document=False).order_by("-uploaded_at")
    if role == "advocate":
        documents = documents.filter(case__advocate=request.user)
    elif role == "secretary":
        documents = documents.all()
    elif role == "clerk":
        documents = documents.filter(uploaded_by=request.user)

    doc_type_filter = request.GET.get("type")
    if doc_type_filter == "litigation":
        documents = documents.filter(case__isnull=False)
    elif doc_type_filter == "nonlitigation":
        documents = documents.filter(nonlit__isnull=False)

    search_query = request.GET.get("q", "").strip()
    if search_query:
        from django.db.models import Q
        documents = documents.filter(
            Q(title__icontains=search_query) |
            Q(case__case_number__icontains=search_query) |
            Q(case__title__icontains=search_query) |
            Q(nonlit__project_title__icontains=search_query)
        )
    from cases.models import Case, NonLitigation
    all_cases = Case.objects.filter(is_archived=False).order_by("-created_at")
    all_nonlit = NonLitigation.objects.filter(status="open").order_by("-created_at")
    return render(request, "documents/document_list.html", {
        "documents": documents,
        "our_filings": documents.filter(party="our_filings"),
        "adverse_party": documents.filter(party="adverse_party"),
        "court": documents.filter(party="court"),
        "uncategorized": documents.filter(party="uncategorized"),
        "all_cases": all_cases,
        "all_nonlit": all_nonlit,
        "role": role,
    })


@login_required
def document_upload(request, case_pk):
    role = get_role(request.user)
    if role not in ["admin", "partner", "advocate", "clerk", "secretary"]:
        return redirect("cases:case_detail", pk=case_pk)
    case = get_object_or_404(Case, pk=case_pk)
    if role == "advocate" and case.advocate != request.user:
        return redirect("cases:case_detail", pk=case_pk)
    if request.method == "POST":
        form = DocumentForm(request.POST, request.FILES)
        if form.is_valid():
            doc = form.save(commit=False)
            doc.case = case
            doc.uploaded_by = request.user
            if form.cleaned_data.get("doc_type") == "other":
                doc.doc_type_other = request.POST.get("doc_type_other", "")
            doc.save()
            messages.success(request, "Document uploaded.")
            return redirect("cases:case_detail", pk=case.pk)
    else:
        form = DocumentForm()
    return render(request, "documents/document_upload.html", {
        "form": form,
        "case": case
    })


@login_required
def document_delete(request, pk):
    role = get_role(request.user)
    if role not in ["admin", "partner"]:
        return redirect("documents:document_list")
    document = get_object_or_404(Document, pk=pk)
    if document.is_firm_document and role != "admin":
        messages.error(request, "Only admin can delete firm documents.")
        return redirect("documents:firm_document_list")
    if request.method == "POST":
        # Store redirect destination before deleting
        try:
            redirect_url = f"/cases/{document.case_id}/" if document.case_id else None
        except:
            redirect_url = None
        if not redirect_url:
            try:
                redirect_url = f"/non-litigation/{document.nonlit_id}/" if document.nonlit_id else None
            except:
                redirect_url = None
        if not redirect_url:
            redirect_url = "/documents/"
        try:
            document.file.delete()
        except:
            pass
        document.delete()
        messages.success(request, "Document deleted.")
        return redirect(redirect_url)
    return render(request, "documents/document_confirm_delete.html", {
        "document": document
    })


@login_required
def document_download(request, pk):
    from django.http import Http404, HttpResponse
    from django.shortcuts import redirect as redir

    document = get_object_or_404(Document, pk=pk)
    role = get_role(request.user)

    # Firm documents are admin-only, regardless of case/nonlit status
    if document.is_firm_document and role != "admin":
        raise Http404

    # Check access
    try:
        if document.case_id and document.case:
            from cases.views import can_access_case
            if not can_access_case(request.user, document.case):
                raise Http404
    except Http404:
        raise
    except Exception:
        pass
    try:
        if document.nonlit_id and document.nonlit:
            from cases.models import NonLitCollaborator
            if role in ["advocate", "secretary", "clerk"]:
                is_staff = document.nonlit.staff_responsible == request.user
                is_collab = NonLitCollaborator.objects.filter(
                    nonlit=document.nonlit, user=request.user
                ).exists()
                if not is_staff and not is_collab:
                    raise Http404
    except Http404:
        raise
    except Exception:
        pass

    try:
        file_name = document.file.name
        filename = file_name.split("/")[-1]
        ext = filename.split(".")[-1].lower() if "." in filename else ""
        content_types = {
            "pdf": "application/pdf",
            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "doc": "application/msword",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "xls": "application/vnd.ms-excel",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "png": "image/png",
            "gif": "image/gif",
        }
        content_type = content_types.get(ext, "application/octet-stream")
        with document.file.open("rb") as f:
            file_data = f.read()
        http_response = HttpResponse(file_data, content_type=content_type)
        http_response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return http_response

    except Exception as e:
        messages.error(request, "File not available. Please re-upload.")
        try:
            if document.case_id:
                return redir(f"/cases/{document.case_id}/")
        except:
            pass
        try:
            if document.nonlit_id:
                return redir(f"/non-litigation/{document.nonlit_id}/")
        except:
            pass
        return redir("/documents/")


@login_required
def firm_document_list(request):
    role = get_role(request.user)
    if role != "admin":
        messages.error(request, "You do not have access to firm documents.")
        return redirect("documents:document_list")
    documents = Document.objects.filter(is_firm_document=True).order_by("-uploaded_at")

    search_query = request.GET.get("q", "").strip()
    if search_query:
        from django.db.models import Q
        documents = documents.filter(
            Q(title__icontains=search_query) |
            Q(firm_category__icontains=search_query)
        )

    return render(request, "documents/firm_document_list.html", {
        "documents": documents,
        "role": role,
    })


@login_required
def firm_document_upload(request):
    role = get_role(request.user)
    if role not in ["admin", "partner"]:
        messages.error(request, "You do not have access to upload firm documents.")
        return redirect("documents:document_list")
    from .forms import FirmDocumentForm
    if request.method == "POST":
        form = FirmDocumentForm(request.POST, request.FILES)
        if form.is_valid():
            doc = form.save(commit=False)
            doc.is_firm_document = True
            doc.doc_type = "other"
            doc.uploaded_by = request.user
            doc.save()
            messages.success(request, "Firm document uploaded.")
            return redirect("documents:firm_document_list")
    else:
        form = FirmDocumentForm()
    return render(request, "documents/firm_document_upload.html", {
        "form": form
    })


from django.views.decorators.clickjacking import xframe_options_sameorigin


@login_required
@xframe_options_sameorigin
def document_preview(request, pk):
    from django.http import Http404, HttpResponse
    from django.shortcuts import redirect as redir

    document = get_object_or_404(Document, pk=pk)
    role = get_role(request.user)

    if document.is_firm_document and role != "admin":
        raise Http404

    try:
        if document.case_id and document.case:
            from cases.views import can_access_case
            if not can_access_case(request.user, document.case):
                raise Http404
    except Http404:
        raise
    except Exception:
        pass
    try:
        if document.nonlit_id and document.nonlit:
            from cases.models import NonLitCollaborator
            if role in ["advocate", "secretary", "clerk"]:
                is_staff = document.nonlit.staff_responsible == request.user
                is_collab = NonLitCollaborator.objects.filter(
                    nonlit=document.nonlit, user=request.user
                ).exists()
                if not is_staff and not is_collab:
                    raise Http404
    except Http404:
        raise
    except Exception:
        pass

    file_name = document.file.name
    filename = file_name.split("/")[-1]
    ext = filename.split(".")[-1].lower() if "." in filename else ""
    previewable = {
        "pdf": "application/pdf",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "gif": "image/gif",
    }
    if ext not in previewable:
        return redir(f"/documents/{document.pk}/download/")

    try:
        with document.file.open("rb") as f:
            file_data = f.read()
        response = HttpResponse(file_data, content_type=previewable[ext])
        response["Content-Disposition"] = f'inline; filename="{filename}"'
        return response
    except Exception:
        messages.error(request, "File not available for preview.")
        return redir(f"/documents/{document.pk}/download/")
