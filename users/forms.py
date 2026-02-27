from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError

from .models import CustomUser, Pacient, Review, Consultatie, Medic
from .validators import validate_telefon


class CustomUserLoginForm(AuthenticationForm):
    username = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Username'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Password'}))


class CustomUserRegisterForm(UserCreationForm):
    first_name = forms.CharField(max_length=30, required=True, help_text="Mandatory")
    last_name = forms.CharField(max_length=30, required=True, help_text="Mandatory")
    email = forms.EmailField(required=True, help_text="Mandatory")

    ROLE_CHOICES = [
        ('medic', 'Doctor'),
        ('pacient', 'Pacient'),
        ('researcher', 'Researcher'),
    ]
    role = forms.ChoiceField(choices=ROLE_CHOICES, required=True,
                             widget=forms.Select(attrs={'class': 'form-control', 'id': 'role-choice'}))

    telefon = forms.CharField(max_length=20, required=False, widget=forms.TextInput(
        attrs={'class': 'form-control', 'id': 'telefon', 'placeholder': 'Telephone'}),label="Telephone",validators=[validate_telefon] )
    spital = forms.CharField(max_length=200, required=False, widget=forms.TextInput(
        attrs={'class': 'form-control', 'id': 'spital', 'placeholder': 'Hospital'}))
    specializare = forms.CharField(max_length=100, required=False, widget=forms.TextInput(
        attrs={'class': 'form-control', 'id': 'specializare', 'placeholder': 'Medical specialty'}))

    class Meta:
        model = CustomUser
        fields = ['username', 'first_name', 'last_name', 'email', 'role', 'password1', 'password2', 'telefon', 'spital',
                  'specializare']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Username'})
        self.fields['first_name'].widget.attrs.update({'class': 'form-control', 'placeholder': 'First Name'})
        self.fields['last_name'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Last Name'})
        self.fields['email'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Email'})
        self.fields['password1'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Password'})
        self.fields['password2'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Confirm Password'}),
        self.fields['telefon'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Telephone'})



        if 'role' in self.data and self.data['role'] in {'pacient', 'researcher'}:

            self.fields['spital'].widget = forms.HiddenInput()
            self.fields['specializare'].widget = forms.HiddenInput()
            self.fields['spital'].label = ''
            self.fields['specializare'].label = ''

        elif 'role' in self.data and self.data['role'] == 'medic':

            self.fields['spital'].widget = forms.TextInput(
                attrs={'class': 'form-control', 'id': 'spital', 'placeholder': 'Hospital'})
            self.fields['specializare'].widget = forms.TextInput(
                attrs={'class': 'form-control', 'id': 'specializare', 'placeholder': 'Medical specialty'})
            self.fields['spital'].label = 'Hospital'
            self.fields['specializare'].label = 'Medical specialty'

        elif self.instance and self.instance.role == 'medic':
            self.fields['spital'].widget = forms.TextInput(
                attrs={'class': 'form-control', 'id': 'spital', 'placeholder': 'Hospital'})
            self.fields['specializare'].widget = forms.TextInput(
                attrs={'class': 'form-control', 'id': 'specializare', 'placeholder': 'Medical specialty'})
            self.fields['spital'].label = 'Hospital'
            self.fields['specializare'].label = 'Medical specialty'




from .models import Programare, CustomUser


class ProgramareForm(forms.ModelForm):
    medic = forms.ModelChoiceField(queryset=CustomUser.objects.filter(role='medic'), empty_label="Choose a doctor", label="Doctor")
    pacient = forms.ModelChoiceField(queryset=CustomUser.objects.filter(role='pacient'), empty_label="Choose a patient", label="Pacient")
    data_programare = forms.DateField(label="Appointment Date")
    ora_programare = forms.TimeField(label="Appointment Time")

    class Meta:
        model = Programare
        fields = ['medic', 'pacient', 'ora_programare', 'data_programare']


class ProgramareForm2(forms.ModelForm):
    medic = forms.ModelChoiceField(queryset=CustomUser.objects.filter(role='medic'), empty_label="Choose a doctor", label="Doctor")
    data_programare = forms.DateField(label="Appointment Date")
    ora_programare = forms.TimeField(label="Appointment Time")
    class Meta:
        model = Programare
        fields = ['medic', 'data_programare', 'ora_programare']

def validate_age(value):
    if value == 0 or value > 99:
        raise ValidationError('Value is not in the range of normal age.')

class PacientProfileUpdateForm(forms.ModelForm):
    age = forms.IntegerField(validators=[validate_age])
    class Meta:
        model = Pacient
        fields = ['age', 'telefon', 'sex']


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ['rating', 'text']


class ConsultatieForm(forms.ModelForm):
    class Meta:
        model = Consultatie
        fields = ['reason', 'diagnosis', 'treatment', 'followup_plan']
        labels = {
            'reason': 'Motive of consult',
            'followup_plan': 'Recomandations'
        }
