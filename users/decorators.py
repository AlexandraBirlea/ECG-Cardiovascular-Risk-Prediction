
from django.contrib.auth.decorators import user_passes_test

def is_medic(user):
    return user.is_authenticated and user.role == 'medic'

def is_pacient(user):
    return user.is_authenticated and user.role == 'pacient'

def is_admin(user):
    return user.is_authenticated and user.role == 'admin'

def is_researcher(user):
    return user.is_authenticated and user.role == 'researcher'

medic_required = user_passes_test(is_medic, login_url='login')
pacient_required = user_passes_test(is_pacient, login_url='login')
admin_required = user_passes_test(is_admin, login_url='login')
researcher_required = user_passes_test(is_researcher,login_url='login')
