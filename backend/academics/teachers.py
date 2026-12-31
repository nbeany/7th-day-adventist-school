"""
Teachers and what they teach. Every change to a course keeps the timetable
in step, so nobody is scheduled for a class they can't grade.
"""
from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from audit.models import AuditLog
from core.people import normalize_phone
from users.services import create_account
from .models import Section, Subject, SubjectTeacher


def _slots(**filters):
    from timetable.models import ClassSchedule
    return ClassSchedule.objects.filter(**filters)


def _move_slots(slots, teacher):
    """Gives timetable slots to `teacher`, unless they're busy at that time."""
    slots = list(slots.select_related('period', 'section'))
    busy = set(_slots(teacher=teacher).values_list('day_of_week', 'period_id'))
    clashes = [s for s in slots if (s.day_of_week, s.period_id) in busy]
    if clashes:
        times = ', '.join(f'{s.get_day_of_week_display()} {s.period.name} ({s.section.name})' for s in clashes[:5])
        raise ValidationError({
            'error': f'{teacher.get_full_name()} already has another class at: {times}. Change the timetable first.'
        })
    _slots(id__in=[s.id for s in slots]).update(teacher=teacher)


@transaction.atomic
def assign_course(actor, teacher, subject, sections, replace=False):
    """One teacher per subject and class. `replace` takes the course, and its
    timetable, over from whoever has it now."""
    current = SubjectTeacher.objects.filter(subject=subject, section__in=sections).exclude(
        teacher=teacher
    ).select_related('teacher', 'section')
    if current and not replace:
        taken = ', '.join(f'{c.section.name} ({c.teacher.get_full_name() or c.teacher.username})' for c in current)
        raise ValidationError({'error': f'{subject.name} already has a teacher in: {taken}.', 'code': 'course_taken'})
    for old in current:
        _move_slots(_slots(teacher=old.teacher, subject=subject, section=old.section), teacher)
        old.delete()
    for section in sections:
        SubjectTeacher.objects.get_or_create(teacher=teacher, subject=subject, section=section)
    AuditLog.objects.log(
        actor, 'teacher.assign', object_repr=f'{teacher} - {subject}', teacher_id=teacher.id, subject_id=subject.id,
        section_ids=[s.id for s in sections]
    )


@transaction.atomic
def remove_course(actor, course):
    """Takes a course away together with its timetable slots."""
    _slots(teacher=course.teacher, subject=course.subject, section=course.section).delete()
    AuditLog.objects.log(actor, 'teacher.unassign', object_repr=str(course), teacher_id=course.teacher_id)
    course.delete()


@transaction.atomic
def set_homeroom(actor, teacher, section, replace=False):
    """`section` None: the teacher has no homeroom class any more."""
    if section and section.homeroom_teacher_id not in (None, teacher.id) and not replace:
        holder = section.homeroom_teacher
        raise ValidationError({
            'error': f'{holder.get_full_name() or holder.username} is already the homeroom teacher of {section.name}.',
            'code': 'homeroom_taken',
        })
    Section.objects.filter(homeroom_teacher=teacher).update(homeroom_teacher=None)
    if section:
        Section.objects.filter(id=section.id).update(homeroom_teacher=teacher)
    AuditLog.objects.log(
        actor, 'teacher.homeroom', object_repr=f'{teacher} - {section or "none"}', teacher_id=teacher.id,
        section_id=section.id if section else None
    )


@transaction.atomic
def hand_over(actor, old, new):
    """A teacher leaves: their courses, timetable and homeroom go to another."""
    if old == new:
        raise ValidationError({'error': 'Choose a different teacher.'})
    _move_slots(_slots(teacher=old), new)
    courses = list(SubjectTeacher.objects.filter(teacher=old))
    for course in courses:
        SubjectTeacher.objects.get_or_create(teacher=new, subject_id=course.subject_id, section_id=course.section_id)
        course.delete()
    homeroom = Section.objects.filter(homeroom_teacher=old).first()
    kept_homeroom = None
    if homeroom:
        if Section.objects.filter(homeroom_teacher=new).exists():
            kept_homeroom = homeroom.name  # a teacher has one homeroom class
        else:
            set_homeroom(actor, new, homeroom, replace=True)
    AuditLog.objects.log(
        actor, 'teacher.hand_over', object_repr=f'{old} -> {new}', from_teacher_id=old.id, to_teacher_id=new.id,
        courses=len(courses)
    )
    message = f'{len(courses)} course(s) handed over to {new.get_full_name() or new.username}.'
    if kept_homeroom:
        message += f' They already have a homeroom class, so choose someone else for {kept_homeroom}.'
    return message


def check_can_delete(teacher):
    if (
        SubjectTeacher.objects.filter(teacher=teacher).exists() or _slots(teacher=teacher).exists()
        or Section.objects.filter(homeroom_teacher=teacher).exists()
    ):
        raise ValidationError({
            'error': 'This teacher still has classes. Hand them over on the Teachers page first, or just deactivate the account.'
        })


class CourseSerializer(serializers.Serializer):
    subject_id = serializers.PrimaryKeyRelatedField(queryset=Subject.objects.all())
    section_ids = serializers.PrimaryKeyRelatedField(queryset=Section.objects.all(), many=True, allow_empty=False)
    replace = serializers.BooleanField(required=False, default=False)


class RegisterTeacherSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    phone_number = serializers.CharField(max_length=30, required=False, allow_blank=True, default='')
    email = serializers.EmailField(required=False, allow_blank=True, default='')
    homeroom_id = serializers.PrimaryKeyRelatedField(
        queryset=Section.objects.select_related('homeroom_teacher'), required=False, allow_null=True
    )
    courses = CourseSerializer(many=True, required=False, default=list)
    allow_duplicate = serializers.BooleanField(required=False, default=False)
    # Applies to the homeroom and to every course.
    replace = serializers.BooleanField(required=False, default=False)

    def validate_phone_number(self, value):
        if not value:
            return None
        phone = normalize_phone(value)
        if phone is None:
            raise serializers.ValidationError('Enter a full phone number, for example 0911223344.')
        return phone


@transaction.atomic
def register_teacher(actor, data):
    """The account, homeroom class and courses together, or nothing."""
    if not data['allow_duplicate'] and get_user_model().objects.filter(
        role='TEACHER', first_name__iexact=data['first_name'], last_name__iexact=data['last_name']
    ).exists():
        raise ValidationError({
            'error': f"A teacher named {data['first_name']} {data['last_name']} is already registered.",
            'code': 'duplicate_teacher',
        })
    teacher, account = create_account(
        'TEACHER', data['first_name'], data['last_name'], phone_number=data['phone_number'], email=data['email']
    )
    if data.get('homeroom_id'):
        set_homeroom(actor, teacher, data['homeroom_id'], data['replace'])
    for course in data['courses']:
        assign_course(actor, teacher, course['subject_id'], course['section_ids'], data['replace'] or course['replace'])
    AuditLog.objects.log(actor, 'teacher.register', object_repr=str(teacher), teacher_id=teacher.id)
    return teacher, account


class TeacherSerializer(serializers.ModelSerializer):
    homeroom = serializers.SerializerMethodField()
    courses = serializers.SerializerMethodField()

    class Meta:
        model = get_user_model()
        fields = ['id', 'username', 'first_name', 'last_name', 'phone_number', 'email', 'is_active', 'homeroom', 'courses']

    def get_homeroom(self, obj):
        section = getattr(obj, 'homeroom_section', None)
        return {'id': section.id, 'name': section.name} if section else None

    def get_courses(self, obj):
        return [
            {'id': c.id, 'subject': c.subject_id, 'subject_name': c.subject.name, 'section': c.section_id, 'section_name': c.section.name}
            for c in sorted(obj.subjectteacher_set.all(), key=lambda c: (c.subject.name, c.section.name))
        ]
