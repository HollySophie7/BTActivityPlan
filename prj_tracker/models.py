import uuid
from django.db import models 
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

from prj_tracker import apps

class UserPermission(models.Model):
    code = models.CharField(max_length=50, unique=True)  # e.g. "ADD_PROJECT"
    name = models.CharField(max_length=100)  # e.g. "Add Project"
    description = models.TextField(blank=True, null=True)
    status = models.BooleanField(default=True)  # active/inactive
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name
    
class UserRole(models.Model):
    name = models.CharField(max_length=100, unique=True)  # e.g. "Developer"
    description = models.TextField(blank=True, null=True)
    status = models.BooleanField(default=True)
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    permissions = models.ManyToManyField(UserPermission, related_name="permissions")

    def __str__(self):
        return self.name

class UserProfile(models.Model):
    
    AVAILABILITY_STATUS_CHOICES = [
        ('available', 'Available'),
        ('busy', 'Busy'),
        ('overloaded', 'Overloaded'),
        ('on_leave', 'On Leave'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, primary_key=True, verbose_name="User")
    role = models.ManyToManyField(UserRole, null=True, blank=True, related_name="roles")
    availability_status = models.CharField(max_length=100, blank=True, null=True, default='available', choices=AVAILABILITY_STATUS_CHOICES)
    current_projects_count = models.IntegerField(default=0)
    specialization = models.CharField(max_length=100, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    def __str__(self):
        return f'{self.user.username} - {[_role.name for _role in self.role.all()] if self.role else "No Role"}'
    
    # TODO: Add a method to update the current_projects_count
    def get_roles_display(self):
        """Return comma-separated role names"""
        return ", ".join([role.name for role in self.role.all()]) if self.role.exists() else "No Role"
    
    def get_primary_role(self):
        """Return the first role (useful for single role display)"""
        return self.role.first() if self.role.exists() else None
    
    def has_role(self, role_name):
        """Check if user has a specific role"""
        return self.role.filter(name=role_name).exists()
    
    @property
    def total_active_projects(self):
        """Get total active projects for this user"""
        from .models import Project  # Import here to avoid circular imports
        
        # Count projects where user is either developer or system analyst
        developer_projects = Project.objects.filter(
            developer=self.user,
            status__in=['incoming', 'in_progress']  
        ).count()
        
        analyst_projects = Project.objects.filter(
            system_analyst=self.user,
            status__in=['incoming', 'in_progress']
        ).count()
        
        # Return total (avoiding double counting if user has multiple roles in same project)
        total_projects = Project.objects.filter(
            models.Q(developer=self.user) | models.Q(system_analyst=self.user),
            status__in=['incoming', 'in_progress', 'on_hold', 'delayed', 'outgoing']
        ).distinct().count()
        
        return total_projects
    
@receiver(post_save, sender=User)
def create_or_update_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.create(user=instance)  # Create a UserProfile for the new user
    else:
        # Only save if profile exists to avoid errors
        if hasattr(instance, 'profile'):
            instance.profile.save()

class Division(models.Model):
    name = models.CharField(max_length=100, unique=True)
    leader = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    def __str__(self):
        return self.name

    def get_name_display(self):
        return self.name
    
    def get_leader(self):
        return self.leader
    
class BeneficiaryDivisionSection(models.Model):
    name = models.CharField(max_length=100, unique=True)
    division = models.ForeignKey(Division, on_delete=models.CASCADE, related_name='beneficiary_division_sections')
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    def __str__(self):
        return self.name

    def get_name_display(self):
        return self.name
    
    def get_leader(self):
        return self.division.leader

class YearlyPlan(models.Model):
    name = models.CharField(max_length=100, unique=True)  
    description = models.TextField(null=True, blank=True)
    weightage = models.TextField(null=True, blank=True)
    division = models.ForeignKey(Division, on_delete=models.CASCADE, related_name='yearly_plans', null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    

    def __str__(self):
        return self.name

class Perspective(models.Model):
    name = models.CharField(max_length=100, null=True, blank=True)  
    yearly_plan = models.ForeignKey(YearlyPlan, on_delete=models.CASCADE, related_name='perspectives')
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    def __str__(self):
        return f"{self.name}"

class StrategicObjective(models.Model):
    strategic_objective_name = models.CharField(max_length=512, blank=True, null=True)
    perspective = models.ForeignKey(Perspective, on_delete=models.CASCADE, related_name='strategic_objective', null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    
    def __str__(self):
        return f"{self.strategic_objective_name}"
    
class StrategicInitiative(models.Model):
    strategic_objective = models.ForeignKey(StrategicObjective, on_delete=models.CASCADE, related_name='strategic_objective', null=True, blank=True)
    strategic_initiative_name = models.CharField(max_length=512, null=True, blank=True)
    perspective = models.ForeignKey(Perspective, on_delete=models.CASCADE, related_name='perspective', null=True, blank=True)
    responsible_person = models.ForeignKey(to=User, on_delete=models.CASCADE, related_name='responsible_person', null=True, blank=True)  
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    performance_measure = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    

    def __str__(self):
        return f"{self.strategic_initiative_name}"

class Project( models.Model):
    STATUS_CHOICES = [
        ('incoming', 'Incoming'),
        ('in_progress', 'In Progress'), 
        ('outgoing', 'Outgoing'),
        ('completed', 'Completed'),
        ('on_hold', 'On Hold'),
        ('delayed', 'Delayed'),  
    ]
    PRIORITY_RATE_CHOICES = [
        ('high', 'High'),
        ('medium', 'Medium'),
        ('low', 'Low'),
    ]
    
    project_name = models.CharField(max_length=100)
    developer = models.ManyToManyField(User, related_name='dev_projects', blank=True)
    system_analyst = models.ManyToManyField(User, related_name='ba_projects', blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    progress = models.DecimalField(decimal_places=2, max_digits=5, default=0.00, blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='incoming')
    status_change_reason = models.TextField(blank=True, null=True)
    priority_rate = models.CharField(max_length=20, blank=True, null=True, choices=PRIORITY_RATE_CHOICES)
    strategic_initiative = models.ForeignKey('StrategicInitiative', on_delete=models.SET_NULL, null=True, blank=True)
    quarterly_status = models.JSONField(default=dict, blank=True)  # Q1, Q2, Q3, Q4 status
    monthly_progress = models.JSONField(default=dict, blank=True)
    beneficiary_division_section = models.ForeignKey(BeneficiaryDivisionSection, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    description = models.TextField(null=True, blank=True)
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

   
    def save(self, *args, **kwargs):
        if self.status == 'completed':
            if self.progress:
                progress_value = float(self.progress)
                if progress_value < 100:
                    self.status = 'in_progress'
        super().save(*args, **kwargs)

    # Display methods for ManyToMany fields
    def get_developers_display(self):
        """Return formatted string of all developers"""
        developers = self.developer.all()
        if developers:
            names = []
            for dev in developers:
                if dev.first_name and dev.last_name:
                    names.append(f"{dev.first_name} {dev.last_name}")
                else:
                    names.append(dev.username)
            return ', '.join(names)
        return "None assigned"

    def get_system_analysts_display(self):
        """Return formatted string of all system analysts"""
        analysts = self.system_analyst.all()
        if analysts:
            names = []
            for sa in analysts:
                if sa.first_name and sa.last_name:
                    names.append(f"{sa.first_name} {sa.last_name}")
                else:
                    names.append(sa.username)
            return ', '.join(names)
        return "None assigned"

    def get_developers_count(self):
        """Return count of developers"""
        return self.developer.count()

    def get_system_analysts_count(self):
        """Return count of system analysts"""
        return self.system_analyst.count()

    # Additional utility methods
    def get_all_team_members(self):
        """Return all developers and system analysts combined"""
        from django.db.models import Q
        team_ids = list(self.developer.values_list('id', flat=True)) + list(self.system_analyst.values_list('id', flat=True))
        return User.objects.filter(id__in=team_ids).distinct()

    def get_team_size(self):
        """Return total number of team members"""
        return self.get_all_team_members().count()

    def is_overdue(self):
        """Check if project is overdue"""
        if self.end_date and self.status not in ['completed', 'on_hold']:
            from django.utils import timezone
            return timezone.now().date() > self.end_date
        return False

    def get_progress_percentage(self):
        """Return progress as integer percentage"""
        if self.progress:
            return int(self.progress)
        return 0
    
    def status_display(self, _status):
        """Return human-readable status"""
        return dict(self.STATUS_CHOICES).get(_status, "Unknown Status")

    def __str__(self):
        return self.project_name

    class Meta:
        verbose_name = "Project"
        verbose_name_plural = "Projects"
        ordering = ['-created_at']

class ProjectChangeRequest(models.Model):
    """
    Unified model for tracking all project change requests (status, end date, etc.)
    """
    CHANGE_TYPE_CHOICES = [
        ('status', 'Status Change'),
        ('end_date', 'End Date Adjustment'),
    ]
    
    REQUEST_STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ]
    
    # Core fields
    project = models.ForeignKey('Project', on_delete=models.CASCADE, related_name='change_requests')
    change_type = models.CharField(max_length=20, choices=CHANGE_TYPE_CHOICES)
    requested_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='requested_changes')
    reason = models.TextField(help_text="Reason for this change request")
    request_status = models.CharField(max_length=20, choices=REQUEST_STATUS_CHOICES, default='pending')
    
    # Status change specific fields
    current_status = models.CharField(max_length=50, blank=True, null=True)
    requested_status = models.CharField(max_length=50, blank=True, null=True)
    
    # End date change specific fields
    current_end_date = models.DateField(blank=True, null=True)
    requested_end_date = models.DateField(blank=True, null=True)
    
    # Approval fields
    approved_by = models.ForeignKey(
        User, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='approved_changes'
    )
    approval_notes = models.TextField(blank=True, null=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['project', 'request_status']),
            models.Index(fields=['change_type', 'request_status']),
        ]
    
    def __str__(self):
        if self.change_type == 'status':
            return f"{self.project}: Status {self.current_status} → {self.requested_status}"
        elif self.change_type == 'end_date':
            return f"{self.project}: End Date {self.current_end_date} → {self.requested_end_date}"
        return f"{self.project}: {self.get_change_type_display()}"
    
    def get_current_status_display(self):
        """Returns the display name for current status"""
        if self.change_type == 'status' and self.current_status:
            return self.project.status_display(self.current_status)
        return None
    
    def get_requested_status_display(self):
        """Returns the display name for requested status"""
        if self.change_type == 'status' and self.requested_status:
            return self.project.status_display(self.requested_status)
        return None
    
    def get_change_summary(self):
        """Returns a human-readable summary of the change"""
        if self.change_type == 'status':
            return f"{self.get_current_status_display()} → {self.get_requested_status_display()}"
        elif self.change_type == 'end_date':
            return f"{self.current_end_date} → {self.requested_end_date}"
        return "Unknown change"
    
class Phase(models.Model):
    STATUS_CHOICES = [
        ('incoming', 'Incoming'),
        ('in_progress', 'In Progress'), 
        ('outgoing', 'Outgoing'),
        ('completed', 'Completed'),
        ('on_hold', 'On Hold'),
        ('delayed', 'Delayed'),  
    ]

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="phases")
    phase_name = models.CharField(max_length=200)
    phase_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='incoming')
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    progress = models.DecimalField(decimal_places=2, max_digits=4, default=0.00, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    description = models.TextField(blank=True)
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    def __str__(self):
        return f"{self.project.project_name} - {self.phase_name}"    
    
class ProjectComment(models.Model):
    status_choices = [
        ("open", "Open"),
        ("in_review", "In Review"),
        ("closed", "Closed"),
    ]
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='comments')
    comment = models.TextField()
    status = models.CharField(max_length=20, choices=status_choices, default='open')   
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

class WeeklyProjectUpdate(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='weekly_updates')
    date = models.DateField()
    notes = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

# class ProjectProgress(models.Model):
#     project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='progress_tracking')
#     month = models.CharField(max_length=3, choices=[
#         ('Jan', 'January'), ('Feb', 'February'), ('Mar', 'March'),
#         ('Apr', 'April'), ('May', 'May'), ('Jun', 'June'),
#         ('Jul', 'July'), ('Aug', 'August'), ('Sep', 'September'),
#         ('Oct', 'October'), ('Nov', 'November'), ('Dec', 'December')
#     ])
#     year = models.IntegerField(default=2025)
#     status = models.CharField(max_length=20, choices=Project.STATUS_CHOICES, default='incoming')
#     notes = models.TextField(blank=True, null=True)
#     created_at = models.DateTimeField(auto_now_add=True)
#     updated_at = models.DateTimeField(auto_now=True)
#     reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    
class AuditLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=50, null=True, blank=True)
    browser = models.CharField(max_length=50)
    model_name = models.CharField(max_length=100, null=True, blank=True)  
    object_id = models.CharField(max_length=100, null=True, blank=True) 
    changes = models.TextField(null=True, blank=True)  
    timestamp = models.DateTimeField(auto_now_add=True)
    
    # Additional fields for device, OS, and IP address
    device = models.CharField(max_length=100, null=True, blank=True)
    os = models.CharField(max_length=100, null=True, blank=True)
    ip_address = models.GenericIPAddressField(max_length=100,null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    def __str__(self):
        return f'{self.user} performed {self.action} on {self.model_name}'
 