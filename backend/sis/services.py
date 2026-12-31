from django.db import transaction
from django.utils import timezone
from audit.models import AuditLog
from grades.services import yearly_results
from schools.models import SchoolConfig
from .models import AcademicDecision, StudentEnrollment, StudentProfile


def section_year(section_id):
    """
    The academic year to close for a class: the earliest one with students
    still active. Next year's students (repeaters, or a class promoted into
    this one first) may already be enrolled alongside them.
    """
    earliest = (
        StudentEnrollment.objects.filter(section_id=section_id, status='ACTIVE')
        .select_related('term__academic_year').order_by('term__start_date').first()
    )
    return earliest.term.academic_year if earliest else None


def promotion_preview(section_id):
    """
    Each current student's yearly result and the outcome the school's rules
    suggest. `suggested` is None when a result is missing: a person decides.
    """
    year = section_year(section_id)
    if year is None:
        return None, []
    students = {
        e.student_id: e.student for e in
        StudentEnrollment.objects.filter(section_id=section_id, status='ACTIVE', term__academic_year=year)
        .select_related('student__user')
    }
    config = SchoolConfig.current()
    results = yearly_results(students.keys(), year)

    rows = []
    for student_id, student in students.items():
        result = results[student_id]
        suggested = None
        if result['complete']:
            too_many_failed = (
                config.max_failed_subjects is not None and len(result['failed_subjects']) > config.max_failed_subjects
            )
            passed = result['average'] >= config.pass_mark and not too_many_failed
            suggested = 'PROMOTED' if passed else 'REPEATED'
        rows.append({
            'student_id': student_id,
            'student_name': student.user.get_full_name() or student.user.username,
            'average': result['average'],
            'complete': result['complete'],
            'failed_subjects': result['failed_subjects'],
            'suggested': suggested,
        })
    rows.sort(key=lambda r: r['student_name'].lower())
    return year, rows


@transaction.atomic
def promote_section(actor, from_section_id, to_term, to_section=None, repeat_section=None, decisions=None, student_ids=None):
    """
    Closes the year for a class. `decisions` ({student_id: decision})
    overrides the suggestion; students with neither are skipped, never
    silently promoted. Returns ({student_id: decision}, [skipped ids]).
    """
    decisions = decisions or {}
    year, rows = promotion_preview(from_section_id)
    applied, skipped = {}, []
    today = timezone.localdate()

    for row in rows:
        student_id = row['student_id']
        if student_ids and student_id not in student_ids:
            continue
        decision = decisions.get(student_id) or row['suggested']
        if decision is None:
            skipped.append(student_id)
            continue

        StudentEnrollment.objects.filter(
            student_id=student_id, status='ACTIVE', term__academic_year=year
        ).update(status='COMPLETED')
        AcademicDecision.objects.update_or_create(
            student_id=student_id, academic_year=year,
            defaults={
                'section_id': from_section_id, 'average': row['average'],
                'decision': decision, 'decided_by': actor,
            }
        )
        if decision == 'GRADUATED':
            StudentProfile.objects.filter(id=student_id).update(status='GRADUATED', left_on=today)
        else:
            target = to_section if decision == 'PROMOTED' else repeat_section
            StudentEnrollment.objects.update_or_create(
                student_id=student_id, section=target, term=to_term, defaults={'status': 'ACTIVE'}
            )
        applied[student_id] = decision

    AuditLog.objects.log(
        actor, 'enrollment.promote', object_repr=f"section {from_section_id}, term {to_term.id}",
        from_section_id=from_section_id, to_section_id=to_section.id if to_section else None,
        to_term_id=to_term.id, student_count=len(applied), skipped_count=len(skipped)
    )
    return applied, skipped


@transaction.atomic
def roll_over_term(actor, from_term, to_term, section_id=None):
    """Next semester, same classes: re-enrolls every active student."""
    enrollments = StudentEnrollment.objects.filter(term=from_term, status='ACTIVE', student__status='ACTIVE')
    if section_id:
        enrollments = enrollments.filter(section_id=section_id)
    already = set(StudentEnrollment.objects.filter(term=to_term).values_list('student_id', flat=True))
    moving = list(enrollments)
    created = StudentEnrollment.objects.bulk_create([
        StudentEnrollment(student_id=e.student_id, section_id=e.section_id, term=to_term)
        for e in {e.student_id: e for e in moving}.values() if e.student_id not in already
    ])
    StudentEnrollment.objects.filter(id__in=[e.id for e in moving]).update(status='COMPLETED')
    AuditLog.objects.log(
        actor, 'enrollment.rollover', object_repr=f"{from_term} -> {to_term}",
        from_term_id=from_term.id, to_term_id=to_term.id, student_count=len(created)
    )
    return len(created)


@transaction.atomic
def withdraw_student(actor, student, reason='', left_on=None, deactivate_account=True):
    """The student leaves; every record they have is kept."""
    student.status = 'WITHDRAWN'
    student.left_on = left_on or timezone.localdate()
    student.leaving_reason = reason
    student.save(update_fields=['status', 'left_on', 'leaving_reason'])
    student.enrollments.filter(status='ACTIVE').update(status='DROPPED')
    if deactivate_account:
        student.user.is_active = False
        student.user.save(update_fields=['is_active'])
    AuditLog.objects.log(actor, 'student.withdraw', object_repr=str(student), student_id=student.id, reason=reason)


@transaction.atomic
def readmit_student(actor, student):
    student.status = 'ACTIVE'
    student.left_on = None
    student.leaving_reason = ''
    student.save(update_fields=['status', 'left_on', 'leaving_reason'])
    student.user.is_active = True
    student.user.save(update_fields=['is_active'])
    AuditLog.objects.log(actor, 'student.readmit', object_repr=str(student), student_id=student.id)
