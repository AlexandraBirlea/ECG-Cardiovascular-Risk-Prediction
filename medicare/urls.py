from django.contrib import admin
from django.urls import path, include
from django.shortcuts import redirect

def home_redirect(request):
    return redirect('login')  # Redirecționează la pagina de login


urlpatterns = [
    path('', home_redirect, name='home'),  # Adaugă această linie
    path('admin/', admin.site.urls),
    path('users/', include('users.urls')),
    path("__reload__/", include("django_browser_reload.urls")),
]
