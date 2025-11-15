from django.db import models
from django.contrib.auth.models import User
import uuid

from django.apps import AppConfig

from django.contrib import admin
from django.urls import path, include

from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone

import json
from datetime import datetime


class StudyRoom(models.Model):
    number = models.CharField(max_length=20, unique=True)
    capacity = models.PositiveIntegerField()
    amenities = models.TextField(blank=True)
    image_url = models.URLField(blank=True)

    def __str__(self):
        return self.number


class Reservation(models.Model):
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('paid', 'Paid'),
        ('cancelled', 'Cancelled'),
    )
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reservations')
    room = models.ForeignKey(StudyRoom, on_delete=models.CASCADE, related_name='reservations')
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    people_count = models.PositiveIntegerField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    code = models.CharField(max_length=32, unique=True, editable=False)
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = uuid.uuid4().hex[:12].upper()
        super().save(*args, **kwargs)


class BookingConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'booking'


@csrf_exempt
@require_POST
def login_view(request):
    try:
        data = json.loads(request.body.decode())
    except Exception:
        return JsonResponse({'success': False, 'error': 'invalid_payload'}, status=400)
    username = data.get('username')
    password = data.get('password')
    user = authenticate(request, username=username, password=password)
    if user is None or not user.is_active:
        return JsonResponse({'success': False, 'error': 'invalid_credentials'}, status=400)
    login(request, user)
    return JsonResponse({'success': True})


@csrf_exempt
@require_POST
@login_required
def search_rooms(request):
    try:
        data = json.loads(request.body.decode())
    except Exception:
        return JsonResponse({'success': False, 'error': 'invalid_payload'}, status=400)
    date_str = data.get('date')
    start_str = data.get('start_time')
    end_str = data.get('end_time')
    people_raw = data.get('people', 1)
    try:
        people = int(people_raw)
    except Exception:
        return JsonResponse({'success': False, 'error': 'invalid_people'}, status=400)
    try:
        date = datetime.strptime(date_str, '%Y-%m-%d').date()
        start_time = datetime.strptime(start_str, '%H:%M').time()
        end_time = datetime.strptime(end_str, '%H:%M').time()
    except Exception:
        return JsonResponse({'success': False, 'error': 'invalid_datetime'}, status=400)
    if start_time >= end_time:
        return JsonResponse({'success': False, 'error': 'invalid_time_range'}, status=400)
    rooms = StudyRoom.objects.filter(capacity__gte=people)
    reserved_room_ids = Reservation.objects.filter(
        date=date,
        status__in=['pending', 'paid']
    ).filter(
        Q(start_time__lt=end_time) & Q(end_time__gt=start_time)
    ).values_list('room_id', flat=True)
    rooms = rooms.exclude(id__in=reserved_room_ids)
    room_list = []
    for room in rooms:
        room_list.append({
            'id': room.id,
            'number': room.number,
            'capacity': room.capacity,
            'amenities': room.amenities,
            'image_url': room.image_url,
        })
    if not room_list:
        return JsonResponse({'success': True, 'rooms': [], 'message': 'no_available_rooms'})
    return JsonResponse({'success': True, 'rooms': room_list})


@csrf_exempt
@require_POST
@login_required
def create_reservation(request):
    try:
        data = json.loads(request.body.decode())
    except Exception:
        return JsonResponse({'success': False, 'error': 'invalid_payload'}, status=400)
    room_id = data.get('room_id')
    date_str = data.get('date')
    start_str = data.get('start_time')
    end_str = data.get('end_time')
    people_raw = data.get('people', 1)
    amount_raw = data.get('amount', '0.00')
    payment_token = data.get('payment_token')
    if not payment_token:
        return JsonResponse({'success': False, 'error': 'payment_failed'}, status=400)
    try:
        people = int(people_raw)
    except Exception:
        return JsonResponse({'success': False, 'error': 'invalid_people'}, status=400)
    try:
        date = datetime.strptime(date_str, '%Y-%m-%d').date()
        start_time = datetime.strptime(start_str, '%H:%M').time()
        end_time = datetime.strptime(end_str, '%H:%M').time()
    except Exception:
        return JsonResponse({'success': False, 'error': 'invalid_datetime'}, status=400)
    if start_time >= end_time:
        return JsonResponse({'success': False, 'error': 'invalid_time_range'}, status=400)
    try:
        room = StudyRoom.objects.get(id=room_id)
    except StudyRoom.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'room_not_found'}, status=404)
    if people > room.capacity:
        return JsonResponse({'success': False, 'error': 'capacity_exceeded'}, status=400)
    with transaction.atomic():
        overlap_exists = Reservation.objects.select_for_update().filter(
            room=room,
            date=date,
            status__in=['pending', 'paid']
        ).filter(
            Q(start_time__lt=end_time) & Q(end_time__gt=start_time)
        ).exists()
        if overlap_exists:
            return JsonResponse({'success': False, 'error': 'no_longer_available'}, status=400)
        reservation = Reservation.objects.create(
            student=request.user,
            room=room,
            date=date,
            start_time=start_time,
            end_time=end_time,
            people_count=people,
            amount=amount_raw,
            status='paid',
            paid_at=timezone.now()
        )
    if request.user.email:
        send_mail(
            'Study room reservation confirmation',
            'Reservation code: {}'.format(reservation.code),
            None,
            [request.user.email],
            fail_silently=True
        )
    return JsonResponse(
        {
            'success': True,
            'reservation': {
                'id': reservation.id,
                'code': reservation.code,
                'room_number': reservation.room.number,
                'date': str(reservation.date),
                'start_time': reservation.start_time.strftime('%H:%M'),
                'end_time': reservation.end_time.strftime('%H:%M'),
                'people': reservation.people_count,
                'amount': str(reservation.amount),
            },
        },
        status=201,
    )


def booking_urls():
    from django.urls import path
    return [
        path('login/', login_view, name='login'),
        path('reservations/search/', search_rooms, name='search_rooms'),
        path('reservations/create/', create_reservation, name='create_reservation'),
    ]


urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include((booking_urls(), 'booking'), namespace='booking')),
]
