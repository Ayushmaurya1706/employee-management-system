from .models import Employee, EmployeeNotification

def auth_employee(request):
    """
    Context processor to make the currently authenticated employee
    available across all templates via {{ current_employee }}.
    Also exposes {{ unread_notif_count }} for the navbar notification bell.
    """
    emp_id = request.session.get('employee_id')
    if emp_id:
        try:
            employee = Employee.objects.get(Employee_ID=emp_id)
            # Only consider active employees as authenticated
            if employee.Status.lower() not in ['inactive', 'deactivated']:
                unread = EmployeeNotification.objects.filter(
                    employee=employee, is_read=False
                ).count()
                return {
                    'current_employee': employee,
                    'unread_notif_count': unread,
                }
        except Employee.DoesNotExist:
            pass
    return {'current_employee': None, 'unread_notif_count': 0}
