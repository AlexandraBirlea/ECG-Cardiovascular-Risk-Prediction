
from django.core.exceptions import ValidationError
import re

def validate_telefon(value):

    if not re.match(r'^07\d{8}$', value):
        raise ValidationError('Telephone number must begin with "07" and contain 10 digits.')
