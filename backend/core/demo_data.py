from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import transaction

# Children before the records they protect (see on_delete=PROTECT).
SCHOOL_DATA = [
    'finance.Payment', 'finance.Invoice', 'finance.StudentDiscount', 'finance.StudentOptionalFee', 'finance.FeeCategory',
    'attendance.AttendanceRecord',
    'grades.ConductRecord', 'grades.TermGrade', 'grades.Grade', 'grades.Assignment', 'grades.ResultPublication',
    'timetable.ClassSchedule', 'timetable.Period',
    'sis.AcademicDecision', 'sis.StudentGuardianRelation', 'sis.StudentEnrollment', 'sis.StudentProfile', 'sis.GuardianProfile',
    'academics.SubjectTeacher', 'academics.Section', 'academics.Subject', 'academics.GradeLevel', 'academics.Term', 'academics.AcademicYear',
    'schools.Announcement', 'notifications.Notification', 'audit.AuditLog',
]


@transaction.atomic
def delete_school_data():
    """Deletes everything except superusers and the school's settings."""
    for label in SCHOOL_DATA:
        apps.get_model(label).objects.all().delete()
    get_user_model().objects.exclude(is_superuser=True).delete()
