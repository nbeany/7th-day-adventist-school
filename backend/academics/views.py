from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response
from core.mixins import ProtectedDestroyMixin
from core.people import search_people
from core.permissions import IsAdmin, IsAdminOrReadOnly
from users.models import User
from . import teachers
from .models import AcademicYear, Term, GradeLevel, Subject, Section, SubjectTeacher
from .serializers import AcademicYearSerializer, TermSerializer, GradeLevelSerializer, SubjectSerializer, SectionSerializer, SubjectTeacherSerializer

class AcademicYearViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    queryset = AcademicYear.objects.all()
    serializer_class = AcademicYearSerializer
    permission_classes = [IsAdminOrReadOnly]

class TermViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    queryset = Term.objects.select_related('academic_year').order_by('-start_date')
    serializer_class = TermSerializer
    permission_classes = [IsAdminOrReadOnly]

class GradeLevelViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    queryset = GradeLevel.objects.all().order_by('level_order')
    serializer_class = GradeLevelSerializer
    permission_classes = [IsAdminOrReadOnly]

from django.db import models

class SubjectViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    queryset = Subject.objects.all().order_by('name')
    serializer_class = SubjectSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not user.is_authenticated:
            return qs.none()
            
        section = self.request.query_params.get('section')
        if user.role == 'TEACHER':
            schedule_filter = models.Q(teacher=user)
            if section:
                schedule_filter &= models.Q(section_id=section)
            scheduled_subject_ids = SubjectTeacher.objects.filter(schedule_filter).values_list('subject_id', flat=True)
            qs = qs.filter(id__in=scheduled_subject_ids).distinct()
        return qs

class SectionViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    queryset = Section.objects.select_related('grade_level', 'homeroom_teacher').order_by('grade_level__level_order', 'name')
    serializer_class = SectionSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not user.is_authenticated:
            return qs.none()
            
        if user.role == 'TEACHER':
            scheduled_section_ids = SubjectTeacher.objects.filter(teacher=user).values_list('section_id', flat=True)
            qs = qs.filter(models.Q(homeroom_teacher=user) | models.Q(id__in=scheduled_section_ids)).distinct()
        return qs

class SubjectTeacherViewSet(mixins.DestroyModelMixin, viewsets.ReadOnlyModelViewSet):
    """Who teaches what. Courses are given out through /teachers/."""
    queryset = SubjectTeacher.objects.select_related('teacher', 'subject', 'section').order_by('id')
    serializer_class = SubjectTeacherSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        qs = super().get_queryset()
        section = self.request.query_params.get('section')
        teacher = self.request.query_params.get('teacher')
        
        if section:
            qs = qs.filter(section_id=section)
        if teacher:
            qs = qs.filter(teacher_id=teacher)
            
        return qs

    def perform_destroy(self, instance):
        teachers.remove_course(self.request.user, instance)


class TeacherViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Register teachers and manage their homeroom class and courses."""
    queryset = User.objects.filter(role='TEACHER').select_related('homeroom_section').prefetch_related(
        'subjectteacher_set__subject', 'subjectteacher_set__section'
    ).order_by('-is_active', 'first_name', 'last_name', 'id')
    serializer_class = teachers.TeacherSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        queryset = super().get_queryset()
        search = self.request.query_params.get('search')
        if search:
            queryset = search_people(queryset, search, ('first_name', 'last_name', 'username', 'email'), ('phone_number',))
        return queryset

    def _input(self, serializer_class):
        serializer = serializer_class(data=self.request.data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    def _active_teacher(self):
        teacher = self.get_object()
        if not teacher.is_active:
            raise ValidationError({'error': 'This account is deactivated. Activate it before giving it classes.'})
        return teacher

    def create(self, request):
        teacher, account = teachers.register_teacher(request.user, self._input(teachers.RegisterTeacherSerializer))
        return Response({'teacher_id': teacher.id, 'accounts': [account]}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def assign(self, request, pk=None):
        teacher, data = self._active_teacher(), self._input(teachers.CourseSerializer)
        teachers.assign_course(request.user, teacher, data['subject_id'], data['section_ids'], data['replace'])
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=True, methods=['post'])
    def homeroom(self, request, pk=None):
        section = None
        if request.data.get('section_id'):
            section = get_object_or_404(Section, pk=request.data['section_id'])
        teacher = self._active_teacher() if section else self.get_object()
        teachers.set_homeroom(request.user, teacher, section, request.data.get('replace') is True)
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=True, methods=['post'])
    def hand_over(self, request, pk=None):
        new = get_object_or_404(User, pk=request.data.get('to_teacher_id'), role='TEACHER', is_active=True)
        return Response({'message': teachers.hand_over(request.user, self.get_object(), new)})
