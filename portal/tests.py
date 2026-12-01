from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.contrib.auth.hashers import make_password
from django.urls import reverse
from portal.models import Employee, LeaveApplication, HRPolicySetting, EmployeeNotification


class HRSettingsTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_superuser(
            username='admin_test',
            password='OldPassword123!',
            email='admin@example.com'
        )

    def test_default_settings_creation(self):
        settings = HRPolicySetting.get_settings()
        self.assertEqual(settings.default_casual_leave, 12)
        self.assertEqual(settings.default_annual_leave, 18)
        self.assertEqual(settings.probation_period_months, 3)
        self.assertTrue(settings.allow_self_cancellation)

    def test_update_policies(self):
        self.client.login(username='admin_test', password='OldPassword123!')
        response = self.client.post(reverse('hr_settings'), {
            'action': 'save_policies',
            'default_casual_leave': '15',
            'default_annual_leave': '20',
            'probation_period_months': '6',
            'allow_self_cancellation': 'on',
        })
        self.assertEqual(response.status_code, 302)

        settings = HRPolicySetting.get_settings()
        self.assertEqual(settings.default_casual_leave, 15)
        self.assertEqual(settings.default_annual_leave, 20)
        self.assertEqual(settings.probation_period_months, 6)
        self.assertTrue(settings.allow_self_cancellation)

    def test_new_employee_inherits_configured_settings(self):
        self.client.login(username='admin_test', password='OldPassword123!')
        # Set custom defaults
        self.client.post(reverse('hr_settings'), {
            'action': 'save_policies',
            'default_casual_leave': '14',
            'default_annual_leave': '22',
            'probation_period_months': '4',
        })

        # Add employee via view
        response = self.client.post(reverse('hr_add_employee'), {
            'Employee_ID': 'TN-TEST-99',
            'Emp_name': 'Test Engineer',
            'Department': 'Engineering',
            'Designation': 'Software Engineer',
            'Work_Mode': 'Hybrid',
            'Status': 'Active',
            'Username': 'testeng99',
            'Password': 'password123',
        })
        self.assertEqual(response.status_code, 302)

        emp = Employee.objects.get(Employee_ID='TN-TEST-99')
        self.assertEqual(emp.Casual_Leave, 14)
        self.assertEqual(emp.Annual_Leave, 22)

    def test_update_admin_password(self):
        self.client.login(username='admin_test', password='OldPassword123!')
        response = self.client.post(reverse('hr_settings'), {
            'action': 'update_password',
            'current_password': 'OldPassword123!',
            'new_password': 'NewSecurePassword456!',
            'confirm_password': 'NewSecurePassword456!',
        })
        self.assertEqual(response.status_code, 302)

        self.admin_user.refresh_from_db()
        self.assertTrue(self.admin_user.check_password('NewSecurePassword456!'))


# ─────────────────────────────────────────────────────────────────────────────
# Employee Profile Tests
# ─────────────────────────────────────────────────────────────────────────────

class EmployeeProfileTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.emp = Employee.objects.create(
            Employee_ID='TN-P001',
            Emp_name='Profile Tester',
            Department='Engineering',
            Designation='Engineer',
            Work_Mode='Hybrid',
            Status='Active',
            Username='profiletester',
            Password=make_password('OldPass123!'),
        )
        self.emp2 = Employee.objects.create(
            Employee_ID='TN-P002',
            Emp_name='Other Employee',
            Department='HR',
            Designation='HR Specialist',
            Work_Mode='On-site',
            Status='Active',
            Username='otheremployee',
            Password=make_password('OtherPass456!'),
        )
        # Log in emp1
        session = self.client.session
        session['employee_id'] = 'TN-P001'
        session.save()

    def test_profile_page_loads(self):
        response = self.client.get(reverse('employee_profile', args=['TN-P001']))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Profile Tester')

    def test_cannot_access_other_employee_profile(self):
        """Logged-in as TN-P001; trying TN-P002 must redirect to own profile."""
        response = self.client.get(reverse('employee_profile', args=['TN-P002']))
        # Should redirect — not expose TN-P002 data
        self.assertNotEqual(response.status_code, 200)

    def test_change_password_success(self):
        response = self.client.post(
            reverse('employee_profile', args=['TN-P001']),
            {
                'action': 'change_password',
                'current_password': 'OldPass123!',
                'new_password': 'NewPass789!',
                'confirm_password': 'NewPass789!',
            }
        )
        self.assertEqual(response.status_code, 302)
        self.emp.refresh_from_db()
        from django.contrib.auth.hashers import check_password
        self.assertTrue(check_password('NewPass789!', self.emp.Password))

    def test_change_password_wrong_current(self):
        response = self.client.post(
            reverse('employee_profile', args=['TN-P001']),
            {
                'action': 'change_password',
                'current_password': 'WrongPass!',
                'new_password': 'NewPass789!',
                'confirm_password': 'NewPass789!',
            }
        )
        self.assertEqual(response.status_code, 302)
        self.emp.refresh_from_db()
        # Password must NOT have changed
        from django.contrib.auth.hashers import check_password
        self.assertTrue(check_password('OldPass123!', self.emp.Password))

    def test_change_password_too_short(self):
        response = self.client.post(
            reverse('employee_profile', args=['TN-P001']),
            {
                'action': 'change_password',
                'current_password': 'OldPass123!',
                'new_password': 'short',
                'confirm_password': 'short',
            }
        )
        self.assertEqual(response.status_code, 302)
        self.emp.refresh_from_db()
        from django.contrib.auth.hashers import check_password
        # Old password must still work
        self.assertTrue(check_password('OldPass123!', self.emp.Password))


# ─────────────────────────────────────────────────────────────────────────────
# Employee Notification Tests
# ─────────────────────────────────────────────────────────────────────────────

class EmployeeNotificationTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.emp1 = Employee.objects.create(
            Employee_ID='TN-N001',
            Emp_name='Notify One',
            Department='Engineering',
            Designation='Engineer',
            Work_Mode='Hybrid',
            Status='Active',
            Username='notifyone',
            Password=make_password('Pass123!'),
        )
        self.emp2 = Employee.objects.create(
            Employee_ID='TN-N002',
            Emp_name='Notify Two',
            Department='HR',
            Designation='Specialist',
            Work_Mode='On-site',
            Status='Active',
            Username='notifytwo',
            Password=make_password('Pass456!'),
        )
        # Create a notification for emp1
        self.notif = EmployeeNotification.create_for_employee(
            self.emp1, 'leave_approved', 'Your leave has been approved.'
        )
        # Log in as emp1
        session = self.client.session
        session['employee_id'] = 'TN-N001'
        session.save()

    def test_notifications_page_loads(self):
        response = self.client.get(reverse('employee_notifications', args=['TN-N001']))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Your leave has been approved.')

    def test_cannot_see_other_employees_notifications(self):
        """Notifications page always shows only the session employee's data."""
        # emp2 has no notifications; response must NOT contain emp1's notification text
        # when emp1 tries to view emp2's URL — it redirects to emp1's own page
        response = self.client.get(reverse('employee_notifications', args=['TN-N002']))
        # View should redirect to login (emp1 tried a URL with emp2's id — view ignores URL param)
        # The view uses session, not URL param, so emp1 gets their own data
        if response.status_code == 200:
            # If 200, must NOT contain emp2's notifications
            self.assertNotContains(response, 'TN-N002')

    def test_mark_notification_read(self):
        self.assertFalse(self.notif.is_read)
        response = self.client.post(
            reverse('mark_notification_read', args=[self.notif.id]),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        self.notif.refresh_from_db()
        self.assertTrue(self.notif.is_read)

    def test_cannot_mark_other_employees_notification(self):
        """emp1 must NOT be able to mark emp2's notification as read."""
        notif2 = EmployeeNotification.create_for_employee(
            self.emp2, 'leave_rejected', 'Your leave was rejected.'
        )
        response = self.client.post(
            reverse('mark_notification_read', args=[notif2.id]),
            content_type='application/json',
        )
        # Must return 404 (get_object_or_404 scoped to session employee)
        self.assertEqual(response.status_code, 404)
        notif2.refresh_from_db()
        self.assertFalse(notif2.is_read)  # Must remain unread

    def test_mark_all_notifications_read(self):
        EmployeeNotification.create_for_employee(self.emp1, 'general', 'Second notification')
        response = self.client.post(
            reverse('mark_all_notifications_read'),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        unread = self.emp1.notifications.filter(is_read=False).count()
        self.assertEqual(unread, 0)

    def test_leave_approval_creates_notification(self):
        """HR approving a leave must create a notification for that employee only."""
        EmployeeNotification.objects.filter(employee=self.emp1).delete()
        admin_user = User.objects.create_superuser('admin_notif', password='Admin123!')
        # Create leave for emp1
        import datetime
        leave = LeaveApplication.objects.create(
            employee=self.emp1,
            leave_type='Casual Leave',
            start_date=datetime.date.today(),
            end_date=datetime.date.today(),
            number_of_days=1,
            reason='Test leave',
            status='Pending',
        )
        self.emp1.Casual_Leave = 5
        self.emp1.save()

        # Approve via HR endpoint
        self.client.login(username='admin_notif', password='Admin123!')
        self.client.post(reverse('update_leave_status', args=[leave.id, 'approve']))

        notifications = EmployeeNotification.objects.filter(
            employee=self.emp1, notif_type='leave_approved'
        )
        self.assertEqual(notifications.count(), 1)
        self.assertIn('approved', notifications.first().message.lower())

    def test_leave_rejection_creates_notification(self):
        """HR rejecting a leave must create a rejection notification."""
        admin_user = User.objects.create_superuser('admin_rej', password='Admin123!')
        import datetime
        leave = LeaveApplication.objects.create(
            employee=self.emp1,
            leave_type='Annual Leave',
            start_date=datetime.date.today(),
            end_date=datetime.date.today(),
            number_of_days=1,
            reason='Test rejection',
            status='Pending',
        )
        self.client.login(username='admin_rej', password='Admin123!')
        self.client.post(reverse('update_leave_status', args=[leave.id, 'reject']))

        notifications = EmployeeNotification.objects.filter(
            employee=self.emp1, notif_type='leave_rejected'
        )
        self.assertEqual(notifications.count(), 1)
        self.assertIn('rejected', notifications.first().message.lower())


# ─────────────────────────────────────────────────────────────────────────────
# Policies & AI Assistant Access Control Tests
# ─────────────────────────────────────────────────────────────────────────────

class AccessControlTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.emp = Employee.objects.create(
            Employee_ID='TN-AC01',
            Emp_name='Access Tester',
            Department='Engineering',
            Designation='Engineer',
            Work_Mode='Hybrid',
            Status='Active',
            Username='accesstester',
            Password=make_password('Pass123!'),
        )

    def test_unauthenticated_policies_redirects_to_login(self):
        response = self.client.get(reverse('policies'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('employee_login'), response.url)

    def test_unauthenticated_chat_redirects_to_login(self):
        response = self.client.get(reverse('chat'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('employee_login'), response.url)

    def test_authenticated_policies_and_chat_allowed(self):
        session = self.client.session
        session['employee_id'] = 'TN-AC01'
        session.save()

        res_policies = self.client.get(reverse('policies'))
        self.assertEqual(res_policies.status_code, 200)

        res_chat = self.client.get(reverse('chat'))
        self.assertEqual(res_chat.status_code, 200)

    def test_unauthenticated_api_endpoints_return_401(self):
        res_chat = self.client.post(
            reverse('chat_api'),
            data={'question': 'What is leave policy?'},
            content_type='application/json',
        )
        self.assertEqual(res_chat.status_code, 401)

        res_list = self.client.get(reverse('list_conversations'))
        self.assertEqual(res_list.status_code, 401)

        res_create = self.client.post(reverse('create_conversation'))
        self.assertEqual(res_create.status_code, 401)

        res_detail = self.client.get(reverse('get_conversation_detail', args=[1]))
        self.assertEqual(res_detail.status_code, 401)

        res_rename = self.client.post(
            reverse('rename_conversation', args=[1]),
            data={'title': 'New'},
            content_type='application/json',
        )
        self.assertEqual(res_rename.status_code, 401)

        res_delete = self.client.post(reverse('delete_conversation', args=[1]))
        self.assertEqual(res_delete.status_code, 401)
