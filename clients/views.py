from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import Client,Agreement,ClientDocument
from .forms import ClientForm, AgreementForm,ClientDocumentForm
from django.core.paginator import Paginator
from projects.models import Project


def clients_page(request):
    user_company = request.user.company
    # --- Apply LIFO (Latest first) ---
    clients_queryset = Client.objects.filter(company=user_company).order_by('id')  
    # If you have a created_at field, use: .order_by('-created_at')

    # --- Filtering ---
    client_id = request.GET.get('client_id', '').strip()
    client_name = request.GET.get('client_name', '').strip()
    company_name = request.GET.get('company_name', '').strip()

    if client_id:
        clients_queryset = clients_queryset.filter(client_id__icontains=client_id)
    if client_name:
        clients_queryset = clients_queryset.filter(client_name__icontains=client_name)
    if company_name:
        clients_queryset = clients_queryset.filter(company_name__icontains=company_name)

    company_list = clients_queryset.values_list('company_name', flat=True).distinct()

    # --- Entries per page ---
    try:
        page_size = int(request.GET.get('page_size', 5))
    except ValueError:
        page_size = 5

    paginator = Paginator(clients_queryset, page_size)
    page_number = request.GET.get('page')
    clients_page = paginator.get_page(page_number)

    edit_forms = {client.id: ClientForm(instance=client) for client in clients_page}
    form = ClientForm()

    context = {
        'clients': clients_page,
        'company_list': company_list,
        'form': form,
        'edit_forms': edit_forms,
        'page_size': page_size,
        'client_id': client_id,
        'client_name': client_name,
        'company_name': company_name,
    }
    return render(request, 'client.html', context)



@login_required
def add_client(request):
    if request.method == 'POST':
        form = ClientForm(request.POST, request.FILES)
        if form.is_valid():
            client = form.save(commit=False)
            client.company = request.user.company
            client.save()
            messages.success(request, "Client added successfully.")
        else:
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f"{error}")
    return redirect('clients_page')


# --- Edit Client (All authenticated users) ---
@login_required
def edit_client(request, client_id):
    client = get_object_or_404(Client, id=client_id, company=request.user.company)
    if request.method == 'POST':
        form = ClientForm(request.POST, request.FILES, instance=client)
        if form.is_valid():
            form.save()
            messages.success(request, "Client updated successfully.")
        else:
            # Loop through all form errors and display them individually
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f"{error}")
    return redirect('clients_page')


# --- Delete Client (All authenticated users) ---
@login_required
def delete_client(request, client_id):
    client = get_object_or_404(Client, id=client_id, company=request.user.company)
    client.delete()
    messages.success(request, "Client deleted successfully.")
    return redirect('clients_page')



@login_required
def view_client_detail(request, client_id):
    client = get_object_or_404(Client, id=client_id)
    agreement = getattr(client, 'agreement', None)
    form = AgreementForm(instance=agreement)
    document_form = ClientDocumentForm()

    # Projects with progress + task status counts
    projects = Project.objects.filter(client=client).prefetch_related(
        'tasks', 'team_members', 'team_leader__profile'
    )

    for project in projects:
        tasks = project.tasks.all()
        total_tasks = tasks.count()
        completed_tasks = tasks.filter(status='Completed').count()
        to_do_tasks = tasks.filter(status='To_Do').count()
        in_progress_tasks = tasks.filter(status='In_Progress').count()

        project.total_tasks = total_tasks
        project.completed_tasks_count = completed_tasks
        project.to_do_tasks_count = to_do_tasks
        project.in_progress_tasks_count = in_progress_tasks
        project.open_tasks_count = total_tasks - completed_tasks
        project.progress_percent = int((completed_tasks / total_tasks) * 100) if total_tasks > 0 else 0

    # Fetch all client documents
    client_documents = ClientDocument.objects.filter(client=client).order_by("-uploaded_at")

    context = {
        'client': client,
        'projects': projects,
        'agreement': agreement,
        'form': form,
        'document_form': document_form,
        'client_documents': client_documents,
    }
    return render(request, 'client_profile.html', context)



@login_required
def client_agreement_save(request, client_id):
    client = get_object_or_404(Client, pk=client_id)
    agreement = getattr(client, 'agreement', None)

    if request.method == 'POST':
        form = AgreementForm(request.POST, request.FILES, instance=agreement)
        if form.is_valid():
            agreement_obj = form.save(commit=False)
            agreement_obj.client = client
            agreement_obj.save()
            messages.success(request, 'Agreement details saved successfully.')
        else:
            messages.error(request, 'Please correct the errors below.')

    return redirect('view_client', client_id=client.id)


@login_required
def client_documents_view(request, client_id):
    client = get_object_or_404(Client, id=client_id)

    if request.method == "POST":
        submit_type = request.POST.get("submit_type")
        doc_id = request.POST.get("document_id")

        if submit_type == "save_clientdocument":
            if doc_id:
                document = get_object_or_404(ClientDocument, pk=doc_id)
                form = ClientDocumentForm(request.POST, request.FILES, instance=document)
            else:
                form = ClientDocumentForm(request.POST, request.FILES)

            if form.is_valid():
                document = form.save(commit=False)
                document.client = client
                document.uploaded_by = request.user
                document.save()
                msg = "updated" if doc_id else "uploaded"
                messages.success(request, f"Client document {msg} successfully.")
            else:
                messages.error(request, "There was an error with the document form.")

        elif submit_type == "delete_clientdocument":
            if doc_id:
                document = get_object_or_404(ClientDocument, pk=doc_id)
                document.delete()
                messages.success(request, "Client document deleted successfully.")
            else:
                messages.error(request, "No document ID provided for deletion.")


    return redirect("view_client", client_id=client.id)