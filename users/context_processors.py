from .models import Pacient


def pacient_context(request):
    if request.user.is_authenticated:
        pacient = Pacient.objects.filter(user=request.user).first()
        return {'pacient': pacient}
    return {}
