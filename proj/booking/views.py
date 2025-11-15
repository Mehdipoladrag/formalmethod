import json

from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_GET
from django.db import transaction
from django.db.models import Q

from .models import StudyRoom, Reservation, Student
from .utils import parse_date, parse_time, calculate_cost


@csrf_exempt
@require_POST
def login_view(request):
    try:
        data = json.loads(request.body.decode())
    except Exception:
        return JsonResponse({"success": False, "error": "invalid_payload"}, status=400)
    username = data.get("username")
    password = data.get("password")
    if not username or not password:
        return JsonResponse({"success": False, "error": "missing_credentials"}, status=400)
    user = authenticate(request, username=username, password=password)
    if user is None or not user.is_active:
        return JsonResponse({"success": False, "error": "invalid_credentials"}, status=400)
    login(request, user)
    return JsonResponse({"success": True})


@login_required
@require_GET
def search_rooms(request):
    date_str = request.GET.get("date")
    start_str = request.GET.get("start_time")
    end_str = request.GET.get("end_time")
    people_str = request.GET.get("people", "1")

    if not date_str or not start_str or not end_str:
        return JsonResponse({"success": False, "error": "missing_parameters"}, status=400)
    try:
        date = parse_date(date_str)
        start_time = parse_time(start_str)
        end_time = parse_time(end_str)
    except Exception:
        return JsonResponse({"success": False, "error": "invalid_datetime"}, status=400)

    try:
        people = int(people_str)
        if people <= 0:
            raise ValueError
    except Exception:
        return JsonResponse({"success": False, "error": "invalid_people"}, status=400)

    if start_time >= end_time:
        return JsonResponse({"success": False, "error": "invalid_time_range"}, status=400)

    rooms_qs = StudyRoom.objects.filter(capacity__gte=people)

    overlapping_reservations = Reservation.objects.filter(
        date=date,
        status__in=[Reservation.STATUS_PENDING, Reservation.STATUS_PAID],
    ).filter(Q(start_time__lt=end_time) & Q(end_time__gt=start_time))

    reserved_room_ids = overlapping_reservations.values_list("room_id", flat=True)
    rooms_qs = rooms_qs.exclude(id__in=reserved_room_ids)

    rooms = []
    for room in rooms_qs:
        rooms.append(
            {
                "id": room.id,
                "number": room.number,
                "capacity": room.capacity,
                "amenities": room.amenities,
                "image_url": room.image_url,
                "hourly_rate": str(room.hourly_rate),
            }
        )

    if not rooms:
        return JsonResponse({"success": True, "rooms": [], "message": "no_available_rooms"})

    return JsonResponse({"success": True, "rooms": rooms})


@csrf_exempt
@login_required
@require_POST
def create_reservation(request):
    user = request.user
    try:
        student = user.student_profile
    except Student.DoesNotExist:
        return JsonResponse({"success": False, "error": "student_profile_missing"}, status=400)

    try:
        data = json.loads(request.body.decode())
    except Exception:
        return JsonResponse({"success": False, "error": "invalid_payload"}, status=400)

    room_id = data.get("room_id")
    date_str = data.get("date")
    start_str = data.get("start_time")
    end_str = data.get("end_time")
    people_str = data.get("people", "1")
    payment_token = data.get("payment_token")

    if not all([room_id, date_str, start_str, end_str]):
        return JsonResponse({"success": False, "error": "missing_parameters"}, status=400)

    if not payment_token:
        return JsonResponse({"success": False, "error": "payment_failed"}, status=400)

    try:
        date = parse_date(date_str)
        start_time = parse_time(start_str)
        end_time = parse_time(end_str)
    except Exception:
        return JsonResponse({"success": False, "error": "invalid_datetime"}, status=400)

    try:
        people = int(people_str)
        if people <= 0:
            raise ValueError
    except Exception:
        return JsonResponse({"success": False, "error": "invalid_people"}, status=400)

    if start_time >= end_time:
        return JsonResponse({"success": False, "error": "invalid_time_range"}, status=400)

    try:
        room = StudyRoom.objects.get(id=room_id)
    except StudyRoom.DoesNotExist:
        return JsonResponse({"success": False, "error": "room_not_found"}, status=404)

    if people > room.capacity:
        return JsonResponse({"success": False, "error": "capacity_exceeded"}, status=400)

    amount = calculate_cost(room.hourly_rate, start_time, end_time)
    if amount <= 0:
        return JsonResponse({"success": False, "error": "invalid_duration"}, status=400)

    with transaction.atomic():
        overlapping = (
            Reservation.objects.select_for_update()
            .filter(
                room=room,
                date=date,
                status__in=[Reservation.STATUS_PENDING, Reservation.STATUS_PAID],
            )
            .filter(Q(start_time__lt=end_time) & Q(end_time__gt=start_time))
            .exists()
        )
        if overlapping:
            return JsonResponse({"success": False, "error": "no_longer_available"}, status=400)

        if student.balance < amount:
            return JsonResponse({"success": False, "error": "insufficient_balance"}, status=400)

        student.balance -= amount
        student.save()

        reservation = Reservation.objects.create(
            student=student,
            room=room,
            date=date,
            start_time=start_time,
            end_time=end_time,
            people_count=people,
            status=Reservation.STATUS_PAID,
            amount=amount,
            paid_at=timezone.now(),
        )

    return JsonResponse(
        {
            "success": True,
            "reservation": {
                "id": reservation.id,
                "code": reservation.code,
                "room_number": reservation.room.number,
                "date": reservation.date.isoformat(),
                "start_time": reservation.start_time.strftime("%H:%M"),
                "end_time": reservation.end_time.strftime("%H:%M"),
                "people": reservation.people_count,
                "status": reservation.status,
                "amount": str(reservation.amount),
            },
            "student": {
                "balance": str(student.balance),
            },
        },
        status=201,
    )
