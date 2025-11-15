from django.urls import path
from . import views

urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("rooms/search/", views.search_rooms, name="search_rooms"),
    path("reservations/create/", views.create_reservation, name="create_reservation"),
]
