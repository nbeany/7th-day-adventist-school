"""The school's grading rules: averages, letters, ranking, yearly results."""
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError
from academics.models import SubjectTeacher, Term
from core.permissions import teacher_has_section_access
from schools.models import SchoolConfig
from .models import Assignment, Grade, ResultPublication, TermGrade

ENROLLED = ('ACTIVE', 'COMPLETED')
INCOMPLETE = 'INC'

# (lowest score, letter, grade points)
LETTER_SCALE = [
    (90, 'A+', '4.00'), (85, 'A', '4.00'), (80, 'A-', '3.75'),
    (75, 'B+', '3.50'), (70, 'B', '3.00'), (65, 'B-', '2.75'),
    (60, 'C+', '2.50'), (55, 'C', '2.00'), (50, 'C-', '1.75'),
    (45, 'D', '1.00'), (0, 'F', '0.00'),
]


def _round(value):
    return Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def _mean(values):
    return _round(sum(values) / len(values)) if values else None


def _scale_row(score):
    return next((row for row in LETTER_SCALE if score >= row[0]), LETTER_SCALE[-1])


def letter_for(score):
    return _scale_row(score)[1]


def display_score(score, scale):
    """A score the way the school's grading scale setting shows it."""
    if score is None:
        return 'Incomplete'
    if scale == 'LETTER':
        return letter_for(score)
    if scale == 'GPA':
        return _scale_row(score)[2]
    return f'{score:.2f}%'


def roster_ids(section_id, term_id):
    """Students who belong to this class in this term. COMPLETED counts, so
    a class list survives the move to the next term."""
    from sis.models import StudentEnrollment
    return set(StudentEnrollment.objects.filter(
        section_id=section_id, term_id=term_id, status__in=ENROLLED
    ).values_list('student_id', flat=True))


def check_can_edit_results(user, section_id, term_id, subject_id=None):
    """Raises unless `user` teaches this class and its results are unlocked."""
    if not teacher_has_section_access(user, section_id, subject_id):
        raise PermissionDenied({'error': 'You are not assigned to teach this subject in this class.'})
    if ResultPublication.objects.filter(section_id=section_id, term_id=term_id, is_locked=True).exists():
        raise ValidationError({'error': 'Results for this class and term are locked. An administrator must unlock them first.'})


def compute_term_grades(section_id, subject_id, term_id):
    """
    (Re)computes one subject's term grade for a whole class.

    Each student gets the weighted average of every assignment. A missing
    score makes the result incomplete, or counts as zero, depending on the
    school's setting - it is never just left out, which would reward missing
    an exam. Only an explicitly excused assignment is left out.
    """
    from sis.models import StudentEnrollment

    assignments = list(Assignment.objects.filter(section_id=section_id, subject_id=subject_id, term_id=term_id))
    grades = {(g.student_id, g.assignment_id): g for g in Grade.objects.filter(assignment__in=assignments)}

    # The class list, plus students with scores who were never enrolled for
    # this term. Someone who withdrew or moved to another class is neither.
    students = roster_ids(section_id, term_id)
    graded = {student_id for student_id, _ in grades} - students
    students |= graded - set(StudentEnrollment.objects.filter(
        student_id__in=graded, term_id=term_id
    ).values_list('student_id', flat=True))

    count_missing_as_zero = SchoolConfig.current().missing_score_policy == 'ZERO'
    results = []
    for student_id in sorted(students):
        total = weight = Decimal(0)
        missing = False
        for assignment in assignments:
            grade = grades.get((student_id, assignment.id))
            if grade and grade.is_excused:
                continue
            if grade is None or grade.score is None:
                if not count_missing_as_zero:
                    missing = True
                    break
                score = Decimal(0)
            else:
                score = grade.score
            total += score / assignment.max_score * 100 * assignment.weight
            weight += assignment.weight
        final = None if missing or not weight else _round(total / weight)
        results.append(TermGrade(
            student_id=student_id, subject_id=subject_id, term_id=term_id, section_id=section_id,
            final_score=final, letter_grade=INCOMPLETE if final is None else letter_for(final)
        ))

    # Leaves teacher_comment alone on rows that already exist.
    TermGrade.objects.bulk_create(
        results, update_conflicts=True, unique_fields=['student', 'subject', 'term'],
        update_fields=['section', 'final_score', 'letter_grade']
    )
    return results


def refresh_term_grades(section_id, subject_id, term_id):
    """Keeps already-computed term grades in step with a changed score."""
    if TermGrade.objects.filter(section_id=section_id, subject_id=subject_id, term_id=term_id).exists():
        compute_term_grades(section_id, subject_id, term_id)


def term_results(section_id, term_id):
    """
    {student_id: {'average', 'complete', 'rank', 'subjects'}} for a class.

    Only students with a final score in every graded subject are ranked, and
    equal averages share a rank (1, 1, 3).
    """
    from sis.models import StudentEnrollment

    rows = list(TermGrade.objects.filter(section_id=section_id, term_id=term_id)
                .values_list('student_id', 'subject_id', 'final_score'))
    left = set(StudentEnrollment.objects.filter(
        section_id=section_id, term_id=term_id, status='DROPPED'
    ).values_list('student_id', flat=True))
    expected = {subject_id for _, subject_id, _ in rows} | set(
        Assignment.objects.filter(section_id=section_id, term_id=term_id).order_by()
        .values_list('subject_id', flat=True).distinct()
    )

    scores = defaultdict(dict)
    for student_id in roster_ids(section_id, term_id):
        scores[student_id] = {}
    for student_id, subject_id, final_score in rows:
        if student_id in left:
            continue
        subjects = scores[student_id]  # listed even when nothing is final yet
        if final_score is not None:
            subjects[subject_id] = final_score

    results = {
        student_id: {
            'average': _mean(list(subjects.values())),
            'complete': bool(expected) and expected <= set(subjects),
            'rank': None,
            'subjects': subjects,
        }
        for student_id, subjects in scores.items()
    }
    ranked = sorted((r['average'] for r in results.values() if r['complete']), reverse=True)
    for result in results.values():
        if result['complete']:
            result['rank'] = ranked.index(result['average']) + 1
    return results


def ranked_count(results):
    return sum(1 for r in results.values() if r['complete'])


def yearly_results(student_ids, academic_year):
    """
    {student_id: {...}} across every term of a year. The yearly average is
    the mean of the term averages, and is complete only when every term is.
    """
    from academics.models import Subject

    student_ids = set(student_ids)
    terms = list(Term.objects.filter(academic_year=academic_year).order_by('start_date'))
    by_term = {term.id: {} for term in terms}
    classes = (
        TermGrade.objects.filter(student_id__in=student_ids, term__in=terms).order_by()
        .values_list('section_id', 'term_id').distinct()
    )
    for section_id, term_id in classes:
        for student_id, result in term_results(section_id, term_id).items():
            # A student who changed class has rows in both; keep the fuller one.
            current = by_term[term_id].get(student_id)
            if current is None or len(result['subjects']) > len(current['subjects']):
                by_term[term_id][student_id] = result

    pass_mark = SchoolConfig.current().pass_mark
    subject_names = dict(Subject.objects.values_list('id', 'name'))
    out = {}
    for student_id in student_ids:
        per_term, subject_scores = [], defaultdict(list)
        for term in terms:
            result = by_term[term.id].get(student_id)
            per_term.append({
                'term_id': term.id, 'term_name': term.name,
                'average': result['average'] if result else None,
                'complete': bool(result and result['complete']),
            })
            for subject_id, score in (result['subjects'] if result else {}).items():
                subject_scores[subject_id].append(score)
        subjects = {subject_id: _mean(values) for subject_id, values in subject_scores.items()}
        out[student_id] = {
            'terms': per_term,
            'average': _mean([t['average'] for t in per_term if t['average'] is not None]),
            'complete': bool(per_term) and all(t['complete'] for t in per_term),
            'failed_subjects': sorted(subject_names[s] for s, avg in subjects.items() if avg < pass_mark),
        }
    return out


def publication_problems(section_id, term_id):
    """Reasons a class's results aren't ready for families to see."""
    from sis.models import StudentProfile

    results = term_results(section_id, term_id)
    if not any(r['subjects'] for r in results.values()):
        return ['No term grades have been computed for this class yet.']

    problems = []
    computed = set(TermGrade.objects.filter(section_id=section_id, term_id=term_id).values_list('subject_id', flat=True))
    unassessed = (
        SubjectTeacher.objects.filter(section_id=section_id).exclude(subject_id__in=computed)
        .order_by('subject__name').values_list('subject__name', flat=True).distinct()
    )
    problems += [f'{name}: no term grades computed.' for name in unassessed]
    incomplete = [student_id for student_id, r in results.items() if not r['complete']]
    problems += [
        f'{s.user.get_full_name() or s.user.username}: result is incomplete.'
        for s in StudentProfile.objects.filter(id__in=incomplete).select_related('user').order_by('user__first_name')
    ]
    return problems


@transaction.atomic
def set_publication(actor, section, term, action):
    """action: lock, unlock, publish (also locks) or unpublish."""
    from audit.models import AuditLog
    from notifications.services import notify
    from sis.models import StudentGuardianRelation, StudentProfile

    state, _ = ResultPublication.objects.select_for_update().get_or_create(section=section, term=term)
    newly_published = action == 'publish' and not state.is_published
    if action == 'publish':
        state.is_locked = state.is_published = True
    elif action == 'unpublish':
        state.is_published = False
    else:
        state.is_locked = action == 'lock'
    state.updated_by = actor
    state.save()
    AuditLog.objects.log(
        actor, f'results.{action}', object_repr=str(state), section_id=section.id, term_id=term.id
    )

    if newly_published:
        ids = list(term_results(section.id, term.id))
        families = [s.user for s in StudentProfile.objects.filter(id__in=ids).select_related('user')]
        families += [r.guardian.user for r in
                     StudentGuardianRelation.objects.filter(student_id__in=ids).select_related('guardian__user')]
        notify(families, f'{term.name} results are available', 'The report card can now be viewed and downloaded.', '/report-cards')
    return state
