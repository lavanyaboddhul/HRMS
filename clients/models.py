from django.db import models
from django.core.validators import EmailValidator
from accounts.models import Company

class Client(models.Model):
    STATUS_CHOICES = [
        ('Active', 'Active'),
        ('Inactive', 'Inactive'),
        
    ]

    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name='clients',
        verbose_name="Company_Name"
    )

    client_id = models.CharField(
        max_length=20,
        verbose_name="Client ID"
    )

    client_name = models.CharField(
        max_length=100,
        verbose_name="Client Name"
    )

    email = models.EmailField(
        validators=[EmailValidator()],
        verbose_name="Email Address"
    )

    phone = models.CharField(
        max_length=15,
        verbose_name="Phone Number",
        blank=True,
        null=True
    )

    company_name = models.CharField(
        max_length=150,
        verbose_name="Client’s Company Name"
    )

    address = models.TextField(
        blank=True,
        null=True,
        verbose_name="Address"
    )

    status = models.CharField(max_length=20, choices=STATUS_CHOICES)


    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Created at"
    )

    class Meta:
        db_table = 'client'
        ordering = ['-created_at']
        unique_together = ('company', 'client_id')
        verbose_name = "Client"
        verbose_name_plural = "Clients"

    def __str__(self):
        return f"{self.client_name} ({self.client_id})"

    def save(self, *args, **kwargs):
        if not self.client_id:
            prefix = "ID_"
            last_client = Client.objects.filter(
                company=self.company,
                client_id__startswith=prefix
            ).order_by('-id').first()

            if last_client and last_client.client_id.startswith(prefix):
                # Extract numeric part and increment
                last_number = int(last_client.client_id.replace(prefix, ''))
                new_number = last_number + 1
            else:
                new_number = 1

            self.client_id = f"{'ID_'}{new_number:05d}"  # ID_00001, ID_00002, ...


            next_id = 1
            if last_client and last_client.client_id:
                try:
                    last_num = int(last_client.client_id.replace(prefix, ''))
                    next_id = last_num + 1
                except ValueError:
                    next_id = 1

            # Ensure uniqueness even in case of concurrent saves
            while True:
                new_client_id = f"{prefix}{next_id:04d}"
                if not Client.objects.filter(company=self.company, client_id=new_client_id).exists():
                    self.client_id = new_client_id
                    break
                next_id += 1

        super().save(*args, **kwargs)


#Agreement#

# clients/models.py
from django.db import models

class Agreement(models.Model):
    CONTRACT_TYPE_CHOICES = [
        ('Retainer', 'Retainer'),
        ('On-demand', 'On-demand'),
        ('Project-based', 'Project-based'),
    ]

    PAYMENT_TERM_CHOICES = [
        ('30 days', '30 days'),
        ('All milestones', 'All milestones'),
    ]

    YES_NO_CHOICES = [
        ('Yes', 'Yes'),
        ('No', 'No'),
    ]

    client = models.OneToOneField('clients.Client', on_delete=models.CASCADE, related_name='agreement')
    start_date = models.DateField(null=True, blank=True,verbose_name='Start Date')
    end_date = models.DateField(null=True, blank=True,verbose_name='End Date')
    contract_type = models.CharField(max_length=50, choices=CONTRACT_TYPE_CHOICES, blank=True, verbose_name='Contract Type')
    
    agreement_file = models.FileField(upload_to='agreements/', null=True, blank=True,verbose_name='Agreement File')
    payment_term = models.CharField(max_length=50, choices=PAYMENT_TERM_CHOICES, blank=True,verbose_name='Payment Term ')
    contract_value = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,verbose_name='Contract Value')

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Agreement - {self.client.client_name}"


from django.db import models
from django.conf import settings
class ClientDocument(models.Model):
    DOCUMENT_CHOICES = [
        ("MOA/Company Certificate", "MOA / Company Certificate"),
        ("NDA Document", "NDA Document"),
        ("Client Onboarding Form", "Client Onboarding Form"),
        ("Compliance Certificate", "Compliance Certificate"),
        ("Other", "Other"),
    ]
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name='documents', null=True, blank=True)
    document_type = models.CharField(max_length=50, choices=DOCUMENT_CHOICES)
    other_document_type = models.CharField(max_length=255, blank=True, null=True)
    document_file = models.FileField(upload_to="client_documents/")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.other_document_type if self.document_type == "Other" else self.document_type