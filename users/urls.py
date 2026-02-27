from django.urls import path
from .views import view_schedule

from .views import login_view, add_consultatie, logout_view, register_view, medic_dashboard,\
 \
    pacient_dashboard, admin_dashboard, \
 \
    statistici_dashboard, upload_excel, generate_chart, send_programare_email, patient_confirm_appointment, \
    view_patient_profile, \
 \
    import_patient_data, run_model, view_patienttatble, view_analize, upload_files, create_medic, set_doctor_schedule, pacient_view, \
 \
    create_programare_pacient, view_patient_profile_short, add_review, view_reviews, view_ecg_record, \
    view_consultation_report, view_analysis, update_patient_profile, researcher_view, run_ekg_model, compute_heatmap_ekg, \
    compute_heatmap_medical_analysis, save_ekg_model, save_model, get_models, get_ekg_models, predict_with_model, predict_with_ekg_model, \
    generate_roc_curve, generate_confusion_matrix, generate_learning_curve, import_patient_data_researcher, upload_files_researcher, \
    upload_excel_researcher, get_csv_files, get_models_data, get_patient_prediction

urlpatterns = [

    path('login/', login_view, name='login'),

    path('logout/', logout_view, name='logout'),

    path('researcher/', researcher_view, name='researcher_view'),

    path('register/', register_view, name='register'),

    path('medic/dashboard/', medic_dashboard, name='medic_dashboard'),

    path('pacient/dashboard/', pacient_dashboard, name='pacient_dashboard'),

    path('admin/dashboard/', admin_dashboard, name='admin_dashboard'),

    path('statistici/dashboard/', statistici_dashboard, name='statistici_dashboard'),

    path('import_patient/', import_patient_data, name='import_patient_data'),

    path('upload_files/', upload_files, name='upload_files'),

    path('upload_excel/', upload_excel, name='upload_excel'),

    path("admin/medic/create/", create_medic, name="create_medic"),

    path('set_doctor_schedule/', set_doctor_schedule, name='set_doctor_schedule'),

    path('pacient/view/', pacient_view, name='pacient_view'),


    path('create_programare_pacient/', create_programare_pacient, name='create_programare_pacient'),

    path('add-review/<int:medic_id>/', add_review, name='add_review'),

    path('view-reviews/', view_reviews, name='view_reviews'),

    path('statistici/dashboard/generate-chart/<int:age>/', generate_chart, name='generate_chart'),

    path('pacient/profile/<int:patient_id>/', view_patient_profile, name='view_patient_profile'),
    path('pacient/profileshort/<int:pacient_id>/', view_patient_profile_short, name='view_patient_profile_short'),

    path('pacient/profile/<int:patient_id>/view_ecg_record/', view_ecg_record, name='view_ecg_record'),

    path('medic/add_consultatie/<int:programare_id>/', add_consultatie, name='add_consultatie'),

    path("medic/send_email/", send_programare_email, name="send_programare_email"),

    path('confirm-appointment/<int:appointment_id>/<str:action>/', patient_confirm_appointment, name='patient_confirm_appointment'),

    path("appointment-status/<int:appointment_id>/<str:action>/", patient_confirm_appointment, name="patient_confirm_appointment"),

    path('consultatie/<int:consultatie_id>/', view_consultation_report, name='view_consultation_report'),

    path('analiza_medicala/<int:pacient_id>/', view_analysis, name='view_analysis'),

    path('update_patient_profile/<int:patient_id>/', update_patient_profile, name='update_patient_profile'),

    path('analize/', view_analize, name='view_analize'),
    path('view_patienttatble/<int:pacient_id>', view_patienttatble, name='view_patienttatble'),
    path('researcher/run_model/', run_model, name='run_model'),
    path('researcher/run_ekg_model/', run_ekg_model, name='run_ekg_model'),
    path('researcher/compute_heatmap_ekg/', compute_heatmap_ekg, name='compute_heatmap'),
    path('researcher/compute_heatmap/', compute_heatmap_medical_analysis, name='heatmap_medical_analysis'),
    path('researcher/save_ekg_model/', save_ekg_model, name='save_ekg_model'),
    path('researcher/save_model/', save_model, name='save_model'),
    path('researcher/get_models/', get_models, name='get_models'),
    path('researcher/get_ekg_models/', get_ekg_models, name='get_ekg_models'),
    path('researcher/predict_with_model/', predict_with_model, name='predict_with_model'),
    path('researcher/predict_with_ekg_model/', predict_with_ekg_model, name='predict_with_ekg_model'),
    path('researcher/roc_auc_ekg/', generate_roc_curve, name='generate_roc_curve'),
    path('researcher/roc_auc/', generate_roc_curve, name='generate_roc_curve'),
    path('researcher/confusion_matrix/', generate_confusion_matrix, name='generate_confusion_matrix'),
    path('researcher/confusion_matrix_ekg/', generate_confusion_matrix, name='generate_confusion_matrix_ekg'),
    path('researcher/show_learning_curve_ekg/', generate_learning_curve, name='generate_learning_curve_ekg'),
    path('researcher/show_learning_curve/', generate_learning_curve, name='generate_learning_curve'),
    path('researcher/import_patient_researcher/', import_patient_data_researcher, name='import_patient_data_researcher'),
    path('researcher/upload_files_researcher/', upload_files_researcher, name='upload_files_researcher'),
    path('researcher/upload_excel_researcher/', upload_excel_researcher, name='upload_excel_researcher'),
    path("researcher/get_csv_files/", get_csv_files, name="get_csv_files"),
    path('researcher/get_models_data/', get_models_data, name='get_models_data'),
    path('pacient/<int:patient_id>/predictions/', get_patient_prediction, name='get_patient_prediction'),
    path('view_schedule/', view_schedule, name='view_schedule'),
]
