from django.db import transaction
from django.db.models import Count, Q
from django.utils.dateparse import parse_date
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from academics.models import Term
from audit.models import AuditLog
from core.permissions import IsAdminOrTeacherReadOnly, can_mark_attendance
from core.csv_export import csv_response
from core.scoping import scope_to_user
from grades.services import roster_ids
from .models import AttendanceRecord
from .serializers import AttendanceRecordSerializer, BulkAttendanceSerializer, check_attendance_date

NO_ACCESS = {"error": "Only the homeroom teacher (or the office) can mark attendance for this class."}


def status_counts(queryset):
    """{'total', 'present', 'absent', 'late', 'excused'} for a queryset."""
    return queryset.order_by().aggregate(total=Count('id'), **{
        code.lower(): Count('id', filter=Q(status=code)) for code, _ in AttendanceRecord.STATUS_CHOICES
    })


class AttendanceRecordViewSet(viewsets.ModelViewSet):
    queryset = AttendanceRecord.objects.all().select_related('student__user', 'section').order_by('-date', 'id')
    serializer_class = AttendanceRecordSerializer
    permission_classes = [IsAdminOrTeacherReadOnly]

    def get_queryset(self):
        queryset = scope_to_user(super().get_queryset(), self.request.user)
        params = self.request.query_params

        for param in ('section', 'student', 'term'):
            value = params.get(param)
            if value:
                if not value.isdigit():
                    raise ValidationError({'error': f'{param} must be a number.'})
                queryset = queryset.filter(**{f'{param}_id': value})
        for param, lookup in {'date': 'date', 'start_date': 'date__gte', 'end_date': 'date__lte'}.items():
            value = params.get(param)
            if value:
                try:
                    day = parse_date(value)
                except ValueError:
                    day = None
                if day is None:
                    raise ValidationError({'error': f'{param} must be a date (YYYY-MM-DD).'})
                queryset = queryset.filter(**{lookup: day})

        return queryset

    def perform_update(self, serializer):
        # The serializer checks the class being moved to; this checks the
        # class the record is in now.
        if not can_mark_attendance(self.request.user, serializer.instance.section_id):
            raise PermissionDenied(NO_ACCESS)
        serializer.save()

    def perform_destroy(self, instance):
        if not can_mark_attendance(self.request.user, instance.section_id):
            raise PermissionDenied(NO_ACCESS)
        instance.delete()

    @action(detail=False, methods=['get'])
    def summary(self, request):
        """Totals over every matching record, not just the current page."""
        return Response(status_counts(self.get_queryset()))

    @action(detail=False, methods=['get'])
    def export(self, request):
        queryset = self.get_queryset()
        rows = (
            [r.date, f"{r.student.user.first_name} {r.student.user.last_name}", r.section.name, r.status, r.notes]
            for r in queryset
        )
        return csv_response('attendance_export.csv', ['Date', 'Student', 'Section', 'Status', 'Notes'], rows)

    @action(detail=False, methods=['post'])
    def bulk_update(self, request):
        serializer = BulkAttendanceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        section_id, date, records = data['section_id'], data['date'], data['records']

        if not can_mark_attendance(request.user, section_id):
            return Response(NO_ACCESS, status=status.HTTP_403_FORBIDDEN)
        term = Term.objects.filter(id=data['term_id']).first()
        if term is None:
            return Response({"error": "Term not found."}, status=status.HTTP_404_NOT_FOUND)
        check_attendance_date(term, date)
        outsiders = {r['student_id'] for r in records} - roster_ids(section_id, term.id)
        if outsiders:
            return Response(
                {"error": f"{len(outsiders)} student(s) are not enrolled in this class for {term.name}."},
                status=status.HTTP_400_BAD_REQUEST
            )

        with transaction.atomic():
            # One record per student, class and day (the model's unique key).
            AttendanceRecord.objects.bulk_create(
                [
                    AttendanceRecord(
                        student_id=student_id, section_id=section_id, term=term, date=date,
                        status=r['status'], notes=r['notes'] or ''
                    )
                    for student_id, r in {r['student_id']: r for r in records}.items()
                ],
                update_conflicts=True, unique_fields=['student', 'section', 'date'],
                update_fields=['term', 'status', 'notes']
            )
            AuditLog.objects.log(
                request.user, 'attendance.bulk_update', object_repr=f"section={section_id} {date}",
                section_id=section_id, date=str(date), student_count=len(records)
            )
        return Response({"message": "Attendance updated successfully"})
