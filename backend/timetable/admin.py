from django.contrib import admin
from .models import ClassSchedule, Period

@admin.register(Period)
class PeriodAdmin(admin.ModelAdmin):
    list_display = ('name', 'start_time', 'end_time', 'is_break')

@admin.register(ClassSchedule)
class ClassScheduleAdmin(admin.ModelAdmin):
    list_display = ('section', 'subject', 'teacher', 'day_of_week', 'period', 'room_number')
    list_filter = ('day_of_week', 'section')
