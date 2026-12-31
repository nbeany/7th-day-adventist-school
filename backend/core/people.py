"""Finding people by the name or phone number someone types."""
import re

from django.db.models import Q


def normalize_phone(value):
    """
    One stored form per number, so 0911 22 33 44, 911223344 and
    +251911223344 are recognised as the same phone. None if it isn't a
    complete number.
    """
    text = (value or '').strip()
    digits = re.sub(r'\D', '', text)
    if digits.startswith('00'):
        digits, text = digits[2:], '+'
    if len(digits) == 10 and digits.startswith('0'):
        digits = '251' + digits[1:]
    elif len(digits) == 9:
        digits = '251' + digits
    elif not (len(digits) == 12 and digits.startswith('251')) and not (text.startswith('+') and 8 <= len(digits) <= 14):
        return None
    return f'+{digits}'


def search_people(queryset, text, name_fields, phone_fields=()):
    """Every word must match some name field ("Abel Bekele" finds that full
    name); text that is only a number is matched against phones instead."""
    text = text.strip()
    if phone_fields and re.fullmatch(r'[\d\s()+-]+', text):
        digits = re.sub(r'\D', '', text)
        digits = re.sub(r'^(00251|251|0)', '', digits)
        if not digits:
            return queryset.none()
        match = Q()
        for field in phone_fields:
            match |= Q(**{f'{field}__contains': digits})
        return queryset.filter(match)
    for word in text.split():
        match = Q()
        for field in name_fields:
            match |= Q(**{f'{field}__icontains': word})
        queryset = queryset.filter(match)
    return queryset
