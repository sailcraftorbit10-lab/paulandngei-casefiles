from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import Client
from .forms import ClientForm
from django.core.paginator import Paginator


def get_role(user):
    try:
        return user.profile.role
    except:
        return "auditor"


@login_required
def client_list(request):
    role = get_role(request.user)
    clients = Client.objects.filter(is_active=True).order_by("-created_at")
    query = request.GET.get("q")
    if query:
        clients = clients.filter(first_name__icontains=query) | clients.filter(last_name__icontains=query)
    all_clients_for_print = list(clients)
    paginator = Paginator(clients, 10)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "clients/client_list.html", {
        "clients": page,
        "all_clients_for_print": all_clients_for_print,
        "can_create": role in ["admin", "partner", "advocate", "secretary"],
    })


@login_required
def client_detail(request, pk):
    role = get_role(request.user)
    client = get_object_or_404(Client, pk=pk)
    cases = client.cases.all()
    return render(request, "clients/client_detail.html", {
        "client": client,
        "cases": cases,
        "can_edit": role in ["admin", "partner", "advocate", "secretary"],
        "can_delete": role in ["admin", "partner"],
    })


@login_required
def client_create(request):
    role = get_role(request.user)
    if role not in ["admin", "partner", "advocate", "secretary"]:
        messages.error(request, "You do not have permission to create clients.")
        return redirect("clients:client_list")
    if request.method == "POST":
        form = ClientForm(request.POST)
        if form.is_valid():
            client = form.save()
            messages.success(request, f"Client {client.get_full_name()} created!")
            return redirect("clients:client_detail", pk=client.pk)
    else:
        form = ClientForm()
    return render(request, "clients/client_form.html", {"form": form, "title": "Add Client"})


@login_required
def client_edit(request, pk):
    role = get_role(request.user)
    if role not in ["admin", "partner", "advocate", "secretary"]:
        messages.error(request, "You do not have permission to edit clients.")
        return redirect("clients:client_detail", pk=pk)
    client = get_object_or_404(Client, pk=pk)
    if request.method == "POST":
        form = ClientForm(request.POST, instance=client)
        if form.is_valid():
            form.save()
            messages.success(request, "Client updated!")
            return redirect("clients:client_detail", pk=client.pk)
    else:
        form = ClientForm(instance=client)
    return render(request, "clients/client_form.html", {"form": form, "title": "Edit Client"})


@login_required
def client_delete(request, pk):
    role = get_role(request.user)
    if role not in ["admin", "partner"]:
        messages.error(request, "Only Admin and Partner can delete clients.")
        return redirect("clients:client_detail", pk=pk)
    client = get_object_or_404(Client, pk=pk)
    if request.method == "POST":
        client.delete()
        messages.success(request, "Client deleted!")
        return redirect("clients:client_list")
    return render(request, "clients/client_confirm_delete.html", {"client": client})
