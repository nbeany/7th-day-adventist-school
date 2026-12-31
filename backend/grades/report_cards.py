"""Everything a report card shows, gathered once per class rather than once
per student."""
import base64

from django.conf import settings
from django.db.models import Count, Q
from django.template.loader import render_to_string
from attendance.models import AttendanceRecord
from schools.models import SchoolConfig
from sis.models import AcademicDecision, StudentEnrollment, StudentProfile
from .models import ConductRecord, TermGrade
from .services import display_score, ranked_count, term_results, yearly_results


def _as_base64(field_file):
    """An uploaded image's contents, read through its storage so it works on
    local disk and S3 alike. '' when there is none."""
    if not field_file:
        return ''
    try:
        with field_file.open('rb') as f:
            return base64.b64encode(f.read()).decode()
    except OSError:
        return ''


def school_branding():
    config = SchoolConfig.current()
    logo = _as_base64(config.logo)
    if not logo:
        default_logo = settings.BASE_DIR / 'media' / 'logo.png'
        if default_logo.exists():
            logo = base64.b64encode(default_logo.read_bytes()).decode()
    custom = config.has_custom_colors
    return {
        'school_name': config.display_name,
        'grading_scale': config.grading_scale,
        'primary_color': config.primary_color if custom else '#0d9488',
        'secondary_color': config.secondary_color if custom else '#d97706',
        'logo_base64': logo,
        'signature_base64': _as_base64(config.principal_signature),
    }


def student_section_id(student_id, term_id):
    """The class whose results make up this student's report card."""
    with_grades = list(TermGrade.objects.filter(student_id=student_id, term_id=term_id).order_by()
                       .values_list('section_id', flat=True).distinct())
    current = StudentEnrollment.objects.filter(
        student_id=student_id, term_id=term_id, status__in=('ACTIVE', 'COMPLETED'), section_id__in=with_grades
    ).values_list('section_id', flat=True).first()
    return current or (with_grades[0] if with_grades else None)


def report_card_contexts(section_id, term, student_ids=None):
    """Template contexts for a class (or some of its students), in name order.
    Students without any term grade are left out."""
    grades = TermGrade.objects.filter(section_id=section_id, term=term).select_related('subject').order_by('subject__name')
    if student_ids is not None:
        grades = grades.filter(student_id__in=student_ids)
    by_student = {}
    for grade in grades:
        by_student.setdefault(grade.student_id, []).append(grade)
    if not by_student:
        return []

    branding = school_branding()
    scale = branding['grading_scale']
    results = term_results(section_id, term.id)
    attendance = {
        row['student_id']: row for row in
        AttendanceRecord.objects.filter(term=term, student_id__in=by_student).order_by().values('student_id').annotate(
            total=Count('id'), **{s.lower(): Count('id', filter=Q(status=s)) for s in ('ABSENT', 'LATE', 'EXCUSED')}
        )
    }
    conduct = {c.student_id: c for c in ConductRecord.objects.filter(term=term, student_id__in=by_student)}

    # The year's last term also carries the yearly result.
    year = term.academic_year
    is_last_term = year is not None and year.terms.count() > 1 and not year.terms.filter(start_date__gt=term.start_date).exists()
    yearly = yearly_results(by_student, year) if is_last_term else {}
    decisions = {
        d.student_id: d.get_decision_display() for d in
        AcademicDecision.objects.filter(academic_year=year, student_id__in=by_student)
    } if is_last_term else {}

    contexts = []
    students = StudentProfile.objects.filter(id__in=by_student).select_related('user').order_by('user__first_name', 'user__last_name')
    for student in students:
        result = results.get(student.id, {'average': None, 'complete': False, 'rank': None})
        for grade in by_student[student.id]:
            grade.display = display_score(grade.final_score, scale)
        year_result = yearly.get(student.id)
        contexts.append({
            **branding,
            'student': student,
            'term': term,
            'term_grades': by_student[student.id],
            'overall_average': display_score(result['average'], scale) if result['complete'] else 'Incomplete',
            'rank': result['rank'],
            'total_students': ranked_count(results),
            'attendance': attendance.get(student.id),
            'conduct': conduct.get(student.id),
            'yearly': {
                'name': year.name,
                'terms': [
                    {'name': t['term_name'], 'average': display_score(t['average'], scale) if t['complete'] else 'Incomplete'}
                    for t in year_result['terms']
                ],
                'average': display_score(year_result['average'], scale) if year_result['complete'] else 'Incomplete',
                'decision': decisions.get(student.id),
            } if year_result else None,
        })
    return contexts


def render_pdf(template, context):
    from weasyprint import HTML
    return HTML(string=render_to_string(template, context)).write_pdf()
