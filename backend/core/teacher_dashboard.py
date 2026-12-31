from collections import defaultdict

from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from academics.models import Section, SubjectTeacher, Term
from attendance.models import AttendanceRecord
from grades.models import Assignment, Grade, ResultPublication
from sis.models import StudentEnrollment
from timetable.models import ClassSchedule

DAYS = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN']


class TeacherDashboardView(APIView):
    """What the signed-in teacher has to do today."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        today = timezone.localdate()
        term = Term.objects.filter(is_active=True).first()
        courses = list(SubjectTeacher.objects.filter(teacher=request.user).select_related('subject', 'section')
                       .order_by('section__grade_level__level_order', 'section__name', 'subject__name'))
        homeroom = Section.objects.filter(homeroom_teacher=request.user).first()
        section_ids = {c.section_id for c in courses} | ({homeroom.id} if homeroom else set())

        roster = defaultdict(set)
        assignments = defaultdict(list)
        scored = defaultdict(set)
        locked = set()
        if term:
            for section_id, student_id in StudentEnrollment.objects.filter(
                term=term, section__in=section_ids, status__in=('ACTIVE', 'COMPLETED')
            ).values_list('section_id', 'student_id'):
                roster[section_id].add(student_id)
            for a_id, section_id, subject_id in Assignment.objects.filter(
                term=term, section__in=section_ids
            ).order_by().values_list('id', 'section_id', 'subject_id'):
                assignments[section_id, subject_id].append(a_id)
            mine = [a for c in courses for a in assignments[c.section_id, c.subject_id]]
            for a_id, student_id in Grade.objects.filter(assignment__in=mine).values_list('assignment_id', 'student_id'):
                scored[a_id].add(student_id)
            locked = set(ResultPublication.objects.filter(
                term=term, section__in=section_ids, is_locked=True
            ).values_list('section_id', flat=True))

        return Response({
            'date': today.isoformat(),
            'term': term.name if term else None,
            'homeroom': {
                'section_id': homeroom.id,
                'section_name': homeroom.name,
                'students': len(roster[homeroom.id]),
                'is_school_day': bool(term and term.start_date <= today <= term.end_date and today.weekday() < 5),
                'marked_today': AttendanceRecord.objects.filter(section=homeroom, date=today).exists(),
            } if homeroom else None,
            'today': [
                {
                    'id': s.id, 'period': s.period.name, 'start_time': s.period.start_time.strftime('%H:%M'),
                    'end_time': s.period.end_time.strftime('%H:%M'), 'subject': s.subject.name,
                    'section': s.section.name, 'room': s.room_number,
                } for s in ClassSchedule.objects.filter(teacher=request.user, day_of_week=DAYS[today.weekday()])
                .select_related('period', 'subject', 'section').order_by('period__start_time')
            ],
            'courses': [
                {
                    'id': c.id, 'section_id': c.section_id, 'section_name': c.section.name,
                    'subject_id': c.subject_id, 'subject_name': c.subject.name,
                    'students': len(roster[c.section_id]),
                    'assignments': len(assignments[c.section_id, c.subject_id]),
                    'missing_scores': sum(len(roster[c.section_id] - scored[a]) for a in assignments[c.section_id, c.subject_id]),
                    'is_locked': c.section_id in locked,
                } for c in courses
            ],
        })
