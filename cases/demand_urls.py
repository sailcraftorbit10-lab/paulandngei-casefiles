from django.urls import path
from . import nonlit_views

app_name = "demand"

urlpatterns = [
    path("", nonlit_views.demand_letter_list, name="demand_letter_list"),
]
