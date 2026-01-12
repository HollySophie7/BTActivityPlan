from django.shortcuts import get_object_or_404, render, redirect
from django.db.models import Avg, Count, Q, Min, Max
from django.utils import timezone
from django.db import transaction
from datetime import date, datetime, timedelta
from django.views import View
from django.views.generic import ListView, CreateView, UpdateView, DeleteView, DetailView, TemplateView, View
from django.urls import reverse_lazy
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from .models import (
    Project, ProjectChangeRequest, UserProfile, StrategicObjective, Division, YearlyPlan,
    Perspective, StrategicInitiative, AuditLog
)

from .forms import *
from .utils import AuditMixin, get_user_permissions
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import csrf_exempt
import json
import csv
import calendar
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
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from calendar import monthrange

class DashboardView(LoginRequiredMixin, TemplateView):
    template_name = 'dashboard.html'

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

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
        
        # Calculate completion rate (percentage of completed projects)
        completion_rate = (completed_projects / total_projects * 100) if total_projects > 0 else 0

        # Get current year
        current_year = timezone.now().year

        # Calculate monthly project distribution
        monthly_data = []
        for month in range(1, 13):
            month_start = datetime(current_year, month, 1).date()
            if month == 12:
                month_end = datetime(current_year, 12, 31).date()
            else:
                month_end = datetime(current_year, month + 1, 1).date() - timedelta(days=1)
            
            # Count projects that overlap with this month
            month_projects = Project.objects.filter(
                Q(start_date__lte=month_end) & Q(end_date__gte=month_start)
            ).count()
            
            monthly_data.append({
                'month': datetime(current_year, month, 1).strftime('%b'),
                'count': month_projects
            })

        # Convert monthly_data to JSON for safe template rendering
        monthly_data_json = json.dumps(monthly_data)

        # Calculate overdue projects (past end_date and not completed)
        today = timezone.now().date()
        overdue_projects = Project.objects.filter(
            end_date__lt=today,
            status__in=['incoming', 'in_progress', 'delayed']  # Fixed status name
        ).count()
        
        # Project status color distribution - ADD PROPER FILTERS
        green_projects = Project.objects.filter(status='completed').count()
        amber_projects = Project.objects.filter(status='in_progress').count()
        red_projects = Project.objects.filter(status='delayed').count()
        brown_projects = Project.objects.filter(status='outgoing').count()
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

        # Add the counts to context
        context.update(counts)  # This adds all the count variables
        
        context.update({
            'total_projects': total_projects,
            'active_projects': active_projects,
            'completed_projects': completed_projects,
            'overdue_projects': overdue_projects,

            'completion_rate': round(completion_rate, 1),
            'monthly_data': monthly_data_json,
            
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

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

    def get(self, request, reference, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'view_project_details' not in perms:
            messages.warning(request, 'You do not have permission to view project details.')
            return redirect('project-list')
        
        return super().get(request, *args, **kwargs)

class ProjectCreateView(LoginRequiredMixin, AuditMixin, CreateView):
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
        """
        MODIFIED: Add maker-checker logic for 100% progress on creation
        """
        context = self.get_context_data()
        phase_formset = context['phase_formset']
        
        # Get permissions
        perms = get_user_permissions(self.request.user)
        
        # Get the progress value from form
        progress = float(form.cleaned_data.get('progress')) if form.cleaned_data.get('progress') else 0
        status = form.cleaned_data.get('status')
        
        # ================================================================
        # CHECK IF CREATING PROJECT WITH 100% PROGRESS (MAKER-CHECKER)
        # ================================================================
        creating_with_100_progress = (progress >= 100)
        can_approve_completion = 'approve_project_completion' in perms
        
        with transaction.atomic():
            if form.is_valid() and phase_formset.is_valid():
                # Save the project first
                self.object = form.save(commit=False)
                
                # ========================================================
                # HANDLE 100% PROGRESS ON CREATION
                # ========================================================
                if creating_with_100_progress:
                    if can_approve_completion:
                        # User has permission to create completed projects directly
                        self.object.status = 'completed'
                        self.object.save()
                        
                        messages.success(
                            self.request,
                            '🎉 Project created and marked as completed! (Progress: 100%)'
                        )
                    else:
                        # User cannot approve completion - set status to in_progress
                        # and create approval request
                        original_status = self.object.status
                        
                        # Force status to NOT be completed
                        if self.object.status == 'completed':
                            self.object.status = 'in_progress'
                        
                        self.object.save()
                        
                        # Create automatic completion approval request
                        try:
                            ProjectChangeRequest.objects.create(
                                project=self.object,
                                change_type='status',
                                requested_by=self.request.user,
                                current_status=self.object.status,
                                requested_status='completed',
                                reason='Project created with 100% progress. Automatic completion request.'
                            )
                            
                            messages.success(
                                self.request,
                                '✓ Project created successfully with 100% progress!'
                            )
                            messages.info(
                                self.request,
                                '📋 A completion approval request has been automatically created. '
                                'The project will be marked as "Completed" once approved by a manager.'
                            )
                        except Exception as e:
                            messages.error(self.request, f'Error creating completion request: {str(e)}')
                else:
                    # Normal creation (progress < 100%)
                    self.object.save()
                    messages.success(self.request, 'Project created successfully!')
                
                # Save the phases
                phase_formset.instance = self.object
                phase_formset.save()
                
                # AuditMixin's method to log creation
                self.create_audit_log(action="CREATED")

                return redirect('project-list')
            else:
                return self.render_to_response(self.get_context_data(form=form))


class ProjectUpdateView(LoginRequiredMixin, AuditMixin, UpdateView):
    model = Project
    template_name = 'projects/project_form.html'
    form_class = ProjectForm
    success_url = reverse_lazy('project-list')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'
    
    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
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
        return reverse_lazy('project-detail', kwargs={'reference': self.object.reference})
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        perms = get_user_permissions(self.request.user)
        context['user_permissions'] = perms
        context['change_status'] = 'change_status' in perms
        context['approve_change_of_status'] = 'approve_change_of_status' in perms
        context['approve_project_completion'] = 'approve_project_completion' in perms
        context['adjust_end_date'] = 'adjust_end_date' in perms
        
        context['pending_change_requests'] = ProjectChangeRequest.objects.filter(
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
            kwargs['original_end_date'] = self.object.end_date
        return kwargs

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        perms = get_user_permissions(self.request.user)
        
        can_approve_status = 'approve_change_of_status' in perms
        can_propose_status = 'change_status' in perms
        can_approve_end_date = 'approve_end_date_change' in perms
        can_adjust_end_date = 'adjust_end_date' in perms
        
        if 'status' in form.fields:
            if not can_propose_status and not can_approve_status:
                form.fields['status'].widget = forms.TextInput(
                    attrs={'readonly': 'readonly', 'class': 'form-control bg-light'}
                )
                form.initial['status'] = self.object.status_display(self.object.status)
                form.fields['status'].disabled = True
                form.fields['status'].help_text = "You don't have permission to change the status"
                
                if 'status_change_reason' in form.fields:
                    del form.fields['status_change_reason']
            else:
                if 'status_change_reason' in form.fields:
                    form.fields['status_change_reason'].required = False
                    form.fields['status_change_reason'].widget = forms.Textarea(
                        attrs={'rows': 3, 'class': 'form-control'}
                    )
                
                if can_approve_status:
                    form.fields['status'].help_text = "You can directly change the status (no approval needed)."
                else:
                    form.fields['status'].help_text = "Select the new status to request approval for."
        
        if 'end_date' in form.fields:
            if not can_adjust_end_date and not can_approve_end_date:
                form.fields['end_date'].widget = forms.DateInput(
                    attrs={'readonly': 'readonly', 'class': 'form-control bg-light', 'type': 'date'}
                )
                form.fields['end_date'].disabled = True
                form.fields['end_date'].help_text = "You don't have permission to adjust the end date"
                
                if 'end_date_change_reason' in form.fields:
                    del form.fields['end_date_change_reason']
            else:
                if 'end_date_change_reason' in form.fields:
                    form.fields['end_date_change_reason'].required = False
                    form.fields['end_date_change_reason'].widget = forms.Textarea(
                        attrs={'rows': 3, 'class': 'form-control'}
                    )
                
                if can_approve_end_date:
                    form.fields['end_date'].help_text = "You can directly change the end date (no approval needed)."
                else:
                    form.fields['end_date'].help_text = "Select the new end date to request approval."
        
        return form
    
    def form_valid(self, form):
        """
        COMPLETE LOGIC: Handles all updates with maker-checker workflow
        """
        perms = get_user_permissions(self.request.user)
        project = self.get_object()
        
        # Store original values
        original_status = project.status
        original_end_date = project.end_date
        original_progress = float(project.progress) if project.progress else 0
        
        # Get requested values
        requested_status = form.cleaned_data.get('status')
        requested_end_date = form.cleaned_data.get('end_date')
        requested_progress = float(form.cleaned_data.get('progress')) if form.cleaned_data.get('progress') else 0
        status_change_reason = form.cleaned_data.get('status_change_reason', '')
        end_date_change_reason = form.cleaned_data.get('end_date_change_reason', '')
        
        # ==================================================================
        # STEP 1: CHECK IF PROGRESS REACHED 100% (MAKER-CHECKER LOGIC)
        # ==================================================================
        progress_reached_100 = (
            original_progress < 100 and 
            requested_progress >= 100 and 
            original_status != 'completed'
        )
        
        can_approve_completion = 'approve_project_completion' in perms
        
        if progress_reached_100:
            if can_approve_completion:
                # User has permission to directly complete
                form.instance.status = 'completed'
                messages.success(
                    self.request,
                    '🎉 Project automatically marked as completed! Progress reached 100%.'
                )
            else:
                # Create approval request for completion
                try:
                    ProjectChangeRequest.objects.create(
                        project=project,
                        change_type='status',
                        requested_by=self.request.user,
                        current_status=original_status,
                        requested_status='completed',
                        reason='Progress reached 100%. Automatic completion request.'
                    )
                    
                    messages.info(
                        self.request,
                        '✓ Progress updated to 100%! A completion approval request has been '
                        'automatically created. The project status will change to "Completed" '
                        'once approved by a manager.'
                    )
                except Exception as e:
                    messages.error(self.request, f'Error creating completion request: {str(e)}')
        
        # ==================================================================
        # STEP 2: HANDLE MANUAL STATUS CHANGES (NOT TRIGGERED BY PROGRESS)
        # ==================================================================
        manual_status_change = (
            requested_status and 
            original_status != requested_status and 
            not progress_reached_100  # Important: Exclude progress-triggered changes
        )
        
        if manual_status_change:
            can_approve = 'approve_change_of_status' in perms
            can_propose = 'change_status' in perms
            
            if can_approve:
                # Allow direct change
                pass
                
            elif can_propose:
                # Validate reason
                if not status_change_reason or status_change_reason.strip() == '':
                    form.add_error('status_change_reason', 'Please provide a reason for the status change.')
                    messages.error(self.request, 'Reason is required when requesting a status change.')
                    context = self.get_context_data()
                    context['form'] = form
                    return self.render_to_response(context)
                
                # Create change request
                try:
                    ProjectChangeRequest.objects.create(
                        project=project,
                        change_type='status',
                        requested_by=self.request.user,
                        current_status=original_status,
                        requested_status=requested_status,
                        reason=status_change_reason
                    )
                    
                    # CRITICAL: Revert status to original
                    form.instance.status = original_status
                    
                    messages.info(
                        self.request,
                        f'Status change request submitted for approval: '
                        f'{original_status} → {requested_status}'
                    )
                except Exception as e:
                    messages.error(self.request, f'Error creating change request: {str(e)}')
                    
            else:
                messages.error(self.request, 'You do not have permission to change the status.')
                context = self.get_context_data()
                context['form'] = form
                return self.render_to_response(context)
        
        # ==================================================================
        # STEP 3: HANDLE END DATE CHANGES
        # ==================================================================
        end_date_changed = requested_end_date and original_end_date != requested_end_date
        
        if end_date_changed:
            can_approve = 'approve_end_date_change' in perms
            can_adjust = 'adjust_end_date' in perms
            
            if can_approve:
                # Allow direct change
                pass
                
            elif can_adjust:
                errors = []

                # ---- 1. Validate end date vs start date ----
                if requested_end_date and project.start_date:
                    if requested_end_date < project.start_date:
                        errors.append(
                            f"End date cannot be before start date ({project.start_date})"
                        )

                # ---- 2. Validate extension duration ----
                if requested_end_date and original_end_date:
                    days_extended = (requested_end_date - original_end_date).days

                    if days_extended > 30:
                        if not end_date_change_reason or len(end_date_change_reason.strip()) < 10:
                            errors.append(
                                "A detailed reason (minimum 10 characters) is required for extensions beyond 30 days"
                )

                
                if errors:
                    for error in errors:
                        form.add_error('end_date', error)
                    messages.error(self.request, 'Please fix the errors with the end date change.')
                    context = self.get_context_data()
                    context['form'] = form
                    return self.render_to_response(context)
                
                # Create change request
                try:
                    ProjectChangeRequest.objects.create(
                        project=project,
                        change_type='end_date',
                        requested_by=self.request.user,
                        current_end_date=original_end_date,
                        requested_end_date=requested_end_date,
                        reason=end_date_change_reason or 'End date adjustment'
                    )
                    
                    # CRITICAL: Revert end date to original
                    form.instance.end_date = original_end_date
                    
                    messages.info(
                        self.request,
                        f'End date change request submitted for approval: '
                        f'{original_end_date} → {requested_end_date}'
                    )
                except Exception as e:
                    messages.error(self.request, f'Error creating change request: {str(e)}')
                    
            else:
                messages.error(self.request, 'You do not have permission to adjust the end date.')
                context = self.get_context_data()
                context['form'] = form
                return self.render_to_response(context)
        
        # ==================================================================
        # STEP 4: SAVE THE FORM
        # ==================================================================
        context = self.get_context_data()
        phase_formset = context['phase_formset']
        
        with transaction.atomic():
            if phase_formset.is_valid():
                # Save the project
                self.object = form.save()
                
                # Save formset
                phase_formset.instance = self.object
                phase_formset.save()
                
                # Create audit log
                self.create_audit_log(action="UPDATED")

                # Show appropriate success message
                if not progress_reached_100 and not manual_status_change and not end_date_changed:
                    messages.success(self.request, 'Project updated successfully!')
                elif (manual_status_change and 'approve_change_of_status' in perms) or \
                     (end_date_changed and 'approve_end_date_change' in perms):
                    messages.success(self.request, 'Project updated successfully!')
                
                return redirect(self.get_success_url())
            else:
                messages.error(self.request, 'Please fix the errors in the form.')
                return self.render_to_response(self.get_context_data(form=form))

class ProjectDeleteView(LoginRequiredMixin, DeleteView):
    model = Project
    template_name = 'projects/project_confirm_delete.html'
    success_url = reverse_lazy('project-list')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'
    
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
    slug_field = 'reference'
    slug_url_kwarg = 'reference'
    
    def get(self, request):
        current_year = datetime.now().year
        
        # Initialize monthly data
        months = [calendar.month_abbr[i] for i in range(1, 13)]
        incoming_monthly = []
        in_progress_monthly = []
        on_hold_monthly = []
        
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
            
            # Count on_hold projects for this month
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


# Function-based view for projects timeline
def projects_timeline(request):
    """
    View to display projects timeline with dynamic year selection and filters
    """
    # Get filter parameters
    perspective_id = request.GET.get('perspective')
    objective_id = request.GET.get('objective')
    initiative_id = request.GET.get('initiative')
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    selected_year = request.GET.get('year')

    current_year = datetime.now().year
    available_years = list(range(2020, 2031)) 
    
    # Get all available years from projects
    year_range = Project.objects.aggregate(
        min_year=Min('start_date__year'),
        max_year=Max('end_date__year')
    )
    
    # Create list of available years with fallback to a reasonable range
    current_year = datetime.now().year
    
    # If no projects exist yet, provide a default range
    if year_range['min_year'] is None or year_range['max_year'] is None:
        min_year = current_year - 2  # Include 2 years back
        max_year = current_year + 5   # Include 5 years forward
        
    else:
        min_year = min(year_range['min_year'], current_year - 2)  # At least 2 years back
        max_year = max(year_range['max_year'], current_year + 5)   # At least 5 years forward
       
    
    available_years = list(range(min_year, max_year + 1))
    
    # Default to current year if no year selected
    if not selected_year:
        selected_year = datetime.now().year
    else:
        selected_year = int(selected_year)
  
    
    # Build query
    projects = Project.objects.all()
    
    # Apply filters
    if perspective_id:
        projects = projects.filter(
            strategic_initiative__strategic_objective__perspective_id=perspective_id
        )
    
    if objective_id:
        projects = projects.filter(
            strategic_initiative__strategic_objective_id=objective_id
        )
    
    if initiative_id:
        projects = projects.filter(strategic_initiative_id=initiative_id)
    
    # Date range filter
    if start_date and end_date:
        projects = projects.filter(
            Q(start_date__lte=end_date) & Q(end_date__gte=start_date)
        )
    elif start_date:
        projects = projects.filter(end_date__gte=start_date)
    elif end_date:
        projects = projects.filter(start_date__lte=end_date)
    
    # Year filter - show projects that overlap with the selected year
    year_start = datetime(selected_year, 1, 1).date()
    year_end = datetime(selected_year, 12, 31).date()
    projects = projects.filter(
        Q(start_date__lte=year_end) & Q(end_date__gte=year_start)
    )
    
    # Get filter options
    perspectives = Perspective.objects.all()
    objectives = StrategicObjective.objects.all()
    initiatives = StrategicInitiative.objects.all()
    
    # Apply cascading filters for dropdowns
    if perspective_id:
        objectives = objectives.filter(perspective_id=perspective_id)
        initiatives = initiatives.filter(strategic_objective__perspective_id=perspective_id)
    
    if objective_id:
        initiatives = initiatives.filter(strategic_objective_id=objective_id)
    
    context = {
        'projects': projects.select_related(
            'strategic_initiative__strategic_objective__perspective',
            'beneficiary_division_section'
        ),
        'perspectives': perspectives,
        'objectives': objectives,
        'initiatives': initiatives,
        'selected_year': selected_year,
        'available_years': available_years,
    }
    return render(request, 'projects/projects_timeline.html', context)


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

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

def create_user_view(request):
    perms = get_user_permissions(request.user)
    if 'add_user' not in perms:
        messages.warning(request, 'You do not have permission to add user.')
        return redirect('userprofile-list')

    if request.method == 'POST':
        form = UserAndUserProfileForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            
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

def update_user_view(request, reference):
    perms = get_user_permissions(request.user)
    if 'edit_user' not in perms:
        messages.warning(request, 'You do not have permission to edit user.')
        return redirect('userprofile-list')
    
    # Get userprofile using uuid
    try:
        profile = UserProfile.objects.get(reference=reference)
        user = profile.user
    except User.DoesNotExist:
        messages.error(request, 'User not found.')
        return redirect('userprofile-list')

    if request.method == 'POST':
        form = UserAndUserProfileForm(request.POST, instance=user)
        if form.is_valid():
            data = form.cleaned_data
            
            # 1. Update the User object fields
            user.username = data['username']
            user.first_name = data['first_name']
            user.last_name = data['last_name']
            user.email = data['email']
            user.save()

            # 2. Update the UserProfile object fileds
            profile = user.userprofile
            profile.availability_status = data['availability_status']
            profile.specialization = data['specialization']
            profile.save()

            # 3. Update the ManyToMany roles
            profile.role.set(data['role'])

            return redirect('userprofile-list')
        else:
            form = UserAndUserProfileForm(request.POST, instance=user)
            
    else:
        form = UserAndUserProfileForm(instance=user)

        # Manually set profile fields
        form.fields['username'].initial = user.username
        form.fields['first_name'].initial = user.first_name
        form.fields['last_name'].initial = user.last_name
        form.fields['email'].initial = user.email
        form.fields['role'].initial = profile.role.all()
        form.fields['availability_status'].initial = profile.availability_status
        form.fields['specialization'].initial = profile.specialization
        return render(request, 'userprofiles/userprofile_form.html', {'form': form, 'object': user})

class UserProfileDeleteView(LoginRequiredMixin, DeleteView):
    model = UserProfile
    template_name = 'userprofiles/userprofile_confirm_delete.html'
    success_url = reverse_lazy('userprofile-list')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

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

class UserRoleCreateView(LoginRequiredMixin, AuditMixin, CreateView):  
    model = UserRole
    form_class = UserRoleForm  
    template_name = 'userroles/userrole_form.html'  
    success_url = reverse_lazy('userrole-list') 
    
    def post(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'add_userrole' not in perms:
            messages.warning(request, 'You do not have permission to add userrole.')
            return redirect('userrole-list')
        return super().post(request, *args, **kwargs) 
    

    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="CREATED")

        messages.success(self.request, 'User Role  created successfully!')
        return redirect(self.get_success_url())

class UserRoleDetailView(LoginRequiredMixin, DetailView):  
    model = UserRole
    template_name = 'userroles/userrole_detail.html'
    context_object_name = 'role'  

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

class UserRoleUpdateView(LoginRequiredMixin, AuditMixin, UpdateView):  
    model = UserRole
    form_class = UserRoleForm  
    template_name = 'userroles/userrole_update.html'
    context_object_name = 'role'  
    success_url = reverse_lazy('userrole-list') 

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="UPDATED")

        messages.success(self.request, 'User Role updated successfully!')
        return redirect(self.get_success_url())

class UserRoleDeleteView(LoginRequiredMixin, DeleteView):  
    model = UserRole
    template_name = 'userroles/userrole_confirm_delete.html'
    context_object_name = 'role'  
    success_url = reverse_lazy('userrole-list')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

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

class UserPermissionCreateView(LoginRequiredMixin, AuditMixin, CreateView):  
    model = UserPermission
    form_class = UserPermissionForm  
    template_name = 'userpermissions/userpermission_form.html'  
    success_url = reverse_lazy('userpermission-list') 

    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="CREATED")

        messages.success(self.request, 'User Permission created successfully!')
        return redirect(self.get_success_url())

class UserPermissionDetailView(LoginRequiredMixin, DetailView):  
    model = UserPermission
    template_name = 'userpermissions/userpermission_detail.html'
    context_object_name = 'permission'  

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

class UserPermissionUpdateView(LoginRequiredMixin, AuditMixin, UpdateView):  
    model = UserPermission
    form_class = UserPermissionForm  
    template_name = 'userpermissions/userpermission_update.html'
    context_object_name = 'permission'  
    success_url = reverse_lazy('userpermission-list') 

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="UPDATED")

        messages.success(self.request, 'User Permission updated successfully!')
        return redirect(self.get_success_url())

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

    slug_field = 'reference'
    slug_url_kwarg = 'reference'  

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'delete_permission' not in perms:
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

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

class DivisionCreateView(LoginRequiredMixin, AuditMixin, CreateView):
    model = Division
    template_name = 'divisions/division_form.html'
    form_class = DivisionForm
    success_url = reverse_lazy('division-list')

    def post(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'add_division' not in perms:
            messages.warning(request, 'You do not have permission to add division.')
            return redirect('division-list')
        return super().post(request, *args, **kwargs)
    
    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="CREATED")

        messages.success(self.request, 'Division  created successfully!')
        return redirect(self.get_success_url())

class DivisionUpdateView(LoginRequiredMixin, AuditMixin, UpdateView):
    model = Division
    template_name = 'divisions/division_form.html'
    form_class = DivisionForm
    success_url = reverse_lazy('division-list')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'edit_division' not in perms:
            messages.warning(request, 'You do not have permission to edit division.')
            return redirect('division-list')
        return super().get(request, *args, **kwargs)
    
    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="UPDATED")

        messages.success(self.request, 'Division plan updated successfully!')
        return redirect(self.get_success_url())

class DivisionDeleteView(LoginRequiredMixin, DeleteView):
    model = Division
    template_name = 'divisions/division_confirm_delete.html'
    success_url = reverse_lazy('division-list')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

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

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'beneficiary'
        return context

class BeneficiaryDivisionCreateView(LoginRequiredMixin, AuditMixin, CreateView):
    model = BeneficiaryDivisionSection
    template_name = 'divisions/division_form.html'
    form_class = BeneficiaryDivisionSectionForm
    success_url = reverse_lazy('beneficiarydiv')

    def post(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'add_beneficiarydivision' not in perms:
            messages.warning(request, 'You do not have permission to add beneficiary division.')
            return redirect('beneficiarydiv')
        return super().post(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'beneficiary'
        return context
    
    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="CREATED")

        messages.success(self.request, 'Department created successfully!')
        return redirect(self.get_success_url())

class BeneficiaryDivisionUpdateView(LoginRequiredMixin, AuditMixin, UpdateView):
    model = BeneficiaryDivisionSection
    template_name = 'divisions/division_form.html'
    form_class = BeneficiaryDivisionSectionForm
    success_url = reverse_lazy('beneficiarydiv')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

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

    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="UPDATED")

        messages.success(self.request, 'Department updated successfully!')
        return redirect(self.get_success_url())    

class BeneficiaryDivisionDeleteView(LoginRequiredMixin, DeleteView):
    model = BeneficiaryDivisionSection
    template_name = 'divisions/division_confirm_delete.html'
    success_url = reverse_lazy('beneficiarydiv')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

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

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

class YearlyPlanCreateView(LoginRequiredMixin, AuditMixin, CreateView):
    model = YearlyPlan
    template_name = 'yearlyplans/yearlyplan_form.html'
    form_class = YearlyPlanForm
    success_url = reverse_lazy('yearlyplan-list')

    def post(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'add_yearly_plan' not in perms:
            messages.warning(request, 'You do not have permission to add yearly plan.')
            return redirect('yearlyplan-list')
        return super().post(request, *args, **kwargs)
    
    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="CREATED")

        messages.success(self.request, 'Yearly plan created successfully!')
        return redirect(self.get_success_url())
    
class YearlyPlanUpdateView(LoginRequiredMixin, AuditMixin, UpdateView):
    model = YearlyPlan
    template_name = 'yearlyplans/yearlyplan_form.html'
    form_class = YearlyPlanForm
    success_url = reverse_lazy('yearlyplan-list')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'edit_yearly_plan' not in perms:
            messages.warning(request, 'You do not have permission to edit yearly plan.')
            return redirect('yearlyplan-list')
        return super().get(request, *args, **kwargs)
    
    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="UPDATED")

        messages.success(self.request, 'Yearly plan updated successfully!')
        return redirect(self.get_success_url())

class YearlyPlanDeleteView(LoginRequiredMixin, DeleteView):
    model = YearlyPlan
    template_name = 'yearlyplans/yearlyplan_confirm_delete.html'
    success_url = reverse_lazy('yearlyplan-list')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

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

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

class PerspectiveCreateView(LoginRequiredMixin, AuditMixin, CreateView):
    model = Perspective
    template_name = 'perspectives/perspective_form.html'
    form_class = PerspectiveForm
    success_url = reverse_lazy('perspective-list')

    def post(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'add_perspective' not in perms:
            messages.warning(request, 'You do not have permission to add perspective.')
            return redirect('perspective-list')
        return super().post(request, *args, **kwargs)
    
    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="CREATED")

        messages.success(self.request, 'Perspective created successfully!')
        return redirect(self.get_success_url())

class PerspectiveUpdateView(LoginRequiredMixin, AuditMixin, UpdateView):
    model = Perspective
    template_name = 'perspectives/perspective_form.html'
    form_class = PerspectiveForm
    success_url = reverse_lazy('perspective-list')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'edit_perspective' not in perms:
            messages.warning(request, 'You do not have permission to edit perspective.')
            return redirect('perspective-list')
        return super().get(request, *args, **kwargs)
    
    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="UPDATED")

        messages.success(self.request, 'Perspective  updated successfully!')
        return redirect(self.get_success_url())

class PerspectiveDeleteView(LoginRequiredMixin, DeleteView):
    model = Perspective
    template_name = 'perspectives/perspective_confirm_delete.html'
    success_url = reverse_lazy('perspective-list')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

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

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

class StrategicObjectiveCreateView(LoginRequiredMixin, AuditMixin, CreateView):
    model = StrategicObjective
    template_name = 'strategicobjectives/strategicobjective_form.html'
    form_class = StrategicObjectiveForm
    success_url = reverse_lazy('strategicobjective-list')

    def post(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'add_strategic_objective' not in perms:
            messages.warning(request, 'You do not have permission to add strategic objective.')
            return redirect('strategicobjective-list')
        return super().post(request, *args, **kwargs)
    
    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="CREATED")

        messages.success(self.request, 'Strategic Objective  created successfully!')
        return redirect(self.get_success_url())

class StrategicObjectiveUpdateView(LoginRequiredMixin, AuditMixin, UpdateView):
    model = StrategicObjective
    template_name = 'strategicobjectives/strategicobjective_form.html'
    form_class = StrategicObjectiveForm
    success_url = reverse_lazy('strategicobjective-list')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'edit_strategic_objective' not in perms:
            messages.warning(request, 'You do not have permission to edit strategic objective.')
            return redirect('strategicobjective-list')
        return super().get(request, *args, **kwargs)
    
    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="UPDATED")

        messages.success(self.request, 'Strategic Objective updated successfully!')
        return redirect(self.get_success_url())

class StrategicObjectiveDeleteView(LoginRequiredMixin, DeleteView):
    model = StrategicObjective
    template_name = 'strategicobjectives/strategicobjective_confirm_delete.html'
    success_url = reverse_lazy('strategicobjective-list')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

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

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

class StrategicInitiativeCreateView(LoginRequiredMixin, AuditMixin, CreateView):
    model = StrategicInitiative
    template_name = 'strategicinitiatives/strategicinitiative_form.html'
    form_class = StrategicInitiativeForm
    success_url = reverse_lazy('strategicinitiative-list')

    def post(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'add_strategic_initiative' not in perms:
            messages.warning(request, 'You do not have permission to add strategic initiative.')
            return redirect('strategicinitiative-list')
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="CREATED")

        messages.success(self.request, 'Strategic Initiative created successfully!')
        return redirect(self.get_success_url())    

class StrategicInitiativeUpdateView(LoginRequiredMixin, AuditMixin, UpdateView):
    model = StrategicInitiative
    template_name = 'strategicinitiatives/strategicinitiative_form.html'
    form_class = StrategicInitiativeForm
    success_url = reverse_lazy('strategicinitiative-list')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'edit_strategic_initiative' not in perms:
            messages.warning(request, 'You do not have permission to edit strategic initiative.')
            return redirect('strategicinitiative-list')
        return super().get(request, *args, **kwargs)
    
    def form_valid(self, form):
        self.object = form.save()

        # AuditMixin's method to log creation
        self.create_audit_log(action="CREATED")

        messages.success(self.request, 'Strategic Initiative updated successfully!')
        return redirect(self.get_success_url())

class StrategicInitiativeDeleteView(LoginRequiredMixin, DeleteView):
    model = StrategicInitiative
    template_name = 'strategicinitiatives/strategicinitiative_confirm_delete.html'
    success_url = reverse_lazy('strategicinitiative-list')

    slug_field = 'reference'
    slug_url_kwarg = 'reference'

    def get(self, request, *args, **kwargs):
        perms = get_user_permissions(request.user)
        if 'delete_strategic_initiative' not in perms:
            messages.warning(request, 'You do not have permission to delete strategic initiative.')
            return redirect('strategicinitiative-list')
        return super().get(request, *args, **kwargs)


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
        start_date = Project.objects.all()
        end_date = Project.objects.all()

        # Get filter values from GET parameters
        perspective_id = request.GET.get('perspective')
        objective_id = request.GET.get('objective')
        initiative_id = request.GET.get('initiative')
        start_date = request.GET.get('start_date')
        end_date = request.GET.get('end_date')
        selected_year = request.GET.get('year')

        current_year = datetime.now().year
        available_years = list(range(2020, 2031))

        # Get all available years from projects
        year_range = Project.objects.aggregate(
            min_year=Min('start_date__year'),
            max_year=Max('end_date__year')
        )

        # Create list of available years with fallback to a reasonable range
        current_year = datetime.now().year
        if year_range['min_year'] is None or year_range['max_year'] is None:
            min_year = current_year - 2 
            max_year = current_year + 5   
        else:
            min_year = min(year_range['min_year'], current_year - 2)  
            max_year = max(year_range['max_year'], current_year + 5)   
        available_years = list(range(min_year, max_year + 1))

        # Default to current year if no year selected
        if not selected_year:
            selected_year = datetime.now().year
        else:
            selected_year = int(selected_year)

        # Build query with filters
        projects = Project.objects.all()    

        # Date range filter
        if start_date and end_date:
            projects = projects.filter(
                Q(start_date__lte=end_date) & Q(end_date__gte=start_date)
            )
        elif start_date:
            projects = projects.filter(end_date__gte=start_date)
        elif end_date:
            projects = projects.filter(start_date__lte=end_date)

        # Year filter - show projects that overlap with the selected year
        year_start = datetime(selected_year, 1, 1).date()
        year_end = datetime(selected_year, 12, 31).date()

        projects = projects.filter(
            Q(start_date__lte=year_end) & Q(end_date__gte=year_start)
        )    
        # projects = projects.filter(Q(start_date__lte=year_end) & Q(end_date__gte=year_start))

        # Filter initiatives and objectives 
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
        if start_date != None or end_date != None or perspective_id != None or objective_id != None or initiative_id != None:
            final_projects = projects
 
        context = {
            'projects': final_projects,
            'start_date': start_date,
            'end_date': end_date,
            'perspectives': perspectives,
            'objectives': objectives,
            'initiatives': initiatives,
            'stats': stats,
            'selected_year': selected_year,
            'available_years': available_years,
        }

        return render(request, 'projects/projects_timeline.html', context)

class ProjectChangeRequestListView(LoginRequiredMixin, ListView):
    """
    Unified view for all pending change requests (status and end date)
    """
    model = ProjectChangeRequest
    template_name = 'projects/change_requests.html'
    context_object_name = 'requests'
    paginate_by = 20

    slug_field = 'reference'
    slug_url_kwarg = 'reference'
    
    def get_queryset(self):
        change_type = self.request.GET.get('type')

        queryset = (
            ProjectChangeRequest.objects.filter(request_status='pending')
            .select_related('project', 'requested_by', 'approved_by')
            .order_by('project_id', '-created_at')
            .distinct('project_id')
        )

        if change_type in ['status', 'end_date']:
            queryset = queryset.filter(change_type=change_type)

        return queryset

    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        perms = get_user_permissions(self.request.user)
        context['user_permissions'] = perms
        context['can_approve'] = 'approve_change_of_status' in perms  
        
        # Add counts by type
        context['status_change_count'] = ( ProjectChangeRequest.objects.filter(
            request_status='pending',
            change_type='status'
        )
        .order_by('project_id', '-created_at')
        .distinct('project_id')
        .count()
        )

        context['end_date_change_count'] = ( ProjectChangeRequest.objects.filter(
            request_status='pending',
            change_type='end_date'
        )
        .order_by('project_id', '-created_at')
        .distinct('project_id')
        .count()
        )

        # Calculate days extended for each end_date change request
        requests = context['requests']
        for req in requests:
         if req.change_type == 'end_date' and req.current_end_date and req.requested_end_date:
            req.days_extended = (req.requested_end_date - req.current_end_date).days
        
        return context


class ApproveChangeRequestView(LoginRequiredMixin, View):
    """
    Unified view to approve any type of change request
    WITH MAKER-CHECKER FOR COMPLETION
    """
    
    def post(self, request, reference):
        perms = get_user_permissions(request.user)
        
        change_request = get_object_or_404(ProjectChangeRequest, reference=reference)
        
        # Check if already processed
        if change_request.request_status != 'pending':
            messages.warning(request, 'This request has already been processed.')
            return redirect('change-requests')
        
        # ============================================================
        # CHECK IF THIS IS A COMPLETION REQUEST (NEEDS SPECIAL PERMISSION)
        # ============================================================
        is_completion_request = (
            change_request.change_type == 'status' and 
            change_request.requested_status == 'completed'
        )
        
        # Verify permissions based on request type
        if is_completion_request:
            # Completion requires special permission
            if 'approve_project_completion' not in perms:
                messages.error(
                    request, 
                    '❌ You do not have permission to approve project completions. '
                    'Only managers with "approve_project_completion" permission can approve this.'
                )
                return redirect('change-requests')
        else:
            # Regular status/date changes
            if 'approve_change_of_status' not in perms and 'approve_end_date_change' not in perms:
                messages.error(
                    request, 
                    '❌ You do not have permission to approve change requests.'
                )
                return redirect('change-requests')
        
        approval_notes = request.POST.get('approval_notes', '')
        
        with transaction.atomic():
            # Apply the change based on type
            project = change_request.project
            
            if change_request.change_type == 'status':
                # Update project status
                old_status = project.status
                project.status = change_request.requested_status
                project.save(update_fields=['status', 'updated_at'])
                
                # Special message for completion
                if is_completion_request:
                    messages.success(
                        request,
                        f'🎉 Project completion approved! {project.project_name} is now completed.'
                    )
                else:
                    messages.success(
                        request,
                        f'✓ Status change approved: {change_request.get_current_status_display()} → '
                        f'{change_request.get_requested_status_display()}'
                    )
            
            elif change_request.change_type == 'end_date':
                # Check end_date approval permission
                if 'approve_end_date_change' not in perms:
                    messages.error(request, '❌ You do not have permission to approve end date changes.')
                    return redirect('change-requests')
                
                # Update project end date
                old_end_date = project.end_date
                project.end_date = change_request.requested_end_date
                project.save(update_fields=['end_date', 'updated_at'])
                
                messages.success(
                    request,
                    f'✓ End date change approved: {old_end_date} → {change_request.requested_end_date}'
                )
            
            # Update the request
            change_request.request_status = 'approved'
            change_request.approved_by = request.user
            change_request.approval_notes = approval_notes
            change_request.approved_at = timezone.now()
            change_request.save()
            
            # Create audit log
            AuditLog.objects.create(
                user=request.user,
                action='APPROVED',
                changes={
                    'change_type': change_request.change_type,
                    'old_value': str(change_request.current_status or change_request.current_end_date),
                    'new_value': str(change_request.requested_status or change_request.requested_end_date),
                }
            )
        
        return redirect('change-requests')


class RejectChangeRequestView(LoginRequiredMixin, View):
    """
    View to reject change requests
    """
    
    def post(self, request, reference):
        perms = get_user_permissions(request.user)
        
        change_request = get_object_or_404(ProjectChangeRequest, reference=reference)
        
        # Check if already processed
        if change_request.request_status != 'pending':
            messages.warning(request, 'This request has already been processed.')
            return redirect('change-requests')
        
        # Check if this is a completion request
        is_completion_request = (
            change_request.change_type == 'status' and 
            change_request.requested_status == 'completed'
        )
        
        # Verify permissions
        if is_completion_request:
            if 'approve_project_completion' not in perms:
                messages.error(request, '❌ You do not have permission to reject project completions.')
                return redirect('change-requests')
        else:
            if 'approve_change_of_status' not in perms:
                messages.error(request, '❌ You do not have permission to reject change requests.')
                return redirect('change-requests')
        
        rejection_notes = request.POST.get('approval_notes', '')
        
        if not rejection_notes or rejection_notes.strip() == '':
            messages.error(request, 'Please provide a reason for rejection.')
            return redirect('change-requests')
        
        with transaction.atomic():
            change_request.request_status = 'rejected'
            change_request.approved_by = request.user
            change_request.approval_notes = rejection_notes
            change_request.approved_at = timezone.now()
            change_request.save()
            
            messages.warning(
                request,
                f'❌ Change request rejected: {change_request.get_change_type_display()}'
            )
        
        return redirect('change-requests')


# AuditLog ListView (Read-only for security)
class AuditLogListView(LoginRequiredMixin, ListView):
    model = AuditLog
    template_name = 'auditlogs/auditlog_list.html'
    context_object_name = 'logs'
    paginate_by = 10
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

# Reports excel exporting
@login_required
def reports_dashboard(request):
    """
    Main reports dashboard - interactive view
    """
    # Get filter parameters
    year = request.GET.get('year', datetime.now().year)
    perspective_id = request.GET.get('perspective')
    
    # Base queryset
    projects = Project.objects.select_related(
        'strategic_initiative__strategic_objective__perspective',
        'beneficiary_division_section'
    )
    
    # Apply filters
    if year:
        year_start = datetime(int(year), 1, 1).date()
        year_end = datetime(int(year), 12, 31).date()
        projects = projects.filter(
            Q(start_date__lte=year_end) & Q(end_date__gte=year_start)
        )
    
    if perspective_id:
        projects = projects.filter(
            strategic_initiative__strategic_objective__perspective_id=perspective_id
        )

    # Get filter options
    perspectives = Perspective.objects.all()
    date_range = Project.objects.aggregate(
    min_year=Min('start_date'),
    max_year=Max('end_date')
    )

    if date_range['min_year'] and date_range['max_year']:
        available_years = list(
            range(
                date_range['min_year'].year,
                date_range['max_year'].year + 1
            )
        )
    else:
        available_years = [datetime.now().year]
    
    context = {
        'perspectives': perspectives,
        'available_years': available_years,
        'selected_year': year,
        'projects' : projects.order_by(
            'strategic_initiative__strategic_objective__perspective__name',
            'strategic_initiative__strategic_objective__strategic_objective_name',
            'project_name'
        )
    }
    
    return render(request, 'reports/reports_dashboard.html', context)


@login_required
def export_activity_plan_excel(request):
    """
    Export comprehensive activity plan matching the desired Excel format

    """


    # year = int(request.GET.get('year', datetime.now().year))
    # perspective_id = request.GET.get('perspective')
    
    # # Base queryset
    # projects = Project.objects.select_related(
    #     'strategic_initiative__strategic_objective__perspective',
    #     'beneficiary_division_section'
    # )
    
    # # Apply filters
    # if year:
    #     year_start = datetime(int(year), 1, 1).date()
    #     year_end = datetime(int(year), 12, 31).date()
    #     projects = projects.filter(
    #         Q(start_date__lte=year_end) & Q(end_date__gte=year_start)
    #     )
    
    # if perspective_id:
    #     projects = projects.filter(
    #         strategic_initiative__strategic_objective__perspective_id=perspective_id
    #     )



    
    # Get filter parameters
    year_param = request.GET.get('year')  
    year_label = year_param if year_param else "All Years"
    has_year_filter = bool(year_param)
    perspective_id = request.GET.get('perspective')

    projects = Project.objects.select_related(
        'strategic_initiative__strategic_objective__perspective',
        'beneficiary_division_section'
    )

    # ✅ Apply year filter ONLY if year is provided
    if year_param:
        year = int(year_param)
        year_start = date(year, 1, 1)
        year_end = date(year, 12, 31)

        projects = projects.filter(
            start_date__lte=year_end,
            end_date__gte=year_start
        )

    # Perspective filter (optional)
    if perspective_id:
        projects = projects.filter(
            strategic_initiative__strategic_objective__perspective_id=perspective_id
        )

    # Ordering (important for grouping/export)
    projects = projects.order_by(
        'strategic_initiative__strategic_objective__perspective__name',
        'strategic_initiative__strategic_objective__strategic_objective_name',
        'strategic_initiative__strategic_initiative_name'
    )

    # year = int(request.GET.get('year', datetime.now().year)) if request.GET.get('year') else ''
    # perspective_id = request.GET.get('perspective')

    # year_start = date(year, 1, 1)
    # year_end = date(year, 12, 31)

    # projects = Project.objects.select_related(
    #     'strategic_initiative__strategic_objective__perspective',
    #     'beneficiary_division_section'
    # ).filter(
    #     start_date__lte=year_end,
    #     end_date__gte=year_start
    # ).order_by(
    #     'strategic_initiative__strategic_objective__perspective__name',
    #     'strategic_initiative__strategic_objective__strategic_objective_name',
    #     'strategic_initiative__strategic_initiative_name'
    # )
    
    # if perspective_id:
    #     projects = projects.filter(
    #         strategic_initiative__strategic_objective__perspective_id=perspective_id
    #     )
    
    # Create workbook
    wb = Workbook()
    ws = wb.active
    ws.title = f"Activity Plan {year_label}"

    # Ignore Spelling
    ws.views.sheetView[0].showGridLines = True
    ws.views.sheetView[0].zoomScale = 100

    
    # ====================
    # DEFINE STYLES
    # ====================

    default_font = Font(name="Calibri", size=10)
    
    # Title style
    title_font = Font(name="Calibri", bold=True, size=14, color="111827")
    title_alignment = Alignment(horizontal='center', vertical='center')
    
    # Header style (gray background, black text)
    header_fill = PatternFill(start_color="d1d5db", end_color="d1d5db", fill_type="solid")
    header_font = Font(name="Calibri", bold=True, color="0000ff", size=10)
    header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    
    # Perspective row (darker blue)
    perspective_fill = PatternFill(start_color="203864", end_color="203864", fill_type="solid")
    perspective_font = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
    perspective_alignment = Alignment(horizontal='left', vertical='center')
    
    # Objective row (lighter blue)
    objective_fill = PatternFill(start_color="5B9BD5", end_color="5B9BD5", fill_type="solid")
    objective_font = Font(name="Calibri", bold=True, color="FFFFFF", size=10)
    objective_alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
    
    # Data cell style
    data_alignment = Alignment(horizontal='left', vertical='top', wrap_text=True)
    data_font = Font(name="Calibri", size=10)
    
    # Border
    thin_border = Border(
        left=Side(style='thin', color='000000'),
        right=Side(style='thin', color='000000'),
        top=Side(style='thin', color='000000'),
        bottom=Side(style='thin', color='000000')
    )
    
    # Status colors (matching the desired format)
    status_colors = {
        'completed': PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid"),  # Green
        'in_progress': PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid"),  # Orange
        'delayed': PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid"),  # Red
        'on_hold': PatternFill(start_color="E7E6E6", end_color="E7E6E6", fill_type="solid"),  # Gray
        'incoming': PatternFill(start_color="DDEBF7", end_color="DDEBF7", fill_type="solid"),  # Light Blue
        'outgoing': PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid"),  # Yellow
    }
    
    # Priority colors
    priority_colors = {
        'high': PatternFill(start_color="FFD9D9", end_color="FFD9D9", fill_type="solid"),
        'medium': PatternFill(start_color="FFE8CC", end_color="FFE8CC", fill_type="solid"),
        'low': PatternFill(start_color="E2F0D9", end_color="E2F0D9", fill_type="solid"),
    }
    
    # ====================
    # BUILD SPREADSHEET
    # ====================
    
    # Row 1: Title (merged across all columns)
    ws.merge_cells('A1:W1')
    title_cell = ws['A1']
    title_cell.value = f"D & D ANNUAL ACTIVITY PLAN - {year_label}"
    title_cell.font = title_font
    title_cell.alignment = title_alignment
    ws.row_dimensions[1].height = 30
    
    # Row 2: Empty (spacing)
    ws.row_dimensions[2].height = 5
    
    # Row 3: Column Headers (matching desired format)
    headers = [
        'Perspective',          # A
        'Strategic Objective',  # B
        'Strategic Initiative', # C
        'Responsible Person',   # D
        'Start Date',           # E
        'End Date',             # F
        'Project',              # G
        'Lead Dev/BA',          # H
        'Status',               # I
        'Priority Rate',        # J
        'Beneficiary Division', # K
        'Jan', 'Feb', 'Mar',    # L, M, N
        'Apr', 'May', 'Jun',    # O, P, Q
        'Jul', 'Aug', 'Sep',    # R, S, T
        'Oct', 'Nov', 'Dec',    # U, V, W
    ]
    
    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=3, column=col_num)
        cell.value = header
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_alignment
        cell.border = thin_border
    
    ws.row_dimensions[3].height = 35
    
    # ====================
    # DATA ROWS
    # ====================
    row_num = 4
    current_perspective = None
    current_objective = None
    
    for project in projects:
        # Skip projects without strategic initiative
        if not project.strategic_initiative:
            continue
            
        perspective = project.strategic_initiative.strategic_objective.perspective
        objective = project.strategic_initiative.strategic_objective
        initiative = project.strategic_initiative
        
        # Add PERSPECTIVE row if changed
        if current_perspective != perspective.name:
            ws.merge_cells(f'A{row_num}:W{row_num}')
            persp_cell = ws.cell(row=row_num, column=1)
            persp_cell.value = perspective.name.upper()
            persp_cell.fill = perspective_fill
            persp_cell.font = perspective_font
            persp_cell.alignment = perspective_alignment
            persp_cell.border = thin_border
            ws.row_dimensions[row_num].height = 25
            row_num += 1
            current_perspective = perspective.name
        
        # Add OBJECTIVE row if changed
        if current_objective != objective.strategic_objective_name:
            ws.merge_cells(f'B{row_num}:W{row_num}')
            obj_cell = ws.cell(row=row_num, column=2)
            obj_cell.value = objective.strategic_objective_name
            obj_cell.fill = objective_fill
            obj_cell.font = objective_font
            obj_cell.alignment = objective_alignment
            obj_cell.border = thin_border
            ws.row_dimensions[row_num].height = 20
            row_num += 1
            current_objective = objective.strategic_objective_name
        
        # ====================
        # PROJECT DATA ROW
        # ====================
        
        # Column A: Perspective (empty - already shown in header row)
        ws.cell(row=row_num, column=1).value = ""
        
        # Column B: Strategic Objective (empty - already shown in header row)
        ws.cell(row=row_num, column=2).value = ""
        
        # Column C: Strategic Initiative
        ws.cell(row=row_num, column=3).value = initiative.strategic_initiative_name
        
        # Column D: Responsible Person
        ws.cell(row=row_num, column=4).value = project.get_developers_display()
        
        # Column E: Start Date
        ws.cell(row=row_num, column=5).value = project.start_date.strftime('%b-%y') if project.start_date else ""
        
        # Column F: End Date
        ws.cell(row=row_num, column=6).value = project.end_date.strftime('%b-%y') if project.end_date else ""
        
        # Column G: Project
        ws.cell(row=row_num, column=7).value = project.project_name
        
        # Column H: Lead Dev/BA
        developers = project.get_developers_display()
        analysts = project.get_system_analysts_display()
        lead_text = f"Dev: {developers}\nBA: {analysts}"
        ws.cell(row=row_num, column=8).value = lead_text
        
        # Column I: Status
        status_cell = ws.cell(row=row_num, column=9)
        status_cell.value = project.get_status_display()
        # Color the status cell
        if project.status in status_colors:
            status_cell.fill = status_colors[project.status]
            if project.status in ['completed', 'in_progress']:
                status_cell.font = Font(bold=True, color="FFFFFF")
            else:
                status_cell.font = Font(bold=True, color="000000")
        
        # Column J: Priority Rate
        priority_cell = ws.cell(row=row_num, column=10)
        priority_cell.value = project.get_priority_rate_display() if project.priority_rate else "Medium"
        # Color the priority cell
        if project.priority_rate and project.priority_rate in priority_colors:
            priority_cell.fill = priority_colors[project.priority_rate]
            priority_cell.font = Font(bold=True, color="FFFFFF")
        
        # Column K: Beneficiary Division
        ws.cell(row=row_num, column=11).value = project.beneficiary_division_section.name if project.beneficiary_division_section else ""
        
        # ====================
        # MONTHLY COLUMNS (L-W) - Columns 12-23
        # ====================
        for month in range(1, 13):
            month_col = 11 + month
            cell = ws.cell(row=row_num, column=month_col)

            if not has_year_filter:
                # All Years selected → leave months empty
                continue

            # Safe: year is guaranteed to exist and be int here
            month_start = date(year, month, 1)
            last_day = monthrange(year, month)[1]
            month_end = date(year, month, last_day)

            if project.start_date and project.end_date:
                if project.start_date <= month_end and project.end_date >= month_start:
                    if project.status in status_colors:
                        cell.fill = status_colors[project.status]

                    cell.value = ""
                    cell.alignment = Alignment(horizontal='center', vertical='center')
                    cell.border = thin_border
                        

        # Apply styling to all cells in this row
        for col in range(1, 24):  # Columns A-W
            cell = ws.cell(row=row_num, column=col)
            cell.border = thin_border
            cell.alignment = data_alignment
            cell.font = data_font
        
        ws.row_dimensions[row_num].height = 40
        row_num += 1
    
    # ====================
    # ADJUST COLUMN WIDTHS
    # ====================
    column_widths = {
        1: 10,  # A: Perspective (empty in data rows)
        2: 15,  # B: Objective (empty in data rows)
        3: 35,  # C: Strategic Initiative
        4: 20,  # D: Responsible Person
        5: 12,  # E: Start Date
        6: 12,  # F: End Date
        7: 40,  # G: Project
        8: 25,  # H: Lead Dev/BA
        9: 15,  # I: Status
        10: 15, # J: Priority
        11: 25, # K: Beneficiary
        12: 8, 13: 8, 14: 8,  # L-N: Jan-Mar
        15: 8, 16: 8, 17: 8,  # O-Q: Apr-Jun
        18: 8, 19: 8, 20: 8,  # R-T: Jul-Sep
        21: 8, 22: 8, 23: 8,   # U-W: Oct-Dec
    }
    
    for col_num, width in column_widths.items():
        ws.column_dimensions[get_column_letter(col_num)].width = width
    
    # ====================
    # CREATE HTTP RESPONSE
    # ====================
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    
    response = HttpResponse(
        output.read(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    filename = f'Activity_Plan_{year_label}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    
    return response

@login_required
def export_projects_dataframe(request):
    """
    Export using pandas for quick CSV export
    """
    projects = Project.objects.select_related(
        'strategic_initiative__strategic_objective__perspective',
        'beneficiary_division_section'
    ).all()
    
    # Create DataFrame
    data = []
    for project in projects:
        data.append({
            'Project Name': project.project_name,
            'Perspective': project.strategic_initiative.strategic_objective.perspective.name if project.strategic_initiative else '',
            'Objective': project.strategic_initiative.strategic_objective.strategic_objective_name if project.strategic_initiative else '',
            'Initiative': project.strategic_initiative.strategic_initiative_name if project.strategic_initiative else '',
            'Start Date': project.start_date,
            'End Date': project.end_date,
            'Status': project.get_status_display(),
            'Priority': project.priority_rate if hasattr(project, 'priority_rate') else '',
            'Beneficiary': project.beneficiary_division_section.name if project.beneficiary_division_section else '',
        })
    
    df = pd.DataFrame(data)
    
    # Create response
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="projects_{datetime.now().strftime("%Y%m%d")}.csv"'
    df.to_csv(response, index=False)
    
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