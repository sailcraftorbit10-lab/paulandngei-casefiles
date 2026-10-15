from django.urls import path
from . import views

app_name = 'documents'

urlpatterns = [
    path('', views.document_list, name='document_list'),
    path('upload/<int:case_pk>/', views.document_upload, name='document_upload'),
    path('<int:pk>/delete/', views.document_delete, name='document_delete'),
    path('<int:pk>/download/', views.document_download, name='document_download'),
    path('<int:pk>/preview/', views.document_preview, name='document_preview'),
    path('firm/', views.firm_document_list, name='firm_document_list'),
    path('firm/upload/', views.firm_document_upload, name='firm_document_upload'),
]
