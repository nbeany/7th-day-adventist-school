import io
import zipfile

from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q
from django.http import HttpResponse
from django.utils.text import slugify
from rest_framework import mixins, viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from academics.models import AcademicYear, Section, Subject, Term
from attendance.models import AttendanceRecord
from audit.models import AuditLog
from core.csv_export import csv_response
from core.mixins import ProtectedDestroyMixin
from core.permissions import IsAdmin, IsAdminOrTeacherReadOnly, is_admin, teacher_has_section_access
from core.scoping import is_family, scope_to_user
from schools.models import SchoolConfig
from sis.models import StudentProfile
from .models import Assignment, ConductRecord, Grade, ResultPublication, TermGrade
from .report_cards import render_pdf, report_card_contexts, student_section_id
from .serializers import (
    AssignmentSerializer, BulkConductSerializer, BulkGradeSerializer, GradeSerializer, TermGradeSerializer, check_score
)
from .services import (
    check_can_edit_results, compute_term_grades, display_score, publication_problems, ranked_count,
    refresh_term_grades, roster_ids, set_publication, term_results, yearly_results
)


def required_ids(source, *names):
    """Integer ids from query params or a request body, or a clear 400."""
    values = []
    for name in names:
        try:
            values.append(int(source.get(name)))
        except (TypeError, ValueError):
            raise ValidationError({'error': f"{' and '.join(names)} are required" if len(names) > 1 else f'{names[0]} is required'})
    return values


def filter_ids(queryset, params, *names):
    for name in names:
        value = params.get(name)
        if value:
            if not value.isdigit():
                raise ValidationError({'error': f'{name} must be a number.'})
            queryset = queryset.filter(**{f'{name}_id': value})
    return queryset


class AssignmentViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    queryset = Assignment.objects.all().select_related('subject', 'section', 'term').annotate(grade_count=Count('grades'))
    serializer_class = AssignmentSerializer
    permission_classes = [IsAdminOrTeacherReadOnly]
    protected_hint = 'Clear its scores first.'

    def get_queryset(self):
        params = self.request.query_params
        queryset = filter_ids(super().get_queryset(), params, 'section', 'subject', 'term')
        if params.get('student'):
            student_id, = required_ids(params, 'student')
            enrollments = StudentProfile.objects.filter(id=student_id).values_list('enrollments__section_id', flat=True)
            if params.get('term'):
                enrollments = enrollments.filter(enrollments__term_id=params['term'])
            queryset = queryset.filter(section_id__in=enrollments)
        return queryset

    def perform_create(self, serializer):
        data = serializer.validated_data
        check_can_edit_results(self.request.user, data['section'].id, data['term'].id, data['subject'].id)
        serializer.save()

    @transaction.atomic
    def perform_update(self, serializer):
        old = serializer.instance
        check_can_edit_results(self.request.user, old.section_id, old.term_id, old.subject_id)
        data = serializer.validated_data
        check_can_edit_results(
            self.request.user, data.get('section', old.section).id, data.get('term', old.term).id,
            data.get('subject', old.subject).id
        )
        new = serializer.save()
        refresh_term_grades(new.section_id, new.subject_id, new.term_id)

    @transaction.atomic
    def perform_destroy(self, instance):
        check_can_edit_results(self.request.user, instance.section_id, instance.term_id, instance.subject_id)
        instance.delete()
        refresh_term_grades(instance.section_id, instance.subject_id, instance.term_id)


class GradeViewSet(viewsets.ModelViewSet):
    queryset = Grade.objects.all().select_related('student__user', 'assignment').order_by('id')
    serializer_class = GradeSerializer
    permission_classes = [IsAdminOrTeacherReadOnly]

    def get_queryset(self):
        queryset = scope_to_user(super().get_queryset(), self.request.user)
        return filter_ids(queryset, self.request.query_params, 'assignment', 'student')

    def _check(self, assignment):
        check_can_edit_results(self.request.user, assignment.section_id, assignment.term_id, assignment.subject_id)

    def _changed(self, action_name, grade):
        a = grade.assignment
        refresh_term_grades(a.section_id, a.subject_id, a.term_id)
        AuditLog.objects.log(
            self.request.user, action_name, object_repr=str(grade)[:255],
            assignment_id=a.id, student_id=grade.student_id,
            score=None if grade.score is None else str(grade.score)
        )

    @transaction.atomic
    def perform_create(self, serializer):
        self._check(serializer.validated_data['assignment'])
        self._changed('grade.update', serializer.save())

    @transaction.atomic
    def perform_update(self, serializer):
        old = serializer.instance.assignment
        self._check(old)
        self._check(serializer.validated_data.get('assignment', old))
        self._changed('grade.update', serializer.save())
        refresh_term_grades(old.section_id, old.subject_id, old.term_id)

    @transaction.atomic
    def perform_destroy(self, instance):
        self._check(instance.assignment)
        instance.delete()
        self._changed('grade.delete', instance)

    @action(detail=False, methods=['post'])
    def bulk_update(self, request):
        serializer = BulkGradeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        entries = {e['student_id']: e for e in serializer.validated_data['grades']}

        assignment = Assignment.objects.select_related('section', 'subject').filter(
            pk=serializer.validated_data['assignment_id']
        ).first()
        if assignment is None:
            return Response({"error": "Assignment not found"}, status=status.HTTP_404_NOT_FOUND)
        self._check(assignment)

        roster = roster_ids(assignment.section_id, assignment.term_id)
        # Clearing is allowed for anyone, so a stray grade can be removed.
        to_save = {sid: e for sid, e in entries.items() if e['is_excused'] or e['score'] is not None}
        outsiders = set(to_save) - roster
        if outsiders:
            return Response(
                {"error": f"{len(outsiders)} student(s) are not enrolled in this class for this term."},
                status=status.HTTP_400_BAD_REQUEST
            )
        names = {
            s.id: s.user.get_full_name() or s.user.username
            for s in StudentProfile.objects.filter(id__in=to_save).select_related('user')
        }
        for student_id, entry in to_save.items():
            if not entry['is_excused']:
                check_score(entry['score'], assignment, f"{names[student_id]}'s")

        with transaction.atomic():
            Grade.objects.bulk_create(
                [
                    Grade(
                        student_id=student_id, assignment=assignment, is_excused=e['is_excused'],
                        score=None if e['is_excused'] else e['score'], comment=e['comment'] or ''
                    )
                    for student_id, e in to_save.items()
                ],
                update_conflicts=True, unique_fields=['student', 'assignment'],
                update_fields=['score', 'is_excused', 'comment']
            )
            Grade.objects.filter(assignment=assignment, student_id__in=set(entries) - set(to_save)).delete()
            refresh_term_grades(assignment.section_id, assignment.subject_id, assignment.term_id)
            AuditLog.objects.log(
                request.user, 'grade.bulk_update', object_repr=str(assignment),
                assignment_id=assignment.id, student_count=len(to_save)
            )
        return Response({"message": "Grades saved successfully"})


class TermGradeViewSet(mixins.RetrieveModelMixin, mixins.UpdateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """
    Term results. Final scores are only ever produced by compute(), so there
    is no create or delete, and an update can change just the comment.
    Students and guardians see a class's results once they are published.
    """
    queryset = TermGrade.objects.all().select_related('student__user', 'subject', 'section', 'term').order_by('id')
    serializer_class = TermGradeSerializer
    permission_classes = [IsAdminOrTeacherReadOnly]

    def get_queryset(self):
        queryset = scope_to_user(super().get_queryset(), self.request.user)
        if is_family(self.request.user):
            queryset = queryset.filter(Exists(ResultPublication.objects.filter(
                section_id=OuterRef('section_id'), term_id=OuterRef('term_id'), is_published=True
            )))
        return filter_ids(queryset, self.request.query_params, 'student', 'term', 'section', 'subject')

    def perform_update(self, serializer):
        instance = serializer.instance
        check_can_edit_results(self.request.user, instance.section_id, instance.term_id, instance.subject_id)
        serializer.save()

    def _visible_student(self, student_id):
        """The student, if this user may see their results, else a 403/404."""
        student = StudentProfile.objects.filter(id=student_id).select_related('user').first()
        if student is None:
            return None, Response({"error": "Student not found."}, status=status.HTTP_404_NOT_FOUND)
        if not scope_to_user(StudentProfile.objects.filter(id=student_id), self.request.user, '').exists():
            return None, Response(
                {"error": "You can only view your own (or your children's) results."}, status=status.HTTP_403_FORBIDDEN
            )
        return student, None

    def _hidden(self, section_id, term_id):
        """True when results exist but this user must wait for publication."""
        return is_family(self.request.user) and not ResultPublication.objects.filter(
            section_id=section_id, term_id=term_id, is_published=True
        ).exists()

    @action(detail=False, methods=['get'])
    def export(self, request):
        rows = (
            [f"{g.student.user.first_name} {g.student.user.last_name}", g.subject.name, g.term.name,
             'Incomplete' if g.final_score is None else g.final_score, g.letter_grade]
            for g in self.get_queryset()
        )
        return csv_response('term_grades_export.csv', ['Student', 'Subject', 'Term', 'Score', 'Letter Grade'], rows)

    @action(detail=False, methods=['post'])
    def compute(self, request):
        """Compute term grades from individual assignment grades."""
        section_id, subject_id, term_id = required_ids(request.data, 'section_id', 'subject_id', 'term_id')
        check_can_edit_results(request.user, section_id, term_id, subject_id)
        if not Assignment.objects.filter(section_id=section_id, subject_id=subject_id, term_id=term_id).exists():
            return Response({"error": "No assignments found"}, status=status.HTTP_404_NOT_FOUND)

        with transaction.atomic():
            results = compute_term_grades(section_id, subject_id, term_id)
            AuditLog.objects.log(
                request.user, 'term_grade.compute', object_repr=f"section={section_id} subject={subject_id} term={term_id}",
                section_id=section_id, subject_id=subject_id, term_id=term_id, student_count=len(results)
            )
        incomplete = sum(1 for r in results if r.final_score is None)
        message = f"Computed term grades for {len(results)} students"
        if incomplete:
            message += f" ({incomplete} incomplete: a score is missing)"
        return Response({"message": message, "incomplete": incomplete, "results": [
            {
                'student_id': r.student_id,
                'final_score': None if r.final_score is None else float(r.final_score),
                'letter_grade': r.letter_grade,
            } for r in results
        ]})

    @action(detail=False, methods=['get'])
    def summary(self, request):
        student_id, term_id = required_ids(request.query_params, 'student_id', 'term_id')
        _, error = self._visible_student(student_id)
        if error:
            return error

        nothing = {"overall_average": None, "overall_display": None, "rank": None, "total_students": 0, "complete": False}
        section_id = student_section_id(student_id, term_id)
        if section_id is None:
            return Response({**nothing, "published": True})
        if self._hidden(section_id, term_id):
            return Response({**nothing, "published": False})

        results = term_results(section_id, term_id)
        mine = results.get(student_id)
        if mine is None:
            return Response({**nothing, "published": True})
        return Response({
            "overall_average": None if mine['average'] is None else float(mine['average']),
            "overall_display": display_score(mine['average'], SchoolConfig.current().grading_scale) if mine['complete'] else 'Incomplete',
            "rank": mine['rank'],
            "total_students": ranked_count(results),
            "complete": mine['complete'],
            "published": True,
        })

    @action(detail=False, methods=['get'])
    def yearly(self, request):
        """One student's average per term and for the year. A term that isn't
        published yet is blank for students and guardians."""
        student_id, year_id = required_ids(request.query_params, 'student_id', 'academic_year_id')
        _, error = self._visible_student(student_id)
        if error:
            return error
        year = AcademicYear.objects.filter(id=year_id).first()
        if year is None:
            return Response({"error": "Academic year not found."}, status=status.HTTP_404_NOT_FOUND)

        result = yearly_results([student_id], year)[student_id]
        hidden = {
            t['term_id'] for t in result['terms'] if self._hidden(student_section_id(student_id, t['term_id']), t['term_id'])
        }
        scale = SchoolConfig.current().grading_scale
        visible = result['complete'] and not hidden
        decision = None
        if visible:
            row = StudentProfile.objects.get(id=student_id).decisions.filter(academic_year=year).first()
            decision = row.get_decision_display() if row else None
        return Response({
            'academic_year': year.name,
            'terms': [
                {
                    'term_id': t['term_id'], 'term_name': t['term_name'],
                    'display': display_score(t['average'], scale) if t['complete'] and t['term_id'] not in hidden else None,
                } for t in result['terms']
            ],
            'average': float(result['average']) if visible else None,
            'display': display_score(result['average'], scale) if visible else None,
            'failed_subjects': result['failed_subjects'] if visible else [],
            'decision': decision,
        })

    @action(detail=False, methods=['get'])
    def class_results(self, request):
        """The whole class on one page: every subject, average, rank,
        attendance and conduct, plus what still blocks publication."""
        section_id, term_id = required_ids(request.query_params, 'section_id', 'term_id')
        section = Section.objects.filter(id=section_id).first()
        if section is None or not teacher_has_section_access(request.user, section_id):
            return Response({"error": "You are not assigned to this class."}, status=status.HTTP_403_FORBIDDEN)

        results = term_results(section_id, term_id)
        scale = SchoolConfig.current().grading_scale
        grades = {}
        for g in TermGrade.objects.filter(section_id=section_id, term_id=term_id):
            grades.setdefault(g.student_id, {})[g.subject_id] = {
                'id': g.id, 'display': display_score(g.final_score, scale), 'letter_grade': g.letter_grade,
                'comment': g.teacher_comment,
            }
        conduct = {c.student_id: c for c in ConductRecord.objects.filter(term_id=term_id, student_id__in=results)}
        absences = dict(
            AttendanceRecord.objects.filter(term_id=term_id, student_id__in=results, status='ABSENT')
            .order_by().values_list('student_id').annotate(Count('id'))
        )
        state = ResultPublication.objects.filter(section_id=section_id, term_id=term_id).first()
        return Response({
            'subjects': [
                {'id': s.id, 'name': s.name} for s in
                Subject.objects.filter(id__in={sid for row in grades.values() for sid in row}).order_by('name')
            ],
            'students': [
                {
                    'student_id': s.id,
                    'student_name': s.user.get_full_name() or s.user.username,
                    'grades': grades.get(s.id, {}),
                    'average': display_score(results[s.id]['average'], scale) if results[s.id]['complete'] else 'Incomplete',
                    'rank': results[s.id]['rank'],
                    'absences': absences.get(s.id, 0),
                    'conduct': conduct[s.id].conduct if s.id in conduct else '',
                    'remark': conduct[s.id].remark if s.id in conduct else '',
                }
                for s in StudentProfile.objects.filter(id__in=results).select_related('user')
                .order_by('user__first_name', 'user__last_name')
            ],
            'is_locked': bool(state and state.is_locked),
            'is_published': bool(state and state.is_published),
            'can_edit_conduct': is_admin(request.user) or section.homeroom_teacher_id == request.user.id,
            'problems': publication_problems(section_id, term_id),
        })

    @action(detail=False, methods=['post'])
    def save_conduct(self, request):
        """Conduct and general remark, by the homeroom teacher or an admin."""
        serializer = BulkConductSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        section = Section.objects.filter(id=data['section_id']).first()
        if section is None or not (is_admin(request.user) or section.homeroom_teacher_id == request.user.id):
            return Response(
                {"error": "Only the homeroom teacher can enter conduct for this class."}, status=status.HTTP_403_FORBIDDEN
            )
        check_can_edit_results(request.user, section.id, data['term_id'])
        records = {r['student_id']: r for r in data['records']}
        if set(records) - set(term_results(section.id, data['term_id'])):
            return Response({"error": "Some students are not in this class."}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            ConductRecord.objects.bulk_create(
                [ConductRecord(student_id=sid, term_id=data['term_id'], conduct=r['conduct'], remark=r['remark'])
                 for sid, r in records.items()],
                update_conflicts=True, unique_fields=['student', 'term'], update_fields=['conduct', 'remark']
            )
            AuditLog.objects.log(
                request.user, 'conduct.bulk_update', object_repr=str(section), section_id=section.id,
                term_id=data['term_id'], student_count=len(records)
            )
        return Response({"message": "Conduct saved successfully"})

    @action(detail=False, methods=['get'])
    def state(self, request):
        section_id, term_id = required_ids(request.query_params, 'section_id', 'term_id')
        state = ResultPublication.objects.filter(section_id=section_id, term_id=term_id).first()
        return Response({"is_locked": bool(state and state.is_locked), "is_published": bool(state and state.is_published)})

    @action(detail=False, methods=['post'], permission_classes=[IsAdmin])
    def set_state(self, request):
        """Lock, unlock, publish or unpublish a class's results. Publishing
        unfinished results needs `force`."""
        section_id, term_id = required_ids(request.data, 'section_id', 'term_id')
        action_name = request.data.get('action')
        if action_name not in ('lock', 'unlock', 'publish', 'unpublish'):
            return Response({"error": "action must be lock, unlock, publish or unpublish."}, status=status.HTTP_400_BAD_REQUEST)
        section, term = Section.objects.filter(id=section_id).first(), Term.objects.filter(id=term_id).first()
        if not section or not term:
            return Response({"error": "Class or term not found."}, status=status.HTTP_404_NOT_FOUND)
        if action_name == 'publish' and request.data.get('force') is not True:
            problems = publication_problems(section_id, term_id)
            if problems:
                return Response(
                    {"error": "These results aren't finished yet.", "problems": problems}, status=status.HTTP_409_CONFLICT
                )
        if action_name == 'unlock' and ResultPublication.objects.filter(
            section=section, term=term, is_published=True
        ).exists():
            return Response(
                {"error": "Unpublish the results before unlocking them, so families never see scores change."},
                status=status.HTTP_400_BAD_REQUEST
            )
        state = set_publication(request.user, section, term, action_name)
        return Response({"is_locked": state.is_locked, "is_published": state.is_published})

    @action(detail=False, methods=['get'])
    def generate_report_card(self, request):
        student_id, term_id = required_ids(request.query_params, 'student_id', 'term_id')
        student, error = self._visible_student(student_id)
        if error:
            return error
        term = Term.objects.filter(id=term_id).select_related('academic_year').first()
        section_id = student_section_id(student_id, term_id)
        contexts = report_card_contexts(section_id, term, [student_id]) if section_id else []
        if not contexts:
            return Response({"error": "No grades found for this student and term"}, status=status.HTTP_404_NOT_FOUND)
        if self._hidden(section_id, term_id):
            return Response({"error": "These results have not been published yet."}, status=status.HTTP_403_FORBIDDEN)

        response = HttpResponse(render_pdf('grades/report_card.html', contexts[0]), content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="report_card_{student.user.username}_{slugify(term.name)}.pdf"'
        return response

    @action(detail=False, methods=['get'])
    def generate_section_report_cards(self, request):
        """Admin/teacher-only: every student's report card for a section
        and term, bundled into one zip. Skips students with no grades yet
        rather than failing the whole batch."""
        section_id, term_id = required_ids(request.query_params, 'section_id', 'term_id')
        if not teacher_has_section_access(request.user, section_id):
            return Response(
                {"error": "You are not the homeroom or a subject teacher for this section."},
                status=status.HTTP_403_FORBIDDEN
            )
        term = Term.objects.filter(id=term_id).select_related('academic_year').first()
        contexts = report_card_contexts(section_id, term) if term else []
        if not contexts:
            return Response({"error": "No grades found for this section and term"}, status=status.HTTP_404_NOT_FOUND)

        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
            for context in contexts:
                filename = f'report_card_{context["student"].user.username}_{slugify(term.name)}.pdf'
                zf.writestr(filename, render_pdf('grades/report_card.html', context))

        response = HttpResponse(zip_buffer.getvalue(), content_type='application/zip')
        response['Content-Disposition'] = f'attachment; filename="report_cards_section_{section_id}_term_{term_id}.zip"'
        return response
