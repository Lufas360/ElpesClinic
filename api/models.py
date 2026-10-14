from django.db import models

class StaffUser(models.Model):
    id = models.CharField(max_length=100, primary_key=True)
    display_name = models.CharField(max_length=255)
    role = models.CharField(max_length=50)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

class Contact(models.Model):
    id = models.CharField(max_length=100, primary_key=True)
    display_name = models.CharField(max_length=255, null=True, blank=True)
    phone = models.CharField(max_length=50, null=True, blank=True)
    email = models.EmailField(null=True, blank=True)
    citizen_card = models.CharField(max_length=50, null=True, blank=True)
    address = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

class Service(models.Model):
    id = models.CharField(max_length=100, primary_key=True)
    code = models.CharField(max_length=50)
    label = models.CharField(max_length=255)
    is_active = models.BooleanField(default=True)

class PipelineStage(models.Model):
    id = models.CharField(max_length=100, primary_key=True)
    code = models.CharField(max_length=50)
    label = models.CharField(max_length=255)
    position = models.IntegerField()
    is_terminal = models.BooleanField(default=False)

class Opportunity(models.Model):
    id = models.CharField(max_length=100, primary_key=True)
    source = models.CharField(max_length=100)
    pipeline_stage = models.ForeignKey(PipelineStage, on_delete=models.PROTECT)
    service = models.ForeignKey(Service, null=True, blank=True, on_delete=models.SET_NULL)
    staff_user = models.ForeignKey(StaffUser, null=True, blank=True, on_delete=models.SET_NULL)
    contact = models.ForeignKey(Contact, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

class LeadSubmission(models.Model):
    id = models.CharField(max_length=100, primary_key=True)
    source = models.CharField(max_length=100)
    source_form = models.CharField(max_length=100)
    idempotency_key = models.CharField(max_length=100, unique=True)
    submitted_name = models.CharField(max_length=255, null=True, blank=True)
    submitted_phone = models.CharField(max_length=50, null=True, blank=True)
    submitted_email = models.CharField(max_length=255, null=True, blank=True)
    state = models.CharField(max_length=50)
    received_at = models.DateTimeField(auto_now_add=True)
    contact = models.ForeignKey(Contact, null=True, blank=True, on_delete=models.SET_NULL)
    opportunity = models.ForeignKey(Opportunity, null=True, blank=True, on_delete=models.SET_NULL)

class Calendar(models.Model):
    id = models.CharField(max_length=100, primary_key=True)
    google_calendar_id = models.CharField(max_length=255)
    label = models.CharField(max_length=255)
    time_zone = models.CharField(max_length=50)
    is_active = models.BooleanField(default=True)

class Appointment(models.Model):
    id = models.CharField(max_length=100, primary_key=True)
    google_event_id = models.CharField(max_length=255, null=True, blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    booking_state = models.CharField(max_length=50)
    sync_state = models.CharField(max_length=50)
    service = models.ForeignKey(Service, null=True, blank=True, on_delete=models.SET_NULL)
    contact = models.ForeignKey(Contact, on_delete=models.CASCADE)
    calendar = models.ForeignKey(Calendar, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)