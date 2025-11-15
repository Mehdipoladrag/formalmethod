# models.py
from django.db import models
from django.contrib.auth.models import User

class Room(models.Model):
    name = models.CharField(max_length=100)
    capacity = models.IntegerField()
    available = models.BooleanField(default=True)

class Reservation(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    room = models.ForeignKey(Room, on_delete=models.CASCADE)
    reserved_at = models.DateTimeField(auto_now_add=True)
    code = models.CharField(max_length=20, unique=True)
    paid = models.BooleanField(default=False)
# forms.py
from django import forms

class LoginForm(forms.Form):
    username = forms.CharField()
    password = forms.CharField(widget=forms.PasswordInput)

class RoomSearchForm(forms.Form):
    capacity = forms.IntegerField(min_value=1)

class PaymentForm(forms.Form):
    card_number = forms.CharField(max_length=16)
    expiry = forms.CharField(max_length=5)
    cvv = forms.CharField(max_length=3)
# views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login
from .models import Room, Reservation
from .forms import LoginForm, RoomSearchForm, PaymentForm
from django.core.mail import send_mail
import random, string

def user_login(request):
    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data["username"]
            password = form.cleaned_data["password"]
            user = authenticate(request, username=username, password=password)
            if user:
                login(request, user)
                return redirect("dashboard")
            return render(request, "login.html", {"form": form, "error": "نام کاربری یا رمز عبور اشتباه است"})
    else:
        form = LoginForm()
    return render(request, "login.html", {"form": form})

def dashboard(request):
    return render(request, "dashboard.html")

def search_room(request):
    if request.method == "POST":
        form = RoomSearchForm(request.POST)
        if form.is_valid():
            capacity = form.cleaned_data["capacity"]
            rooms = Room.objects.filter(capacity__gte=capacity, available=True)
            if rooms.exists():
                return render(request, "room_list.html", {"rooms": rooms})
            return render(request, "search_room.html", {"form": form, "error": "اتاقی یافت نشد"})
        return render(request, "search_room.html", {"form": form, "error": "معیارها نامعتبر است"})
    form = RoomSearchForm()
    return render(request, "search_room.html", {"form": form})

def confirm_reservation(request, room_id):
    room = get_object_or_404(Room, id=room_id, available=True)
    if request.method == "POST":
        return redirect("payment", room_id=room.id)
    return render(request, "confirm_reservation.html", {"room": room})

def payment(request, room_id):
    room = get_object_or_404(Room, id=room_id, available=True)
    if request.method == "POST":
        form = PaymentForm(request.POST)
        if form.is_valid():
            reservation = Reservation.objects.create(
                user=request.user,
                room=room,
                code="".join(random.choices(string.ascii_uppercase + string.digits, k=8)),
                paid=True
            )
            room.available = False
            room.save()
            send_mail(
                "تأیید رزرو",
                f"رزرو شما با کد {reservation.code} ثبت شد.",
                "from@example.com",
                [request.user.email]
            )
            return render(request, "confirmation.html", {"reservation": reservation})
        return render(request, "payment.html", {"form": form, "error": "پرداخت ناموفق بود"})
    form = PaymentForm()
    return render(request, "payment.html", {"form": form})
# urls.py
from django.urls import path
from . import views

urlpatterns = [
    path("login/", views.user_login, name="login"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("search-room/", views.search_room, name="search_room"),
    path("confirm/<int:room_id>/", views.confirm_reservation, name="confirm_reservation"),
    path("payment/<int:room_id>/", views.payment, name="payment"),
]
