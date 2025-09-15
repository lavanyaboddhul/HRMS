from django.urls import path
from . import views

urlpatterns = [
    path('clients/', views.clients_page, name='clients_page'),
    path('clients/add/', views.add_client, name='add_client'),
    path('client/<int:client_id>/', views.view_client_detail, name='view_client'),
    path('clients/edit/<int:client_id>/', views.edit_client, name='edit_client'),
    path('clients/delete/<int:client_id>/', views.delete_client, name='delete_client'),

    # clients/urls.py

    path('profile/<int:client_id>/agreement/save/', views.client_agreement_save, name='client_agreement_save'),
path("client-documents/<int:client_id>/", views.client_documents_view, name="client_documents"),


]