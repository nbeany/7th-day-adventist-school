from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models.deletion import ProtectedError
from rest_framework import serializers, status
from rest_framework.response import Response


class ProtectedDestroyMixin:
    """
    Turns Django's ProtectedError (raised when deleting a row that's still
    referenced by an on_delete=PROTECT foreign key) into a clean 400
    response instead of an unhandled 500.
    """
    protected_hint = ''

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError as e:
            names = sorted({str(obj._meta.verbose_name_plural) for obj in e.protected_objects})
            message = f"Can't delete this - it's still used by existing {', '.join(names) or 'records'}."
            return Response(
                {"error": f"{message} {self.protected_hint}".strip()},
                status=status.HTTP_400_BAD_REQUEST
            )


class ModelCleanMixin:
    """Runs the model's own clean() from a ModelSerializer, so the API and
    Django admin enforce the same rules."""

    def validate(self, attrs):
        attrs = super().validate(attrs)
        model = self.Meta.model
        concrete = {f.name for f in model._meta.concrete_fields}
        values = {name: getattr(self.instance, name) for name in concrete} if self.instance else {}
        values.update({k: v for k, v in attrs.items() if k in concrete})
        try:
            model(**values).clean()
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.message_dict)
        return attrs
