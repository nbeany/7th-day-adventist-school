"""
Registering families: a student and their guardians in one step.

The office types names and a phone number; usernames, temporary passwords
and the links between people are made here, all together or not at all.
"""
from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from academics.models import Section, Term
from audit.models import AuditLog
from core.people import normalize_phone
from users.services import create_account
from .models import GuardianProfile, StudentEnrollment, StudentGuardianRelation, StudentProfile


class GuardianInputSerializer(serializers.Serializer):
    """Either `guardian_id` (already registered) or the details of a new one."""
    guardian_id = serializers.PrimaryKeyRelatedField(
        queryset=GuardianProfile.objects.select_related('user'), required=False, allow_null=True
    )
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    phone_number = serializers.CharField(max_length=30, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    relationship = serializers.CharField(max_length=50)
    is_primary_contact = serializers.BooleanField(required=False, default=False)
    # A husband and wife may share one phone; the office confirms that.
    allow_shared_phone = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        if attrs.get('guardian_id'):
            return attrs
        if not attrs.get('first_name') or not attrs.get('last_name'):
            raise serializers.ValidationError({'error': "Enter the guardian's first and last name."})
        phone = normalize_phone(attrs.get('phone_number'))
        if phone is None:
            raise serializers.ValidationError({'error': "Enter the guardian's full phone number, for example 0911223344."})
        attrs['phone_number'] = phone
        return attrs


class RegisterStudentSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    gender = serializers.ChoiceField(choices=['M', 'F', 'O'], required=False, allow_null=True, allow_blank=True)
    date_of_birth = serializers.DateField(required=False, allow_null=True)
    address = serializers.CharField(required=False, allow_blank=True, default='')
    medical_notes = serializers.CharField(required=False, allow_blank=True, default='')
    section_id = serializers.PrimaryKeyRelatedField(queryset=Section.objects.all(), required=False, allow_null=True)
    guardians = GuardianInputSerializer(many=True, required=False, default=list)
    allow_duplicate = serializers.BooleanField(required=False, default=False)


def _get_or_create_guardian(data):
    """(guardian, sign-in details or None when they already had an account)"""
    if data.get('guardian_id'):
        return data['guardian_id'], None
    phone = data['phone_number']
    if not data['allow_shared_phone']:
        same = GuardianProfile.objects.filter(user__phone_number__endswith=phone[-9:]).select_related('user').first()
        if same:
            raise ValidationError({
                'error': f'This phone number already belongs to {same.user.get_full_name()}. '
                         'Choose them from the list, or confirm that this is a different person.',
                'code': 'shared_phone',
            })
    user, account = create_account(
        'PARENT', data['first_name'], data['last_name'], phone_number=phone, email=data.get('email', '')
    )
    return GuardianProfile.objects.create(user=user, emergency_contact_number=phone), account


def ensure_one_primary(student_id, preferred=None):
    """Every student with guardians has exactly one primary contact."""
    relations = list(StudentGuardianRelation.objects.filter(student_id=student_id).order_by('-is_primary_contact', 'id'))
    if not relations:
        return
    chosen = preferred.id if preferred else relations[0].id
    StudentGuardianRelation.objects.filter(student_id=student_id).exclude(id=chosen).update(is_primary_contact=False)
    StudentGuardianRelation.objects.filter(id=chosen).update(is_primary_contact=True)


def _link(student, guardian, relationship, is_primary=False):
    relation, created = StudentGuardianRelation.objects.get_or_create(
        student=student, guardian=guardian, defaults={'relationship': relationship}
    )
    if not created:
        raise ValidationError({'error': f'{guardian.user.get_full_name()} is already linked to {student.user.get_full_name()}.'})
    ensure_one_primary(student.id, preferred=relation if is_primary else None)


@transaction.atomic
def add_guardian(actor, student, data):
    """Links a guardian to a student, registering them first if they're new."""
    guardian, account = _get_or_create_guardian(data)
    _link(student, guardian, data['relationship'], data['is_primary_contact'])
    AuditLog.objects.log(
        actor, 'guardian.link', object_repr=f'{guardian} -> {student}', student_id=student.id, guardian_id=guardian.id
    )
    return account


@transaction.atomic
def register_student(actor, data):
    """Student, class and guardians. Returns (student, new sign-in details)."""
    if data.get('date_of_birth') and not data['allow_duplicate'] and StudentProfile.objects.filter(
        user__first_name__iexact=data['first_name'], user__last_name__iexact=data['last_name'],
        date_of_birth=data['date_of_birth']
    ).exists():
        raise ValidationError({
            'error': f"{data['first_name']} {data['last_name']} with this date of birth is already registered.",
            'code': 'duplicate_student',
        })

    user, account = create_account('STUDENT', data['first_name'], data['last_name'])
    student = StudentProfile.objects.create(
        user=user, gender=data.get('gender') or None, date_of_birth=data.get('date_of_birth'),
        address=data['address'], medical_notes=data['medical_notes']
    )
    accounts = [account]

    if data.get('section_id'):
        term = Term.objects.filter(is_active=True).first()
        if term is None:
            raise ValidationError({'error': 'Set the current term on the Academics page before choosing a class.'})
        StudentEnrollment.objects.create(student=student, section=data['section_id'], term=term)

    for guardian in data['guardians']:
        guardian_account = add_guardian(actor, student, guardian)
        if guardian_account:
            accounts.append(guardian_account)

    AuditLog.objects.log(
        actor, 'student.register', object_repr=str(student), student_id=student.id, guardians=len(data['guardians'])
    )
    return student, accounts
