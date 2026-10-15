from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import Document
from .forms import DocumentForm
from cases.models import Case


@login_required
def document_list(request):
    documents = Document.objects.order_by('-uploaded_at')
    return render(request, 'documents/document_list.html', {'documents': documents})


@login_required
def document_upload(request, case_pk):
    case = get_object_or_404(Case, pk=case_pk)
    if request.method == 'POST':
        form = DocumentForm(request.POST, request.FILES)
        if form.is_valid():
            doc = form.save(commit=False)
            doc.case = case
            doc.uploaded_by = request.user
            doc.save()
            messages.success(request, 'Document uploaded successfully!')
            return redirect('cases:case_detail', pk=case.pk)
    else:
        form = DocumentForm()
    return render(request, 'documents/document_upload.html', {'form': form, 'case': case})


@login_required
def document_delete(request, pk):
    document = get_object_or_404(Document, pk=pk)
    case_pk = document.case.pk
    if request.method == 'POST':
        document.file.delete()
        document.delete()
        messages.success(request, 'Document deleted successfully!')
        return redirect('cases:case_detail', pk=case_pk)
    return render(request, 'documents/document_confirm_delete.html', {'document': document})
    