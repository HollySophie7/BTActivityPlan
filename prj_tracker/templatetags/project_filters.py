from django import template
from datetime import datetime
from calendar import monthrange

register = template.Library()

@register.simple_tag(takes_context=True)
def is_active_in_month(context, project, month_num):
    """
    Check if a project is active in a specific month of the selected year.
    This version is year-aware and uses the selected_year from context.
    
    Usage in template:
    {% is_active_in_month project forloop.counter as is_active %}
    {% if is_active %}...{% endif %}
    """
    try:
        month = int(month_num)
        selected_year = context.get('selected_year', datetime.now().year)
        
        # Validate month
        if not (1 <= month <= 12):
            return False
        
        # Check if project has dates
        if not project.start_date or not project.end_date:
            return False
        
        # Create the month range for the selected year
        month_start = datetime(selected_year, month, 1).date()
        
        # Last day of the month
        if month == 12:
            month_end = datetime(selected_year, 12, 31).date()
        else:
            last_day = monthrange(selected_year, month)[1]
            month_end = datetime(selected_year, month, last_day).date()
        
        # Check if project overlaps with this specific month and year
        is_active = (project.start_date <= month_end and 
                     project.end_date >= month_start)
        
        return is_active
        
    except (ValueError, TypeError, AttributeError) as e:
        # Log the error for debugging
        print(f"Error in is_active_in_month: {e}")
        return False


@register.filter(name='is_active_in_month_filter')
def is_active_in_month_filter(project, month_year_str):
    """
    Alternative filter version that accepts "month:year" as a string.
    
    Usage in template:
    {% if project|is_active_in_month_filter:"1:2025" %}...{% endif %}
    """
    try:
        # Split the string to get month and year
        month_str, year_str = month_year_str.split(':')
        month = int(month_str)
        year = int(year_str)
        
        # Validate
        if not (1 <= month <= 12):
            return False
        
        if not project.start_date or not project.end_date:
            return False
        
        # Create month range
        month_start = datetime(year, month, 1).date()
        
        if month == 12:
            month_end = datetime(year, 12, 31).date()
        else:
            last_day = monthrange(year, month)[1]
            month_end = datetime(year, month, last_day).date()
        
        # Check overlap
        return (project.start_date <= month_end and 
                project.end_date >= month_start)
        
    except (ValueError, TypeError, AttributeError):
        return False


# DEPRECATED - Old version (not year-aware)
# Keep for backwards compatibility but don't use in new code
@register.filter(name='is_active_in_month_old')
def is_active_in_month_old(project, month_str):
    """
    OLD VERSION - Checks ALL years (not recommended)
    Use is_active_in_month (simple_tag) instead
    """
    try:
        month = int(month_str)
        if not (1 <= month <= 12):
            return False
        
        if not project.start_date or not project.end_date:
            return False
        
        project_start = project.start_date
        project_end = project.end_date
        
        # Check all years the project spans
        for year in range(project_start.year, project_end.year + 1):
            month_start = datetime(year, month, 1).date()
            
            if month == 12:
                month_end = datetime(year, 12, 31).date()
            else:
                last_day = monthrange(year, month)[1]
                month_end = datetime(year, month, last_day).date()
            
            if project_start <= month_end and project_end >= month_start:
                return True
        
        return False
    except (ValueError, TypeError, AttributeError):
        return False