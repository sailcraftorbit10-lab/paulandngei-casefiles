from django.urls import path
from . import views

app_name = "cases"

urlpatterns = [
    path("", views.case_list, name="case_list"),
    path("create/", views.case_create, name="case_create"),
    path("<int:pk>/", views.case_detail, name="case_detail"),
    path("<int:pk>/edit/", views.case_edit, name="case_edit"),
    path("<int:pk>/delete/", views.case_delete, name="case_delete"),
    path("<int:pk>/add-note/", views.add_note, name="add_note"),
    path("<int:pk>/share/", views.share_case, name="share_case"),
    path("<int:pk>/remove-collaborator/<int:user_id>/", views.remove_collaborator, name="remove_collaborator"),
    path("<int:pk>/add-activity/", views.add_activity, name="add_activity"),
    path("<int:pk>/delete-activity/<int:activity_id>/", views.delete_activity, name="delete_activity"),
    path("tasks/", views.pending_tasks, name="pending_tasks"),
    path("notices/", views.notices, name="notices"),
    path("tasks/activity/<int:activity_id>/toggle/", views.toggle_activity_done, name="toggle_activity_done"),
    path("tasks/task/<int:task_id>/toggle/", views.toggle_task_done, name="toggle_task_done"),
    path("tasks/note/<int:note_id>/toggle/", views.toggle_note_done, name="toggle_note_done"),
]
