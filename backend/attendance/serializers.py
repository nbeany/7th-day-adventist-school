from django.utils import timezone
from rest_framework import serializers
from core.permissions import can_mark_attendance
from .models import AttendanceRecord


def check_attendance_date(term, date):
    if not term.start_date <= date <= term.end_date:
        raise serializers.ValidationError(
            {'error': f'{date} is outside {term.name} ({term.start_date} to {term.end_date}).'}
        )
    if date > timezone.localdate():
        raise serializers.ValidationError({'error': "Attendance can't be marked for a future date."})


class AttendanceRecordSerializer(serializers.ModelSerializer):
    student_name = serializers.SerializerMethodField()
    section_name = serializers.CharField(source='section.name', read_only=True)

    class Meta:
        model = AttendanceRecord
        fields = '__all__'

    def get_student_name(self, obj):
        return f"{obj.student.user.first_name} {obj.student.user.last_name}"

    def validate(self, attrs):
        from grades.services import roster_ids

        def value(name):
            return attrs.get(name, getattr(self.instance, name, None))

        section, term, student = value('section'), value('term'), value('student')
        if not can_mark_attendance(self.context['request'].user, section.id):
            raise serializers.ValidationError({'error': 'Only the homeroom teacher (or the office) can mark attendance for this class.'})
        check_attendance_date(term, value('date'))
        if student.id not in roster_ids(section.id, term.id):
            raise serializers.ValidationError({'error': 'This student is not enrolled in this class for this term.'})
        return attrs


class AttendanceEntrySerializer(serializers.Serializer):
    student_id = serializers.IntegerField()
    status = serializers.ChoiceField(choices=AttendanceRecord.STATUS_CHOICES, default='PRESENT')
    notes = serializers.CharField(required=False, allow_blank=True, allow_null=True, default='')


class BulkAttendanceSerializer(serializers.Serializer):
    section_id = serializers.IntegerField()
    term_id = serializers.IntegerField()
    date = serializers.DateField()
    records = AttendanceEntrySerializer(many=True)
