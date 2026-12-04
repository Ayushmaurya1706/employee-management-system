from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from .models import Employee, LeaveApplication, HRPolicySetting, EmployeeNotification
from .forms import LeaveApplicationForm, EmployeeForm
from django.contrib.auth import authenticate, login
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.contrib import messages
from django.db.models import Q
from django.core.cache import cache
from django.http import HttpResponseForbidden
from django.db import connection

def home_view(request):
    """Company Landing Page"""
    return render(request, 'home.html')

def policies_view(request):
    """Company Policies Center — authenticated employees only"""
    employee = _get_session_employee(request)
    if not employee:
        return redirect('employee_login')
    return render(request, 'policies.html', {'employee': employee})

def chat_view(request):
    """AI Assistant Chatbot Page with Conversation History — authenticated employees only"""
    employee = _get_session_employee(request)
    if not employee:
        return redirect('employee_login')

    conversations = employee.conversations.all()
    conv_id = request.GET.get('c')
    if conv_id:
        try:
            current_conv = employee.conversations.get(id=conv_id)
        except Exception:
            current_conv = conversations.first()
    else:
        current_conv = conversations.first()

    messages_list = []
    if current_conv:
        messages_list = current_conv.messages.all().order_by('timestamp')

    return render(
        request,
        'chatbot.html',
        {
            'employee': employee,
            'conversations': conversations,
            'current_conv': current_conv,
            'messages_list': messages_list,
        }
    )

def employee_logout(request):
    """Log out employee from session"""
    request.session.flush()
    return redirect('employee_login')

def portal_view(request, employee_id=None):
    session_emp_id = request.session.get('employee_id')

    # 1. Check if user is authenticated via session
    if not session_emp_id:
        return redirect('employee_login')

    try:
        current_emp = Employee.objects.get(Employee_ID=session_emp_id)
        if current_emp.Status.lower() in ['inactive', 'deactivated']:
            request.session.flush()
            return redirect('employee_login')
    except Employee.DoesNotExist:
        request.session.flush()
        return redirect('employee_login')

    # 2. If employee_id is omitted or different from authenticated user's ID,
    # prevent manual URL tampering and always direct to the authenticated employee's dashboard
    if not employee_id or employee_id != current_emp.Employee_ID:
        return redirect('portal', employee_id=current_emp.Employee_ID)

    employee = current_emp
    leave_applications = LeaveApplication.objects.filter(employee=employee).order_by('-applied_date')
    unread_notif_count = employee.notifications.filter(is_read=False).count()

    return render(
        request,
        "portal.html",
        {
            "employee": employee,
            "leave_applications": leave_applications,
            "unread_notif_count": unread_notif_count,
        }
    )

def employee_login(request):
    # If already logged in, redirect straight to their dashboard
    session_emp_id = request.session.get('employee_id')
    if session_emp_id:
        try:
            current_emp = Employee.objects.get(Employee_ID=session_emp_id)
            if current_emp.Status.lower() not in ['inactive', 'deactivated']:
                return redirect('portal', employee_id=current_emp.Employee_ID)
        except Employee.DoesNotExist:
            request.session.flush()

    if request.method == "POST":
        ip = request.META.get('REMOTE_ADDR', '127.0.0.1')
        cache_key = f"login_attempts_{ip}"
        attempts = cache.get(cache_key, 0)
        if attempts >= 5:
            return render(
                request,
                "employee_login.html",
                {"error": "Too many failed login attempts. Please wait 5 minutes before trying again."}
            )

        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        print("ENTERED USERNAME:", repr(username))
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database(), current_schema()")
            print("DJANGO DATABASE:", cursor.fetchone())

        print("EMPLOYEE TABLE:", Employee._meta.db_table)
        print("TOTAL EMPLOYEES:", Employee.objects.count())

        emp = Employee.objects.filter(Username=username).first()

        print("EMPLOYEE FOUND:", bool(emp))

        if emp:
            print("DATABASE USERNAME:", repr(emp.Username))

        try:
            employee = Employee.objects.get(Username=username)

            # Check password via check_password (supports hashed and legacy plaintext migration)
            is_valid = False
            if check_password(password, employee.Password):
                is_valid = True
            elif employee.Password == password:
                # Upgrade legacy plain-text password to PBKDF2 hash on successful login
                employee.Password = make_password(password)
                employee.save()
                is_valid = True
            print("PASSWORD MATCH:", is_valid)
            print("EMPLOYEE STATUS:", employee.Status)
            print("EMPLOYEE ID:", employee.Employee_ID)
            if not is_valid:
                cache.set(cache_key, attempts + 1, 300)
                return render(
                    request,
                    "employee_login.html",
                    {"error": "Invalid username or password"}
                )

            # Prevent deactivated / inactive employees from logging in
            if employee.Status.lower() in ["inactive", "deactivated"]:
                return render(
                    request,
                    "employee_login.html",
                    {"error": "Your employee account has been deactivated. Please contact HR."}
                )

            # Reset failed login count on success
            cache.delete(cache_key)
            request.session.cycle_key()
            request.session['employee_id'] = employee.Employee_ID
            return redirect('portal', employee_id=employee.Employee_ID)

        except Employee.DoesNotExist:
            cache.set(cache_key, attempts + 1, 300)
            return render(
                request,
                "employee_login.html",
                {"error": "Invalid username or password"}
            )

    return render(request, "employee_login.html")

def apply_leave(request, employee_id):
    session_emp_id = request.session.get('employee_id')
    if not session_emp_id:
        return redirect('employee_login')

    # Ensure employee cannot apply leave for someone else
    if employee_id != session_emp_id:
        return redirect('apply_leave', employee_id=session_emp_id)

    try:
        employee = Employee.objects.get(Employee_ID=session_emp_id)
    except Employee.DoesNotExist:
        request.session.flush()
        return redirect('employee_login')

    if request.method == "POST":
        form = LeaveApplicationForm(request.POST)

        if form.is_valid():
            leave = form.save(commit=False)
            leave.employee = employee
            leave.number_of_days = (
                leave.end_date - leave.start_date
            ).days + 1
            leave.save()
            return redirect('portal', employee_id=employee.Employee_ID)

    else:
        form = LeaveApplicationForm()

    return render(
        request,
        "apply_leave.html",
        {
            "form": form,
            "employee": employee
        }
    )

def cancel_leave(request, employee_id, leave_id):
    session_emp_id = request.session.get('employee_id')
    if not session_emp_id:
        return redirect('employee_login')

    # Security check: only allow cancelling own leaves
    if employee_id != session_emp_id:
        return redirect('portal', employee_id=session_emp_id)

    policy_settings = HRPolicySetting.get_settings()
    if not policy_settings.allow_self_cancellation:
        messages.error(request, "Self-cancellation of leave is currently disabled by HR policy.")
        return redirect('portal', employee_id=session_emp_id)

    if request.method == "POST":
        try:
            leave = LeaveApplication.objects.get(id=leave_id, employee__Employee_ID=session_emp_id)
            if leave.status == "Pending":
                leave.status = "Cancelled"
                leave.save()
                messages.success(request, "Leave request successfully cancelled.")
                # Notify employee (self-action confirmation notification)
                try:
                    employee_obj = Employee.objects.get(Employee_ID=session_emp_id)
                    EmployeeNotification.create_for_employee(
                        employee=employee_obj,
                        notif_type='leave_cancelled',
                        message=(
                            f"Your {leave.leave_type} request "
                            f"({leave.start_date.strftime('%d %b')} – {leave.end_date.strftime('%d %b %Y')}) "
                            f"has been cancelled."
                        ),
                    )
                except Employee.DoesNotExist:
                    pass
        except LeaveApplication.DoesNotExist:
            pass

    return redirect('portal', employee_id=session_emp_id)


def hr_login(request):
    if request.method == "POST":
        ip = request.META.get('REMOTE_ADDR', '127.0.0.1')
        cache_key = f"hr_login_attempts_{ip}"
        attempts = cache.get(cache_key, 0)
        if attempts >= 5:
            return render(
                request,
                "hr_login.html",
                {"error": "Too many failed admin login attempts. Please wait 10 minutes."}
            )

        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is not None and user.is_superuser:
            cache.delete(cache_key)
            login(request, user)
            return redirect('hr_dashboard')

        cache.set(cache_key, attempts + 1, 600)
        return render(
            request,
            "hr_login.html",
            {"error": "Invalid HR username or password"}
        )

    return render(request, "hr_login.html")

COMPANY_HOLIDAYS = [
    {"date": "2026-01-01", "name": "New Year's Day", "day": "Thursday", "type": "Public Holiday"},
    {"date": "2026-01-26", "name": "Republic Day", "day": "Monday", "type": "National Holiday"},
    {"date": "2026-03-04", "name": "Holi Festival", "day": "Wednesday", "type": "Public Holiday"},
    {"date": "2026-05-01", "name": "International Workers' Day", "day": "Friday", "type": "Public Holiday"},
    {"date": "2026-08-15", "name": "Independence Day", "day": "Saturday", "type": "National Holiday"},
    {"date": "2026-10-02", "name": "Gandhi Jayanti", "day": "Friday", "type": "National Holiday"},
    {"date": "2026-10-20", "name": "Dussehra", "day": "Tuesday", "type": "Public Holiday"},
    {"date": "2026-11-08", "name": "Diwali Festival of Lights", "day": "Sunday", "type": "Public Holiday"},
    {"date": "2026-11-09", "name": "Govardhan Puja", "day": "Monday", "type": "Public Holiday"},
    {"date": "2026-12-25", "name": "Christmas Day", "day": "Friday", "type": "Public Holiday"},
]

@login_required
def hr_dashboard(request):
    total_employees = Employee.objects.count()
    pending_leaves = LeaveApplication.objects.filter(status="Pending").count()
    approved_leaves = LeaveApplication.objects.filter(status="Approved").count()
    rejected_leaves = LeaveApplication.objects.filter(status="Rejected").count()
    cancelled_leaves = LeaveApplication.objects.filter(status="Cancelled").count()
    total_leave_requests = LeaveApplication.objects.count()

    # Search & Filter employees in Employee Overview section
    emp_search = request.GET.get("emp_search", "").strip()
    dept_filter = request.GET.get("dept", "").strip()

    employees_qs = Employee.objects.all()
    if emp_search:
        employees_qs = employees_qs.filter(
            Q(Emp_name__icontains=emp_search) |
            Q(Employee_ID__icontains=emp_search) |
            Q(Designation__icontains=emp_search)
        )
    if dept_filter:
        employees_qs = employees_qs.filter(Department__iexact=dept_filter)

    departments = Employee.objects.values_list("Department", flat=True).distinct().order_by("Department")

    # Pending Leave Requests
    pending_requests = LeaveApplication.objects.filter(status="Pending").order_by("-applied_date")

    # Stats percentages
    total_valid = total_leave_requests if total_leave_requests > 0 else 1
    pending_pct = round((pending_leaves / total_valid) * 100, 1)
    approved_pct = round((approved_leaves / total_valid) * 100, 1)
    rejected_pct = round((rejected_leaves / total_valid) * 100, 1)

    return render(
        request,
        "hr_dashboard.html",
        {
            "total_employees": total_employees,
            "pending_leaves": pending_leaves,
            "approved_leaves": approved_leaves,
            "rejected_leaves": rejected_leaves,
            "cancelled_leaves": cancelled_leaves,
            "total_leave_requests": total_leave_requests,
            "pending_pct": pending_pct,
            "approved_pct": approved_pct,
            "rejected_pct": rejected_pct,
            "pending_requests": pending_requests,
            "employees": employees_qs[:10],
            "departments": departments,
            "emp_search": emp_search,
            "dept_filter": dept_filter,
            "holidays": COMPANY_HOLIDAYS,
            "active_page": "dashboard",
        }
    )

@login_required
def hr_employees(request):
    search_query = request.GET.get("search", "").strip()
    dept_filter = request.GET.get("dept", "").strip()

    employees = Employee.objects.all()
    if search_query:
        employees = employees.filter(
            Q(Emp_name__icontains=search_query) |
            Q(Employee_ID__icontains=search_query) |
            Q(Designation__icontains=search_query)
        )
    if dept_filter:
        employees = employees.filter(Department__iexact=dept_filter)

    departments = Employee.objects.values_list("Department", flat=True).distinct().order_by("Department")

    return render(
        request,
        "hr_employees.html",
        {
            "employees": employees,
            "departments": departments,
            "search_query": search_query,
            "dept_filter": dept_filter,
            "total_count": employees.count(),
            "active_page": "employees",
        }
    )

@login_required
def hr_add_employee(request):
    settings_obj = HRPolicySetting.get_settings()
    if request.method == "POST":
        form = EmployeeForm(request.POST)
        if form.is_valid():
            employee = form.save(commit=False)
            employee.Casual_Leave = settings_obj.default_casual_leave
            employee.Annual_Leave = settings_obj.default_annual_leave
            employee.save()
            messages.success(
                request,
                f"Employee {employee.Emp_name} ({employee.Employee_ID}) has been successfully created and added to the database."
            )
            return redirect('hr_employees')
        else:
            messages.error(
                request,
                "Please correct the errors indicated below to add the employee."
            )
    else:
        form = EmployeeForm()

    return render(
        request,
        "hr_add_employee.html",
        {
            "form": form,
            "active_page": "employees",
        }
    )

@login_required
def hr_employee_detail(request, employee_id):
    employee = get_object_or_404(Employee, Employee_ID=employee_id)
    leaves = LeaveApplication.objects.filter(employee=employee).order_by("-applied_date")

    return render(
        request,
        "hr_employee_detail.html",
        {
            "employee": employee,
            "leaves": leaves,
            "total_leaves": leaves.count(),
            "pending_leaves": leaves.filter(status="Pending").count(),
            "approved_leaves": leaves.filter(status="Approved").count(),
            "active_page": "employees",
        }
    )

@login_required
def hr_edit_employee(request, employee_id):
    employee = get_object_or_404(Employee, Employee_ID=employee_id)
    if request.method == "POST":
        form = EmployeeForm(request.POST, instance=employee)
        if form.is_valid():
            updated_emp = form.save()
            messages.success(request, f"Employee profile for {updated_emp.Emp_name} ({updated_emp.Employee_ID}) updated successfully.")
            return redirect('hr_employee_detail', employee_id=updated_emp.Employee_ID)
        else:
            messages.error(request, "Please correct the errors indicated below.")
    else:
        form = EmployeeForm(instance=employee)

    return render(
        request,
        "hr_edit_employee.html",
        {
            "form": form,
            "employee": employee,
            "active_page": "employees",
        }
    )

@login_required
def hr_toggle_employee_status(request, employee_id):
    employee = get_object_or_404(Employee, Employee_ID=employee_id)
    if request.method == "POST":
        if employee.Status.lower() == "inactive":
            employee.Status = "Active"
            action_name = "reactivated"
        else:
            employee.Status = "Inactive"
            action_name = "deactivated"
        employee.save()
        messages.success(request, f"Employee {employee.Emp_name} ({employee.Employee_ID}) has been successfully {action_name}.")
    return redirect('hr_employee_detail', employee_id=employee_id)

@login_required
def hr_delete_employee(request, employee_id):
    employee = get_object_or_404(Employee, Employee_ID=employee_id)
    if request.method == "POST":
        emp_name = employee.Emp_name
        emp_id = employee.Employee_ID
        employee.delete()
        messages.success(request, f"Employee {emp_name} ({emp_id}) has been removed from the system.")
        return redirect('hr_employees')

    return redirect('hr_employee_detail', employee_id=employee_id)

@login_required
def hr_leaves(request):
    status_filter = request.GET.get("status", "").strip()
    leaves = LeaveApplication.objects.all().order_by("-applied_date")
    if status_filter:
        leaves = leaves.filter(status=status_filter)

    return render(
        request,
        "hr_leaves.html",
        {
            "leaves": leaves,
            "status_filter": status_filter,
            "pending_count": LeaveApplication.objects.filter(status="Pending").count(),
            "approved_count": LeaveApplication.objects.filter(status="Approved").count(),
            "rejected_count": LeaveApplication.objects.filter(status="Rejected").count(),
            "active_page": "leaves",
        }
    )

@login_required
def hr_holidays(request):
    return render(
        request,
        "hr_holidays.html",
        {
            "holidays": COMPANY_HOLIDAYS,
            "active_page": "holidays",
        }
    )

@login_required
def hr_reports(request):
    total_employees = Employee.objects.count()
    total_leaves = LeaveApplication.objects.count()
    approved = LeaveApplication.objects.filter(status="Approved").count()
    pending = LeaveApplication.objects.filter(status="Pending").count()
    rejected = LeaveApplication.objects.filter(status="Rejected").count()
    cancelled = LeaveApplication.objects.filter(status="Cancelled").count()

    dept_counts = {}
    for emp in Employee.objects.all():
        dept_counts[emp.Department] = dept_counts.get(emp.Department, 0) + 1

    return render(
        request,
        "hr_reports.html",
        {
            "total_employees": total_employees,
            "total_leaves": total_leaves,
            "approved": approved,
            "pending": pending,
            "rejected": rejected,
            "cancelled": cancelled,
            "dept_counts": dept_counts,
            "active_page": "reports",
        }
    )

@login_required
def hr_settings(request):
    settings_obj = HRPolicySetting.get_settings()

    if request.method == "POST":
        action = request.POST.get("action", "save_policies")

        if action == "save_policies":
            try:
                casual = int(request.POST.get("default_casual_leave", 12))
                annual = int(request.POST.get("default_annual_leave", 18))
                probation = int(request.POST.get("probation_period_months", 3))

                if casual < 0 or annual < 0 or probation < 0:
                    raise ValueError("Values must be non-negative.")

                settings_obj.default_casual_leave = casual
                settings_obj.default_annual_leave = annual
                settings_obj.probation_period_months = probation
                settings_obj.allow_self_cancellation = request.POST.get("allow_self_cancellation") == "on"
                settings_obj.save()

                messages.success(request, "Leave policies and quota preferences updated successfully.")
            except ValueError as e:
                messages.error(request, f"Invalid value provided: {e}")

        elif action == "save_notifications":
            settings_obj.notify_leave_submission = request.POST.get("notify_leave_submission") == "on"
            settings_obj.notify_leave_cancellation = request.POST.get("notify_leave_cancellation") == "on"
            settings_obj.save()
            messages.success(request, "Notification preferences updated successfully.")

        elif action == "update_password":
            current_password = request.POST.get("current_password")
            new_password = request.POST.get("new_password")
            confirm_password = request.POST.get("confirm_password")

            if not request.user.check_password(current_password):
                messages.error(request, "Current password does not match.")
            elif not new_password or len(new_password) < 6:
                messages.error(request, "New password must be at least 6 characters long.")
            elif new_password != confirm_password:
                messages.error(request, "New password and confirmation do not match.")
            else:
                request.user.set_password(new_password)
                request.user.save()
                # Keep user logged in after password change
                login(request, request.user)
                messages.success(request, "Admin password changed successfully.")

        return redirect("hr_settings")

    return render(
        request,
        "hr_settings.html",
        {
            "settings": settings_obj,
            "active_page": "settings",
        }
    )

@login_required
def update_leave_status(request, leave_id, action):

    if request.method != "POST":
        return redirect("hr_dashboard")

    leave = LeaveApplication.objects.get(id=leave_id)

    if leave.status != "Pending":
        return redirect("hr_dashboard")

    employee = leave.employee

    if action == "approve":

        if leave.leave_type == "Casual Leave":

            if employee.Casual_Leave >= leave.number_of_days:
                employee.Casual_Leave -= leave.number_of_days
            else:
                return redirect("hr_dashboard")

        elif leave.leave_type in ("Annual Leave", "Sick Leave"):

            if employee.Annual_Leave >= leave.number_of_days:
                employee.Annual_Leave -= leave.number_of_days
            else:
                return redirect("hr_dashboard")

        employee.save()

        leave.status = "Approved"
        leave.save()

        # Notify employee about approval — strictly scoped to leave.employee
        EmployeeNotification.create_for_employee(
            employee=employee,
            notif_type='leave_approved',
            message=(
                f"Your {leave.leave_type} request "
                f"({leave.start_date.strftime('%d %b')} – {leave.end_date.strftime('%d %b %Y')}, "
                f"{leave.number_of_days} day{'s' if leave.number_of_days != 1 else ''}) "
                f"has been approved."
            ),
        )

    elif action == "reject":

        leave.status = "Rejected"
        leave.save()

        # Notify employee about rejection — strictly scoped to leave.employee
        EmployeeNotification.create_for_employee(
            employee=employee,
            notif_type='leave_rejected',
            message=(
                f"Your {leave.leave_type} request "
                f"({leave.start_date.strftime('%d %b')} – {leave.end_date.strftime('%d %b %Y')}, "
                f"{leave.number_of_days} day{'s' if leave.number_of_days != 1 else ''}) "
                f"has been rejected. Please contact HR for more details."
            ),
        )

    return redirect("hr_dashboard")


# ═══════════════════════════════════════════════════════════════════════════════
# EMPLOYEE PROFILE / ACCOUNT SETTINGS
# ═══════════════════════════════════════════════════════════════════════════════

def _get_session_employee(request):
    """Return the authenticated Employee from session, or None."""
    emp_id = request.session.get('employee_id')
    if not emp_id:
        return None
    try:
        emp = Employee.objects.get(Employee_ID=emp_id)
        if emp.Status.lower() in ['inactive', 'deactivated']:
            return None
        return emp
    except Employee.DoesNotExist:
        return None


def employee_profile(request, employee_id):
    """
    GET  /portal/<emp_id>/profile/   – view own profile
    POST /portal/<emp_id>/profile/   – change password only
    Employees can ONLY access their own profile; no HR-controlled fields editable.
    """
    employee = _get_session_employee(request)
    if not employee:
        return redirect('employee_login')

    # Prevent URL-tampering: redirect to own profile if someone tries another employee's URL
    if employee_id != employee.Employee_ID:
        return redirect('employee_profile', employee_id=employee.Employee_ID)

    if request.method == 'POST':
        action = request.POST.get('action', '')

        if action == 'change_password':
            current_password  = request.POST.get('current_password', '')
            new_password      = request.POST.get('new_password', '')
            confirm_password  = request.POST.get('confirm_password', '')

            # Verify current password
            if not check_password(current_password, employee.Password):
                messages.error(request, 'Current password is incorrect.')
            elif new_password != confirm_password:
                messages.error(request, 'New password and confirmation do not match.')
            elif check_password(new_password, employee.Password):
                messages.error(request, 'New password must be different from the current password.')
            else:
                try:
                    validate_password(new_password)
                except ValidationError as e:
                    for err in e.messages:
                        messages.error(request, err)
                else:
                    employee.Password = make_password(new_password)
                    employee.save(update_fields=['Password'])
                    request.session.cycle_key()   # session fixation protection after credential change
                    messages.success(request, 'Password changed successfully.')

        return redirect('employee_profile', employee_id=employee.Employee_ID)

    return render(request, 'employee_profile.html', {'employee': employee})


# ═══════════════════════════════════════════════════════════════════════════════
# EMPLOYEE NOTIFICATIONS
# ═══════════════════════════════════════════════════════════════════════════════

def employee_notifications(request, employee_id):
    """
    GET  /portal/<emp_id>/notifications/  – list all notifications for logged-in employee
    Employees can ONLY see their own notifications — URL param is validated against session.
    """
    employee = _get_session_employee(request)
    if not employee:
        return redirect('employee_login')

    # Prevent URL-tampering: redirect to own notifications if URL doesn't match session
    if employee_id != employee.Employee_ID:
        return redirect('employee_notifications', employee_id=employee.Employee_ID)

    # Fetching ONLY this employee's notifications — always employee-scoped
    notifications = employee.notifications.all().order_by('-created_at')
    unread_count  = notifications.filter(is_read=False).count()

    return render(request, 'employee_notifications.html', {
        'employee':      employee,
        'notifications': notifications,
        'unread_count':  unread_count,
    })


def mark_notification_read(request, notif_id):
    """
    POST /notifications/<notif_id>/read/
    Mark a single notification as read — only if it belongs to the session employee.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed.'}, status=405)

    employee = _get_session_employee(request)
    if not employee:
        return JsonResponse({'error': 'Unauthorized.'}, status=401)

    # get_object_or_404 scoped to employee — prevents access to other employees' notifications
    notif = get_object_or_404(EmployeeNotification, id=notif_id, employee=employee)
    notif.is_read = True
    notif.save(update_fields=['is_read'])

    unread_count = employee.notifications.filter(is_read=False).count()
    return JsonResponse({'status': 'ok', 'unread_count': unread_count})


def mark_all_notifications_read(request):
    """
    POST /notifications/read-all/
    Mark ALL unread notifications as read — scoped strictly to the session employee.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed.'}, status=405)

    employee = _get_session_employee(request)
    if not employee:
        return JsonResponse({'error': 'Unauthorized.'}, status=401)

    employee.notifications.filter(is_read=False).update(is_read=True)
    return JsonResponse({'status': 'ok', 'unread_count': 0})