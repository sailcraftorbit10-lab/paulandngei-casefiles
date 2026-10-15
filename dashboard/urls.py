from django.urls import path
from . import views

app_name = "dashboard"

urlpatterns = [
    path('calendar/', views.calendar_view, name='calendar'),
    path('calendar/events/', views.calendar_events_api, name='calendar_events'),
    path("", views.home, name="home"),
]
