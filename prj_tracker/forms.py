from django.forms import ModelForm
from .models import *
from django import forms
from django.forms.models import inlineformset_factory

class YearlyPlanForm(ModelForm):
    class Meta:
        model = YearlyPlan
        fields = ['name', 'description', 'weightage', 'division']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control form-control-lg'}),
            'description': forms.Textarea(attrs={'class': 'form-control form-control-lg', 'rows': 3}),
            'weightage': forms.NumberInput(attrs={'class': 'form-control form-control-lg', 'step': '0.01'}),
            'division': forms.Select(attrs={'class': 'form-select'})
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['division'].queryset = Division.objects.all()

        for field_name, field in self.fields.items():
            field.widget.attrs["class"] = field.widget.attrs.get("class", "") + " form-control"

class DivisionForm(ModelForm):
    class Meta:
        model = Division
        fields = ['name', 'leader']

        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control form-control-lg'}),
            'leader': forms.Select(attrs={'class': 'form-select form-select-lg'}),
        }


    def __init__(self, *args, **kwargs):
        super(DivisionForm, self).__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            field.widget.attrs["class"] = field.widget.attrs.get("class", "") + " form-control"

class PerspectiveForm(ModelForm):
    class Meta:
        model = Perspective
        fields = ['name', 'yearly_plan']

        widget = {
            'name': forms.TextInput(attrs={'class': 'form-control form-control-lg'}),
            'yearly_plan': forms.Select(attrs={'class': 'form-select form-select-lg'}),
        }

    def __init__(self, *args, **kwargs):
        super(PerspectiveForm, self).__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            field.widget.attrs["class"] = field.widget.attrs.get("class", "") + " form-control"

class StrategicObjectiveForm(ModelForm):
    class Meta:
        model = StrategicObjective
        fields = ['strategic_objective_name', 'perspective']

        widgets = {
            'strategic_objective_name': forms.TextInput(attrs={'class': 'form-control form-control-lg'}),
            'perspective': forms.Select(attrs={'class': 'form-select form-select-lg'}),
        }

    def __init__(self, *args, **kwargs):
        super(StrategicObjectiveForm, self).__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            field.widget.attrs["class"] = field.widget.attrs.get("class", "") + " form-control"

class StrategicInitiativeForm(ModelForm):
    class Meta:
        model = StrategicInitiative
        fields = [
            "strategic_objective", "strategic_initiative_name", "perspective", "responsible_person", "start_date", "end_date", "performance_measure"
        ]

        widgets = {
            'strategic_objective': forms.Select(attrs={'class': 'form-select form-select-lg'}),
            'strategic_initiative_name': forms.TextInput(attrs={'class': 'form-control form-control-lg'}),
            'perspective': forms.Select(attrs={'class': 'form-select form-select-lg'}),
            'responsible_person': forms.Select(attrs={'class': 'form-select form-select-lg'}),
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control form-control-lg'}),
            'end_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control form-control-lg'}),
            'performance_measure': forms.Textarea(attrs={'class': 'form-control form-control-lg', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super(StrategicInitiativeForm, self).__init__(*args, **kwargs)
        self.fields['strategic_objective'].queryset = StrategicObjective.objects.all()

        for field_name, field in self.fields.items():
            field.widget.attrs["class"] = field.widget.attrs.get("class", "") + " form-control"

class ProjectForm(forms.ModelForm):
    # Status change reason field (for System Analysts with change_status permission)
    status_change_reason = forms.CharField(
        max_length=255, 
        required=False, 
        widget=forms.Textarea(attrs={'rows': 3, 'class': 'form-control'}),
        label='Reason for Status Change',
        help_text="Provide a detailed reason for the requested status change."
    )
    
    # End date change reason field (for users with adjust_end_date permission)
    end_date_change_reason = forms.CharField(
        max_length=255, 
        required=False, 
        widget=forms.Textarea(attrs={'rows': 3, 'class': 'form-control'}),
        label='Reason for End Date Change',
        help_text='Provide a reason for the end date adjustment (required for extensions beyond 30 days).'
    )
    
    developer = forms.ModelMultipleChoiceField(
        queryset=User.objects.filter(userprofile__role__name='Developer'),
        widget=forms.SelectMultiple(attrs={'class': 'form-select'}),
        required=False
    )

    system_analyst = forms.ModelMultipleChoiceField(
        queryset=User.objects.filter(userprofile__role__name='System Analyst'),
        widget=forms.SelectMultiple(attrs={'class': 'form-select'}),
        required=False
    )
    
    class Meta:
        model = Project
        fields = [
            'project_name', 'developer', 'system_analyst', 'start_date', 
            'end_date', 'status', 'status_change_reason', 'priority_rate', 
            'progress', 'strategic_initiative', 'beneficiary_division_section', 
            'description', 'end_date_change_reason'
        ]
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control form-control-lg'}),
            'end_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control form-control-lg'}),
            'project_name': forms.TextInput(attrs={'class': 'form-control form-control-lg'}),
            'developer': forms.SelectMultiple(attrs={'class': 'form-select form-select-lg'}),
            'system_analyst': forms.SelectMultiple(attrs={'class': 'form-select form-select-lg'}),
            'status': forms.Select(attrs={'class': 'form-select form-select-lg'}),
            'status_change_reason': forms.Textarea(attrs={'class': 'form-control form-control-lg', 'rows': 3}),
            'priority_rate': forms.Select(attrs={'class': 'form-select form-select-lg'}),
            'progress': forms.NumberInput(attrs={'class': 'form-control form-control-lg', 'min': '0', 'max': '100.00', 'step': '0.01'}),
            'strategic_initiative': forms.Select(attrs={'class': 'form-select form-select-lg'}),
            'beneficiary_division_section': forms.Select(attrs={'class': 'form-select form-select-lg'}),
            'description': forms.Textarea(attrs={'class': 'form-control form-control-lg', 'rows': 3}),
            'end_date_change_reason': forms.Textarea(attrs={'class': 'form-control form-control-lg', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        # Pop custom arguments before calling the parent constructor
        self.user = kwargs.pop('user', None)
        self.original_status = kwargs.pop('original_status', None)
        self.original_end_date = kwargs.pop('original_end_date', None)  # ✅ Added this
        
        super().__init__(*args, **kwargs)

        # Re-order fields to place reason fields right after their respective fields
        current_fields = list(self.fields.keys())
        
        # Move status_change_reason after status
        if 'status_change_reason' in current_fields and 'status' in current_fields:
            current_fields.remove('status_change_reason')
            status_index = current_fields.index('status')
            current_fields.insert(status_index + 1, 'status_change_reason')
        
        # Move end_date_change_reason after end_date ✅ Added this
        if 'end_date_change_reason' in current_fields and 'end_date' in current_fields:
            current_fields.remove('end_date_change_reason')
            end_date_index = current_fields.index('end_date')
            current_fields.insert(end_date_index + 1, 'end_date_change_reason')
        
        # Apply the new field order
        self.order_fields(current_fields)

    def clean(self):
        cleaned_data = super().clean()
        end_date = cleaned_data.get('end_date')
        start_date = cleaned_data.get('start_date')
        cleaned_data['progress'] = self.data.get('progress')
        
        # Validate end_date is not before start_date
        if end_date and start_date and end_date < start_date:
            self.add_error('end_date', f"End date cannot be before start date ({start_date})")
        
        # Check if end_date changed significantly
        if self.original_end_date and end_date and self.original_end_date != end_date:
            days_extended = (end_date - self.original_end_date).days
            end_date_change_reason = cleaned_data.get('end_date_change_reason', '').strip()
            
            # If extending by more than 30 days, require a detailed reason
            if days_extended > 30 and len(end_date_change_reason) < 10:
                self.add_error(
                    'end_date_change_reason', 
                    'A detailed reason (minimum 10 characters) is required for extensions beyond 30 days.'
                )
        print(cleaned_data, "((((((((( CLEANED DATA )))))))))")
        print(self.errors)
        return cleaned_data
    
    def clean_progress(self):
        print(self.errors)

    def save(self, commit=True):
        # Get the instance from the parent's save method, but don't commit yet
        instance = super().save(commit=False)
        
        # ✅ Removed the ProjectChangeRequest creation logic from here
        # The view's form_valid() method now handles all change request creation
        # This is better separation of concerns - the form validates, the view decides on permissions
        
        # Save the instance if commit is True
        if commit:
            instance.save()
            # Save ManyToMany fields
            self.save_m2m()

        return instance

class PhaseForm(forms.ModelForm):
    class Meta:
        model = Phase
        fields = ['phase_name', 'phase_status', 'start_date', 'end_date', 'progress', 'description']
        widgets = {
            'phase_name': forms.TextInput(attrs={'class': 'form-control form-control-lg', 'placeholder': 'Phase name'}),
            'phase_status': forms.Select(attrs={'class': 'form-select form-select-lg'}),
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control form-control-lg'}),
            'end_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control form-control-lg'}),
            'progress': forms.NumberInput(attrs={'class': 'form-control form-control-lg', 'min': '0', 'max': '100', 'step': '0.01'}),
            'description': forms.Textarea(attrs={'class': 'form-control form-control-lg', 'rows': 2}),
        }

# Create the formset for managing phases
PhaseFormSet = inlineformset_factory(
    Project, 
    Phase, 
    form=PhaseForm,
    extra=1,  # Show 1 empty form by default
    can_delete=True,  # Allow deleting phases
    min_num=0,  # Minimum number of phases (0 = optional)
    validate_min=True
)

class BeneficiaryDivisionSectionForm(ModelForm):
    class Meta:
        model = BeneficiaryDivisionSection
        fields = ['name', 'division']

        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control form-control-lg'}),
            'division': forms.Select(attrs={'class': 'form-select form-select-lg'}),
        }

    def __init__(self, *args, **kwargs):
        super(BeneficiaryDivisionSectionForm, self).__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            field.widget.attrs["class"] = field.widget.attrs.get("class", "") + " form-control"

class UserPermissionForm(ModelForm):
    class Meta:
        model = UserPermission
        fields = ['code', 'name', 'description', 'status']
        widgets = {
            'code': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., add_project'
            }),
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., Add Project'
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Enter permission description...'
            }),
            'status': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
        }

    def __init__(self, *args, **kwargs):
        super(UserPermissionForm, self).__init__(*args, **kwargs)
        # Make code lowercase automatically
        self.fields['code'].help_text = "Permission code (will be converted to lowercase)"
        self.fields['status'].help_text = "Check to activate this permission"

    def clean_code(self):
        code = self.cleaned_data.get('code')
        if code:
            return code.lower()
        return code

class UserRoleForm(ModelForm):
    permissions = forms.ModelMultipleChoiceField(
        queryset=UserPermission.objects.filter(status=True),
        widget=forms.SelectMultiple(attrs={
            'class': 'form-select',
            'size': '6'
        }),
        required=False,
        help_text="Hold Ctrl (Cmd on Mac) to select multiple permissions"
    )

    class Meta:
        model = UserRole
        fields = ['name', 'description', 'status', 'permissions']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., Developer'
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Enter role description...'
            }),
            'status': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
        }

    def __init__(self, *args, **kwargs):
        super(UserRoleForm, self).__init__(*args, **kwargs)
        self.fields['status'].help_text = "Check to activate this role"
        # Order permissions by name for better UX
        self.fields['permissions'].queryset = UserPermission.objects.filter(status=True).order_by('name')

AVAILABILITY_CHOICES = [
    ('available', 'Available'),
    ('busy', 'Busy'),
    ('overloaded', 'Overloaded'),
    ('on_leave', 'On Leave'),
]

class UserAndUserProfileForm(forms.Form):
    # Fields from User model
    username = forms.CharField(max_length=150, widget=forms.TextInput(attrs={'class': 'form-control'}))
    first_name = forms.CharField(max_length=100, widget=forms.TextInput(attrs={'class': 'form-control'}))
    last_name = forms.CharField(max_length=100, widget=forms.TextInput(attrs={'class': 'form-control'}))
    email = forms.EmailField(widget=forms.EmailInput(attrs={'class': 'form-control'}))

    # Fields from UserProfile model
    role = forms.ModelMultipleChoiceField(
        queryset=UserRole.objects.all(),
        widget=forms.SelectMultiple(attrs={'class': 'form-select'}),
        required=False
    )
    availability_status = forms.ChoiceField(
        choices=AVAILABILITY_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    specialization = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )

    # We can add username field just for the creation form
    def __init__(self, *args, **kwargs):
        # Pop the 'instance' keyword argument if it's there; we'll handle it manually
        self.instance = kwargs.pop('instance', None)
        super().__init__(*args, **kwargs)

        # If this is an update form (instance exists), we don't need username/password
        if self.instance:
            # Populate initial data from both user and profile
            self.fields['first_name'].initial = self.instance.first_name
            self.fields['last_name'].initial = self.instance.last_name
            self.fields['email'].initial = self.instance.email
            if hasattr(self.instance, 'userprofile'):
                self.fields['role'].initial = self.instance.userprofile.role.all()
                self.fields['availability_status'].initial = self.instance.userprofile.availability_status
                self.fields['specialization'].initial = self.instance.userprofile.specialization
        else:
            # If this is a create form, add username and field
            self.fields['username'] = forms.CharField(max_length=150, widget=forms.TextInput(attrs={'class': 'form-control'}))

# class ProjectProgressForm(ModelForm):
#     class Meta:
#         model = ProjectProgress
#         fields = ['project', 'month', 'year', 'status', 'notes']

#     def __init__(self, *args, **kwargs):
#         super(ProjectProgressForm, self).__init__(*args, **kwargs)
#         self.fields['project'].queryset = Project.objects.all()
#         for field_name, field in self.fields.items():
#             field.widget.attrs["class"] = field.widget.attrs.get("class", "") + " form-control"

class WeeklyProjectUpdateForm(ModelForm):
    class Meta:
        model = WeeklyProjectUpdate
        fields = ['project', 'date', 'notes']

    def __init__(self, *args, **kwargs):
        super(WeeklyProjectUpdateForm, self).__init__(*args, **kwargs)
        self.fields['project'].queryset = Project.objects.all()
        for field_name, field in self.fields.items():
            field.widget.attrs["class"] = field.widget.attrs.get("class", "") + " form-control"

class ProjectCommentForm(ModelForm):
    class Meta:
        model = ProjectComment
        fields = ['project', 'comment', 'status']

    def __init__(self, *args, **kwargs):
        super(ProjectCommentForm, self).__init__(*args, **kwargs)
        self.fields['project'].queryset = Project.objects.all()
        for field_name, field in self.fields.items():
            field.widget.attrs["class"] = field.widget.attrs.get("class", "") + " form-control"