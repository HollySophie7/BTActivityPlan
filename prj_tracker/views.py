import calendar
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render, redirect
from django.db.models import Avg, Count, Q
from django.utils import timezone
from django.db import transaction
from datetime import datetime, timedelta
from django.views import View
from django.views.generic import ListView, CreateView, UpdateView, DeleteView, DetailView, TemplateView, View
from django.urls import reverse_lazy
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from .models import (
    Project, UserProfile, StrategicObjective, Division, YearlyPlan,
    Perspective, StrategicInitiative, ProjectProgress, AuditLog
)

from .forms import *
from .utils import AuditMixin, get_user_permissions
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import csrf_exempt
import json
import csv
from django.http import HttpResponse
from django.template.loader import render_to_string
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from io import BytesIO
from datetime import datetime
from convert_to_queryset import list_to_queryset

class DashboardView(LoginRequiredMixin, TemplateView):
    template_name = 'dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Get counts for each status - FIXED VERSION
        status_counts = Project.objects.values('status').annotate(count=Count('status'))
        
        # Initialize counts dictionary with default values
        counts = {
            'incoming_count': 0,
            'in_progress_count': 0,
            'outgoing_count': 0,
            'completed_count': 0,
            'on_hold_count': 0,
            'delayed_count': 0,
        }
        
        # Update counts based on database results
        for item in status_counts:
            status = item['status']
            count = item['count']
            
            if status == 'incoming':
                counts['incoming_count'] = count
            elif status == 'in_progress':  
                counts['in_progress_count'] = count
            elif status == 'outgoing':
                counts['outgoing_count'] = count
            elif status == 'completed':
                counts['completed_count'] = count
            elif status == 'on_hold':
                counts['on_hold_count'] = count
            elif status == 'delayed':
                counts['delayed_count'] = count
        
        # Calculate total projects
        total_count = sum(counts.values())
        counts['total_count'] = total_count
        
        # Basic project statistics
        total_projects = Project.objects.count()
        active_projects = Project.objects.filter(status__in=['incoming', 'in_progress']).count()  # Fixed status name
        completed_projects = Project.objects.filter(status='completed').count()
        
        # Calculate overdue projects (past end_date and not completed)
        today = timezone.now().date()
        overdue_projects = Project.objects.filter(
            end_date__lt=today,
            status__in=['incoming', 'in_progress', 'delayed']  # Fixed status name
        ).count()
        
        # Project status color distribution - ADD PROPER FILTERS
        green_projects = Project.objects.filter(status='completed').count()
        amber_projects = Project.objects.filter(status='in_progress').count()
        brown_projects = Project.objects.filter(status='delayed').count()
        red_projects = Project.objects.filter(status='outgoing').count()
        not_started_projects = Project.objects.filter(status='incoming').count()
        
        # Team workload statistics
        total_team = UserProfile.objects.count()
        if total_team > 0:
            available_team = UserProfile.objects.filter(availability_status='available').count()
            busy_team = UserProfile.objects.filter(availability_status='busy').count()
            overloaded_team = UserProfile.objects.filter(availability_status='overloaded').count()
            
            available_percentage = (available_team / total_team) * 100
            busy_percentage = (busy_team / total_team) * 100
            overloaded_percentage = (overloaded_team / total_team) * 100
        else:
            available_team = busy_team = overloaded_team = 0
            available_percentage = busy_percentage = overloaded_percentage = 0
        
        # Recent projects (last 10)
        recent_projects = Project.objects.order_by('-created_at')[:10]
        
        # Upcoming deadlines (next 30 days)
        upcoming_deadline_date = today + timedelta(days=30)
        upcoming_deadlines = Project.objects.filter(
            end_date__gte=today,
            end_date__lte=upcoming_deadline_date,
            status__in=['incoming', 'in_progress']  # Fixed status name
        ).order_by('end_date')[:5]
        
        # Add days remaining for each deadline
        for project in upcoming_deadlines:
            project.days_remaining = (project.end_date - today).days
            if project.days_remaining <= 7:
                project.priority = 'danger'
            elif project.days_remaining <= 14:
                project.priority = 'warning'
            else:
                project.priority = 'info'
        
        # Strategic objectives with completion status
        strategic_objectives = StrategicInitiative.objects.all()[:6]
        for objective in strategic_objectives:
            # Calculate completion percentage based on associated projects
            objective_projects = Project.objects.filter(strategic_initiative=objective)
            if objective_projects.exists():
                total_progress = sum(float(p.progress) for p in objective_projects)
                objective.completion_percentage = total_progress / objective_projects.count()
                objective.projects_count = objective_projects.count()
            else:
                objective.completion_percentage = 0
                objective.projects_count = 0

        # IMPORTANT: Add the counts to context
        context.update(counts)  # This adds all the count variables
        
        context.update({
            'total_projects': total_projects,
            'active_projects': active_projects,
            'completed_projects': completed_projects,
            'overdue_projects': overdue_projects,
            
            'green_projects': green_projects,
            'amber_projects': amber_projects,
            'brown_projects': brown_projects,
            'red_projects': red_projects,
            'not_started_projects': not_started_projects,
            
            'available_team': available_team,
            'busy_team': busy_team,
            'overloaded_team': overloaded_team,
            'available_percentage': available_percentage,
            'busy_percentage': busy_percentage,
            'overloaded_percentage': overloaded_percentage,
            
            'recent_projects': recent_projects,
            'upcoming_deadlines': upcoming_deadlines,
            'strategic_objectives': strategic_objectives,
        })
        
        return context
    
# Project CRUD Views
class ProjectListView(LoginRequiredMixin, ListView):
    model = Project
    template_name = 'projects/project_list.html'
    context_object_name = 'projects'
    paginate_by = 20


    def get_context_data(self, **kwargs):

        context = super().get_context_data(**kwargs)

        user_permissions = get_user_permissions(self.request.user)
        context['user_permissions'] = user_permissions

        return context
    
    def get_queryset(self):
        queryset = Project.objects.order_by('-created_at')
        search = self.request.GET.get('search')
        status_filter = self.request.GET.get('status')
        
        if search:
            queryset = queryset.filter(
                Q(project_name__icontains=search) |
                Q(developer__username__icontains=search) |
                Q(developer__first_name__icontains=search) |
                Q(developer__last_name__icontains=search) |
                Q(system_analyst__username__icontains=search) |
                Q(system_analyst__first_name__icontains=search) |
                Q(system_analyst__last_name__icontains=search)
            )
        if status_filter:
            queryset = queryset.filter(status=status_filter)
            
        return queryset

class ProjectDetailView(LoginRequiredMixin, DetailView):
    model = Project
    template_name = 'projects/project_detail.html'
    context_object_name = 'project'

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'view_project_details' not in perms:
            messages.warning(request, 'You do not have permission to view project details.')
            return redirect('project-list')
        return super().get(request, *args, **kwargs)
    
    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'view_project_details' not in perms:
            messages.warning(request, 'You do not have permission to view project details.')
            return redirect('project-list')
        return super().get(request, *args, **kwargs)

class ProjectCreateView(LoginRequiredMixin, CreateView):
    model = Project
    template_name = 'projects/project_form.html'
    form_class = ProjectForm
    success_url = reverse_lazy('project-list')
    
    def post(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'create_project' not in perms:
            messages.warning(request, 'You do not have permission to create project.')
            return redirect('project-list')
        return super().post(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.request.POST:
            context['phase_formset'] = PhaseFormSet(self.request.POST)
        else:
            context['phase_formset'] = PhaseFormSet()
        return context

    def form_valid(self, form):
        context = self.get_context_data()
        phase_formset = context['phase_formset']
        
        with transaction.atomic():
            if form.is_valid() and phase_formset.is_valid():
                self.object = form.save()
                phase_formset.instance = self.object
                phase_formset.save()
                messages.success(self.request, 'Project created successfully!')
                return redirect('project-list')
            else:
                return self.render_to_response(self.get_context_data(form=form))

class ProjectUpdateView(LoginRequiredMixin, UpdateView):
    model = Project
    template_name = 'projects/project_form.html'
    form_class = ProjectForm
    success_url = reverse_lazy('project-list')
    
    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        print("user:", request.user)
        print("perms:", perms)
        if 'update_project' not in perms:
            messages.warning(request, 'You do not have permission to update project.')
            return redirect('project-list')
        return super().get(request, *args, **kwargs)
    
    def post(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'update_project' not in perms:
            messages.warning(request, 'You do not have permission to update project.')
            return redirect('project-list')
        return super().post(request, *args, **kwargs)
    
    def get_success_url(self):
        return reverse_lazy('project-detail', kwargs={'pk': self.object.pk})
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        perms = get_user_permissions(self.request.user)
        context['user_permissions'] = perms
        context['change_status'] = 'change_status' in perms
        context['approve_change_of_status'] = 'approve_change_of_status' in perms
        
        # Get pending status change requests for this project
        context['pending_status_requests'] = StatusChangeRequest.objects.filter(
            project=self.object,
            request_status='pending'
        )
        
        if self.request.POST:
            context['phase_formset'] = PhaseFormSet(self.request.POST, instance=self.object)
        else:
            context['phase_formset'] = PhaseFormSet(instance=self.object)
        
        return context
    
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        if self.object:
            kwargs['original_status'] = self.object.status
        return kwargs

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        perms = get_user_permissions(self.request.user)
        
        can_approve_status = 'approve_change_of_status' in perms    
        can_propose_status = 'change_status' in perms
        
        
        if 'status' in form.fields:
            
            # SCENARIO 3: User cannot change/propose/approve status (Read-Only required)
            if not can_propose_status:
                # 1. Change the widget to a read-only text input.
                form.fields['status'].widget = forms.TextInput(
                    attrs={'readonly': 'readonly', 'class': 'form-control bg-light'}
                )
                
                # 2. Set the current approved status as the displayed value.
                form.initial['status'] = self.object.status_display(self.object.status)

                # 3. Disable the field to ensure it is NOT submitted in POST data.
                form.fields['status'].disabled = True
                form.fields['status'].widget.attrs['class'] = 'form-control bg-light'
                form.fields['status'].widget.attrs['readonly'] = 'readonly'
                form.fields['status'].help_text = "You don't have permission to change the status"
                
                # 4. Remove the reason field entirely.
                if 'status_change_reason' in form.fields:
                    del form.fields['status_change_reason']
            
            # SCENARIO 1 & 2: User can change/propose (status dropdown is necessary)
            else:
                # If user can APPROVE (Manager & Chief Manager), hide the reason field (Scenario 1)
                # if can_approve_status and 'status_change_reason' in form.fields:
                #     form.fields['status_change_reason'].required = False
                #     form.fields['status_change_reason'].widget = forms.HiddenInput()
                
                # If user can only PROPOSE (System Analyst), the status dropdown and reason field are visible (Scenario 2)
               
                form.fields['status_change_reason'].required = False
                form.fields['status_change_reason'].widget = forms.Textarea(attrs={'rows': 3, 'class': 'form-control'})
                form.fields['status'].help_text = "Select the new status to request approval for."
        
        return form
    
    def form_valid(self, form):
        perms = get_user_permissions(self.request.user)
        project = self.get_object()
        requested_status = form.cleaned_data.get('status')
        status_change_reason = form.cleaned_data.get('status_change_reason', '')
        
        # Check if status has changed
        status_changed = project.status != requested_status
        
        # If status changed and user doesn't have direct change permission
        if status_changed and 'change_status' not in perms:
            # Validate that reason is provided
            if not status_change_reason or status_change_reason.strip() == '':
                form.add_error('status_change_reason', 'Please provide a reason for the status change.')
                messages.error(self.request, 'Reason is required when requesting a status change.')
                return self.form_invalid(form)
            
            # Create a status change request instead
            StatusChangeRequest.objects.create(
                project=project,
                requested_by=self.request.user,
                current_status=project.status,
                requested_status=requested_status,
                reason=status_change_reason
            )
            
            # Revert status to original
            form.instance.status = project.status
            
            # Get status display names
            from django.apps import apps
            Project = apps.get_model('projects', 'Project')
            status_choices = dict(Project._meta.get_field('status').choices)
            current_display = status_choices.get(project.status, project.status)
            requested_display = status_choices.get(requested_status, requested_status)
            
            messages.info(
                self.request,
                f'Status change request submitted for approval. '
                f'Current: {current_display} → Requested: {requested_display}'
            )
        
        context = self.get_context_data()
        phase_formset = context['phase_formset']
        
        with transaction.atomic():
            if form.is_valid() and phase_formset.is_valid():
                self.object = form.save()
                phase_formset.save()
                
                if not status_changed or 'change_status' in perms:
                    messages.success(self.request, 'Project updated successfully!')
                
                return redirect(self.get_success_url())
            else:
                return self.render_to_response(self.get_context_data(form=form))

class ProjectDeleteView(LoginRequiredMixin, DeleteView):
    model = Project
    template_name = 'projects/project_confirm_delete.html'
    success_url = reverse_lazy('project-list')
    
    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'delete_project' not in perms:
            messages.warning(request, 'You do not have permission to delete project.')
            return redirect('project-list')
        return super().get(request, *args, **kwargs)
    
    def post(self, request, *args, **kwargs):  
        perms = get_user_permissions(request.user)
        if 'delete_project' not in perms:
            return redirect('project-list')
        return super().post(request, *args, **kwargs)

    def delete(self, request, *args, **kwargs):
        messages.success(self.request, 'Project deleted successfully!')
        return super().delete(request, *args, **kwargs)
    
class ProjectStatisticsView(LoginRequiredMixin, View):
    """API view to get project statistics for charts"""
    
    def get(self, request):
        current_year = datetime.now().year
        
        # Initialize monthly data
        months = [calendar.month_abbr[i] for i in range(1, 13)]
        incoming_monthly = []
        in_progress_monthly = []
        on_hold_monthly = []
        # average_progress_monthly = []
        
        for month in range(1, 13):
            # Count incoming projects for this month
            incoming_count = Project.objects.filter(
                status='incoming',
                created_at__year=current_year,
                created_at__month=month
            ).count()
            incoming_monthly.append(incoming_count)

            # Count in_progress projects for this month
            in_progress_count = Project.objects.filter(
                status='in_progress',
                created_at__year=current_year,
                created_at__month=month
            ).count()
            in_progress_monthly.append(in_progress_count)
            
            # Count outgoing projects for this month
            on_hold_count = Project.objects.filter(
                status='on_hold',
                created_at__year=current_year,
                created_at__month=month
            ).count()
            on_hold_monthly.append(on_hold_count)
            
        
        return JsonResponse({
            'months': months,
            'incoming_monthly': incoming_monthly,
            'in_progress_monthly': in_progress_monthly,
            'on_hold_monthly': on_hold_monthly,
            'total_projects': Project.objects.count(),
            'current_year': current_year,
        })    

# UserProfile CRUD Views
class UserProfileListView(LoginRequiredMixin, ListView):
    model = UserProfile
    template_name = 'userprofiles/userprofile_list.html'
    context_object_name = 'profiles'
    paginate_by = 10

class UserProfileDetailView(LoginRequiredMixin, DetailView):
    model = UserProfile
    template_name = 'userprofiles/userprofile_detail.html'
    context_object_name = 'profile'

def create_user_view(request):
    perms = get_user_permissions(request.user)
    if 'add_user' not in perms:
        messages.warning(request, 'You do not have permission to add user.')
        return redirect('userprofile-list')

    if request.method == 'POST':
        form = UserAndUserProfileForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data

            print(data)
            
            # 1. Create the User object
            user, _created = User.objects.get_or_create(
                email=data['email']
            )
            if not _created:
                messages.warning(request, 'User with this username or email already exists.')
                return redirect('userprofile-create')
            user.first_name = data['first_name']
            user.last_name = data['last_name']
            user.username = data['username']
            user.save()
            

            # 2. Create the UserProfile object
            profile, created = UserProfile.objects.get_or_create(
                user=user.id
            )
            profile.availability_status = data['availability_status']
            profile.specialization = data['specialization']
            profile.save()

            # 3. Add the ManyToMany roles
            profile.role.set(data['role'])
            return redirect('userprofile-list') 
    else:
        form = UserAndUserProfileForm()

    return render(request, 'userprofiles/userprofile_form.html', {'form': form})

def update_user_view(request, pk):
    perms = get_user_permissions(request.user)
    if 'edit_user' not in perms:
        messages.warning(request, 'You do not have permission to edit user.')
        return redirect('userprofile-list')
    user = User.objects.get(pk=pk)
    
    if request.method == 'POST':
        form = UserAndUserProfileForm(request.POST, instance=user)
        if form.is_valid():
            data = form.cleaned_data
            
            # 1. Update the User object
            user.first_name = data['first_name']
            user.last_name = data['last_name']
            user.email = data['email']
            user.save()

            # 2. Update the UserProfile object
            profile = user.userprofile
            profile.availability_status = data['availability_status']
            profile.specialization = data['specialization']
            profile.save()

            # 3. Update the ManyToMany roles
            profile.role.set(data['role'])

            return redirect('userprofile-list')
    else:
        # Pass instance to the form to populate initial data
        form = UserAndUserProfileForm(instance=user, initial={'role': user.userprofile.role.all(), 
                                                              'availability_status': user.userprofile.availability_status,
                                                              'specialization': user.userprofile.specialization, 'email': user.email, 'username': user.username, 'first_name': user.first_name, 'last_name': user.last_name})

    return render(request, 'userprofiles/userprofile_form.html', {'form': form, 'object': user})

class UserProfileDeleteView(LoginRequiredMixin, DeleteView):
    model = UserProfile
    template_name = 'userprofiles/userprofile_confirm_delete.html'
    success_url = reverse_lazy('userprofile-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'delete_user' not in perms:
            messages.warning(request, 'You do not have permission to delete userprofile.')
            return redirect('userprofile-list')
        return super().get(request, *args, **kwargs)

# UserRole CRUD Views
class UserRoleListView(LoginRequiredMixin, ListView):  
    model = UserRole
    template_name = 'userroles/userrole_list.html'
    context_object_name = 'roles'
    paginate_by = 10 

    def get_queryset(self):
        queryset = UserRole.objects.all().order_by('-created_at') 
        search = self.request.GET.get('search')
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | 
                Q(description__icontains=search)
            )
        return queryset

class UserRoleCreateView(LoginRequiredMixin, CreateView):  
    model = UserRole
    form_class = UserRoleForm  
    template_name = 'userroles/userrole_form.html'  
    success_url = reverse_lazy('userrole-list') 
    
    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'add_userrole' not in perms:
            messages.warning(request, 'You do not have permission to add userrole.')
            return redirect('userrole-list')
        return super().get(request, *args, **kwargs) 

class UserRoleDetailView(LoginRequiredMixin, DetailView):  
    model = UserRole
    template_name = 'userroles/userrole_detail.html'
    context_object_name = 'role'  

class UserRoleUpdateView(LoginRequiredMixin, UpdateView):  
    model = UserRole
    form_class = UserRoleForm  
    template_name = 'userroles/userrole_update.html'
    context_object_name = 'role'  
    success_url = reverse_lazy('userrole-list') 

    # def get(self, request, *args, **kwargs):
    #     perms = get_user_permissions(request.user)
    #     if 'edit_userrole' not in perms:
    #         messages.warning(request, 'You do not have permission to edit userrole.')
    #         return redirect('userrole-list')
    #     return super().get(request, *args, **kwargs)  

class UserRoleDeleteView(LoginRequiredMixin, DeleteView):  
    model = UserRole
    template_name = 'userroles/userrole_confirm_delete.html'
    context_object_name = 'role'  
    success_url = reverse_lazy('userrole-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'delete_userrole' not in perms:
            messages.warning(request, 'You do not have permission to delete userrole.')
            return redirect('userrole-list')
        return super().get(request, *args, **kwargs) 

# UserPermission CRUD Views
class UserPermissionListView(LoginRequiredMixin, ListView):  
    model = UserPermission
    template_name = 'userpermissions/userpermission_list.html'
    context_object_name = 'permissions' 
    paginate_by = 10

    def get_queryset(self):
        queryset = UserPermission.objects.all().order_by('-created_at')
        search = self.request.GET.get('search')
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | 
                Q(code__icontains=search) | 
                Q(description__icontains=search)
            )
        return queryset

class UserPermissionCreateView(LoginRequiredMixin, CreateView):  
    model = UserPermission
    form_class = UserPermissionForm  
    template_name = 'userpermissions/userpermission_form.html'  
    success_url = reverse_lazy('userpermission-list') 

    # def get(self, request, *args, **kwargs):
    #     perms = get_user_permissions(request.user)
    #     if 'add_permission' not in perms:
    #         messages.warning(request, 'You do not have permission to add userpermission.')
    #         return redirect('userpermission-list')
    #     return super().get(request, *args, **kwargs)  

class UserPermissionDetailView(LoginRequiredMixin, DetailView):  
    model = UserPermission
    template_name = 'userpermissions/userpermission_detail.html'
    context_object_name = 'permission'  

class UserPermissionUpdateView(LoginRequiredMixin, UpdateView):  
    model = UserPermission
    form_class = UserPermissionForm  
    template_name = 'userpermissions/userpermission_update.html'
    context_object_name = 'permission'  
    success_url = reverse_lazy('userpermission-list') 

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'edit_permission' not in perms:
            messages.warning(request, 'You do not have permission to edit userpermission.')
            return redirect('userpermission-list')
        return super().get(request, *args, **kwargs)  

class UserPermissionDeleteView(LoginRequiredMixin, DeleteView):  
    model = UserPermission
    template_name = 'userpermissions/userpermission_confirm_delete.html'
    context_object_name = 'permission'  
    success_url = reverse_lazy('userpermission-list')    

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'delete_userrole' not in perms:
            messages.warning(request, 'You do not have permission to delete userpermission.')
            return redirect('userpermission-list')
        return super().get(request, *args, **kwargs)           

# Division CRUD Views
class DivisionListView(LoginRequiredMixin, ListView):
    model = Division
    template_name = 'divisions/division_list.html'
    context_object_name = 'divisions'
    paginate_by = 20

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'division'
        return context

class DivisionDetailView(LoginRequiredMixin, DetailView):
    model = Division
    template_name = 'divisions/division_detail.html'
    context_object_name = 'division'

class DivisionCreateView(LoginRequiredMixin, CreateView):
    model = Division
    template_name = 'divisions/division_form.html'
    form_class = DivisionForm
    success_url = reverse_lazy('division-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'add_division' not in perms:
            messages.warning(request, 'You do not have permission to add division.')
            return redirect('division-list')
        return super().get(request, *args, **kwargs)

class DivisionUpdateView(LoginRequiredMixin, UpdateView):
    model = Division
    template_name = 'divisions/division_form.html'
    form_class = DivisionForm
    success_url = reverse_lazy('division-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'edit_division' not in perms:
            messages.warning(request, 'You do not have permission to edit division.')
            return redirect('division-list')
        return super().get(request, *args, **kwargs)

class DivisionDeleteView(LoginRequiredMixin, DeleteView):
    model = Division
    template_name = 'divisions/division_confirm_delete.html'
    success_url = reverse_lazy('division-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'delete_division' not in perms:
            messages.warning(request, 'You do not have permission to delete division.')
            return redirect('division-list')
        return super().get(request, *args, **kwargs)


#Beneficiary Division
class BeneficiaryDivisionListView(LoginRequiredMixin, ListView):
    model = BeneficiaryDivisionSection
    template_name = 'divisions/division_list.html'
    context_object_name = 'divisions'
    paginate_by = 20
    success_url = reverse_lazy('beneficiarydiv')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'beneficiary'
        return context

class BeneficiaryDivisionDetailView(LoginRequiredMixin, DetailView):
    model = BeneficiaryDivisionSection
    template_name = 'divisions/division_detail.html'
    context_object_name = 'division'
    success_url = reverse_lazy('beneficiarydiv')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'beneficiary'
        return context

class BeneficiaryDivisionCreateView(LoginRequiredMixin, CreateView):
    model = BeneficiaryDivisionSection
    template_name = 'divisions/division_form.html'
    form_class = BeneficiaryDivisionSectionForm
    success_url = reverse_lazy('beneficiarydiv')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'add_beneficiarydivision' not in perms:
            messages.warning(request, 'You do not have permission to add beneficiary division.')
            return redirect('beneficiarydiv')
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'beneficiary'
        return context

class BeneficiaryDivisionUpdateView(LoginRequiredMixin, UpdateView):
    model = BeneficiaryDivisionSection
    template_name = 'divisions/division_form.html'
    form_class = BeneficiaryDivisionSectionForm
    success_url = reverse_lazy('beneficiarydiv')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'edit_beneficiarydivision' not in perms:
            messages.warning(request, 'You do not have permission to edit beneficiary division.')
            return redirect('beneficiarydiv')
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'beneficiary'
        return context

class BeneficiaryDivisionDeleteView(LoginRequiredMixin, DeleteView):
    model = BeneficiaryDivisionSection
    template_name = 'divisions/division_confirm_delete.html'
    success_url = reverse_lazy('beneficiarydiv')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'delete_beneficiarydivision' not in perms:
            messages.warning(request, 'You do not have permission to delete beneficiary division.')
            return redirect('beneficiarydiv')
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'beneficiary'
        return context

# YearlyPlan CRUD Views
class YearlyPlanListView(LoginRequiredMixin, ListView):
    model = YearlyPlan
    template_name = 'yearlyplans/yearlyplan_list.html'
    context_object_name = 'plans'
    paginate_by = 20

class YearlyPlanDetailView(LoginRequiredMixin, DetailView):
    model = YearlyPlan
    template_name = 'yearlyplans/yearlyplan_detail.html'
    context_object_name = 'plan'

class YearlyPlanCreateView(LoginRequiredMixin, CreateView):
    model = YearlyPlan
    template_name = 'yearlyplans/yearlyplan_form.html'
    form_class = YearlyPlanForm
    success_url = reverse_lazy('yearlyplan-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'add_yearly_plan' not in perms:
            messages.warning(request, 'You do not have permission to add yearly plan.')
            return redirect('yearlyplan-list')
        return super().get(request, *args, **kwargs)

class YearlyPlanUpdateView(LoginRequiredMixin, UpdateView):
    model = YearlyPlan
    template_name = 'yearlyplans/yearlyplan_form.html'
    form_class = YearlyPlanForm
    success_url = reverse_lazy('yearlyplan-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'edit_yearly_plan' not in perms:
            messages.warning(request, 'You do not have permission to edit yearly plan.')
            return redirect('yearlyplan-list')
        return super().get(request, *args, **kwargs)

class YearlyPlanDeleteView(LoginRequiredMixin, DeleteView):
    model = YearlyPlan
    template_name = 'yearlyplans/yearlyplan_confirm_delete.html'
    success_url = reverse_lazy('yearlyplan-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'delete_yearly_plan' not in perms:
            messages.warning(request, 'You do not have permission to delete yearly plan.')
            return redirect('yearlyplan-list')
        return super().get(request, *args, **kwargs)


#Perspectives Views 
class PerspectiveListView(LoginRequiredMixin, ListView):
    model = Perspective
    template_name = 'perspectives/perspective_list.html'
    context_object_name = 'perspectives'
    paginate_by = 20

class PerspectiveDetailView(LoginRequiredMixin, DetailView):
    model = Perspective
    template_name = 'perspectives/perspective_detail.html'
    context_object_name = 'perspective'

class PerspectiveCreateView(LoginRequiredMixin, CreateView):
    model = Perspective
    template_name = 'perspectives/perspective_form.html'
    form_class = PerspectiveForm
    success_url = reverse_lazy('perspective-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'add_perspective' not in perms:
            messages.warning(request, 'You do not have permission to add perspective.')
            return redirect('perspective-list')
        return super().get(request, *args, **kwargs)

class PerspectiveUpdateView(LoginRequiredMixin, UpdateView):
    model = Perspective
    template_name = 'perspectives/perspective_form.html'
    form_class = PerspectiveForm
    success_url = reverse_lazy('perspective-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'edit_perspective' not in perms:
            messages.warning(request, 'You do not have permission to edit perspective.')
            return redirect('perspective-list')
        return super().get(request, *args, **kwargs)

class PerspectiveDeleteView(LoginRequiredMixin, DeleteView):
    model = Perspective
    template_name = 'perspectives/perspective_confirm_delete.html'
    success_url = reverse_lazy('perspective-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'delete_perspective' not in perms:
            messages.warning(request, 'You do not have permission to delete perspective.')
            return redirect('perspective-list')
        return super().get(request, *args, **kwargs)


# StrategicObjective CRUD Views
class StrategicObjectiveListView(LoginRequiredMixin, ListView):
    model = StrategicObjective
    template_name = 'strategicobjectives/strategicobjective_list.html'
    context_object_name = 'objectives'
    paginate_by = 20

class StrategicObjectiveDetailView(LoginRequiredMixin, DetailView):
    model = StrategicObjective
    template_name = 'strategicobjectives/strategicobjective_detail.html'
    context_object_name = 'objective'

class StrategicObjectiveCreateView(LoginRequiredMixin, CreateView):
    model = StrategicObjective
    template_name = 'strategicobjectives/strategicobjective_form.html'
    form_class = StrategicObjectiveForm
    success_url = reverse_lazy('strategicobjective-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'add_strategic_objective' not in perms:
            messages.warning(request, 'You do not have permission to add strategic objective.')
            return redirect('strategicobjective-list')
        return super().get(request, *args, **kwargs)

class StrategicObjectiveUpdateView(LoginRequiredMixin, UpdateView):
    model = StrategicObjective
    template_name = 'strategicobjectives/strategicobjective_form.html'
    form_class = StrategicObjectiveForm
    success_url = reverse_lazy('strategicobjective-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'edit_strategic_objective' not in perms:
            messages.warning(request, 'You do not have permission to edit strategic objective.')
            return redirect('strategicobjective-list')
        return super().get(request, *args, **kwargs)

class StrategicObjectiveDeleteView(LoginRequiredMixin, DeleteView):
    model = StrategicObjective
    template_name = 'strategicobjectives/strategicobjective_confirm_delete.html'
    success_url = reverse_lazy('strategicobjective-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'delete_strategic_objective' not in perms:
            messages.warning(request, 'You do not have permission to delete strategic objective.')
            return redirect('strategicobjective-list')
        return super().get(request, *args, **kwargs)

# StrategicInitiative CRUD Views
class StrategicInitiativeListView(LoginRequiredMixin, ListView):
    model = StrategicInitiative
    template_name = 'strategicinitiatives/strategicinitiative_list.html'
    context_object_name = 'initiatives'
    paginate_by = 20

class StrategicInitiativeDetailView(LoginRequiredMixin, DetailView):
    model = StrategicInitiative
    template_name = 'strategicinitiatives/strategicinitiative_detail.html'
    context_object_name = 'initiative'

class StrategicInitiativeCreateView(LoginRequiredMixin, CreateView):
    model = StrategicInitiative
    template_name = 'strategicinitiatives/strategicinitiative_form.html'
    form_class = StrategicInitiativeForm
    success_url = reverse_lazy('strategicinitiative-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'add_strategic_initiative' not in perms:
            messages.warning(request, 'You do not have permission to add strategic initiative.')
            return redirect('strategicinitiative-list')
        return super().get(request, *args, **kwargs)

class StrategicInitiativeUpdateView(LoginRequiredMixin, UpdateView):
    model = StrategicInitiative
    template_name = 'strategicinitiatives/strategicinitiative_form.html'
    form_class = StrategicInitiativeForm
    success_url = reverse_lazy('strategicinitiative-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'edit_strategic_initiative' not in perms:
            messages.warning(request, 'You do not have permission to edit strategic initiative.')
            return redirect('strategicinitiative-list')
        return super().get(request, *args, **kwargs)

class StrategicInitiativeDeleteView(LoginRequiredMixin, DeleteView):
    model = StrategicInitiative
    template_name = 'strategicinitiatives/strategicinitiative_confirm_delete.html'
    success_url = reverse_lazy('strategicinitiative-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'delete_strategic_initiative' not in perms:
            messages.warning(request, 'You do not have permission to delete strategic initiative.')
            return redirect('strategicinitiative-list')
        return super().get(request, *args, **kwargs)

# ProjectProgress CRUD Views
class ProjectProgressListView(LoginRequiredMixin, ListView):
    model = ProjectProgress
    template_name = 'projectprogress/projectprogress_list.html'
    context_object_name = 'progress_entries'
    paginate_by = 20

class ProjectProgressDetailView(LoginRequiredMixin, DetailView):
    model = ProjectProgress
    template_name = 'projectprogress/projectprogress_detail.html'
    context_object_name = 'progress'

class ProjectProgressCreateView(LoginRequiredMixin, CreateView, AuditMixin):
    model = ProjectProgress
    template_name = 'projectprogress/projectprogress_form.html'
    form_class = ProjectProgressForm
    success_url = reverse_lazy('projectprogress-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'add_projectprogress' not in perms:
            messages.warning(request, 'You do not have permission to add projectprogress.')
            return redirect('projectprogress-list')
        return super().get(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        
        # Create audit log
        details = []
        if hasattr(self.object, 'project'):
            details.append(f"Project: {self.object.project}")
        if hasattr(self.object, 'progress_percentage'):
            details.append(f"Progress: {self.object.progress_percentage}%")
        
        changes = f"Created project progress: {'; '.join(details) if details else 'New progress entry'}"
        self.create_audit_log('CREATE', changes)
        
        return response

class ProjectProgressUpdateView(LoginRequiredMixin, UpdateView, AuditMixin):
    model = ProjectProgress
    template_name = 'projectprogress/projectprogress_form.html'
    form_class = ProjectProgressForm
    success_url = reverse_lazy('projectprogress-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'edit_projectprogress' not in perms:
            messages.warning(request, 'You do not have permission to edit projectprogress.')
            return redirect('projectprogress-list')
        return super().get(request, *args, **kwargs)

    def form_valid(self, form):
        # Store the original object for comparison
        original_obj = ProjectProgress.objects.get(pk=self.object.pk)
        
        # Save the form first
        response = super().form_valid(form)
        
        # Create audit log for the update
        fields_to_track = ['progress_percentage', 'status', 'description', 'milestone']
        changes = self.get_field_changes(original_obj, form.instance, fields_to_track)
        
        self.create_audit_log('UPDATE', f"Updated project progress: {changes}")
        
        return response

class ProjectProgressDeleteView(LoginRequiredMixin, DeleteView, AuditMixin):
    model = ProjectProgress
    template_name = 'projectprogress/projectprogress_confirm_delete.html'
    success_url = reverse_lazy('projectprogress-list')

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'delete_projectprogress' not in perms:
            messages.warning(request, 'You do not have permission to delete projectprogress.')
            return redirect('projectprogress-list')
        return super().get(request, *args, **kwargs)

    def delete(self, request, *args, **kwargs):
        # Store object info before deletion
        obj = self.get_object()
        self.object = obj  # Set for the mixin
        
        # Create audit log before deletion
        object_info = f"Progress ID: {obj.pk}"
        if hasattr(obj, 'project'):
            object_info += f", Project: {obj.project}"
        if hasattr(obj, 'progress_percentage'):
            object_info += f", Progress: {obj.progress_percentage}%"
        
        self.create_audit_log('DELETE', f"Deleted project progress: {object_info}")
        
        # Proceed with deletion
        return super().delete(request, *args, **kwargs)


# Projects TimelineView
class ProjectsTimelineView(LoginRequiredMixin, TemplateView):
    template_name = 'projects/projects_timeline.html'

    def get(self, request, *args, **kwargs):
        """Projects Timeline View with cascading filters"""

        # Get all data
        projects = Project.objects.all()
        perspectives = Perspective.objects.all()
        objectives = StrategicObjective.objects.all()
        initiatives = StrategicInitiative.objects.all()

        # Get filter values from GET parameters
        perspective_id = request.GET.get('perspective')
        objective_id = request.GET.get('objective')
        initiative_id = request.GET.get('initiative')


        # Filter initiatives and objectives first
        if perspective_id:
            objectives = objectives.filter(perspective_id=perspective_id)
            initiatives = initiatives.filter(strategic_objective__perspective_id=perspective_id)

        if objective_id:
            initiatives = initiatives.filter(strategic_objective_id=objective_id)
        
        # Filter projects based on the related strategic initiative
        if perspective_id:
            projects = projects.filter(strategic_initiative__strategic_objective__perspective_id=perspective_id)
        
        if objective_id:
            projects = projects.filter(strategic_initiative__strategic_objective_id=objective_id)
        
        if initiative_id:
            projects = projects.filter(strategic_initiative_id=initiative_id)

        # Calculate stats
        stats = {
            'total': projects.count(),
            'completed': projects.filter(status__icontains='completed').count(),
            'in_progress': projects.filter(status__icontains='in_progress').count(),
            'incoming': projects.filter(status__icontains='incoming').count(),
            'delayed': projects.filter(status__icontains='delayed').count(),
            'outgoing': projects.filter(status__icontains='outgoing').count(),
        }

        final_projects = []
        if perspective_id != None or objective_id != None or initiative_id != None:
            print(f'-------XX------>{perspective_id}, {objective_id}, {initiative_id}')
            final_projects = projects

        context = {
            'projects': final_projects,
            'perspectives': perspectives,
            'objectives': objectives,
            'initiatives': initiatives,
            'stats': stats,
        }

        return render(request, 'projects/projects_timeline.html', context)


# Status Change ApprovalView
class StatusChangeRequestListView(LoginRequiredMixin, ListView):
    model = StatusChangeRequest
    template_name = 'projects/status_change_requests.html'
    context_object_name = 'requests'
    paginate_by = 20
    
    def get_queryset(self):
        perms = get_user_permissions(self.request.user)
        
        if 'approve_change_of_status' not in perms:
            messages.warning(self.request, 'You do not have permission to view status change requests.')
            return StatusChangeRequest.objects.none()
        
        # queryset = super().get_queryset()
        # queryset = list(set(StatusChangeRequest.objects.order_by('-created_at')))
        # queryset = list_to_queryset(StatusChangeRequest,queryset)

        # queryset = StatusChangeRequest.objects.all().order_by('-id').distinct()
        # queryset = StatusChangeRequest.objects.distinct('project').order_by('-project')
        # queryset = StatusChangeRequest.objects.distinct('project__id').all()
        queryset = StatusChangeRequest.objects.order_by('project_id', '-created_at').distinct('project_id')

 
        print('queryset----->',queryset)

        # Filter based on query parameters
        queryset = queryset.select_related(
            'project', 'requested_by', 'approved_by'
        ).filter(request_status='pending')
        
        # Optional: Filter by project
        project_id = self.request.GET.get('project')
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        
        return queryset
        # return StatusChangeRequest.objects.filter(request_status='pending')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['user_permissions'] = get_user_permissions(self.request.user)
        context['pending_count'] = StatusChangeRequest.objects.filter(
            request_status='pending'
        ).count()
        return context


class ApproveStatusChangeView(LoginRequiredMixin, View):
    def post(self, request, pk):
        perms = get_user_permissions(request.user)
        
        if 'approve_change_of_status' not in perms:
            messages.error(request, 'You do not have permission to approve status changes.')
            return redirect('status-change-requests')
        
        try:
            change_request = get_object_or_404(
                StatusChangeRequest,
                pk=pk,
                request_status='pending'
            )
            
            approval_notes = request.POST.get('approval_notes', '')
            
            with transaction.atomic():
                # Update the project status
                project = change_request.project
                old_status = project.status
                project.status = change_request.requested_status
                project.save()
                
                # Update the request
                change_request.request_status = 'approved'
                change_request.approved_by = request.user
                change_request.approval_notes = approval_notes
                change_request.save()
                
                # Get status display names
                # from django.apps import apps
                # Project = apps.get_model('projects', 'Project')
                status_choices = dict(Project._meta.get_field('status').choices)
                old_display = status_choices.get(old_status, old_status)
                new_display = status_choices.get(project.status, project.status)
                
                messages.success(
                    request,
                    f'✅ Status change approved for "{project.project_name}". '
                    f'Status updated: {old_display} → {new_display}'
                )
                
        except StatusChangeRequest.DoesNotExist:
            messages.error(request, 'Status change request not found or already processed.')
        except Exception as e:
            messages.error(request, f'Error approving status change: {str(e)}')
        
        return redirect(request.POST.get('next', 'status-change-requests'))


class RejectStatusChangeView(LoginRequiredMixin, View):
    def post(self, request, pk):
        perms = get_user_permissions(request.user)
        
        if 'approve_change_of_status' not in perms:
            messages.error(request, 'You do not have permission to reject status changes.')
            return redirect('status-change-requests')
        
        try:
            change_request = get_object_or_404(
                StatusChangeRequest,
                pk=pk,
                request_status='pending'
            )
            
            rejection_notes = request.POST.get('rejection_notes', '')
            
            if not rejection_notes or rejection_notes.strip() == '':
                messages.error(request, 'Please provide a reason for rejection.')
                return redirect('status-change-requests')
            
            # Update the request
            change_request.request_status = 'rejected'
            change_request.approved_by = request.user
            change_request.approval_notes = rejection_notes
            change_request.save()
            
            # Get status display names
            # from django.apps import apps
            # Project = apps.get_model('projects', 'Project')
            status_choices = dict(Project._meta.get_field('status').choices)
            current_display = status_choices.get(change_request.current_status, change_request.current_status)
            requested_display = status_choices.get(change_request.requested_status, change_request.requested_status)
            
            messages.warning(
                request,
                f'❌ Status change request rejected for "{change_request.project}". '
                f'Requested change: {current_display} → {requested_display}'
            )
            
        except StatusChangeRequest.DoesNotExist:
            messages.error(request, 'Status change request not found or already processed.')
        except Exception as e:
            messages.error(request, f'Error rejecting status change: {str(e)}')
        
        return redirect(request.POST.get('next', 'status-change-requests'))



# AuditLog ListView (Read-only for security)
class AuditLogListView(LoginRequiredMixin, ListView):
    model = AuditLog
    template_name = 'auditlogs/auditlog_list.html'
    context_object_name = 'logs'
    paginate_by = 50
    ordering = ['-timestamp']

# Export Projects to CSV and PDF
def project_export_csv(request):
    """Export projects to CSV format"""
    perms = get_user_permissions(request.user)
    if 'export_project' not in perms:
        messages.warning(request, 'You do not have permission to export project.')
        return redirect('project-list')

    # Get the same filtered queryset as your main view
    projects = Project.objects.all()
    
    # Apply same filters as in your main view
    search = request.GET.get('search')
    status = request.GET.get('status')
    
    if search:
        projects = projects.filter(project_name__icontains=search)
    if status:
        projects = projects.filter(status=status)
    
    # Create HTTP response with CSV content type
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="projects_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv"'
    
    writer = csv.writer(response)
    
    # Write CSV header
    writer.writerow([
        'Project Name',
        'Status',
        'Progress (%)',
        'Start Date',
        'End Date',
        'Developer',
        'System Analyst',
        'Division/Section'
    ])
    
    # Write project data
    for project in projects:
        writer.writerow([
            project.project_name,
            project.status_display(project.status),
            project.progress,
            project.start_date.strftime('%Y-%m-%d') if project.start_date else '',
            project.end_date.strftime('%Y-%m-%d') if project.end_date else '',
            str(project.developer) if project.developer else 'Unassigned',
            str(project.system_analyst) if project.system_analyst else 'Unassigned',
            project.beneficiary_division_section.name if project.beneficiary_division_section else 'No division'
        ])
    
    return response

def project_export_pdf(request):
    """Export projects to PDF format"""
    perms = get_user_permissions(request.user)
    if 'export_project' not in perms:
        messages.warning(request, 'You do not have permission to export projects.')
        return redirect('project-list')

    # Get the same filtered queryset
    projects = Project.objects.all()
    
    # Apply same filters
    search = request.GET.get('search')
    status = request.GET.get('status')
    
    if search:
        projects = projects.filter(project_name__icontains=search)
    if status:
        projects = projects.filter(status=status)
    
    # Create HTTP response with PDF content type
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="projects_report_{datetime.now().strftime("%Y%m%d_%H%M%S")}.pdf"'
    
    # Create PDF buffer
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=0.5*inch)
    
    # Container for PDF elements
    elements = []
    
    # Get styles
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=18,
        spaceAfter=30,
        alignment=TA_CENTER
    )
    
    # Add title
    title = Paragraph("Project Management Report", title_style)
    elements.append(title)
    
    # Add generation date
    date_style = ParagraphStyle('DateStyle', parent=styles['Normal'], alignment=TA_CENTER)
    date_text = Paragraph(f"Generated on: {datetime.now().strftime('%B %d, %Y at %H:%M')}", date_style)
    elements.append(date_text)
    elements.append(Spacer(1, 20))
    
    # Add filters info if any
    if search or status:
        filter_info = "Applied Filters: "
        filters = []
        if search:
            filters.append(f"Search: '{search}'")
        if status:
            filters.append(f"Status: {status}")
        filter_text = Paragraph(filter_info + " | ".join(filters), styles['Normal'])
        elements.append(filter_text)
        elements.append(Spacer(1, 15))
    
    # Prepare table data
    data = [['Project Name', 'Status', 'Progress', 'Start Date', 'End Date', 'Developer', 'Business Analyst']]
    
    for project in projects:
        data.append([
            project.project_name[:30] + ('...' if len(project.project_name) > 30 else ''),
            project.status_display(project.status),
            f"{project.progress}%",
            project.start_date.strftime('%m/%d/%Y') if project.start_date else 'N/A',
            project.end_date.strftime('%m/%d/%Y') if project.end_date else 'N/A',
            str(project.developer)[:20] if project.developer else 'Unassigned',
            str(project.system_analyst)[:20] if project.system_analyst else 'Unassigned'
        ])
    
    # Create table
    table = Table(data, colWidths=[2.2*inch, 0.8*inch, 0.8*inch, 1*inch, 1*inch, 1.2*inch, 1.4*inch])
    
    # Style the table
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    
    elements.append(table)
    
    # Add summary
    elements.append(Spacer(1, 20))
    summary_text = f"Total Projects: {projects.count()}"
    summary = Paragraph(summary_text, styles['Normal'])
    elements.append(summary)
    
    # Build PDF
    doc.build(elements)
    
    # Get PDF data and return response
    pdf = buffer.getvalue()
    buffer.close()
    response.write(pdf)
    
    return response


# Export Users to CSV and PDF
def user_export_csv(request):
    """Export users to CSV format"""
    perms = get_user_permissions(request.user)
    if 'export_user' not in perms:
        messages.warning(request, 'You do not have permission to export users.')
        return redirect('userprofile-list')

    users = User.objects.all()
    
    # Create HTTP response with CSV content type
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="users_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv"'
    
    writer = csv.writer(response)
    
    # Write CSV header
    writer.writerow([
        'Username',
        'Full Name',
        'Email',
        'Is Staff',
        'Is Active',
        'Date Joined'
    ])
    
    # Write user data
    for user in users:
        writer.writerow([
            user.username,
            user.get_full_name(),
            user.email,
            'Yes' if user.is_staff else 'No',
            'Yes' if user.is_active else 'No',
            user.date_joined.strftime('%Y-%m-%d %H:%M')
        ])
    
    return response

def user_export_pdf(request):
    """Export users to PDF format"""
    perms = get_user_permissions(request.user)
    if 'export_user' not in perms:
        messages.warning(request, 'You do not have permission to export users.')
        return redirect('userprofile-list')

    users = User.objects.all()
    
    # Create HTTP response with PDF content type
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="users_report_{datetime.now().strftime("%Y%m%d_%H%M%S")}.pdf"'
    
    # Create PDF buffer
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=0.5*inch)
    
    # Container for PDF elements
    elements = []
    
    # Get styles
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=18,
        spaceAfter=30,
        alignment=TA_CENTER
    )
    
    # Add title
    title = Paragraph("User Management Report", title_style)
    elements.append(title)
    
    # Add generation date
    date_style = ParagraphStyle('DateStyle', parent=styles['Normal'], alignment=TA_CENTER)
    date_text = Paragraph(f"Generated on: {datetime.now().strftime('%B %d, %Y at %H:%M')}", date_style)
    elements.append(date_text)
    elements.append(Spacer(1, 20))
    
    # Prepare table data
    data = [['Username', 'Full Name', 'Email', 'Is Staff', 'Is Active', 'Date Joined']]
    
    for user in users:
        data.append([
            user.username,
            user.get_full_name()[:25] + ('...' if len(user.get_full_name()) > 25 else ''),
            user.email,
            'Yes' if user.is_staff else 'No',
            'Yes' if user.is_active else 'No',
            user.date_joined.strftime('%Y-%m-%d %H:%M')
        ])
    
    # Create table
    table = Table(data, colWidths=[1.2*inch, 1.8*inch, 2.2*inch, 0.8*inch, 0.8*inch, 1.2*inch])
    
    # Style the table
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    elements.append(table)
    doc.build(elements) 
    buffer.seek(0) 
    response.write(buffer.read()) 
    return response 

# Export AuditLogs to CSV and PDF  
def auditlog_export_csv(request):
    """Export audit logs to CSV format"""
    perms = get_user_permissions(request.user)
    if 'export_audit_log' not in perms:
        messages.warning(request, 'You do not have permission to export audit logs.')
        return redirect('auditlog-list')

    logs = AuditLog.objects.all().select_related('user')
    
    # Create HTTP response with CSV content type
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="auditlogs_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv"'
    
    writer = csv.writer(response)
    
    # Write CSV header
    writer.writerow([
        'Timestamp',
        'User',
        'Action',
        'Object Type',
        'Object ID',
        'Changes'
    ])
    
    # Write audit log data
    for log in logs:
        writer.writerow([
            log.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
            str(log.user) if log.user else 'System',
            log.action,
            log.object_type,
            log.object_id,
            log.changes
        ])
    
    return response

def auditlog_export_pdf(request):  
    """Export audit logs to PDF format"""
    perms = get_user_permissions(request.user)
    if 'export_audit_log' not in perms:
        messages.warning(request, 'You do not have permission to export audit logs.')
        return redirect('auditlog-list')

    logs = AuditLog.objects.all().select_related('user')
    
    # Create HTTP response with PDF content type
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="auditlogs_report_{datetime.now().strftime("%Y%m%d_%H%M%S")}.pdf"'
    
    # Create PDF buffer
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=0.5*inch)
    
    # Container for PDF elements
    elements = []
    
    # Get styles
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=18,
        spaceAfter=30,
        alignment=TA_CENTER
    )
    
    # Add title
    title = Paragraph("Audit Log Report", title_style)
    elements.append(title)
    
    # Add generation date
    date_style = ParagraphStyle('DateStyle', parent=styles['Normal'], alignment=TA_CENTER)
    date_text = Paragraph(f"Generated on: {datetime.now().strftime('%B %d, %Y at %H:%M')}", date_style)
    elements.append(date_text)
    elements.append(Spacer(1, 20))
    
    # Prepare table data
    data = [['Timestamp', 'User', 'Action', 'Object Type', 'Object ID', 'Changes']]
    
    for log in logs:
        data.append([
            log.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
            str(log.user) if log.user else 'System',
            log.action,
            log.object_type,
            str(log.object_id),
            (log.changes[:30] + '...') if len(log.changes) > 30 else log.changes
        ])
    
    # Create table
    table = Table(data, colWidths=[1.2*inch, 1.2*inch, 0.8*inch, 1.2*inch, 0.8*inch, 2.8*inch])
    
    # Style the table
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1,   -1), 8),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    elements.append(table)
    doc.build(elements) 
    buffer.seek(0) 
    response.write(buffer.read()) 
    return response                   

# Alternative Class-Based Views (if you prefer CBVs)
from django.views.generic import View
from django.utils.decorators import method_decorator

@method_decorator([login_required, csrf_exempt], name='dispatch')
class GetObjectivesAjaxView(View):
    def get(self, request):
        perspective_id = request.GET.get('perspective_id')
        
        if not perspective_id:
            return JsonResponse({'objectives': []})
        
        try:
            from .models import StrategicObjective
            
            objectives = StrategicObjective.objects.filter(
                perspective_id=perspective_id
            ).select_related('perspective').values(
                'id', 
                'strategic_objective_name',
                'perspective_id'
            )
            
            return JsonResponse({
                'objectives': list(objectives),
                'success': True
            })
            
        except Exception as e:
            return JsonResponse({
                'objectives': [],
                'success': False,
                'error': str(e)
            }, status=500)

@method_decorator([login_required, csrf_exempt], name='dispatch')
class GetInitiativesAjaxView(View):
    def get(self, request):
        objective_id = request.GET.get('objective_id')
        
        if not objective_id:
            return JsonResponse({'initiatives': []})
        
        try:
            from .models import StrategicInitiative
            
            initiatives = StrategicInitiative.objects.filter(
                strategic_objective_id=objective_id
            ).select_related('strategic_objective').values(
                'id', 
                'strategic_initiative_name',
                'strategic_objective_id'
            )
            
            return JsonResponse({
                'initiatives': list(initiatives),
                'success': True
            })
            
        except Exception as e:
            return JsonResponse({
                'initiatives': [],
                'success': False,
                'error': str(e)
            }, status=500)