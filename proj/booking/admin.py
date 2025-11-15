from django.contrib import admin
from .models import StudyRoom, Student, Reservation


@admin.register(StudyRoom)
class StudyRoomAdmin(admin.ModelAdmin):
    list_display = ("number", "capacity", "hourly_rate")


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("user", "balance")


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ("code", "student", "room", "date", "start_time", "end_time", "status", "amount")
