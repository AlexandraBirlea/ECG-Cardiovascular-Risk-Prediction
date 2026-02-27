import csv
import json
import logging
import os
import shutil
import uuid
import zipfile
from datetime import datetime
from itertools import islice

import matplotlib
import openpyxl
import pywt
import scipy
import wfdb
from django.contrib.auth.hashers import make_password
from django.core.files.storage import default_storage
from django.http import JsonResponse
from scipy.signal import butter, filtfilt

from .models import Medic, CustomUser, ECGRecord, ECGCode
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
from io import BytesIO
import base64


logger = logging.getLogger(__name__)
matplotlib.use('Agg')

def process_files(file_path_csv, file_path_zip, row_limit=40):

    with open(file_path_csv, newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        for row in islice(reader, row_limit):
            try:
                sex_value = row.get("sex", "").strip()
                if sex_value in ["1", "M"]:
                    sex = "M"
                elif sex_value in ["0", "F"]:
                    sex = "F"
                else:
                    sex = None

                patient_id = row.get("patient_id").strip()
                if not patient_id:
                    print(f"Skipping row due to missing patient_id: {row}")
                    continue


                user, _ = CustomUser.objects.update_or_create(
                    username=str(uuid.uuid4()),
                    defaults={
                        "first_name": row.get("firstname", ""),
                        "last_name": row.get("name", ""),
                        "password": make_password("1234"),
                        "role": "pacient",
                    }
                )

                bmi = None
                height = row.get("height", None)
                weight = row.get("weight", None)

                if height and weight:
                    try:
                        height = float(height) / 100
                        weight = float(weight)
                        bmi = weight / (height ** 2)
                    except ValueError:
                        bmi = None

                if height == "":
                    height = None
                else:
                    height = row.get("height", None)

                pacient, _ = Pacient.objects.update_or_create(
                    pacient=user,
                    defaults={
                        "age": row.get("age", None),
                        "address": row.get("address", ""),
                        "telefon": row.get("telefon", ""),
                        "sex": sex,
                        "inaltime": height,
                        "greutate": row.get("weight", None),
                        "bmi": bmi,
                        "medic": Medic.objects.filter(medic_id=row.get("medic_id")).first()
                    }
                )

                filename_full = row.get("filename_lr", "")
                target_dir = "uploads/ecg_files"
                os.makedirs(default_storage.path(target_dir), exist_ok=True)

                base_path = None

                with zipfile.ZipFile(file_path_zip, "r") as zip_ref:
                    for search_file in zip_ref.namelist():
                        if filename_full in search_file:
                            file_name = os.path.basename(search_file)
                            file_base_name, file_extension = os.path.splitext(file_name)

                            final_relative_path = os.path.join(target_dir, file_base_name)

                            final_absolute_path = default_storage.path(final_relative_path)

                            extracted_path = zip_ref.extract(search_file, default_storage.path("uploads/temp"))

                            shutil.move(default_storage.path(extracted_path), final_absolute_path + file_extension)

                            if base_path is None:
                                base_path = final_relative_path

                            if os.path.exists(final_absolute_path + ".dat") and os.path.exists(final_absolute_path + ".hea"):
                                break

                shutil.rmtree(default_storage.path("uploads/temp"))

                if not base_path:
                    print(f"Files not found for base filename: {filename_full}")
                    continue

                recording_date_str = row.get("recording_date", "").strip()
                if recording_date_str:
                    try:
                        recording_date = datetime.strptime(recording_date_str, "%m/%d/%Y %H:%M")
                    except ValueError:
                        logger.error(f"Invalid date format: {recording_date_str}")
                        recording_date = None
                else:
                    recording_date = None

                scp_code = row.get("scp_codes", "").strip()
                if scp_code:
                    matching_codes = ECGCode.objects.filter(category=scp_code)
                    if matching_codes.exists():
                        egc_code = matching_codes.first()
                    else:
                        egc_code = None

                ecg_record, _ = ECGRecord.objects.update_or_create(
                    ecg_id=int(float(row.get("ecg_id", None))),
                    defaults={
                        "pacient": pacient,
                        "file_ecg": base_path,
                        "recording_date": recording_date,
                        "infarction_stadium1": row.get("infarction_stadium1", ""),
                        "infarction_stadium2": row.get("infarction_stadium2", ""),
                        "report": row.get("report", ""),
                        "baseline_drift": row.get("baseline_drift", ""),
                        "static_noise": row.get("static_noise", ""),
                        "statement_category": egc_code,
                    }
                )
                compute_avg_values(ecg_record)

            except Exception as e:
                print(f"Error processing row {row}: {e}")


def generate_plot():

    buffer = io.BytesIO()
    plt.savefig(buffer, format='png')
    buffer.seek(0)
    image_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')
    plt.close()
    return image_base64


def process_files2(file_path_excel):


    try:
        wb = openpyxl.load_workbook(file_path_excel)
        sheet = wb.active

        for row in sheet.iter_rows(min_row=2, values_only=True):
            try:

                chol = row[0]
                tg = row[1]
                hdl = row[2]
                ldl = row[3]
                cr = row[4]
                bun = row[5]
                pacient_id = row[6]
                diagnosis = row[7]



                patient = Pacient.objects.filter(pacient_id=pacient_id).first()

                if not patient:
                    print(f"Patient with ID {pacient_id} not found.")
                    continue


                medical_analysis, _ = AnalizaMedicala.objects.update_or_create(
                    pacient=patient,
                    defaults={
                        "Chol": chol,
                        "TG": tg,
                        "HDL": hdl,
                        "LDL": ldl,
                        "Cr": cr,
                        "BUN": bun,
                        "Diagnosis": diagnosis
                    }
                )

                print(f"Processed medical analysis for patient {pacient_id}.")
            except Exception as e:
                print(f"Error processing row {row}: {e}")

        wb.close()
        print("Excel file processed successfully.")

    except Exception as e:
        print(f"Error reading the Excel file: {e}")


import io


def generate_male_vs_female_over_age(age):
    non_norm_patients = Pacient.objects.exclude(
        ecg_records__statement_category__statement_category__iexact="NORM"
    ).distinct()
    male_over_age = non_norm_patients.objects.filter(sex='M', age__gte=age).count()
    female_over_age = non_norm_patients.objects.filter(sex='F', age__gte=age).count()

    labels = ['Male', 'Female']
    values = [male_over_age, female_over_age]

    fig, ax = plt.subplots()
    ax.bar(labels, values, color=['blue', 'pink'])
    ax.set_title(f'Male vs Female Patients over {age} years')
    ax.set_ylabel(f'Number of Patients over {age}')


    buf = io.BytesIO()
    plt.savefig(buf, format='png')
    buf.seek(0)
    img_str = base64.b64encode(buf.read()).decode('utf-8')
    buf.close()
    return img_str


def generate_plots_non_norm():

    non_norm_patients = Pacient.objects.exclude(
        ecg_records__statement_category__statement_category__iexact="NORM"
    ).distinct()

    patients_data = list(non_norm_patients.values('sex', 'inaltime', 'greutate', 'age'))
    df = pd.DataFrame.from_records(patients_data)

    plots = {}


    if "age" in df.columns:
        plt.figure(figsize=(8, 5))
        sns.histplot(data=df, x="age", hue="sex", kde=True, bins=30, palette="coolwarm")
        plt.title("Distribution of age and sex for people with diagnosis")
        plt.xlabel("Age")
        plt.ylabel("Number of patients")
        plots['age-sex-non-norm'] = generate_plot()


    if "age" in df.columns:
        plt.figure(figsize=(8, 5))
        sns.histplot(data=df, x="age", kde=True, bins=30, color="teal")
        plt.title("Distribution of age for people with diagnosis")
        plt.xlabel("Age")
        plt.ylabel("Number of patients")
        plots['age-non-norm'] = generate_plot()

    return plots


def load_ecg(file_path):

    record = wfdb.rdrecord(file_path)
    signal = record.p_signal
    fs = record.fs
    leads = record.sig_name

    return signal, fs, leads


def detect_qrs(signal, fs, lead_index=1):

    ecg_signal = signal[:, lead_index]
    qrs_peaks, _ = scipy.signal.find_peaks(ecg_signal, distance=fs * 0.6, height=0.3, prominence=0.4)
    return qrs_peaks, ecg_signal


def detect_qrs_duration(ecg_signal, qrs_peaks, fs):

    qrs_durations = []
    for peak in qrs_peaks:
        left_base = max(0, peak - int(0.05 * fs))
        right_base = min(len(ecg_signal) - 1, peak + int(0.05 * fs))
        qrs_durations.append((right_base - left_base) / fs)
    return np.array(qrs_durations)


def detect_p_t_waves(ecg_signal, qrs_peaks, fs):

    p_peaks, _ = scipy.signal.find_peaks(ecg_signal, distance=fs * 0.2, height=0.15, prominence=0.2)
    t_peaks, _ = scipy.signal.find_peaks(ecg_signal, distance=fs * 0.4, height=0.2, prominence=0.25)
    return p_peaks, t_peaks


def analyze_intervals(qrs_peaks, p_peaks, fs):

    if len(qrs_peaks) > 1:
        rr_intervals = np.diff(qrs_peaks) / fs
        heart_rate = 60 / rr_intervals
        qt_intervals = rr_intervals * 0.4
        pr_intervals = rr_intervals * 0.2
    else:
        rr_intervals, heart_rate, qt_intervals, pr_intervals = np.array([]), np.array([]), np.array([]), np.array([])

    if len(p_peaks) > 1:
        pp_intervals = np.diff(p_peaks) / fs
    else:
        pp_intervals = np.array([])

    return rr_intervals, heart_rate, qt_intervals, pr_intervals, pp_intervals


def analyze_st_segment(ecg_signal, qrs_peaks, fs):

    st_segments = []
    for peak in qrs_peaks:
        st_index = min(peak + int(0.08 * fs), len(ecg_signal) - 1)
        st_segments.append(ecg_signal[st_index])
    return np.array(st_segments)


def plot_ecg_with_features(ecg_signal, qrs_peaks, p_peaks, t_peaks, st_segments, fs):

    plt.figure(figsize=(12, 6))
    plt.plot(ecg_signal, label="ECG Signal")
    plt.scatter(qrs_peaks, ecg_signal[qrs_peaks], color='red', marker='o', label='QRS Peaks')
    plt.scatter(p_peaks, ecg_signal[p_peaks], color='green', marker='x', label='P Peaks')
    plt.scatter(t_peaks, ecg_signal[t_peaks], color='blue', marker='s', label='T Peaks')
    plt.scatter(qrs_peaks + int(0.08 * fs), st_segments, color='purple', marker='d', label='ST Segments')
    plt.scatter(qrs_peaks, ecg_signal[qrs_peaks], color='orange', marker='^', label='R Peaks')
    plt.xlabel("Samples")
    plt.ylabel("Amplitude")
    plt.title("ECG Signal with Marked Features")
    plt.legend()
    plt.grid()

    buffer = io.BytesIO()
    plt.savefig(buffer, format='png')
    buffer.seek(0)
    image_data = base64.b64encode(buffer.read()).decode('utf-8')
    buffer.close()

    plt.close()
    return image_data


def compute_additional_ecg_features(ecg_signal):

    freqs = np.fft.rfftfreq(len(ecg_signal), d=1)
    power_spectrum = np.abs(np.fft.rfft(ecg_signal)) ** 2
    avg_power_spectrum = np.mean(power_spectrum) if len(power_spectrum) > 0 else None


    coeffs = pywt.wavedec(ecg_signal, 'db4', level=3)
    wavelet_details = coeffs[1]
    wavelet_detail_coeffs = wavelet_details.tolist()

    return avg_power_spectrum, wavelet_detail_coeffs


def compute_avg_values(ecg_record, filtered_signal=None, fs=None):

    try:
        if filtered_signal is None or fs is None:
            signal, fs, leads = load_ecg(ecg_record.file_ecg)
        else:
            signal = filtered_signal

        qrs_peaks, ecg_signal = detect_qrs(signal, fs)
        qrs_durations = detect_qrs_duration(ecg_signal, qrs_peaks, fs)

        p_peaks, t_peaks = detect_p_t_waves(ecg_signal, qrs_peaks, fs)

        rr_intervals, heart_rate, qt_intervals, pr_intervals, pp_intervals = analyze_intervals(qrs_peaks, p_peaks, fs)

        st_segments = analyze_st_segment(ecg_signal, qrs_peaks, fs)
        avg_power_spectrum, wavelet_detail_coeffs = compute_additional_ecg_features(ecg_signal)

        metrics = {
            "avg_pp_interval": np.mean(pp_intervals) if len(pp_intervals) else None,
            "avg_rr_interval": np.mean(rr_intervals) if len(rr_intervals) else None,
            "avg_heart_rate": np.mean(heart_rate) if len(heart_rate) else None,
            "avg_qt_interval": np.mean(qt_intervals) if len(qt_intervals) else None,
            "avg_pr_interval": np.mean(pr_intervals) if len(pr_intervals) else None,
            "avg_qrs_duration": np.mean(qrs_durations) if len(qrs_durations) else None,
            "avg_st_segment": np.mean(st_segments) if len(st_segments) else None,
            "avg_power_spectrum": avg_power_spectrum,
            "wavelet_detail_coeffs": wavelet_detail_coeffs
        }

        ecg_record.__class__.objects.filter(ecg_id=ecg_record.ecg_id).update(**metrics)

    except Exception as e:
        print(f"Error processing ECG data for record {ecg_record.ecg_id}: {e}")


def compute_avg_values_researcher(file_ecg=None, filtered_signal=None, fs=None):
    if filtered_signal is None or fs is None:
        signal, fs, leads = load_ecg(default_storage.path(f"uploads/ecg_files_researcher/{file_ecg}"))
    else:
        signal = filtered_signal

    qrs_peaks, ecg_signal = detect_qrs(signal, fs)
    qrs_durations = detect_qrs_duration(ecg_signal, qrs_peaks, fs)

    p_peaks, t_peaks = detect_p_t_waves(ecg_signal, qrs_peaks, fs)

    rr_intervals, heart_rate, qt_intervals, pr_intervals, pp_intervals = analyze_intervals(qrs_peaks, p_peaks, fs)

    st_segments = analyze_st_segment(ecg_signal, qrs_peaks, fs)
    avg_power_spectrum, wavelet_detail_coeffs = compute_additional_ecg_features(ecg_signal)

    metrics = {
        "avg_pp_interval": np.mean(pp_intervals) if len(pp_intervals) else None,
        "avg_rr_interval": np.mean(rr_intervals) if len(rr_intervals) else None,
        "avg_heart_rate": np.mean(heart_rate) if len(heart_rate) else None,
        "avg_qt_interval": np.mean(qt_intervals) if len(qt_intervals) else None,
        "avg_pr_interval": np.mean(pr_intervals) if len(pr_intervals) else None,
        "avg_qrs_duration": np.mean(qrs_durations) if len(qrs_durations) else None,
        "avg_st_segment": np.mean(st_segments) if len(st_segments) else None,
        "avg_power_spectrum": avg_power_spectrum,
        "wavelet_detail_coeffs": json.dumps(wavelet_detail_coeffs)
    }
    return metrics


def generate_ecg_for_pacient(ecg_record):
    signal, fs, leads = load_ecg(ecg_record.file_ecg)
    qrs_peaks, ecg_signal = detect_qrs(signal, fs)
    p_peaks, t_peaks = detect_p_t_waves(ecg_signal, qrs_peaks, fs)
    st_segments = analyze_st_segment(ecg_signal, qrs_peaks, fs)

    image_data = plot_ecg_with_features(ecg_signal, qrs_peaks, p_peaks, t_peaks, st_segments, fs)
    return JsonResponse({"image_data": image_data})


from collections import defaultdict

ORDERED_ANALYSES = ['Chol', 'TG', 'HDL', 'LDL', 'Cr', 'BUN']

NORMAL_RANGES = {
    'Chol': (3.1, 5.2),
    'TG': (0.4, 1.7),
    'HDL': (1.03, 1.55),
    'LDL': (1.29, 3.36),
    'Cr': (53, 106),
    'BUN': (2.5, 7.1),
}


def count_patients_outside_normal_range():

    analiza_anormala_count = defaultdict(set)


    for analiza in AnalizaMedicala.objects.all():
        for camp, (min_val, max_val) in NORMAL_RANGES.items():
            valoare = getattr(analiza, camp, None)
            if valoare is not None and (valoare < min_val or valoare > max_val):
                analiza_anormala_count[camp].add(analiza.pacient_id)


    analiza_anormala_count = {key: len(analiza_anormala_count.get(key, [])) for key in ORDERED_ANALYSES}


    for key in NORMAL_RANGES.keys():
        if key not in analiza_anormala_count:
            analiza_anormala_count[key] = 0


    plt.figure(figsize=(8, 5))
    plt.bar(analiza_anormala_count.keys(), analiza_anormala_count.values(), color='red')
    plt.ylabel("Number of pacients")
    plt.xlabel("Type of analysys")
    plt.title("Distribution of all patients with abnormal analyses")
    plt.xticks(rotation=45)


    buffer = BytesIO()
    plt.savefig(buffer, format="png", bbox_inches="tight")
    buffer.seek(0)
    image_base64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
    buffer.close()

    return image_base64


def count_patients_outside_normal_range_medic(medic_logat):

    analiza_anormala_count = defaultdict(set)

    analiza_anormala_count = {key: len(analiza_anormala_count.get(key, [])) for key in ORDERED_ANALYSES}


    pacienti_medic = Pacient.objects.filter(medic=medic_logat)
    analize_medic = AnalizaMedicala.objects.filter(pacient__in=pacienti_medic)

    for analiza in analize_medic:
        for camp, (min_val, max_val) in NORMAL_RANGES.items():
            valoare = getattr(analiza, camp, None)
            if valoare is not None and (valoare < min_val or valoare > max_val):
                analiza_anormala_count[camp] += 1


    plt.figure(figsize=(8, 5))
    plt.bar(analiza_anormala_count.keys(), analiza_anormala_count.values(), color='blue')
    plt.ylabel("Number of pacients")
    plt.xlabel("Type of analysys")
    plt.title("Distribution of your patients with abnormal analyses")
    plt.xticks(rotation=45)


    buffer = BytesIO()
    plt.savefig(buffer, format="png", bbox_inches="tight")
    buffer.seek(0)
    image_base64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
    buffer.close()

    return image_base64


def generate_bun_vs_age_boxplot(medic_logat):
    bun_analize = AnalizaMedicala.objects.filter(pacient__medic=medic_logat).exclude(BUN__isnull=True)
    data = []
    for analiza in bun_analize:
        pacient = analiza.pacient
        if pacient.age and analiza.BUN:
            try:
                value = float(analiza.BUN)
                data.append({'age': pacient.age, 'bun': value})
            except ValueError:
                continue
    if not data:
        return None
    df = pd.DataFrame(data)
    df['age_group'] = pd.cut(df['age'], bins=[0, 18, 35, 50, 65, 120], labels=['0-18', '19-35', '36-50', '51-65', '66+'])
    plt.figure(figsize=(8, 5))
    sns.boxplot(x='age_group', y='bun', data=df)
    plt.title("Distribution of Blood Urea Nitrogen by Age for Cardiovascular Patients")
    plt.xlabel("Age Group")
    plt.ylabel("BUN Value")
    plt.grid(True)
    buffer = BytesIO()
    plt.savefig(buffer, format='png')
    buffer.seek(0)
    image_data = base64.b64encode(buffer.read()).decode('utf-8')
    buffer.close()
    return image_data

from users.models import Pacient, ECGRecord, AnalizaMedicala

def count_patients_with_and_without_ekg_medic(medic_logat):
    pacienti = Pacient.objects.filter(medic=medic_logat)
    with_ekg = pacienti.filter(ecg_records__isnull=False).distinct().count()
    total = pacienti.count()
    without_ekg = total - with_ekg
    return with_ekg, without_ekg


def count_patients_with_and_without_analyses_medic(medic_logat):
    pacienti = Pacient.objects.filter(medic=medic_logat)
    with_analyses = pacienti.filter(analize_medicale__isnull=False).distinct().count()
    total = pacienti.count()
    without_analyses = total - with_analyses
    return with_analyses, without_analyses


def generate_bar_chart_with_labels(count_with, count_without, title, label_base):
    import matplotlib.pyplot as plt
    from io import BytesIO
    import base64

    labels = [f'{label_base} Present', f'{label_base} Absent']
    values = [count_with, count_without]

    plt.figure(figsize=(6, 4))
    bars = plt.bar(labels, values, color=['green', 'red'])

    for bar in bars:
        height = bar.get_height()
        plt.text(bar.get_x() + bar.get_width() / 2.0, height, str(height), ha='center', va='bottom')

    plt.title(title)
    plt.ylabel("Number of Patients")
    plt.tight_layout()

    buffer = BytesIO()
    plt.savefig(buffer, format='png')
    buffer.seek(0)
    image_data = base64.b64encode(buffer.read()).decode('utf-8')
    buffer.close()
    plt.close()

    return image_data

def generate_cholesterol_vs_weight(medic_logat):
    data = []
    analize = AnalizaMedicala.objects.filter(pacient__medic=medic_logat).exclude(Chol__isnull=True).select_related('pacient')

    for analiza in analize:
        if analiza.pacient.greutate:
            cholesterol_mmol = analiza.Chol
            data.append({'weight': analiza.pacient.greutate, 'cholesterol': cholesterol_mmol})
    if not data:
        return None

    df = pd.DataFrame(data)

    plt.figure(figsize=(7, 5))
    sns.scatterplot(x="weight", y="cholesterol", data=df, alpha=0.6)


    z = np.polyfit(df["weight"], df["cholesterol"], 2)
    p = np.poly1d(z)
    x_range = np.linspace(df["weight"].min(), df["weight"].max(), 100)
    plt.plot(x_range, p(x_range), color='blue', linestyle='-', linewidth=2, label="Trend Line (Polynomial)")


    plt.axhline(5.18, color='green', linestyle='dashed', label="Desirable Chol <5.18 mmol/L")
    plt.axhline(5.7, color='orange', linestyle='dashed', label="Borderline High 5.18–6.18 mmol/L")
    plt.axhline(6.19, color='red', linestyle='dashed', label="High Chol >6.18 mmol/L")

    plt.title("Correlation Between Total Cholesterol Values and Weight")
    plt.xlabel("Weight (kg)")
    plt.ylabel("Cholesterol (mmol/L)")
    plt.legend()
    plt.grid(True)

    buffer = BytesIO()
    plt.savefig(buffer, format='png')
    buffer.seek(0)
    image_data = base64.b64encode(buffer.read()).decode('utf-8')
    buffer.close()
    return image_data


def generate_bmi_vs_tg(medic_logat):
    data = []
    analize = AnalizaMedicala.objects.filter(pacient__medic=medic_logat).exclude(TG__isnull=True).select_related('pacient')
    for analiza in analize:
        pacient = analiza.pacient
        if pacient.bmi:
            data.append({'BMI': pacient.bmi, 'TG': analiza.TG})
    if not data:
        return None
    df = pd.DataFrame(data)
    plt.figure(figsize=(7, 5))
    sns.scatterplot(x="BMI", y="TG", data=df, alpha=0.6)
    z = np.polyfit(df["BMI"], df["TG"], 2)
    p = np.poly1d(z)
    x_range = np.linspace(df["BMI"].min(), df["BMI"].max(), 100)
    plt.plot(x_range, p(x_range), color='blue', linestyle='-', linewidth=2, label="Trend Line (Polynomial)")
    plt.axhline(y=1.7, color='green', linestyle='--', linewidth=2, label='Normal <1.7 mmol/L')
    plt.axhline(y=2.2, color='orange', linestyle='--', linewidth=2, label='Borderline High 1.8-2.2 mmol/L')
    plt.axhline(y=5.6, color='red', linestyle='--', linewidth=2, label='High 2.3-5.6 mmol/L')
    plt.axhline(y=5.7, color='darkred', linestyle='--', linewidth=2, label='Very High ≥5.7 mmol/L')
    plt.title("Correlation between BMI and Triglycerides values")
    plt.xlabel("BMI (kg/m²)")
    plt.ylabel("Triglycerides (mmol/L)")
    plt.legend()
    plt.grid(True)
    buffer = BytesIO()
    plt.savefig(buffer, format='png')
    buffer.seek(0)
    image_data = base64.b64encode(buffer.read()).decode('utf-8')
    buffer.close()
    return image_data


def generate_creatinine_vs_sex(medic_logat):
    data = []
    analize = AnalizaMedicala.objects.filter(pacient__medic=medic_logat).exclude(Cr__isnull=True).select_related('pacient')
    for analiza in analize:
        data.append({'sex': analiza.pacient.sex, 'creatinine': analiza.Cr})
    if not data:
        return None
    df = pd.DataFrame(data)
    plt.figure(figsize=(7, 5))
    sns.boxplot(x="sex", y="creatinine", data=df)
    plt.axhline(y=115, color='blue', linestyle='--', linewidth=2, label="Upper Limit (Men) 115 µmol/L")
    plt.axhline(y=62, color='blue', linestyle='--', linewidth=2, label="Lower Limit (Men) 62 µmol/L")
    plt.axhline(y=97, color='red', linestyle='--', linewidth=2, label="Upper Limit (Women) 97 µmol/L")
    plt.axhline(y=44, color='red', linestyle='--', linewidth=2, label="Lower Limit (Women) 44 µmol/L")
    plt.title("Distribution of Creatinine Level by Sex")
    plt.xlabel("Sex")
    plt.ylabel("Creatinine (µmol/L)")
    plt.legend()
    plt.grid(True)
    buffer = BytesIO()
    plt.savefig(buffer, format='png')
    buffer.seek(0)
    image_data = base64.b64encode(buffer.read()).decode('utf-8')
    buffer.close()
    return image_data


def generate_hdl_vs_age(medic_logat):
    data = []
    analize = AnalizaMedicala.objects.filter(pacient__medic=medic_logat).exclude(HDL__isnull=True).select_related('pacient')
    for analiza in analize:
        if analiza.pacient.age:
            data.append({'age': analiza.pacient.age, 'HDL': analiza.HDL})
    if not data:
        return None
    df = pd.DataFrame(data)
    plt.figure(figsize=(7, 5))
    sns.scatterplot(x="age", y="HDL", data=df, alpha=0.6)
    z = np.polyfit(df["age"], df["HDL"], 2)
    p = np.poly1d(z)
    x_range = np.linspace(df["age"].min(), df["age"].max(), 100)
    plt.plot(x_range, p(x_range), color='blue', linestyle='-', linewidth=2, label="Trend Line (Polynomial)")
    plt.axhline(y=1.03, color='red', linestyle='--', linewidth=2, label="Low HDL <1.03 mmol/L (Risk)")
    plt.axhline(y=1.55, color='green', linestyle='--', linewidth=2, label="High HDL >1.55 mmol/L (Protective)")
    plt.title("Distribution of HDL values  by Age")
    plt.xlabel("Age")
    plt.ylabel("HDL (mmol/L)")
    plt.legend()
    plt.grid(True)
    buffer = BytesIO()
    plt.savefig(buffer, format='png')
    buffer.seek(0)
    image_data = base64.b64encode(buffer.read()).decode('utf-8')
    buffer.close()
    return image_data


def generate_ldl_vs_weight(medic_logat):
    data = []
    analize = AnalizaMedicala.objects.filter(pacient__medic=medic_logat).exclude(LDL__isnull=True).select_related('pacient')
    for analiza in analize:
        if analiza.pacient.greutate:
            data.append({'weight': analiza.pacient.greutate, 'LDL': analiza.LDL})
    if not data:
        return None
    df = pd.DataFrame(data)
    plt.figure(figsize=(7, 5))
    sns.scatterplot(x="weight", y="LDL", data=df, alpha=0.6)
    sns.regplot(x="weight", y="LDL", data=df, scatter=False, color='blue', line_kws={"linewidth": 2}, label="Trend Line (Linear)")
    plt.axhline(y=2.6, color='green', linestyle='--', linewidth=2, label="Normal LDL <2.6 mmol/L")
    plt.axhline(y=3.3, color='orange', linestyle='--', linewidth=2, label="Moderate Risk 2.6-3.3 mmol/L")
    plt.axhline(y=3.4, color='red', linestyle='--', linewidth=2, label="High Risk >3.4 mmol/L")
    plt.title("Correlation between LDL values and Weight")
    plt.xlabel("Weight (kg)")
    plt.ylabel("LDL (mmol/L)")
    plt.legend()
    plt.grid(True)
    buffer = BytesIO()
    plt.savefig(buffer, format='png')
    buffer.seek(0)
    image_data = base64.b64encode(buffer.read()).decode('utf-8')
    buffer.close()
    return image_data


import numpy as np


def generate_cholesterol_vs_bmi(medic_logat):
    data = []
    analize = AnalizaMedicala.objects.filter(pacient__medic=medic_logat).exclude(Chol__isnull=True).select_related('pacient')
    for analiza in analize:
        if analiza.pacient.bmi:
            data.append({'BMI': analiza.pacient.bmi, 'cholesterol': analiza.Chol})
    if not data:
        return None
    df = pd.DataFrame(data)
    plt.figure(figsize=(7, 5))
    sns.scatterplot(x="BMI", y="cholesterol", data=df, alpha=0.6)
    z = np.polyfit(df["BMI"], df["cholesterol"], 2)
    p = np.poly1d(z)
    x_range = np.linspace(df["BMI"].min(), df["BMI"].max(), 100)
    plt.plot(x_range, p(x_range), color='blue', linestyle='-', linewidth=2, label="Trend Line (Polynomial)")
    plt.axhline(5.18, color='green', linestyle='dashed', label="Desirable Chol <5.18 mmol/L")
    plt.axhline(5.7, color='orange', linestyle='dashed', label="Borderline High 5.18–6.18 mmol/L")
    plt.axhline(6.19, color='red', linestyle='dashed', label="High Chol >6.18 mmol/L")
    plt.title("Correlation between total cholesterol values  and BMI")
    plt.xlabel("BMI (kg/m²)")
    plt.ylabel("Cholesterol (mmol/L)")
    plt.legend()
    plt.grid(True)
    buffer = BytesIO()
    plt.savefig(buffer, format='png')
    buffer.seek(0)
    image_data = base64.b64encode(buffer.read()).decode('utf-8')
    buffer.close()
    return image_data


def bandpass_filter(signal, lowcut, highcut, fs, order=4):
    nyquist = 0.5 * fs
    low = lowcut / nyquist
    high = highcut / nyquist
    b, a = butter(order, [low, high], btype='band')
    return filtfilt(b, a, signal)


def filter_ekg(file_ecg):
    record_path = default_storage.path(f"uploads/ecg_files_researcher/{file_ecg}")
    record = wfdb.rdrecord(record_path)
    ecg_signal = record.p_signal
    fs = record.fs
    filtered_signal = np.zeros_like(ecg_signal)
    for i in range(ecg_signal.shape[1]):
        filtered_signal[:, i] = bandpass_filter(ecg_signal[:, i], 0.5, 40, fs)
    return filtered_signal, fs