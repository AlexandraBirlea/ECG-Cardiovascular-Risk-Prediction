from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from datetime import date
from django.utils import timezone



class CustomUserManager(BaseUserManager):
    def create_user(self, username, email=None, password=None, **extra_fields):
        if not username:
            raise ValueError("The Username field must be set")
        email = self.normalize_email(email)
        user = self.model(username=username, email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", "admin")

        if extra_fields.get("role") != "admin":
            raise ValueError("Superuser must have role='admin'.")

        return self.create_user(username, email, password, **extra_fields)



class CustomUser(AbstractUser):
    ROLE_CHOICES = (
        ("admin", "Admin"),
        ("medic", "Medic"),
        ("pacient", "Pacient"),
        ("researcher", "Researcher"),
    )
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default="pacient")

    objects = CustomUserManager()

    def is_admin(self):
        return self.role == "admin"

    def is_medic(self):
        return self.role == "medic"

    def is_pacient(self):
        return self.role == "pacient"

    def is_researcher(self):
        return self.role == "researcher"


class Researcher(models.Model):
    researcher = models.OneToOneField(CustomUser, on_delete=models.CASCADE, primary_key=True)
    telefon = models.CharField(max_length=30, blank=True, null=True)

    def __str__(self):
        return f"{self.researcher.first_name} {self.researcher.last_name} - Researcher"


class Medic(models.Model):
    medic = models.OneToOneField(CustomUser, on_delete=models.CASCADE, primary_key=True)
    specializare = models.CharField(max_length=50, blank=True, null=True)
    telefon = models.CharField(max_length=15, blank=True, null=True)
    spital = models.CharField(max_length=150, blank=True, null=True)

    def __str__(self):
        return f"{self.medic.first_name} {self.medic.last_name}"

class Schedule(models.Model):
    medic = models.ForeignKey(Medic, on_delete=models.CASCADE, related_name="schedules")
    data_programare = models.DateField()
    ora_start = models.TimeField()
    ora_end = models.TimeField()

    class Meta:
        unique_together = ('medic', 'data_programare')  # Asigură că există o singură programare pe zi pentru fiecare doctor

    def __str__(self):
        return f"{self.medic.first_name} {self.medic.last_name}"


class Pacient(models.Model):
    pacient = models.OneToOneField(CustomUser, on_delete=models.CASCADE, primary_key=True)
    age = models.IntegerField(blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    telefon = models.CharField(max_length=30, blank=True, null=True)
    sex = models.CharField(max_length=10, choices=[("M", "Male"), ("F", "Female")], null=True, blank=True)
    inaltime = models.FloatField(null=True, blank=True)
    greutate = models.FloatField(null=True, blank=True)
    bmi = models.FloatField(null=True, blank=True)
    medic = models.ForeignKey(Medic, on_delete=models.SET_NULL, null=True, blank=True, related_name="pacienti")

    def __str__(self):
        return f"{self.pacient.first_name} {self.pacient.last_name} - Pacient"



class ECGCode(models.Model):
    category = models.CharField(max_length=255, blank=True, null=True)
    description = models.CharField(max_length=255, blank=True, null=True)
    statement_category = models.CharField(max_length=255, blank=True, null=True)
    SCP_ECG_Statement_Description = models.CharField(max_length=255, blank=True, null=True)
    diagnostic_subclass = models.CharField(max_length=255, blank=True, null=True)

    def __str__(self):
        return f"ECG Code {self.category}: {self.description}"



class ECGRecord(models.Model):
    ecg_id = models.AutoField(primary_key=True)
    pacient = models.ForeignKey(Pacient, on_delete=models.CASCADE, related_name="ecg_records")
    file_ecg = models.TextField(null=True, blank=True)
    recording_date = models.DateTimeField(null=True, blank=True)
    avg_rr_interval = models.FloatField(null=True, blank=True)
    avg_pp_interval = models.FloatField(null=True, blank=True)
    avg_heart_rate = models.FloatField(null=True, blank=True)
    avg_qt_interval = models.FloatField(null=True, blank=True)
    avg_qrs_duration = models.FloatField(null=True, blank=True)
    avg_pr_interval = models.FloatField(null=True, blank=True)
    avg_st_segment = models.FloatField(null=True, blank=True)


    avg_power_spectrum = models.FloatField(null=True, blank=True)
    wavelet_detail_coeffs = models.JSONField(null=True, blank=True)

    infarction_stadium1 = models.TextField(blank=True, null=True)
    infarction_stadium2 = models.TextField(blank=True, null=True)
    report = models.TextField(blank=True, null=True)
    baseline_drift = models.TextField(blank=True, null=True)
    static_noise = models.TextField(blank=True, null=True)
    statement_category = models.ForeignKey(ECGCode, on_delete=models.SET_NULL, null=True, blank=True)

    def __str__(self):
        return f"ECG {self.ecg_id} for {self.pacient.pacient.first_name} {self.pacient.pacient.last_name}"


class Programare(models.Model):
    STATUS_CHOICES = [
        ("waiting", "Waiting"),
        ("confirmed", "Confirmed"),
        ("canceled", "Canceled"),
    ]
    medic = models.ForeignKey(CustomUser, on_delete=models.CASCADE, limit_choices_to={'role': 'medic'}, related_name='programari_medici')
    pacient = models.ForeignKey(CustomUser, on_delete=models.CASCADE, null=True, limit_choices_to={'role': 'pacient'},
                                related_name='programari_pacienti')
    data_programare = models.DateField()
    ora_programare = models.TimeField()
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="waiting"
    )


def __str__(self):
    return f"Programare {self.pacient} cu {self.medic} pe {self.data_programare} la {self.ora_programare} - {self.status}"


class Review(models.Model):
    medic = models.ForeignKey(Medic, on_delete=models.CASCADE, related_name='reviews')
    pacient = models.ForeignKey(Pacient, on_delete=models.CASCADE, related_name='reviews')
    rating = models.IntegerField(choices=[(1, '1 Star'), (2, '2 Stars'), (3, '3 Stars'), (4, '4 Stars'), (5, '5 Stars')], default=5)
    text = models.TextField(blank=True, null=True)
    data_review = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Review for {self.medic.medic.first_name} {self.medic.medic.last_name} by {self.pacient.pacient.first_name} {self.pacient.pacient.last_name}"


class Consultatie(models.Model):
    programare = models.OneToOneField(Programare, on_delete=models.CASCADE)
    medic = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="medic_id")
    pacient = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="pacient_id")
    reason = models.TextField()
    diagnosis = models.TextField()
    treatment = models.TextField()
    followup_plan = models.TextField()
    data_consultatie = models.DateField(default=date.today)

    def __str__(self):
        return f"Consultatie {self.id} - {self.pacient.first_name} {self.pacient.last_name}"


class AnalizaMedicala(models.Model):
    pacient = models.ForeignKey(Pacient, on_delete=models.CASCADE, related_name="analize_medicale")
    Chol = models.FloatField(null=True, blank=True)
    TG = models.FloatField(null=True, blank=True)
    HDL = models.FloatField(null=True, blank=True)
    LDL = models.FloatField(null=True, blank=True)
    Cr = models.FloatField(null=True, blank=True)
    BUN = models.FloatField(null=True, blank=True)
    Diagnosis = models.FloatField(null=True, blank=True)

    def __str__(self):
        return f"Analizele medicale pentru {self.pacient.pacient.first_name} {self.pacient.pacient.last_name}"


class Predictions(models.Model):
    nume_model = models.CharField(max_length=255)
    data_set = models.TextField(null=True, blank=True)
    prediction = models.TextField(null=True, blank=True)
    user_id = models.IntegerField(null=True, blank=True)

    def __str__(self):
        return f"{self.nume_model} - {self.user_id.pacient.first_name} {self.user_id.pacient.last_name} - {self.data_set} - {self.prediction}"


class ModelAccuracy(models.Model):
    nume_model = models.CharField(max_length=255)
    accuracy = models.FloatField(null=True, blank=True)
    data_set = models.TextField(null=True, blank=True)
    time_stamp = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"{self.nume_model} - {self.accuracy:.2f}"
