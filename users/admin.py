from django.contrib import admin

from .models import CustomUser, Medic, Pacient, Programare

admin.site.register(CustomUser)
admin.site.register(Medic)
admin.site.register(Pacient)
admin.site.register(Programare)
