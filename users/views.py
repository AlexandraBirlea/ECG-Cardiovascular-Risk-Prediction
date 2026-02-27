import ast
import json
import os
import pickle
import zipfile
from ast import literal_eval
from io import BytesIO
from urllib.parse import unquote

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse, HttpResponse
from django.urls import reverse
from django.utils.timezone import make_aware
from django.utils.timezone import now
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST
from scipy.stats import skew, kurtosis, stats
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_curve, auc, confusion_matrix, \
    ConfusionMatrixDisplay
from sklearn.model_selection import train_test_split, learning_curve, StratifiedShuffleSplit
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

from medicare import settings
from .decorators import admin_required
from .forms import CustomUserLoginForm, CustomUserRegisterForm, ReviewForm, ConsultatieForm
from .forms import PacientProfileUpdateForm
from .models import AnalizaMedicala, Predictions, ModelAccuracy
from .models import ECGRecord
from .models import Review, Consultatie, Researcher
from .utils import process_files, generate_male_vs_female_over_age, \
    process_files2, \
    generate_ecg_for_pacient, count_patients_outside_normal_range, count_patients_outside_normal_range_medic, \
    generate_bun_vs_age_boxplot, generate_cholesterol_vs_weight, generate_bmi_vs_tg, generate_creatinine_vs_sex, \
    generate_hdl_vs_age, generate_ldl_vs_weight, generate_cholesterol_vs_bmi, filter_ekg, \
    compute_avg_values_researcher, count_patients_with_and_without_ekg_medic, generate_bar_chart_with_labels, \
    count_patients_with_and_without_analyses_medic


MODEL_DIRECTORY = os.path.join('uploads', 'saved_models')
EKG_MODEL_DIRECTORY = os.path.join('uploads', 'saved_ekg_models')

os.makedirs(MODEL_DIRECTORY, exist_ok=True)
os.makedirs(EKG_MODEL_DIRECTORY, exist_ok=True)


from datetime import time
from .models import Schedule, Medic

def view_schedule(request):
    selected_date = request.GET.get('date')
    programari = []

    if selected_date:
        toti_medicii = Medic.objects.all()
        programari_salvate = Schedule.objects.filter(data_programare=selected_date).select_related('medic')
        programari_dict = {p.medic.medic_id: p for p in programari_salvate}
        programari = []
        for medic in toti_medicii:
            if medic.medic_id in programari_dict:
                programari.append(programari_dict[medic.medic_id])
            else:
                programari.append(
                    Schedule(
                        medic=medic,
                        data_programare=selected_date,
                        ora_start=time(8, 0),
                        ora_end=time(16, 0)
                    )
                )

    return render(request, 'users/view_schedule.html', {
        'selected_date': selected_date,
        'programari': programari
    })


def import_patient_data(request):
    return render(request, 'users/import_patient.html', )


def import_patient_data_researcher(request):
    return render(request, 'users/import_patient_researcher.html', )


def view_patient_profile(request, patient_id):
    pacient = get_object_or_404(Pacient, pacient_id=patient_id)
    ecg_records = ECGRecord.objects.filter(pacient=pacient)

    return render(request, 'users/patient_profile.html', {
        'pacient': pacient,
        'ecg_records': ecg_records
    })


def view_patient_profile_short(request, pacient_id):
    pacient = get_object_or_404(Pacient, pacient_id=pacient_id)

    return render(request, 'users/patient_profileSHORT.html', {
        'pacient': pacient,
    })


def view_patienttatble(request, pacient_id):
    pacient = get_object_or_404(Pacient, pacient_id=pacient_id)
    ecg_records = ECGRecord.objects.filter(pacient=pacient)

    return render(request, 'users/patient_analysysTable.html', {
        'pacient': pacient,
        'ecg_records': ecg_records
    })


def update_patient_profile(request, patient_id):
    pacient = get_object_or_404(Pacient, pacient_id=patient_id)
    if request.method == 'POST':
        # Actualizarea profilului
        form = PacientProfileUpdateForm(request.POST, instance=pacient)
        if form.is_valid():
            form.save()
            messages.success(request, "Profil actualizat cu succes!")
            return redirect('pacient_view')
    else:
        form = PacientProfileUpdateForm(instance=pacient)

    return render(request, 'users/patient_profile_update.html', {
        'pacient': request.user,
        'form': form
    })


def upload_files(request):
    if request.method == "POST" and request.FILES.get("csv_file") and request.FILES.get("zip_file"):
        csv_file = request.FILES["csv_file"]
        zip_file = request.FILES["zip_file"]
        if not csv_file.name.endswith(".csv"):
            messages.error(request, "Invalid file format. Please upload a CSV file.")
            return redirect("import_patient_data")

        if not zipfile.is_zipfile(zip_file):
            messages.error(request, "Invalid file format. Please upload a zip/rar file.")
            return redirect("import_patient_data")

        csv_path = default_storage.save("uploads/" + csv_file.name, ContentFile(csv_file.read()))
        zip_path = default_storage.save("uploads/" + zip_file.name, ContentFile(b""))
        with default_storage.open(zip_path, "wb") as destination:
            for chunk in zip_file.chunks():
                destination.write(chunk)

        try:
            process_files(default_storage.path(csv_path), default_storage.path(zip_path))
            messages.success(request, "CSV file successfully uploaded!")
            os.remove(default_storage.path(csv_path))
            os.remove(default_storage.path(zip_path))
            return redirect("import_patient_data")
        except Exception as e:
            messages.error(request, f"Error processing CSV: {e}")
            os.remove(default_storage.path(csv_path))
            os.remove(default_storage.path(zip_path))
            return redirect("import_patient_data")

    return JsonResponse({"error": "Invalid request"}, status=400)


def upload_files_researcher(request):
    if request.method == "POST" and request.FILES.get("csv_file") and request.FILES.get("zip_file"):
        csv_file = request.FILES["csv_file"]
        zip_file = request.FILES["zip_file"]

        if not csv_file.name.endswith(".csv"):
            messages.error(request, "Invalid file format. Please upload a CSV file.")
            return redirect("import_patient_data")

        if not zipfile.is_zipfile(zip_file):
            messages.error(request, "Invalid file format. Please upload a zip/rar file.")
            return redirect("import_patient_data")

        temp_csv_path = default_storage.save("uploads/researcher_datasets/tmp_" + csv_file.name, ContentFile(csv_file.read()))
        zip_path = default_storage.save("uploads/researcher_datasets/" + zip_file.name, ContentFile(b""))

        with default_storage.open(zip_path, "wb") as destination:
            for chunk in zip_file.chunks():
                destination.write(chunk)

        try:
            process_files(default_storage.path(temp_csv_path), default_storage.path(zip_path))

            final_csv_path = "uploads/researcher_datasets/" + csv_file.name
            with default_storage.open(temp_csv_path, "rb") as source_csv:
                default_storage.save(final_csv_path, ContentFile(source_csv.read()))

            messages.success(request, "CSV file successfully uploaded!")

            os.remove(default_storage.path(temp_csv_path))
            os.remove(default_storage.path(zip_path))

            return redirect("import_patient_data_researcher")

        except Exception as e:
            messages.error(request, f"Error processing CSV: {e}")
            os.remove(default_storage.path(temp_csv_path))
            os.remove(default_storage.path(zip_path))
            return redirect("import_patient_data_researcher")

    return JsonResponse({"error": "Invalid request"}, status=400)


def view_analize(request):
    pacient_id = request.user.pacient  # Asigură-te că pacientul este legat de user
    analize = AnalizaMedicala.objects.filter(pacient_id=pacient_id)  # Filtrare pe baza pacientului logat

    return render(request, 'users/analize.html', {'analize': analize})


def upload_excel(request):
    if request.method == "POST" and request.FILES.get("excel_file"):
        excel_file = request.FILES["excel_file"]
        if not excel_file.name.endswith(".xlsx"):
            messages.error(request, "Invalid file format. Please upload an Excel file.")
            return redirect("import_patient_data")

        excel_path = default_storage.save("uploads/" + excel_file.name, ContentFile(excel_file.read()))
        try:
            process_files2(default_storage.path(excel_path))
            messages.success(request, "Excel file successfully uploaded!")
            os.remove(default_storage.path(excel_path))
            return redirect("import_patient_data")
        except Exception as e:
            messages.error(request, f"Error processing Excel: {e}")
            os.remove(default_storage.path(excel_path))
            return redirect("import_patient_data")

    return JsonResponse({"error": "Invalid request"}, status=400)


def upload_excel_researcher(request):
    if request.method == "POST" and request.FILES.get("excel_file"):
        excel_file = request.FILES["excel_file"]
        if not excel_file.name.endswith(".xlsx"):
            messages.error(request, "Invalid file format. Please upload an Excel file.")
            return redirect("import_patient_data_researcher")

        excel_path = default_storage.save("uploads/researcher_datasets_analysis/" + excel_file.name, ContentFile(excel_file.read()))
        try:
            process_files2(default_storage.path(excel_path))
            messages.success(request, "Excel file successfully uploaded!")
            return redirect("import_patient_data_researcher")
        except Exception as e:
            messages.error(request, f"Error processing Excel: {e}")
            os.remove(default_storage.path(excel_path))
            return redirect("import_patient_data_researcher")

    return JsonResponse({"error": "Invalid request"}, status=400)


def login_view(request):
    if request.method == "POST":
        form = CustomUserLoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)

            dashboard_redirects = {
                'admin': "admin_dashboard",
                'medic': "medic_dashboard",
                'pacient': "pacient_view",
                'researcher': "researcher_view"
            }
            return redirect(dashboard_redirects.get(user.role, "login"))
        else:
            messages.error(request, "Invalid credentials.")

    else:
        form = CustomUserLoginForm()

    return render(request, "users/login.html", {"form": form})


@login_required(login_url='login')
def researcher_view(request):
    return render(request, 'users/researcher_view.html')


@login_required(login_url='login')
def pacient_view(request):
    programari = Programare.objects.filter(pacient=request.user).exclude(
        Q(status='canceled') | Q(status='waiting', data_programare__lt=now().date())
    )

    return render(request, 'users/pacient_view.html', {
        'pacient': request.user,
        'programari': programari
    })


def create_medic(request):
    if request.method == "POST":
        username = request.POST.get('username')
        email = request.POST.get('email')
        last_name = request.POST.get('last_name')
        first_name = request.POST.get('first_name')
        password = request.POST.get('password')
        specializare = request.POST.get('specializare')
        telefon = request.POST.get('telefon')
        spital = request.POST.get('spital')

        try:
            # Create the CustomUser via CustomUserManager (use the model manager directly)
            user = CustomUser.objects.create_user(username=username, first_name=first_name, last_name=last_name, email=email,
                                                  password=password, role='medic')

            # Now create the Medic object and link it to the user
            medic = Medic.objects.create(
                medic=user,  # Link the user (CustomUser) with the Medic
                specializare=specializare,
                telefon=telefon,
                spital=spital
            )

            return render(request, 'users/admin_dashboard.html')
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)})

    return render(request, 'users/admin_dashboard.html')


@login_required
def set_doctor_schedule(request):
    medici = Medic.objects.all()

    if request.method == 'POST':
        medic_id = request.POST.get('medic_id')
        ora_start = request.POST.get('ora_start')
        ora_end = request.POST.get('ora_end')
        data_programare = request.POST.get('data_programare')  # Data în format 'YYYY-MM-DD'

        medic = get_object_or_404(Medic, pk=medic_id)

        try:
            # Convertim stringul "HH:MM" în obiecte time
            ora_start_obj = time.fromisoformat(ora_start)
            ora_end_obj = time.fromisoformat(ora_end)

            # Verificăm dacă ora de start este înaintea orei de end
            if ora_start_obj >= ora_end_obj:
                messages.error(request, "Start time must be before end time.")
            else:
                # Creăm un obiect de tip ProgramareMedic și salvăm datele
                # Setăm data programării
                if data_programare:
                    data_obj = datetime.strptime(data_programare, '%Y-%m-%d').date()  # Convertim stringul într-o dată
                else:
                    data_obj = None  # Setăm None dacă nu s-a specificat data

                # Creăm programarea medicului
                schedule = Schedule(
                    medic=medic,
                    ora_start=ora_start_obj,
                    ora_end=ora_end_obj,
                    data_programare=data_obj
                )
                schedule.save()

                messages.success(request, "Schedule updated successfully.")
                return redirect('set_doctor_schedule')

        except ValueError:
            messages.error(request, "Invalid time format. Use HH:MM.")

    return render(request, 'users/set_hours_doctor.html', {'medici': medici})


from datetime import time

from django.shortcuts import render, redirect, get_object_or_404
from datetime import datetime, timedelta
from .models import CustomUser, Medic, Schedule, Programare, Pacient
from .forms import ProgramareForm2


def create_programare_pacient(request):
    medici_useri = CustomUser.objects.filter(role='medic')

    if request.method == 'POST':
        form = ProgramareForm2(request.POST)
        if form.is_valid():
            medic_user = form.cleaned_data['medic']
            data = form.cleaned_data['data_programare']
            ora = form.cleaned_data['ora_programare']

            # Verificare dacă pacientul are deja o programare în acea zi
            programare_existenta = Programare.objects.filter(
                pacient=request.user,
                data_programare=data,
                status__in=['waiting', 'confirmed']
            ).exists()

            if programare_existenta:
                return render(request, 'users/create_programare_pacient.html', {
                    'form': form,
                    'medici': medici_useri,
                    'error_message': "You already have an appointment scheduled on this day.",
                    'ore_libere': None,
                    'doctori_disponibili': None
                })

            medic = get_object_or_404(Medic, medic=medic_user)

            try:
                schedule = Schedule.objects.get(medic=medic, data_programare=data)
                ora_start = schedule.ora_start
                ora_end = schedule.ora_end
            except Schedule.DoesNotExist:
                # Program default: 08:00 - 16:00
                ora_start = time(8, 0)
                ora_end = time(16, 0)

            if ora < ora_start or ora > ora_end:
                return render(request, 'users/create_programare_pacient.html', {
                    'form': form,
                    'medici': medici_useri,
                    'error_message': f"The selected time is outside the doctor's working hours. Working schedule: {ora_start.strftime('%H:%M')} - {ora_end.strftime('%H:%M')}.",
                    'ore_libere': None,
                    'doctori_disponibili': None
                })

            current_time = datetime.combine(datetime.today(), ora_start)
            end_time = datetime.combine(datetime.today(), ora_end)
            sloturi = []
            while current_time.time() <= end_time.time():
                sloturi.append(current_time.time())
                current_time += timedelta(minutes=30)

            ore_ocupate = list(
                Programare.objects.filter(
                    medic=medic_user,
                    data_programare=data,
                    status__in=['waiting', 'confirmed']
                ).values_list('ora_programare', flat=True)
            )

            ore_libere = [o for o in sloturi if o not in ore_ocupate]

            if not ore_libere:
                return _render_alti_doctori(
                    request, form, medici_useri, ora, data, medic_user,
                    error_message="The doctor has no available hours on this day.",
                    include_doctors=True
                )

            if ora in ore_ocupate:
                return render(request, 'users/create_programare_pacient.html', {
                    'form': form,
                    'medici': medici_useri,
                    'error_message': "The doctor already has an appointment at that time.",
                    'ore_libere': ore_libere,
                    'doctori_disponibili': None
                })

            programare = form.save(commit=False)
            programare.pacient = request.user
            programare.medic = medic_user
            programare.save()

            pacient = get_object_or_404(Pacient, pacient=request.user)
            pacient.medic = medic
            pacient.save()

            return redirect('pacient_view')

    else:
        form = ProgramareForm2()

    return render(request, 'users/create_programare_pacient.html', {
        'form': form,
        'medici': medici_useri
    })

def _render_alti_doctori(request, form, medici_useri, ora, data, medic_user, error_message, include_doctors):
    doctori_disponibili = []

    if include_doctors:
        for alt_medic in Medic.objects.exclude(medic=medic_user):
            try:
                sched = Schedule.objects.get(medic=alt_medic, data_programare=data)
                current = datetime.combine(datetime.today(), sched.ora_start)
                end = datetime.combine(datetime.today(), sched.ora_end)
                ore_disponibile = []
                while current.time() <= end.time():
                    ore_disponibile.append(current.time())
                    current += timedelta(minutes=30)

                ocupate = list(
                    Programare.objects.filter(
                        medic=alt_medic.medic,
                        data_programare=data,
                        status__in=['waiting', 'confirmed']
                    ).values_list('ora_programare', flat=True)
                )

                libere = [o for o in ore_disponibile if o not in ocupate]

                if libere:
                    doctori_disponibili.append(alt_medic)

            except Schedule.DoesNotExist:
                continue

    return render(request, 'users/create_programare_pacient.html', {
        'form': form,
        'medici': medici_useri,
        'error_message': error_message,
        'ore_libere': None,
        'doctori_disponibili': doctori_disponibili if include_doctors else None
    })


@login_required(login_url='login')
def logout_view(request):
    logout(request)
    return redirect("login")


def register_view(request):
    send_programare_email()
    if request.method == "POST":
        form = CustomUserRegisterForm(request.POST)
        if form.is_valid():
            try:
                # Save the user
                user = form.save(commit=False)
                user.first_name = form.cleaned_data['first_name']
                user.last_name = form.cleaned_data['last_name']
                user.email = form.cleaned_data['email']
                user.role = form.cleaned_data['role']
                user.save()

                # Handle role-specific actions
                if user.role == 'medic':
                    Medic.objects.create(
                        medic=user,
                        telefon=form.cleaned_data.get('telefon'),
                        spital=form.cleaned_data.get('spital'),
                        specializare=form.cleaned_data.get('specializare')
                    )
                if user.role == 'pacient':
                    # Create Pacient entry when the role is pacient
                    Pacient.objects.create(
                        pacient=user,  # Associate the CustomUser with the Pacient model
                        telefon=form.cleaned_data.get('telefon'),  # You can get the medic ID if required
                    )
                elif user.role == 'researcher':
                    Researcher.objects.create(
                        researcher=user,
                        telefon=form.cleaned_data.get('telefon'),  # You can get the medic ID if required
                    )

                # Log the user in after registration
                login(request, user)

                # Redirect to dashboard based on role

                return redirect(f"{user.role}_dashboard" if user.role == 'medic' else f"{user.role}_view")
            except Exception as e:
                messages.error(request, f"Error saving user: {e}")
        else:
            messages.error(request, "Invalid form.")

    else:
        form = CustomUserRegisterForm()

    return render(request, "users/register.html", {"form": form})


@login_required(login_url='login')
def medic_dashboard(request):
    programari_azi = Programare.objects.filter(
        medic=request.user,
        data_programare=now().date()
    ).order_by('data_programare')

    programari_viitoare = Programare.objects.filter(
        medic=request.user,
        data_programare__gt=now().date(),
        status__in=['confirmed', 'waiting']
    ).order_by('data_programare')

    return render(request, 'users/medic_dashboard.html',
                  {'user': request.user, 'programari_azi': programari_azi, 'programari_viitoare': programari_viitoare})


@login_required(login_url='login')
def pacient_dashboard(request):
    pacients_list = Pacient.objects.filter(medic_id=request.user.medic.medic_id)
    paginator = Paginator(pacients_list, 10)
    page_number = request.GET.get('page')
    pacients = paginator.get_page(page_number)

    return render(request, 'users/pacient_dashboard.html', {'user': request.user, 'pacients': pacients})


def view_ecg_record(request, patient_id):
    if request.method == 'GET':
        pacient = Pacient.objects.filter(pacient_id=patient_id).first()

        ecg_record = ECGRecord.objects.filter(pacient=pacient).first()

        if ecg_record:
            image_data = generate_ecg_for_pacient(ecg_record)
            return image_data

        return JsonResponse({'error': 'No ECG records found for this patient'}, status=400)

    return JsonResponse({'error': 'Invalid request method'}, status=400)


@login_required
def view_consultation_report(request, consultatie_id):
    consultatie = get_object_or_404(Consultatie, id=consultatie_id)
    return render(request, 'users/view_consultation_report.html', {'consultatie': consultatie, 'pacient': request.user})


def view_analysis(request, pacient_id):
    analize = AnalizaMedicala.objects.filter(pacient_id=pacient_id)
    return render(request, 'users/analize.html', {'analize': analize})


@admin_required
def admin_dashboard(request):
    return render(request, 'users/admin_dashboard.html')


def add_review(request, medic_id):
    medic = get_object_or_404(Medic, medic_id=medic_id)
    star_range = range(1, 6)
    if request.method == "POST":
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.medic = medic
            review.pacient = request.user.pacient
            review.save()
            return redirect('pacient_view')

    else:
        form = ReviewForm()

    return render(request, 'users/add_review.html', {'form': form, 'medic': medic, 'star_range': star_range, 'pacient': request.user})


def view_reviews(request):
    # Obținem toți medicii care au rolul 'medic'
    medici = CustomUser.objects.filter(role='medic')  # Filtrăm utilizatorii cu rolul 'medic'
    reviews = None  # Inițializăm variabila review-urilor

    if request.method == "POST":
        medic_id = request.POST.get("medic_id")  # Obținem medicul selectat din dropdown
        if medic_id:
            # Obținem review-urile pentru medicul selectat pe baza medic_id
            reviews = Review.objects.filter(medic_id=medic_id)

    return render(request, "users/view_reviews.html", {"medici": medici, "reviews": reviews, 'pacient': request.user})


def send_programare_email():
    tomorrow = make_aware(datetime.now() + timedelta(days=1))
    tomorrow_date = tomorrow.date()

    programari_maine = Programare.objects.filter(data_programare=tomorrow_date)

    for programare in programari_maine:
        pacient = programare.pacient  # Corect: `Pacient` are `first_name` și `email`
        medic = programare.medic  # Corect: `Medic` are `first_name` și `last_name`

        pacient_nume = f"{pacient.first_name} {pacient.last_name}"
        pacient_email = pacient.email
        medic_nume = f"Dr. {medic.first_name} {medic.last_name}"

        # Construim linkurile pentru confirmare și anulare
        base_url = "http://127.0.0.1:8000"
        confirmation_link = f"{base_url}{reverse('patient_confirm_appointment', args=[programare.id, 'confirm'])}"
        cancel_link = f"{base_url}{reverse('patient_confirm_appointment', args=[programare.id, 'cancel'])}"

        # Creăm conținutul email-ului
        subject = f"Appointment for {tomorrow_date}"
        message = (
            f"Dear {pacient_nume},\n\n"
            f"You have an appointment with {medic_nume} "
            f"on {tomorrow_date} at {programare.ora_programare.strftime('%H:%M')}.\n\n"
            f"To confirm the appointment click on this link:\n{confirmation_link}\n\n"
            f"To cancel the appointment click on this link:\n{cancel_link}\n\n"
            f"We are waiting for you!\n\nBest regards,\nCardiology Platform"
        )

        # Trimitem email-ul pacientului
        send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [pacient_email],
            fail_silently=False,
        )


def statistici_dashboard(request, age=None):
    plots = {}

    try:
        medic_logat = Medic.objects.get(medic=request.user)

        # Statistica după vârstă (dacă este transmisă)
        if age:
            plots['age_sex_norm'] = generate_male_vs_female_over_age(age, medic_logat)

        # Statistici doar pentru pacienții medicului logat
        plots['pacienti_anormali_medic'] = count_patients_outside_normal_range_medic(medic_logat)

        # Pacienți cu/ fără EKG
        with_ekg, without_ekg = count_patients_with_and_without_ekg_medic(medic_logat)
        plots['ekg_presence'] = generate_bar_chart_with_labels(
            with_ekg, without_ekg, "My Patients with and without ECG Records", "ECG")

        # Pacienți cu/ fără analize medicale
        with_analyses, without_analyses = count_patients_with_and_without_analyses_medic(medic_logat)
        plots['analyses_presence'] = generate_bar_chart_with_labels(
            with_analyses, without_analyses, "My Patients with and without Medical Analyses", "Analyses")

        # Alte statistici
        plots['bun_vs_age_boxplot'] = generate_bun_vs_age_boxplot(medic_logat)
        plots['chol_vs_weight'] = generate_cholesterol_vs_weight(medic_logat)
        plots['bmi_vs_tg'] = generate_bmi_vs_tg(medic_logat)
        plots['creatinine_vs_sex'] = generate_creatinine_vs_sex(medic_logat)
        plots['hdl_vs_age'] = generate_hdl_vs_age(medic_logat)
        plots['ldl_vs_weight'] = generate_ldl_vs_weight(medic_logat)
        plots['chol_vs_bmi'] = generate_cholesterol_vs_bmi(medic_logat)

    except Medic.DoesNotExist:
        # În caz că utilizatorul nu este medic
        for key in [
            'age_sex_norm', 'pacienti_anormali_medic', 'ekg_presence', 'analyses_presence',
            'bun_vs_age_boxplot', 'chol_vs_weight', 'bmi_vs_tg',
            'creatinine_vs_sex', 'hdl_vs_age', 'ldl_vs_weight', 'chol_vs_bmi'
        ]:
            plots[key] = None
    plots['pacienti_anormali_all'] = count_patients_outside_normal_range()
    return render(request, 'users/statistici_dashboard.html', {"plots": plots})


def generate_chart(request, age):
    # Fetch data based on the provided age and generate a chart
    patients = Pacient.objects.filter(age__gte=age)

    # Generate the chart
    import matplotlib.pyplot as plt
    from io import BytesIO
    import base64

    # Create a simple plot
    plt.figure(figsize=(6, 4))
    plt.bar(['Male', 'Female'], [patients.filter(sex='M').count(), patients.filter(sex='F').count()])
    plt.title(f"Male vs Female Patients over age {age}")

    # Save plot to PNG and encode to base64
    buffer = BytesIO()
    plt.savefig(buffer, format='png')
    buffer.seek(0)
    image_data = base64.b64encode(buffer.read()).decode('utf-8')
    buffer.close()

    # Return image data to template
    return render(request, 'users/statistici_dashboard.html', {'image_data': image_data})


def add_consultatie(request, programare_id):
    programare = get_object_or_404(Programare, id=programare_id)

    if request.method == 'POST':
        form = ConsultatieForm(request.POST)
        if form.is_valid():
            consultatie = form.save(commit=False)
            consultatie.medic = programare.medic
            consultatie.pacient = programare.pacient
            consultatie.programare = programare
            consultatie.save()
            return redirect('medic_dashboard')
    else:
        form = ConsultatieForm()

    return render(request, 'users/add_consultatie.html', {'form': form, 'programare': programare})


def patient_confirm_appointment(request, appointment_id, action):
    programare = get_object_or_404(Programare, id=appointment_id)

    if action == "confirm":
        programare.status = "confirmed"
        mesaj = f"You confirmed your appointment on {programare.data_programare} at{programare.ora_programare}."
    elif action == "cancel":
        programare.status = "canceled"
        mesaj = f"You canceled your appointment on {programare.data_programare} at{programare.ora_programare}."

    programare.save()
    return render(request, "users/appointment_status.html", {"mesaj": mesaj})


def appointment_status(request):
    return render(request, 'users/appointment_status.html')


def preprocessing_medical_analysis_db(preprocessing_options):
    analize = AnalizaMedicala.objects.select_related('pacient').values(
        'Chol', 'TG', 'HDL', 'LDL', 'Cr', 'BUN',
        'pacient__age', 'pacient__sex', 'pacient__bmi', 'Diagnosis',
        'pacient__pacient_id'
    )

    if not analize:
        return JsonResponse({'error': 'Nu există date pentru predicție'}, status=400)

    df = pd.DataFrame(list(analize))
    pacient_ids = df.pop('pacient__pacient_id').tolist()

    df.rename(columns={'pacient__age': 'age', 'pacient__sex': 'sex', 'pacient__bmi': 'bmi'}, inplace=True)

    df['sex'] = df['sex'].apply(lambda x: 0 if x == 'M' else 1)

    y_true = df.pop('Diagnosis')

    if preprocessing_options.get('remove_missing', False):
        df = df.dropna()

    if preprocessing_options.get('normalize', False):
        scaler = StandardScaler()
        df[df.columns] = scaler.fit_transform(df)

    if preprocessing_options.get('remove_outliers', False):
        df = df[(np.abs(stats.zscore(df)) < 3).all(axis=1)]

    return df, y_true, pacient_ids


def preprocessing_medical_analysis(preprocessing_options, filename):
    filepath = default_storage.path(f"uploads/researcher_datasets_analysis/{filename}")

    try:
        df = pd.read_excel(filepath, engine="openpyxl")
    except Exception as e:
        print(f"Error reading file: {e}")
        return None

    pacient_ids = df.pop('pacient_id').tolist()

    if preprocessing_options.get('remove_missing', False):
        df = df.dropna()

    if preprocessing_options.get('normalize', False):
        scaler = StandardScaler()
        features_to_scale = df.drop(columns=['Diagnosis']).columns
        df[features_to_scale] = scaler.fit_transform(df[features_to_scale])

    if preprocessing_options.get('remove_outliers', False):
        threshold = 2
        z_scores = np.abs(stats.zscore(df))
        acceptable_percentage = (z_scores < threshold).sum(axis=1) / z_scores.shape[1]
        df = df[acceptable_percentage >= 0.8]

    y_true = df.pop('Diagnosis')

    return df, y_true, pacient_ids


def compute_heatmap_medical_analysis(request):
    preprocess_params = json.loads(request.GET.get('preprocessing', '{}'))
    filename = request.GET.get('filename', 'medical_analysis_data.xlsx')
    is_db = request.GET.get('is_db', 'false')
    if is_db:
        df, _, _ = preprocessing_medical_analysis_db(preprocess_params)
    else:
        df, _, _ = preprocessing_medical_analysis(preprocess_params, filename)
    correlation_matrix = df.corr()
    plt.figure(figsize=(10, 8))
    sns.heatmap(correlation_matrix, annot=True, fmt=".2f", cmap='coolwarm', square=True)
    plt.title('Correlation Heatmap Medical Analysis')
    img_io = BytesIO()
    plt.savefig(img_io, format='png')
    img_io.seek(0)

    response = HttpResponse(img_io, content_type='image/png')
    response['Content-Disposition'] = 'inline; filename="heatmap.png"'

    plt.close()

    return response


def run_model(request):
    model_type = request.GET.get('model', '')
    additional_params = json.loads(request.GET.get('params', '{}'))
    preprocessing_options = json.loads(request.GET.get('preprocessing', '{}'))
    n_estimators = int(additional_params.get('n_estimators', 100))
    max_depth = int(additional_params.get('max_depth', 0))
    reg_strength = float(additional_params.get('C', 1.0))
    random_state = int(request.GET.get('random_state', 42))
    gamma = float(additional_params.get('gamma', 0.1))
    hidden_layers_str = additional_params.get('hidden_layers', "100")
    hidden_layers_list = list(map(int, hidden_layers_str.split(',')))
    hidden_layer_sizes = tuple(hidden_layers_list)
    learning_rate = additional_params.get('learning_rate', 'constant')
    max_iter = int(additional_params.get('max_iter', 200))
    activation = additional_params.get('activation', 'relu')
    test_size = json.loads(request.GET.get('testsize', '0.2'))
    filename = request.GET.get('filename', '')
    is_db = request.GET.get('is_db', 'false')

    if is_db == "true":
        df, y_true, pacient_ids = preprocessing_medical_analysis_db(preprocessing_options)
    else:
        df, y_true, pacient_ids = preprocessing_medical_analysis(preprocessing_options, filename)

    df = df[y_true.notna()]
    y_true = y_true[y_true.notna()]

    df = df.drop_duplicates()
    y_true = y_true[df.index]

    x_train, x_test, y_train, y_test = train_test_split(df, y_true, test_size=test_size, random_state=random_state)

    match model_type:
        case 'random_forest':
            model = RandomForestClassifier(n_estimators=n_estimators, random_state=random_state)
        case 'svm':
            model = SVC(C=reg_strength, gamma=gamma, random_state=random_state)
        case 'decision_tree':
            model = DecisionTreeClassifier(max_depth=max_depth, random_state=random_state)
        case 'logistic_regression':
            model = LogisticRegression(C=reg_strength, max_iter=max_iter, random_state=random_state)
        case 'neural_network':
            model = MLPClassifier(
                hidden_layer_sizes=hidden_layer_sizes,
                learning_rate=learning_rate,
                max_iter=max_iter,
                activation=activation,
                random_state=random_state
            )
        case _:
            return JsonResponse({'error': 'Modelul specificat nu există'}, status=400)

    model.fit(x_train, y_train)
    y_pred = model.predict(x_test)

    accuracy = accuracy_score(y_test, y_pred) * 100
    precision = precision_score(y_test, y_pred, average='weighted')
    recall = recall_score(y_test, y_pred, average='weighted')
    f1 = f1_score(y_test, y_pred, average='weighted')

    data_set = filename if not is_db else 'medical_analysis_db'
    ModelAccuracy.objects.update_or_create(
        nume_model=model_type,
        accuracy=accuracy,
        data_set=data_set,
    )

    all_preds = model.predict(df)
    for patient_id, pred in zip(pacient_ids, all_preds):
        Predictions.objects.update_or_create(
            nume_model=model_type,
            data_set=data_set,
            user_id=patient_id,
            defaults={"prediction": str(pred)}
        )
    return JsonResponse({'accuracy': accuracy, 'predictions': y_pred.tolist(), 'precision': precision, 'recall': recall, 'f1_score': f1,
                         'y_true': y_test.tolist(), 'y_pred': y_pred.tolist(), 'model': model_type})


def extract_wavelet_features(coeffs):
    if isinstance(coeffs, str):
        try:
            coeffs = ast.literal_eval(coeffs)
        except Exception as e:
            print(f"Error parsing coeffs: {e}")
            coeffs = []

    mean_val = np.mean(coeffs)
    std_val = np.std(coeffs)
    min_val = np.min(coeffs)
    max_val = np.max(coeffs)
    median_val = np.median(coeffs)
    skewness_val = skew(coeffs) if len(coeffs) > 1 else 0
    kurtosis_val = kurtosis(coeffs) if len(coeffs) > 1 else 0
    return pd.Series([mean_val, std_val, min_val, max_val, median_val, skewness_val, kurtosis_val])


def preprocess_data_ecg_db(preprocessing_options):
    ekg_values = ECGRecord.objects.select_related('pacient').values(
        'avg_rr_interval', 'avg_pp_interval', 'avg_heart_rate',
        'avg_qt_interval', 'avg_qrs_duration', 'avg_pr_interval',
        'avg_st_segment', 'avg_power_spectrum', 'wavelet_detail_coeffs',
        'pacient__age', 'pacient__sex', 'pacient__bmi',
        'statement_category__category', 'pacient__pacient_id'
    )

    if not ekg_values:
        return JsonResponse({'error': 'No ECG data available for prediction'}, status=400)

    df = pd.DataFrame(list(ekg_values))

    pacient_ids = df.pop('pacient__pacient_id').tolist()
    df['statement_category__category'] = df['statement_category__category'].apply(lambda x: 0 if x == 'NORM' else 1)

    df_wavelet_stats = df['wavelet_detail_coeffs'].apply(extract_wavelet_features)
    df[['wavelet_mean', 'wavelet_std', 'wavelet_min', 'wavelet_max', 'wavelet_median', 'wavelet_skew',
        'wavelet_kurtosis']] = df_wavelet_stats

    df.rename(columns={
        'pacient__age': 'age',
        'pacient__sex': 'sex',
        'pacient__bmi': 'bmi',
        'statement_category__category': 'diagnosis'
    }, inplace=True)

    df['sex'] = df['sex'].apply(lambda x: 0 if x == 'M' else 1)

    df.drop(columns=['wavelet_detail_coeffs'], inplace=True)

    if preprocessing_options.get('remove_missing', False):
        df = df.dropna()

    if preprocessing_options.get('normalize', False):
        scaler = StandardScaler()
        features_to_scale = df.drop(columns=['diagnosis'])
        df[features_to_scale.columns] = scaler.fit_transform(features_to_scale)

    if preprocessing_options.get('remove_outliers', False):
        df = df[(np.abs(stats.zscore(df)) < 3).all(axis=1)]

    if preprocessing_options.get('filter_signal', False):
        for ecg in ECGRecord.objects.all():
            filename = os.path.basename(ecg.file_ecg)
            filtered_signal, fs = filter_ekg(filename)
            compute_avg_values_researcher(filename, filtered_signal, fs)

    if preprocessing_options.get('extract_features', False):
        for ekg in ECGRecord.objects.all():
            compute_avg_values_researcher(filename)

    y_true = df.pop('diagnosis')

    df = df[y_true.notna()]
    y_true = y_true[y_true.notna()]

    df = df.dropna()
    y_true = y_true[df.index]

    return df, y_true, pacient_ids


def preprocess_data_ecg(preprocessing_options, filename):
    file_path = default_storage.path(f"uploads/researcher_datasets/{filename}")

    try:
        df = pd.read_csv(file_path)
    except Exception as e:
        return JsonResponse({'error': f'Failed to read CSV: {str(e)}'}, status=400)

    required_columns = [
        'avg_rr_interval', 'avg_pp_interval', 'avg_heart_rate',
        'avg_qt_interval', 'avg_qrs_duration', 'avg_pr_interval',
        'avg_st_segment', 'avg_power_spectrum', 'wavelet_detail_coeffs',
        'age', 'sex', 'patient_id', 'scp_codes', 'filename_lr', 'bmi_value'
    ]

    missing_columns = [col for col in required_columns if col not in df.columns]
    if missing_columns:
        return JsonResponse({'error': f'Missing columns: {", ".join(missing_columns)}'}, status=400)

    df = df.head(40)
    df = df[required_columns]
    pacient_ids = df.pop('patient_id').tolist()

    df['scp_codes'] = df['scp_codes'].apply(lambda x: 0 if x == 'NORM' else 1)

    df.rename(columns={
        'pacient__age': 'age',
        'pacient__sex': 'sex',
        'pacient__bmi': 'bmi',
        'scp_codes': 'diagnosis'
    }, inplace=True)

    df['sex'] = df['sex'].apply(lambda x: 0 if x == 'M' else 1)

    df['filename_lr'] = df['filename_lr'].apply(lambda x: os.path.basename(str(x)))

    if preprocessing_options.get('remove_missing', False):
        df = df.dropna()

    if preprocessing_options.get('filter_signal', False):
        for fname in df['filename_lr']:
            filtered_signal, fs = filter_ekg(fname)
            metrics = compute_avg_values_researcher(filtered_signal=filtered_signal, fs=fs)
            df.loc[df['filename_lr'] == fname, metrics.keys()] = metrics.values()
            df_wavelet_stats = df['wavelet_detail_coeffs'].apply(extract_wavelet_features)
            df[['wavelet_mean', 'wavelet_std', 'wavelet_min', 'wavelet_max', 'wavelet_median', 'wavelet_skew',
                'wavelet_kurtosis']] = df_wavelet_stats
    else:
        df_wavelet_stats = df['wavelet_detail_coeffs'].apply(extract_wavelet_features)
        df[['wavelet_mean', 'wavelet_std', 'wavelet_min', 'wavelet_max', 'wavelet_median', 'wavelet_skew',
            'wavelet_kurtosis']] = df_wavelet_stats

    if preprocessing_options.get('extract_features', False):
        for fname in df['filename_lr']:
            metrics = compute_avg_values_researcher(fname)
            df.loc[df['filename_lr'] == fname, metrics.keys()] = metrics.values()

    df.drop(columns=['filename_lr'], inplace=True)
    df.drop(columns=['wavelet_detail_coeffs'], inplace=True)

    if preprocessing_options.get('normalize', False):
        scaler = StandardScaler()
        features_to_scale = df.drop(
            columns=['diagnosis', 'wavelet_mean', 'wavelet_std', 'wavelet_min', 'wavelet_max', 'wavelet_median', 'wavelet_skew',
                     'wavelet_kurtosis'])
        df[features_to_scale.columns] = scaler.fit_transform(features_to_scale)

    if preprocessing_options.get('remove_outliers', False):
        threshold = 2
        z_scores = np.abs(stats.zscore(df))
        acceptable_percentage = (z_scores < threshold).sum(axis=1) / z_scores.shape[1]
        df = df[acceptable_percentage >= 0.8]

    y_true = df.pop('diagnosis')

    df = df[y_true.notna()]
    y_true = y_true[y_true.notna()]

    df = df.dropna()
    y_true = y_true[df.index]

    return df, y_true, pacient_ids


def compute_heatmap_ekg(request):
    preprocessing_param = unquote(request.GET.get('preprocessing', '{}'))
    filename_param = unquote(request.GET.get('filename', ''))
    is_db = request.GET.get('is_db', 'false')
    try:
        preprocess_params = json.loads(preprocessing_param)
    except json.JSONDecodeError:
        preprocess_params = {}

    if is_db:
        result = preprocess_data_ecg_db(preprocess_params)
    else:
        result = preprocess_data_ecg(preprocess_params, filename_param)

    df, _, _ = result
    ecg_values = ['avg_rr_interval', 'avg_pp_interval', 'avg_heart_rate',
                  'avg_qt_interval', 'avg_qrs_duration', 'avg_pr_interval',
                  'avg_st_segment', 'avg_power_spectrum']
    df_avg = df[ecg_values]
    correlation_matrix = df_avg.corr()
    plt.figure(figsize=(10, 8))
    sns.heatmap(correlation_matrix, annot=True, fmt=".2f", cmap='coolwarm', square=True)
    plt.title('Correlation Heatmap EKG')
    img_io = BytesIO()
    plt.savefig(img_io, format='png')
    img_io.seek(0)

    response = HttpResponse(img_io, content_type='image/png')
    response['Content-Disposition'] = 'inline; filename="heatmap.png"'

    plt.close()

    return response


def run_ekg_model(request):
    model_type = request.GET.get('model', '')
    additional_params = json.loads(request.GET.get('params', '{}'))
    preprocessing_options = json.loads(request.GET.get('preprocessing', '{}'))
    n_estimators = int(additional_params.get('n_estimators', 100))
    max_depth = int(additional_params.get('max_depth', 0))
    reg_strength = float(additional_params.get('C', 1.0))
    random_state = int(request.GET.get('random_state', 42))
    gamma = float(additional_params.get('gamma', 0.1))
    hidden_layers_str = additional_params.get('hidden_layers', "100")
    hidden_layers_list = list(map(int, hidden_layers_str.split(',')))
    hidden_layer_sizes = tuple(hidden_layers_list)
    learning_rate = additional_params.get('learning_rate', 'constant')
    max_iter = int(additional_params.get('max_iter', 200))
    activation = additional_params.get('activation', 'relu')
    test_size = json.loads(request.GET.get('testsize', '0.2'))
    filename = request.GET.get('filename', '')
    is_db = request.GET.get('is_db', 'false')

    if is_db == "true":
        df, y_true, pacient_ids = preprocess_data_ecg_db(preprocessing_options)
    else:
        response = preprocess_data_ecg(preprocessing_options, filename)
        if isinstance(response, JsonResponse):
            print(response.content)
            return JsonResponse({'error': 'Encountered an error while preprocessing the data'}, status=500)
        df, y_true, pacient_ids = response

    x_train, x_test, y_train, y_test = train_test_split(df, y_true, test_size=test_size, random_state=random_state)

    match model_type:
        case 'random_forest':
            model = RandomForestClassifier(n_estimators=n_estimators, random_state=random_state)
        case 'svm':
            model = SVC(C=reg_strength, gamma=gamma, random_state=random_state)
        case 'decision_tree':
            model = DecisionTreeClassifier(max_depth=max_depth, random_state=random_state)
        case 'logistic_regression':
            model = LogisticRegression(C=reg_strength, max_iter=max_iter, random_state=random_state)
        case 'neural_network':
            model = MLPClassifier(
                hidden_layer_sizes=hidden_layer_sizes,
                learning_rate=learning_rate,
                max_iter=max_iter,
                activation=activation,
                random_state=random_state
            )
        case _:
            return JsonResponse({'error': 'Specified model does not exist'}, status=400)

    model.fit(x_train, y_train)
    y_pred = model.predict(x_test)

    accuracy = accuracy_score(y_test, y_pred) * 100
    precision = precision_score(y_test, y_pred, average='weighted')
    recall = recall_score(y_test, y_pred, average='weighted')
    f1 = f1_score(y_test, y_pred, average='weighted')

    data_set = filename if not is_db else 'ekg_db'
    ModelAccuracy.objects.update_or_create(
        nume_model=model_type,
        accuracy=accuracy,
        data_set=data_set,
    )

    all_preds = model.predict(df)
    for patient_id, pred in zip(pacient_ids, all_preds):
        Predictions.objects.update_or_create(
            nume_model=model_type,
            data_set=data_set,
            user_id=patient_id,
            defaults={"prediction": str(pred)}
        )

    return JsonResponse({'accuracy': accuracy, 'predictions': y_pred.tolist(), 'precision': precision, 'recall': recall, 'f1_score': f1,
                         'y_true': y_test.tolist(), 'y_pred': y_pred.tolist(), 'model': model_type})


@login_required
@require_POST
@ensure_csrf_cookie
def save_model(request):
    """Save a trained medical analysis model"""
    try:
        data = json.loads(request.body)

        model_name = data.get('model_name')
        model_type = data.get('model_type')
        accuracy = data.get('accuracy')
        parameters = data.get('parameters')
        preprocessing = data.get('preprocessing')
        random_state = data.get('random_state')
        test_size = data.get('test_size')
        excel_name = data.get('excel_name')
        is_db = data.get('is_db', 'false')

        if not model_name or not model_type or accuracy is None:
            return JsonResponse({'success': False, 'error': 'Missing required fields'})

        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        filename = f"{request.user.id}_{model_name.replace(' ', '_')}_{timestamp}.pkl"
        filepath = os.path.join('uploads', 'saved_models', filename)

        os.makedirs(os.path.join('uploads', 'saved_models'), exist_ok=True)

        if is_db:
            df, y_true, pacient_ids = preprocessing_medical_analysis_db(preprocessing)
        else:
            df, y_true, pacient_ids = preprocessing_medical_analysis(preprocessing, excel_name)

        x_train, x_test, y_train, y_test = train_test_split(df, y_true, test_size=float(test_size), random_state=int(random_state))

        if model_type == 'random_forest':
            n_estimators = int(parameters.get('n_estimators', 100))
            model = RandomForestClassifier(n_estimators=n_estimators, random_state=int(random_state))
        elif model_type == 'svm':
            C = float(parameters.get('C', 1.0))
            gamma = float(parameters.get('gamma', 0.1))
            model = SVC(C=C, gamma=gamma, random_state=int(random_state))
        elif model_type == 'decision_tree':
            max_depth = int(parameters.get('max_depth', 0))
            model = DecisionTreeClassifier(max_depth=max_depth, random_state=int(random_state))
        elif model_type == 'logistic_regression':
            C = float(parameters.get('C', 1.0))
            max_iter = int(parameters.get('max_iter', 1000))
            model = LogisticRegression(C=C, max_iter=max_iter, random_state=int(random_state))
        elif model_type == 'neural_network':
            hidden_layers_str = parameters.get('hidden_layers', "100")
            hidden_layers_list = list(map(int, hidden_layers_str.split(',')))
            hidden_layer_sizes = tuple(hidden_layers_list)
            learning_rate = parameters.get('learning_rate', 'constant')
            max_iter = int(parameters.get('max_iter', 200))
            activation = parameters.get('activation', 'relu')
            model = MLPClassifier(
                hidden_layer_sizes=hidden_layer_sizes,
                learning_rate=learning_rate,
                max_iter=max_iter,
                activation=activation,
                random_state=int(random_state)
            )
        else:
            return JsonResponse({'success': False, 'error': 'Invalid model type'})

        model.fit(x_train, y_train)

        model_data = {
            'model': model,
            'model_name': model_name,
            'model_type': model_type,
            'parameters': parameters,
            'preprocessing': preprocessing,
            'random_state': random_state,
            'test_size': float(test_size),
            'accuracy': accuracy,
            'is_ekg': False,
            'created_at': datetime.now(),
            'created_by': request.user.id,
            'is_db': is_db,
        }

        with open(filepath, 'wb') as f:
            pickle.dump(model_data, f)

        return JsonResponse({
            'success': True,
            'message': f'Model "{model_name}" saved successfully'
        })

    except Exception as e:
        print(f"Error saving model: {str(e)}")
        return JsonResponse({'success': False, 'error': str(e)})


@login_required
@require_POST
@ensure_csrf_cookie
def save_ekg_model(request):
    """Save a trained EKG analysis model"""
    try:
        data = json.loads(request.body)

        model_name = data.get('model_name')
        model_type = data.get('model_type')
        accuracy = data.get('accuracy')
        parameters = data.get('parameters')
        preprocessing = data.get('preprocessing')
        random_state = data.get('random_state')
        test_size = data.get('test_size')
        excel_name = data.get('excel_name')
        is_db = data.get('is_db', 'false')

        if not model_name or not model_type or accuracy is None:
            return JsonResponse({'success': False, 'error': 'Missing required fields'})

        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        filename = f"{request.user.id}_ekg_{model_name.replace(' ', '_')}_{timestamp}.pkl"
        filepath = os.path.join('uploads', 'saved_ekg_models', filename)
        os.makedirs(os.path.join('uploads', 'saved_ekg_models'), exist_ok=True)

        if is_db:
            df, y_true, pacient_ids = preprocess_data_ecg_db(preprocessing)
        else:
            df, y_true, pacient_ids = preprocess_data_ecg(preprocessing, excel_name)

        x_train, x_test, y_train, y_test = train_test_split(df, y_true, test_size=float(test_size), random_state=int(random_state))

        if model_type == 'random_forest':
            n_estimators = int(parameters.get('n_estimators', 100))
            model = RandomForestClassifier(n_estimators=n_estimators, random_state=int(random_state))
        elif model_type == 'svm':
            C = float(parameters.get('C', 1.0))
            gamma = float(parameters.get('gamma', 0.1))
            model = SVC(C=C, gamma=gamma, random_state=int(random_state))
        elif model_type == 'decision_tree':
            max_depth = int(parameters.get('max_depth', 0))
            model = DecisionTreeClassifier(max_depth=max_depth, random_state=int(random_state))
        elif model_type == 'logistic_regression':
            C = float(parameters.get('C', 1.0))
            max_iter = int(parameters.get('max_iter', 1000))
            model = LogisticRegression(C=C, max_iter=max_iter, random_state=int(random_state))
        elif model_type == 'neural_network':
            hidden_layers_str = parameters.get('hidden_layers', "100")
            hidden_layers_list = list(map(int, hidden_layers_str.split(',')))
            hidden_layer_sizes = tuple(hidden_layers_list)
            learning_rate = parameters.get('learning_rate', 'constant')
            max_iter = int(parameters.get('max_iter', 200))
            activation = parameters.get('activation', 'relu')
            model = MLPClassifier(
                hidden_layer_sizes=hidden_layer_sizes,
                learning_rate=learning_rate,
                max_iter=max_iter,
                activation=activation,
                random_state=int(random_state)
            )
        else:
            return JsonResponse({'success': False, 'error': 'Invalid model type'})

        model.fit(x_train, y_train)

        model_data = {
            'model': model,
            'model_name': model_name,
            'model_type': model_type,
            'parameters': parameters,
            'preprocessing': preprocessing,
            'random_state': random_state,
            'test_size': float(test_size),
            'accuracy': accuracy,
            'is_ekg': True,
            'created_at': datetime.now(),
            'created_by': request.user.id,
            'is_db': is_db,
        }

        with open(filepath, 'wb') as f:
            pickle.dump(model_data, f)

        return JsonResponse({
            'success': True,
            'message': f'EKG model "{model_name}" saved successfully'
        })

    except Exception as e:
        print(f"Error saving EKG model: {str(e)}")
        return JsonResponse({'success': False, 'error': str(e)})


@login_required
def get_models(request):
    """Return a list of available saved models for the current user"""
    try:
        models = []
        user_id = request.user.id
        model_dir = MODEL_DIRECTORY

        if not os.path.exists(model_dir):
            return JsonResponse({'models': []})

        for filename in os.listdir(model_dir):
            if filename.startswith(f"{user_id}_") and filename.endswith('.pkl'):
                try:
                    file_path = os.path.join(model_dir, filename)
                    with open(file_path, 'rb') as f:
                        model_data = pickle.load(f)

                    created_date = None
                    if 'created_at' in model_data:
                        created_date = model_data['created_at'].strftime('%d-%m-%Y %H:%M:%S')

                    models.append({
                        'id': filename,
                        'name': model_data.get('model_name', 'Unnamed Model'),
                        'model_type': model_data.get('model_type', 'Unknown'),
                        'accuracy': model_data.get('accuracy', 0),
                        'created_date': created_date,
                        'is_db': model_data.get('is_db', False)
                    })
                except Exception as e:
                    print(f"Error loading model {filename}: {str(e)}")
                    continue

        return JsonResponse({'models': models})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@login_required
def get_ekg_models(request):
    """Return a list of available saved EKG models for the current user"""
    try:
        models = []
        user_id = request.user.id
        model_dir = EKG_MODEL_DIRECTORY

        if not os.path.exists(model_dir):
            return JsonResponse({'models': []})

        for filename in os.listdir(model_dir):
            if filename.startswith(f"{user_id}_ekg_") and filename.endswith('.pkl'):
                try:
                    file_path = os.path.join(model_dir, filename)
                    with open(file_path, 'rb') as f:
                        model_data = pickle.load(f)

                    created_date = None
                    if 'created_at' in model_data:
                        created_date = model_data['created_at'].strftime('%d-%m-%Y %H:%M:%S')

                    models.append({
                        'id': filename,
                        'name': model_data.get('model_name', 'Unnamed EKG Model'),
                        'model_type': model_data.get('model_type', 'Unknown'),
                        'accuracy': model_data.get('accuracy', 0),
                        'created_date': created_date
                    })
                except Exception as e:
                    print(f"Error loading model {filename}: {str(e)}")
                    continue

        return JsonResponse({'models': models})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@login_required
def predict_with_model(request):
    """Use a saved model to make predictions on the full dataset"""
    try:
        model_id = request.GET.get('model_id')
        excel_name = request.GET.get('excel_name')
        is_db = request.GET.get('is_db', 'false')
        if not model_id:
            return JsonResponse({'error': 'No model ID provided'}, status=400)

        user_id = request.user.id
        if not model_id.startswith(f"{user_id}_"):
            return JsonResponse({'error': 'Access denied to this model'}, status=403)

        model_path = os.path.join(MODEL_DIRECTORY, model_id)
        if not os.path.exists(model_path):
            return JsonResponse({'error': 'Model not found'}, status=404)

        with open(model_path, 'rb') as f:
            model_data = pickle.load(f)

        if is_db == "true":
            x_processed, y, _ = preprocessing_medical_analysis_db(model_data.get('preprocessing', {}))
        else:
            x_processed, y, _ = preprocessing_medical_analysis(model_data.get('preprocessing', {}), excel_name)

        model = model_data.get('model')
        y_pred = model.predict(x_processed)

        accuracy = accuracy_score(y, y_pred) * 100
        precision = precision_score(y, y_pred, average='weighted')
        recall = recall_score(y, y_pred, average='weighted')
        f1 = f1_score(y, y_pred, average='weighted')
        model_params = model_data.get('parameters', {})
        model_test_size = model_data.get('test_size', 0.2)
        model_type = model_data.get('model_type', 'Unknown')

        data_set = excel_name if not is_db == "true" else 'ekg_db'
        ModelAccuracy.objects.update_or_create(
            nume_model=model_type,
            accuracy=accuracy,
            data_set=data_set,
        )

        return JsonResponse({
            'accuracy': accuracy,
            'precision': precision,
            'recall': recall,
            'f1_score': f1,
            'y_true': y.tolist(),
            'y_pred': y_pred.tolist(),
            'model': model_type,
            'model_test_size': model_test_size,
            'model_params': model_params,
        })
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@login_required
def predict_with_ekg_model(request):
    """Use a saved EKG model to make predictions on the full dataset"""
    try:
        model_id = request.GET.get('model_id')
        excel_name = request.GET.get('excel_name')
        is_db = request.GET.get('is_db', 'false')
        if not model_id:
            return JsonResponse({'error': 'No model ID provided'}, status=400)

        user_id = request.user.id
        if not model_id.startswith(f"{user_id}_ekg_"):
            return JsonResponse({'error': 'Access denied to this model'}, status=403)

        model_path = os.path.join(EKG_MODEL_DIRECTORY, model_id)
        if not os.path.exists(model_path):
            return JsonResponse({'error': 'Model not found'}, status=404)

        with open(model_path, 'rb') as f:
            model_data = pickle.load(f)

        if is_db == "true":
            x_processed, y, _ = preprocess_data_ecg_db(model_data.get('preprocessing', {}))
        else:
            x_processed, y, _ = preprocess_data_ecg(model_data.get('preprocessing', {}), excel_name)

        model = model_data.get('model')
        y_pred = model.predict(x_processed)

        accuracy = accuracy_score(y, y_pred) * 100
        precision = precision_score(y, y_pred, average='weighted')
        recall = recall_score(y, y_pred, average='weighted')
        f1 = f1_score(y, y_pred, average='weighted')
        model_params = model_data.get('parameters', {})
        model_test_size = model_data.get('test_size', 0.2)
        model_type = model_data.get('model_type', 'Unknown')

        data_set = excel_name if not is_db == "true" else 'ekg_db'
        ModelAccuracy.objects.update_or_create(
            nume_model=model_type,
            accuracy=accuracy,
            data_set=data_set,
        )

        return JsonResponse({
            'accuracy': accuracy,
            'precision': precision,
            'recall': recall,
            'f1_score': f1,
            'y_true': y.tolist(),
            'y_pred': y_pred.tolist(),
            'model': model_type,
            'model_test_size': model_test_size,
            'model_params': model_params,
        })
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@require_POST
def generate_roc_curve(request):
    data = json.loads(request.body)
    y_true = data.get('y_true', [])
    y_pred = data.get('y_pred', [])

    try:
        y_true = np.array(literal_eval(y_true), dtype=np.float32)
        y_pred = np.array(literal_eval(y_pred), dtype=np.float32)
    except (ValueError, SyntaxError) as e:
        return JsonResponse({'error': f'Invalid array data: {str(e)}'}, status=400)

    fpr, tpr, thresholds = roc_curve(y_true, y_pred)
    roc_auc = auc(fpr, tpr)

    plt.figure()
    plt.plot(fpr, tpr, color='darkorange', lw=2, label='ROC curve (area = %0.2f)' % roc_auc)
    plt.plot([0, 1], [0, 1], color='navy', lw=2, linestyle='--')
    plt.xlim([0.0, 1.0])
    plt.ylim([0.0, 1.05])
    plt.xlabel('False Positive Rate')
    plt.ylabel('True Positive Rate')
    plt.title('Receiver Operating Characteristic')
    plt.legend(loc="lower right")

    img_io = BytesIO()
    plt.savefig(img_io, format='png')
    img_io.seek(0)

    response = HttpResponse(img_io, content_type='image/png')
    response['Content-Disposition'] = 'inline; filename="roc_curve.png"'

    return response


@require_POST
def generate_confusion_matrix(request):
    data = json.loads(request.body)
    y_true = data.get('y_true', [])
    y_pred = data.get('y_pred', [])

    try:
        y_true = np.array(literal_eval(y_true), dtype=np.float32)
        y_pred = np.array(literal_eval(y_pred), dtype=np.float32)
    except (ValueError, SyntaxError) as e:
        return JsonResponse({'error': f'Invalid array data: {str(e)}'}, status=400)

    cm = confusion_matrix(y_true, y_pred)
    disp = ConfusionMatrixDisplay(confusion_matrix=cm)
    disp.plot(cmap=plt.cm.Blues)

    img_io = BytesIO()
    plt.savefig(img_io, format='png')
    img_io.seek(0)

    response = HttpResponse(img_io, content_type='image/png')
    response['Content-Disposition'] = 'inline; filename="confusion_matrix.png"'

    return response


@require_POST
def generate_learning_curve(request):
    try:
        data = json.loads(request.body)
        filename = data.get('filename', '')
        is_db = data.get('is_db', 'false')
        is_ekg = data.get('is_ekg', 'false')
        if is_db:
            if is_ekg:
                response = preprocess_data_ecg_db(data.get('preprocessing', {}))
                if isinstance(response, JsonResponse):
                    print(response.content)
                    return JsonResponse({'error': 'Encountered an error while preprocessing the data'}, status=500)
            else:
                response = preprocessing_medical_analysis_db(data.get('preprocessing', {}))
                if isinstance(response, JsonResponse):
                    print(response.content)
                    return JsonResponse({'error': 'Encountered an error while preprocessing the data'}, status=500)
            df, y, _ = response
        else:
            if filename.endswith('.csv'):
                response = preprocess_data_ecg(data.get('preprocessing', {}), filename)
                if isinstance(response, JsonResponse):
                    print(response.content)
                    return JsonResponse({'error': 'Encountered an error while preprocessing the data'}, status=500)
            else:
                response = preprocessing_medical_analysis(data.get('preprocessing', {}), filename)
                if isinstance(response, JsonResponse):
                    print(response.content)
                    return JsonResponse({'error': 'Encountered an error while preprocessing the data'}, status=500)
            df, y, _ = response
        model_type = data.get('model_type', 'random_forest')

        additional_params = json.loads(request.GET.get('params', '{}'))
        n_estimators = int(additional_params.get('n_estimators', 100))
        max_depth = int(additional_params.get('max_depth', 10))
        reg_strength = float(additional_params.get('C', 1.0))
        random_state = int(request.GET.get('random_state', 42))
        gamma = float(additional_params.get('gamma', 0.1))
        hidden_layers_str = additional_params.get('hidden_layers', "100")
        hidden_layers_list = list(map(int, hidden_layers_str.split(',')))
        hidden_layer_sizes = tuple(hidden_layers_list)
        learning_rate = additional_params.get('learning_rate', 'constant')
        max_iter = int(additional_params.get('max_iter', 200))
        activation = additional_params.get('activation', 'relu')
        test_size = json.loads(request.GET.get('testsize', '0.2'))

        plt.figure(figsize=(12, 6))

        if model_type == 'neural_network':
            X_train, X_val, y_train, y_val = train_test_split(
                df, y, test_size=test_size, random_state=random_state
            )

            model = MLPClassifier(
                hidden_layer_sizes=hidden_layer_sizes,
                learning_rate=learning_rate,
                max_iter=max_iter,
                activation=activation,
                random_state=random_state,
                verbose=False
            )

            train_loss = []
            val_accuracy = []

            for i in range(1, max_iter + 1):
                model.partial_fit(X_train, y_train, classes=np.unique(y))
                train_loss.append(model.loss_)
                val_accuracy.append(model.score(X_val, y_val))

            ax1 = plt.gca()
            ax1.plot(range(1, max_iter + 1), train_loss, 'b-', label='Training Loss')
            ax1.set_xlabel('Epochs')
            ax1.set_ylabel('Loss', color='b')
            ax1.tick_params(axis='y', labelcolor='b')
            ax1.set_ylim(bottom=0)

            ax2 = ax1.twinx()
            ax2.plot(range(1, max_iter + 1), val_accuracy, 'r-', label='Validation Accuracy')
            ax2.set_ylabel('Accuracy', color='r')
            ax2.tick_params(axis='y', labelcolor='r')
            ax2.set_ylim(0, 1.1)

            plt.title(f'Neural Network Training\nLoss & Accuracy Over Epochs')
            lines1, labels1 = ax1.get_legend_handles_labels()
            lines2, labels2 = ax2.get_legend_handles_labels()
            ax1.legend(lines1 + lines2, labels1 + labels2, loc='best')

        else:
            match model_type:
                case 'random_forest':
                    model = RandomForestClassifier(n_estimators=n_estimators, random_state=random_state)
                case 'svm':
                    model = SVC(C=reg_strength, gamma=gamma, random_state=random_state)
                case 'decision_tree':
                    model = DecisionTreeClassifier(max_depth=max_depth, random_state=random_state)
                case 'logistic_regression':
                    model = LogisticRegression(C=reg_strength, max_iter=max_iter, random_state=random_state)
                case _:
                    return JsonResponse({'error': 'Specified model does not exist'}, status=400)

            train_sizes, train_scores, val_scores = learning_curve(
                estimator=model,
                X=df,
                y=y,
                cv=StratifiedShuffleSplit(n_splits=5, test_size=test_size),
                train_sizes=np.linspace(0.1, 1.0, 5),
                scoring='accuracy',
                n_jobs=-1,
            )

            train_acc = np.mean(train_scores, axis=1)
            val_acc = np.mean(val_scores, axis=1)
            train_err = 1 - train_acc
            val_err = 1 - val_acc

            plt.plot(train_sizes, train_acc, 'bo-', label='Training Accuracy')
            plt.plot(train_sizes, val_acc, 'go-', label='Validation Accuracy')
            plt.plot(train_sizes, train_err, 'b:', label='Training Error')
            plt.plot(train_sizes, val_err, 'g:', label='Validation Error')

            plt.xlabel('Training Set Size')
            plt.ylabel('Score')
            plt.ylim(0.0, 1.1)
            plt.title(f'{model_type.replace("_", " ").title()} Learning Curve')
            plt.legend(loc='best')

        plt.grid(True, alpha=0.3)
        plt.tight_layout()

        buf = BytesIO()
        plt.savefig(buf, format='png', dpi=150)
        plt.close()
        buf.seek(0)

        return HttpResponse(buf, content_type='image/png')

    except Exception as e:
        print(e)
        return JsonResponse({'error': str(e)}, status=500)


def get_csv_files(request):
    mode = request.GET.get("mode", "")
    if mode == "ekg":
        folder = "uploads/researcher_datasets/"
    else:
        folder = "uploads/researcher_datasets_analysis/"

    try:
        path = default_storage.path(folder)
        if os.path.exists(path) and os.path.isdir(path):
            if mode == "ekg":
                files = [f for f in os.listdir(path) if f.endswith(".csv")]
            else:
                files = [f for f in os.listdir(path) if f.endswith(".xlsx")]
            return JsonResponse({"files": files})
        else:
            return JsonResponse({"files": []})
    except Exception as e:
        return JsonResponse({"files": [], "error": str(e)}, status=500)


def get_models_data(request):
    filename = request.GET.get('filename', '')
    use_database = request.GET.get('use_database', 'false').lower() == 'true'

    all_models = ModelAccuracy.objects.all().order_by('-time_stamp')

    seen_modelsets = set()
    latest_models = []

    for model in all_models:
        model_is_database = model.data_set in ['ekg_db', 'medical_analysis_db']
        print("Model is database is: ", model_is_database)

        if use_database != model_is_database:
            continue

        if not use_database and filename and model.data_set != filename:
            continue

        if model.nume_model not in seen_modelsets:
            seen_modelsets.add(model.nume_model)
            latest_models.append({
                "id": model.id,
                "model_type": model.nume_model,
                "accuracy": model.accuracy,
                "excel_name": model.data_set,
                "created_date": model.time_stamp.strftime('%d-%m-%Y %H:%M:%S'),
                "is_database": model_is_database,
            })

    return JsonResponse({"models": latest_models})


def get_patient_prediction(request, patient_id):
    patient = get_object_or_404(Pacient, pacient_id=patient_id)

    best_model_ekg = ModelAccuracy.objects.filter(data_set="ekg_db").order_by('-accuracy').first()
    best_model_medical = ModelAccuracy.objects.filter(data_set="medical_analysis_db").order_by('-accuracy').first()
    if not best_model_ekg and not best_model_medical:
        return JsonResponse({'error': 'No models available'}, status=404)

    prediction_ekg = Predictions.objects.filter(user_id=patient.pacient.id, data_set="ekg_db", nume_model=best_model_ekg.nume_model).first()
    prediction_medical_analysis = Predictions.objects.filter(user_id=patient.pacient.id, data_set="medical_analysis_db",
                                                             nume_model=best_model_medical.nume_model).first()

    if not prediction_ekg and not prediction_medical_analysis:
        return JsonResponse({'error': 'No prediction available for this patient'}, status=404)

    return JsonResponse({
        'model_name_ekg': best_model_ekg.nume_model if prediction_ekg else None,
        'accuracy_ekg': best_model_ekg.accuracy if prediction_ekg else None,
        'model_name_medical_analysis': best_model_medical.nume_model if prediction_medical_analysis else None,
        'accuracy_medical_analysis': best_model_medical.accuracy if prediction_medical_analysis else None,
        'prediction_ekg': prediction_ekg.prediction if prediction_ekg else None,
        'prediction_medical_analysis': prediction_medical_analysis.prediction if prediction_medical_analysis else None,
    })
