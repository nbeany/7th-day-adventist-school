from rest_framework import serializers
from schools.models import SchoolConfig
from .models import Assignment, ConductRecord, Grade, TermGrade
from .services import display_score, roster_ids


def check_score(score, assignment, student_name='The'):
    if score is not None and not 0 <= score <= assignment.max_score:
        raise serializers.ValidationError(
            {'error': f'{student_name} score must be between 0 and {assignment.max_score.normalize():f}.'}
        )


class AssignmentSerializer(serializers.ModelSerializer):
    subject_name = serializers.CharField(source='subject.name', read_only=True)
    section_name = serializers.CharField(source='section.name', read_only=True)

    class Meta:
        model = Assignment
        fields = '__all__'

    def validate_max_score(self, value):
        if value <= 0:
            raise serializers.ValidationError('The maximum score must be more than 0.')
        return value

    def validate_weight(self, value):
        if value <= 0:
            raise serializers.ValidationError('The weight must be more than 0.')
        return value

    def validate(self, attrs):
        if self.instance:
            grades = self.instance.grades.all()
            moved = any(
                name in attrs and attrs[name] != getattr(self.instance, name) for name in ('section', 'subject', 'term')
            )
            if moved and grades.exists():
                raise serializers.ValidationError("An assignment with scores can't move to another class, subject or term.")
            if 'max_score' in attrs and grades.filter(score__gt=attrs['max_score']).exists():
                raise serializers.ValidationError({'max_score': 'Some students already have a higher score than this.'})
        return attrs


class GradeSerializer(serializers.ModelSerializer):
    student_name = serializers.SerializerMethodField()

    class Meta:
        model = Grade
        fields = '__all__'

    def get_student_name(self, obj):
        return f"{obj.student.user.first_name} {obj.student.user.last_name}"

    def validate(self, attrs):
        def value(name):
            return attrs.get(name, getattr(self.instance, name, None))

        assignment = value('assignment')
        if value('is_excused'):
            attrs['score'] = None
        elif value('score') is None:
            raise serializers.ValidationError({'error': 'Enter a score, or mark the student as excused.'})
        check_score(attrs.get('score'), assignment)
        if value('student').id not in roster_ids(assignment.section_id, assignment.term_id):
            raise serializers.ValidationError({'error': 'This student is not enrolled in this class for this term.'})
        return attrs


class GradeEntrySerializer(serializers.Serializer):
    student_id = serializers.IntegerField()
    score = serializers.DecimalField(max_digits=6, decimal_places=2, allow_null=True, required=False, default=None)
    is_excused = serializers.BooleanField(required=False, default=False)
    comment = serializers.CharField(required=False, allow_blank=True, allow_null=True, default='')


class BulkGradeSerializer(serializers.Serializer):
    """An entry with neither a score nor is_excused clears that student's grade."""
    assignment_id = serializers.IntegerField()
    grades = GradeEntrySerializer(many=True)


class TermGradeSerializer(serializers.ModelSerializer):
    """Results come only from compute(); the teacher's comment is the one
    thing written directly."""
    student_name = serializers.SerializerMethodField()
    subject_name = serializers.CharField(source='subject.name', read_only=True)
    display_score = serializers.SerializerMethodField()

    class Meta:
        model = TermGrade
        fields = [
            'id', 'student', 'student_name', 'subject', 'subject_name', 'section', 'term',
            'final_score', 'letter_grade', 'display_score', 'teacher_comment'
        ]
        read_only_fields = [f for f in fields if f != 'teacher_comment']

    def get_student_name(self, obj):
        return f"{obj.student.user.first_name} {obj.student.user.last_name}"

    def get_display_score(self, obj):
        if 'grading_scale' not in self.context:
            self.context['grading_scale'] = SchoolConfig.current().grading_scale
        return display_score(obj.final_score, self.context['grading_scale'])


class ConductEntrySerializer(serializers.Serializer):
    student_id = serializers.IntegerField()
    conduct = serializers.ChoiceField(choices=ConductRecord.CONDUCT_CHOICES, allow_blank=True, required=False, default='')
    remark = serializers.CharField(allow_blank=True, required=False, default='')


class BulkConductSerializer(serializers.Serializer):
    section_id = serializers.IntegerField()
    term_id = serializers.IntegerField()
    records = ConductEntrySerializer(many=True)
