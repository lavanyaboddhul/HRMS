# forms.py
from django import forms
from .models import Contact

class ContactForm(forms.ModelForm):
    class Meta:
        model = Contact
        fields = ['name', 'email', 'phone', 'status']
        widgets = {
            'status': forms.Select(choices=Contact.STATUS_CHOICES),
        }
