from django.urls import path
from dashboard import activity_views as views

urlpatterns = [
    path("submissions/", views.submissions, name="submissions"),
    path("responses/", views.responses, name="responses"),
    path("client-meeting/", views.client_meeting, name="client_meeting"),
    path("consultation/", views.consultation, name="consultation"),
]
