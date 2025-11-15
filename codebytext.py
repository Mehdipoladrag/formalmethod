# models.py
from django.db import models
from django.contrib.auth.models import User
import uuid

class StudyRoom(models.Model):
    number = models.CharField(max_length=10)
    capacity = models.IntegerField()
    amenities = models.TextField()
    image = models.ImageField(upload_to="rooms/")
    status = models.CharField(max_length=20, default="available")

class Reservation(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    room = models.ForeignKey(StudyRoom, on_delete=models.CASCADE)
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    attendees = models.IntegerField()
    total_cost = models.DecimalField(max_digits=10, decimal_places=2)
    code = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    paid = models.BooleanField(default=False)

# forms.py
from django import forms
from .models import Reservation

class SearchForm(forms.Form):
    date = forms.DateField(widget=forms.SelectDateWidget())
    start_time = forms.TimeField(widget=forms.TimeInput(format='%H:%M'))
    end_time = forms.TimeField(widget=forms.TimeInput(format='%H:%M'))
    attendees = forms.IntegerField(min_value=1)

class ReservationForm(forms.ModelForm):
    class Meta:
        model = Reservation
        fields = ['room', 'date', 'start_time', 'end_time', 'attendees', 'total_cost']

# views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from .models import StudyRoom, Reservation
from .forms import SearchForm, ReservationForm
from django.utils import timezone

@login_required
def dashboard(request):
    return render(request, 'dashboard.html')

@login_required
def search_room(request):
    if request.method == 'POST':
        form = SearchForm(request.POST)
        if form.is_valid():
            date = form.cleaned_data['date']
            start_time = form.cleaned_data['start_time']
            end_time = form.cleaned_data['end_time']
            attendees = form.cleaned_data['attendees']
            if start_time >= end_time:
                return render(request, 'search.html', {'form': form, 'error': 'Invalid time range'})
            rooms = StudyRoom.objects.filter(capacity__gte=attendees, status='available')
            return render(request, 'results.html', {'rooms': rooms, 'form_data': form.cleaned_data})
    else:
        form = SearchForm()
    return render(request, 'search.html', {'form': form})

@login_required
def confirm_reservation(request, room_id):
    room = get_object_or_404(StudyRoom, id=room_id)
    if request.method == 'POST':
        form = ReservationForm(request.POST)
        if form.is_valid():
            reservation = form.save(commit=False)
            reservation.user = request.user
            reservation.room = room
            reservation.paid = False
            reservation.save()
            return redirect('payment', reservation_id=reservation.id)
    else:
        form = ReservationForm(initial={'room': room})
    return render(request, 'confirm.html', {'form': form, 'room': room})

@login_required
def payment(request, reservation_id):
    reservation = get_object_or_404(Reservation, id=reservation_id)
    if request.method == 'POST':
        reservation.paid = True
        reservation.room.status = 'reserved'
        reservation.room.save()
        reservation.save()
        send_mail(
            'Reservation Confirmed',
            f'Your reservation code is {reservation.code}',
            'noreply@university.com',
            [request.user.email]
        )
        return redirect('reservation_success', reservation_id=reservation.id)
    return render(request, 'payment.html', {'reservation': reservation})

@login_required
def reservation_success(request, reservation_id):
    reservation = get_object_or_404(Reservation, id=reservation_id)
    return render(request, 'success.html', {'reservation': reservation})

# urls.py
from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/', views.dashboard, name='dashboard'),
    path('search/', views.search_room, name='search_room'),
    path('confirm/<int:room_id>/', views.confirm_reservation, name='confirm_reservation'),
    path('payment/<int:reservation_id>/', views.payment, name='payment'),
    path('success/<int:reservation_id>/', views.reservation_success, name='reservation_success'),
]
