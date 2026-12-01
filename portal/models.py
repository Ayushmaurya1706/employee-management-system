from django.db import models

class Employee(models.Model):
    Employee_ID= models.CharField(max_length=30)
    Emp_name=models.CharField(max_length=40)
    Department=models.CharField(max_length=30)
    Designation=models.CharField(max_length=30)
    Work_Mode=models.CharField(max_length=30)
    Casual_Leave=models.IntegerField(default=12)
    Annual_Leave=models.IntegerField(default=18)
    Status=models.CharField(max_length=30, default='Active')
    Username = models.CharField(max_length=30, unique=True)
    Password = models.CharField(max_length=255)

def __str__(self):
    return self.Emp_name

class LeaveApplication(models.Model):

    LEAVE_TYPES = [
        ('Casual Leave', 'Casual Leave'),
        ('Annual Leave', 'Annual Leave'),
        ('Sick Leave', 'Sick Leave'),
    ]

    STATUS_CHOICES = [
        ('Pending', 'Pending'),
        ('Approved', 'Approved'),
        ('Rejected', 'Rejected'),
        ('Cancelled', 'Cancelled'),
    ]

    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE
    )

    leave_type = models.CharField(
        max_length=30,
        choices=LEAVE_TYPES
    )

    start_date = models.DateField()
    end_date = models.DateField()
    number_of_days = models.IntegerField()
    reason = models.TextField()

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='Pending'
    )

    applied_date = models.DateTimeField(
        auto_now_add=True
    )

    def __str__(self):
        return f"{self.employee.Emp_name} - {self.leave_type}"


class Conversation(models.Model):
    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name="conversations"
    )
    title = models.CharField(max_length=150, default="New Conversation")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f"{self.employee.Emp_name} - {self.title} ({self.created_at.strftime('%Y-%m-%d %H:%M')})"


class ChatMessage(models.Model):
    SENDER_CHOICES = [
        ('user', 'User'),
        ('assistant', 'Assistant'),
    ]

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="messages"
    )
    sender = models.CharField(max_length=20, choices=SENDER_CHOICES)
    message = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['timestamp']

    def __str__(self):
        return f"[{self.sender}] {self.conversation.id}: {self.message[:30]}"


class EmployeeNotification(models.Model):
    """In-app notification for an employee (leave approved, rejected, etc.)."""

    TYPE_CHOICES = [
        ('leave_approved',  'Leave Approved'),
        ('leave_rejected',  'Leave Rejected'),
        ('leave_cancelled', 'Leave Cancelled'),
        ('hr_update',       'HR / Policy Update'),
        ('general',         'General'),
    ]

    employee   = models.ForeignKey(
        'Employee',
        on_delete=models.CASCADE,
        related_name='notifications'
    )
    notif_type = models.CharField(max_length=30, choices=TYPE_CHOICES, default='general')
    message    = models.TextField()
    is_read    = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.notif_type}] {self.employee.Emp_name}: {self.message[:50]}"

    @classmethod
    def create_for_employee(cls, employee, notif_type, message):
        """Convenience constructor — always employee-scoped."""
        return cls.objects.create(
            employee=employee,
            notif_type=notif_type,
            message=message,
        )


class HRPolicySetting(models.Model):
    default_casual_leave = models.IntegerField(default=12)
    default_annual_leave = models.IntegerField(default=18)
    probation_period_months = models.IntegerField(default=3)
    allow_self_cancellation = models.BooleanField(default=True)
    notify_leave_submission = models.BooleanField(default=True)
    notify_leave_cancellation = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_settings(cls):
        settings_obj, created = cls.objects.get_or_create(id=1)
        return settings_obj

    def __str__(self):
        return f"HR Policy Settings (Updated: {self.updated_at.strftime('%Y-%m-%d %H:%M')})"
