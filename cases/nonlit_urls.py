from django.urls import path
from cases import nonlit_views as views

app_name = "nonlit"

urlpatterns = [
    path("<int:pk>/add-note/", views.nonlit_add_note, name="nonlit_add_note"),
    path("<int:pk>/upload-doc/", views.nonlit_upload_doc, name="nonlit_upload_doc"),
    path("<int:pk>/mark-done/", views.nonlit_mark_done, name="nonlit_mark_done"),
    path("", views.nonlit_list, name="nonlit_list"),
    path("create/", views.nonlit_create, name="nonlit_create"),
    path("<int:pk>/quick-status/", views.nonlit_quick_status, name="nonlit_quick_status"),
    path("<int:pk>/", views.nonlit_detail, name="nonlit_detail"),
    path("<int:pk>/edit/", views.nonlit_edit, name="nonlit_edit"),
    path("<int:pk>/delete/", views.nonlit_delete, name="nonlit_delete"),
]
