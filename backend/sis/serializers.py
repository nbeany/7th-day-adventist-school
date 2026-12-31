from rest_framework import serializers
from .models import StudentProfile, GuardianProfile, StudentGuardianRelation, StudentEnrollment
from core.permissions import is_admin, user_role
from users.serializers import UserSerializer
from academics.models import Section

class GuardianProfileSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    user_id = serializers.IntegerField(write_only=True, required=False)

    student_relations = serializers.SerializerMethodField()

    class Meta:
        model = GuardianProfile
        fields = '__all__'

    def get_student_relations(self, obj):
        return [{
            "id": rel.student.id,
            "first_name": rel.student.user.first_name,
            "last_name": rel.student.user.last_name,
            "relation_id": rel.id,
            "relationship": rel.relationship,
            "is_primary": rel.is_primary_contact
        } for rel in obj.student_relations.all()]

    def create(self, validated_data):
        user_id = validated_data.pop('user_id', None)
        if user_id:
            validated_data['user_id'] = user_id
        return super().create(validated_data)

class StudentGuardianRelationSerializer(serializers.ModelSerializer):
    guardian_detail = GuardianProfileSerializer(source='guardian', read_only=True)

    class Meta:
        model = StudentGuardianRelation
        fields = '__all__'

class StudentEnrollmentSerializer(serializers.ModelSerializer):
    student_name = serializers.SerializerMethodField()
    student_username = serializers.CharField(source='student.user.username', read_only=True)
    section_name = serializers.CharField(source='section.name', read_only=True)
    term_name = serializers.CharField(source='term.name', read_only=True)

    class Meta:
        model = StudentEnrollment
        fields = '__all__'

    def get_student_name(self, obj):
        return f"{obj.student.user.first_name} {obj.student.user.last_name}"

    def validate(self, attrs):
        def value(name):
            return attrs.get(name, getattr(self.instance, name, None))

        if (value('status') or 'ACTIVE') == 'ACTIVE':
            student = value('student')
            if student.status != 'ACTIVE':
                raise serializers.ValidationError(f"This student is {student.get_status_display().lower()}. Readmit them first.")
            other = StudentEnrollment.objects.filter(
                student=student, term=value('term'), status='ACTIVE'
            ).exclude(pk=getattr(self.instance, 'pk', None)).select_related('section').first()
            if other:
                raise serializers.ValidationError(
                    f"This student is already in {other.section.name} for this term. Change that enrollment instead."
                )
        return attrs

class StudentProfileSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    user_id = serializers.IntegerField(write_only=True, required=False)
    guardian_relations = StudentGuardianRelationSerializer(many=True, read_only=True)
    enrollments = StudentEnrollmentSerializer(many=True, read_only=True)

    class Meta:
        model = StudentProfile
        fields = '__all__'
        # Changed only by the withdraw/readmit/promote actions.
        read_only_fields = ['status', 'left_on', 'leaving_reason']

    def create(self, validated_data):
        user_id = validated_data.pop('user_id', None)
        if user_id:
            validated_data['user_id'] = user_id
        return super().create(validated_data)

    def to_representation(self, obj):
        data = super().to_representation(obj)
        if not self._may_see_medical_notes(obj):
            data['medical_notes'] = ''
        return data

    def _may_see_medical_notes(self, obj):
        """Of the teachers, only the student's own homeroom teacher."""
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if user is None or is_admin(user) or user_role(user) != 'TEACHER':
            return True
        if 'homeroom_id' not in self.context:
            self.context['homeroom_id'] = Section.objects.filter(homeroom_teacher=user).values_list('id', flat=True).first()
        homeroom_id = self.context['homeroom_id']
        return homeroom_id is not None and any(
            e.section_id == homeroom_id and e.status == 'ACTIVE' for e in obj.enrollments.all()
        )
