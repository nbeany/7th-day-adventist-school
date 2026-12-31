from django.db import transaction
from django.utils.dateparse import parse_date
from rest_framework import serializers, viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from core.mixins import ProtectedDestroyMixin
from core.people import search_people
from core.permissions import IsAdmin, IsAdminOrReadOnly, is_admin
from core.scoping import scope_to_user
from academics.models import Section, Term
from . import registration, services
from .models import AcademicDecision, StudentProfile, GuardianProfile, StudentGuardianRelation, StudentEnrollment
from .serializers import (
    StudentProfileSerializer,
    GuardianProfileSerializer,
    StudentGuardianRelationSerializer,
    StudentEnrollmentSerializer
)


def filter_by_params(queryset, params, fields):
    """Applies ?name=value filters; {param: lookup}. A non-numeric id is a
    400 rather than a server error."""
    for param, lookup in fields.items():
        value = params.get(param)
        if value:
            if lookup.endswith('_id') and not value.isdigit():
                raise ValidationError({'error': f'{param} must be a number.'})
            queryset = queryset.filter(**{lookup: value})
    return queryset


class StudentProfileViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    protected_hint = 'Withdraw the student instead, which keeps their history.'
    queryset = StudentProfile.objects.all().select_related('user').prefetch_related(
        # The guardian serializer lists each guardian's other children too.
        'guardian_relations__guardian__user', 'guardian_relations__guardian__student_relations__student__user',
        'enrollments__section', 'enrollments__term', 'enrollments__student__user'
    ).order_by('id')
    serializer_class = StudentProfileSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        queryset = scope_to_user(super().get_queryset(), self.request.user, student_field='')
        queryset = filter_by_params(queryset, self.request.query_params, {'status': 'status'})
        search = self.request.query_params.get('search')
        if search:
            queryset = search_people(queryset, search, ('user__first_name', 'user__last_name', 'user__username'))
        return queryset

    @action(detail=False, methods=['post'], permission_classes=[IsAdmin])
    def register_family(self, request):
        """The student, their class and their guardians in one step."""
        serializer = registration.RegisterStudentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        student, accounts = registration.register_student(request.user, serializer.validated_data)
        return Response({'student_id': student.id, 'accounts': accounts}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], permission_classes=[IsAdmin])
    def add_guardian(self, request, pk=None):
        serializer = registration.GuardianInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        account = registration.add_guardian(request.user, self.get_object(), serializer.validated_data)
        return Response({'accounts': [account] if account else []}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], permission_classes=[IsAdmin])
    def withdraw(self, request, pk=None):
        student = self.get_object()
        if student.status != 'ACTIVE':
            return Response({"error": "This student has already left."}, status=status.HTTP_400_BAD_REQUEST)
        left_on = None
        if request.data.get('left_on'):
            try:
                left_on = parse_date(request.data['left_on'])
            except (TypeError, ValueError):
                pass
            if left_on is None:
                return Response({"error": "left_on must be a date (YYYY-MM-DD)."}, status=status.HTTP_400_BAD_REQUEST)
        services.withdraw_student(
            request.user, student, reason=request.data.get('reason', ''), left_on=left_on,
            deactivate_account=request.data.get('deactivate_account', True) is not False
        )
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=True, methods=['post'], permission_classes=[IsAdmin])
    def readmit(self, request, pk=None):
        student = self.get_object()
        if student.status == 'ACTIVE':
            return Response({"error": "This student is already active."}, status=status.HTTP_400_BAD_REQUEST)
        services.readmit_student(request.user, student)
        return Response(self.get_serializer(self.get_object()).data)


class GuardianProfileViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    queryset = GuardianProfile.objects.all().select_related('user').prefetch_related('student_relations__student__user').order_by('id')
    serializer_class = GuardianProfileSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user

        if not user.is_authenticated:
            return queryset.none()

        if not is_admin(user):
            if user.role == 'PARENT':
                queryset = queryset.filter(user=user)
            else:
                # Guardians of the students this teacher or student may see.
                students = scope_to_user(StudentProfile.objects.all(), user, student_field='')
                queryset = queryset.filter(
                    id__in=StudentGuardianRelation.objects.filter(student__in=students).values('guardian_id')
                )

        search = self.request.query_params.get('search')
        if search:
            queryset = search_people(
                queryset, search, ('user__first_name', 'user__last_name', 'user__username', 'user__email'),
                phone_fields=('user__phone_number', 'emergency_contact_number')
            )
        return queryset


class StudentGuardianRelationViewSet(viewsets.ModelViewSet):
    queryset = StudentGuardianRelation.objects.all().order_by('id')
    serializer_class = StudentGuardianRelationSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user

        if not user.is_authenticated:
            return queryset.none()

        if user.role == 'PARENT' and not is_admin(user):
            queryset = queryset.filter(guardian__user=user)
        else:
            queryset = scope_to_user(queryset, user)
        return queryset

    # Whatever changes, each student keeps exactly one primary contact.
    @transaction.atomic
    def perform_create(self, serializer):
        relation = serializer.save()
        registration.ensure_one_primary(relation.student_id, relation if relation.is_primary_contact else None)

    @transaction.atomic
    def perform_update(self, serializer):
        old_student_id = serializer.instance.student_id
        relation = serializer.save()
        registration.ensure_one_primary(relation.student_id, relation if relation.is_primary_contact else None)
        if old_student_id != relation.student_id:
            registration.ensure_one_primary(old_student_id)

    @transaction.atomic
    def perform_destroy(self, instance):
        instance.delete()
        registration.ensure_one_primary(instance.student_id)


class PromoteSerializer(serializers.Serializer):
    from_section_id = serializers.IntegerField()
    to_term_id = serializers.PrimaryKeyRelatedField(queryset=Term.objects.all())
    to_section_id = serializers.PrimaryKeyRelatedField(queryset=Section.objects.all(), required=False, allow_null=True)
    repeat_section_id = serializers.PrimaryKeyRelatedField(queryset=Section.objects.all(), required=False, allow_null=True)
    student_ids = serializers.ListField(child=serializers.IntegerField(), required=False)
    decisions = serializers.DictField(
        child=serializers.ChoiceField(choices=AcademicDecision.Decision.choices), required=False
    )


class StudentEnrollmentViewSet(viewsets.ModelViewSet):
    queryset = StudentEnrollment.objects.select_related('student__user', 'section', 'term').order_by(
        'student__user__first_name', 'student__user__last_name', 'id'
    )
    serializer_class = StudentEnrollmentSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        queryset = scope_to_user(super().get_queryset(), self.request.user)
        params = self.request.query_params
        queryset = filter_by_params(queryset, params, {
            'section': 'section_id', 'term': 'term_id', 'student': 'student_id', 'status': 'status'
        })
        if params.get('roster') == 'true':
            # Everyone who belongs to the class in that term, including
            # after they have moved on to the next one.
            queryset = queryset.filter(status__in=('ACTIVE', 'COMPLETED'))
        return queryset

    def perform_destroy(self, instance):
        used = {'student_id': instance.student_id, 'section_id': instance.section_id, 'term_id': instance.term_id}
        from attendance.models import AttendanceRecord
        from grades.models import Grade, TermGrade
        if (
            AttendanceRecord.objects.filter(**used).exists() or TermGrade.objects.filter(**used).exists()
            or Grade.objects.filter(
                student_id=instance.student_id, assignment__section_id=instance.section_id,
                assignment__term_id=instance.term_id
            ).exists()
        ):
            raise ValidationError({
                'error': 'This enrollment already has attendance or grades. Change its status to Withdrawn instead.'
            })
        instance.delete()

    @action(detail=False, methods=['get'], permission_classes=[IsAdmin])
    def promotion_preview(self, request):
        section_id = request.query_params.get('section_id', '')
        if not section_id.isdigit():
            return Response({"error": "section_id is required"}, status=status.HTTP_400_BAD_REQUEST)
        year, rows = services.promotion_preview(section_id)
        return Response({'academic_year': year.name if year else None, 'students': rows})

    @action(detail=False, methods=['post'], permission_classes=[IsAdmin])
    def promote(self, request):
        """
        Year-end promotion for one class. Each student is promoted, repeats
        or graduates, by `decisions` ({student_id: decision}) or, without
        one, by the school's pass rules. Students with an incomplete result
        and no decision are left where they are and reported as skipped.
        Old enrollments become COMPLETED so history stays attached to them.
        """
        serializer = PromoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            decisions = {int(k): v for k, v in data.get('decisions', {}).items()}
        except ValueError:
            return Response({"error": "decisions must be keyed by student id."}, status=status.HTTP_400_BAD_REQUEST)

        from_section = Section.objects.filter(id=data['from_section_id']).first()
        if from_section is None:
            return Response({"error": "Class not found."}, status=status.HTTP_404_NOT_FOUND)
        to_term = data['to_term_id']
        year, rows = services.promotion_preview(from_section.id)
        if year is None:
            return Response({"error": "This class has no active students."}, status=status.HTTP_400_BAD_REQUEST)
        if to_term.start_date <= year.start_date or to_term.academic_year_id == year.id:
            return Response(
                {"error": f"Promotion needs a term in a later academic year than {year.name}. "
                          "To continue in the same year, use 'Start next term' instead."},
                status=status.HTTP_400_BAD_REQUEST
            )

        chosen = {decisions.get(r['student_id']) or r['suggested'] for r in rows}
        if 'PROMOTED' in chosen and not data.get('to_section_id'):
            return Response({"error": "Choose the class for promoted students."}, status=status.HTTP_400_BAD_REQUEST)

        applied, skipped = services.promote_section(
            request.user, from_section.id, to_term,
            to_section=data.get('to_section_id'), repeat_section=data.get('repeat_section_id') or from_section,
            decisions=decisions, student_ids=data.get('student_ids')
        )
        message = f"Processed {len(applied)} student(s)."
        if skipped:
            message += f" {len(skipped)} skipped: their yearly result is incomplete and needs a decision."
        return Response({
            "message": message,
            "promoted_student_ids": [sid for sid, decision in applied.items() if decision == 'PROMOTED'],
            "decisions": applied,
            "skipped_student_ids": skipped,
        })

    @action(detail=False, methods=['post'], permission_classes=[IsAdmin])
    def roll_over(self, request):
        """Starts the next term of the same year with the same classes."""
        terms = {t.id: t for t in Term.objects.all()}
        from_term = terms.get(request.data.get('from_term_id'))
        to_term = terms.get(request.data.get('to_term_id'))
        if not from_term or not to_term:
            return Response({"error": "from_term_id and to_term_id are required"}, status=status.HTTP_400_BAD_REQUEST)
        if from_term.academic_year_id != to_term.academic_year_id or to_term.start_date <= from_term.start_date:
            return Response(
                {"error": "Choose a later term in the same academic year. For a new year, use promotion."},
                status=status.HTTP_400_BAD_REQUEST
            )
        count = services.roll_over_term(request.user, from_term, to_term, request.data.get('section_id'))
        return Response({"message": f"Enrolled {count} student(s) in {to_term.name}.", "count": count})
