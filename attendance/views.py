from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse
from django.views.decorators.http import require_POST
from django.core.files.base import ContentFile
from django.utils import timezone
from django.db.models import Value, Q
from django.db.models.functions import Concat
import base64
import csv
from datetime import datetime, timedelta, time, date
import logging
from django.utils.timezone import localtime, now
from django.contrib.auth import get_user_model
from .models import Attendance, BreakTime
from overtime.models import Overtime
from employee.models import Employee
from leave_management.models import LeaveRequest
from calendar import monthrange
from django.views.decorators.clickjacking import xframe_options_exempt

User = get_user_model()
logger = logging.getLogger(__name__)




def role_required(allowed_roles):
    def decorator(view_func):
        def _wrapped_view(request, *args, **kwargs):
            if request.user.is_authenticated and request.user.role in allowed_roles:
                return view_func(request, *args, **kwargs)
            messages.error(request, "Access denied!")
            return redirect("attendance_dashboard")
        return _wrapped_view
    return decorator

def format_hours_and_minutes(hours_float):
    total_minutes = int(hours_float * 60)
    hrs, mins = divmod(total_minutes, 60)
    if hrs and mins:
        return f"{hrs} hr {mins} min"
    elif hrs:
        return f"{hrs} hr{'s' if hrs > 1 else ''}"
    elif mins:
        return f"{mins} min"
    return "0 min"


@login_required
def mark_attendance(request):
    user = request.user
    today = timezone.localtime(timezone.now()).date()

    try:
        employee = Employee.objects.get(user=user)
    except Employee.DoesNotExist:
        messages.error(request, "Employee Profile Not Found.")
        return redirect('attendance_dashboard')

    already_marked = Attendance.objects.filter(employee=employee, date=today, company=user.company).exists()

    if request.method == 'POST':
        if already_marked:
            messages.warning(request, "⚠ You have already marked your attendance for today.")
            return redirect('mark_attendance')

        current_time = timezone.localtime().time()
        

        status = request.POST.get('status')
        location = request.POST.get('location')
        image_data = request.POST.get('image_data')

        attendance = Attendance(
            employee=employee,
            date=today,
            status=status,
            location=location,
            check_in_time=current_time,
            company=user.company
        )

        if image_data:
            try:
                format, imgstr = image_data.split(';base64,')
                ext = format.split('/')[-1]
                image_file = ContentFile(base64.b64decode(imgstr), name=f'employee_{user.id}_{today}.{ext}')
                attendance.image = image_file
            except Exception as e:
                logger.error(f"Error saving image: {e}")
                messages.warning(request, "⚠ Failed to save image.")

        attendance.save()
        messages.success(request, "✅ Attendance submitted successfully!")
        return redirect('mark_attendance')

    # ======================
    # Summary Calculations
    # ======================
    attendance_today = Attendance.objects.filter(employee=employee, date=today, company=user.company).first()
    break_total = float(attendance_today.break_hours or 0.0) if attendance_today else 0.0

    if attendance_today and attendance_today.check_in_time and attendance_today.check_out_time:
        in_dt = datetime.combine(today, attendance_today.check_in_time)
        out_dt = datetime.combine(today, attendance_today.check_out_time)
        total_hours_today = round((out_dt - in_dt).total_seconds() / 3600, 2)
        productive_hours = round(total_hours_today - break_total, 2)
        productive_hours_display = format_hours_and_minutes(productive_hours)

        # Optional: Display-friendly overtime
        overtime_today = total_hours_today - 8 if total_hours_today > 8 else 0
        overtime_today_display = format_hours_and_minutes(overtime_today)


    else:

        total_hours_today = 0.0
        productive_hours = 0.0
        productive_hours_display = "0 min"
        overtime_today_display = "0 min"


    start_of_week = today - timedelta(days=today.weekday())
    end_of_week = start_of_week + timedelta(days=6)
    week_records = Attendance.objects.filter(
        employee=employee,
        company=user.company,
        date__range=[start_of_week, end_of_week],
        check_in_time__isnull=False,
        check_out_time__isnull=False
    )
    total_hours_week = round(sum(
        (datetime.combine(r.date, r.check_out_time) - datetime.combine(r.date, r.check_in_time)).total_seconds()
        for r in week_records
    ) / 3600, 2)

    start_of_month = today.replace(day=1)
    end_of_month = (start_of_month + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    month_records = Attendance.objects.filter(
        employee=employee,
        company=user.company,
        date__range=[start_of_month, end_of_month],
        check_in_time__isnull=False,
        check_out_time__isnull=False
    )
    total_hours_month = overtime_month = 0.0
    for r in month_records:
        hours = (datetime.combine(r.date, r.check_out_time) - datetime.combine(r.date, r.check_in_time)).total_seconds() / 3600
        total_hours_month += hours
        if hours > 8:
            overtime_month += (hours - 8)
    total_hours_month = round(total_hours_month, 2)
    overtime_month = round(overtime_month, 2)

    # ======================
    # Attendance History
    # ======================
    history = Attendance.objects.filter(employee=employee, company=user.company).order_by('-date')
    date_filter = request.GET.get('date')
    month_filter = request.GET.get('month')
    year_filter = request.GET.get('year')

    if date_filter:
        history = history.filter(date=date_filter)
    if month_filter:
        history = history.filter(date__month=month_filter)
    if year_filter:
        history = history.filter(date__year=year_filter)

    for r in history:
        if r.check_in_time and r.check_out_time:
            in_dt = datetime.combine(r.date, r.check_in_time)
            out_dt = datetime.combine(r.date, r.check_out_time)
            duration = out_dt - in_dt
            hours, rem = divmod(duration.total_seconds(), 3600)
            minutes = rem // 60
            r.duration_str = f"{int(hours)}h {int(minutes)}m"

            r.break_hours = float(r.break_hours or 0.0)
            r.productive_hours = round((duration.total_seconds() / 3600) - r.break_hours, 2)

            r.productive_hours_display = format_hours_and_minutes(r.productive_hours)

            r.late_time = "--"


            # Overtime if total hours > 8
            total_hrs = duration.total_seconds() / 3600
            r.overtime_hours = round(total_hrs - 8, 2) if total_hrs > 8 else 0.0
        else:
            r.duration_str = "--"
            r.productive_hours = "--"
            r.overtime_hours = "--"
            r.late_time = "--"

    # ======================
    # Progress Bar Segments
    # ======================
    timeline_segments = []
    total_minutes = 0
    if productive_hours:
        minutes = int(productive_hours * 60)
        timeline_segments.append({"label": "Productive", "color_class": "bg-success", "minutes": minutes})
        total_minutes += minutes
    if break_total:
        minutes = int(break_total * 60)
        timeline_segments.append({"label": "Break", "color_class": "bg-warning", "minutes": minutes})
        total_minutes += minutes
    if overtime_month:
        minutes = int(overtime_month * 60)
        timeline_segments.append({"label": "Overtime", "color_class": "bg-primary", "minutes": minutes})
        total_minutes += minutes

    for s in timeline_segments:
        s["width"] = round((s["minutes"] / total_minutes) * 100, 2) if total_minutes else 0

    # ======================
    # Final Context
    # ======================
    percent_today = round((total_hours_today / 8) * 100) if total_hours_today else 0
    percent_week = round((total_hours_week / 40) * 100) if total_hours_week else 0
    percent_month = round((total_hours_month / 160) * 100) if total_hours_month else 0
    remaining_percent = max(0, 100 - percent_month)

    current_year = today.year
    years = list(range(current_year, current_year - 6, -1))

    return render(request, 'mark_attendance.html', {
        'already_marked': already_marked,
        'months': list(range(1, 13)),
        'today_date': today,
        'now': timezone.localtime(timezone.now()),
        'records': history,
        'attendance_today': attendance_today, 
        'total_hours_today': total_hours_today,
        'total_hours_week': total_hours_week,
        'total_hours_month': total_hours_month,
        'total_hours_today_display': format_hours_and_minutes(total_hours_today),
        'total_hours_week_display': format_hours_and_minutes(total_hours_week),
        'total_hours_month_display': format_hours_and_minutes(total_hours_month),

        'overtime_month': overtime_month,
        'percent_today': percent_today,
        'percent_week': percent_week,
        'percent_month': percent_month,
        'years': years,
        'remaining_percent': remaining_percent,
        'break_time': break_total,
        'productive_hours': productive_hours,
        'timeline_segments': timeline_segments,
        'productive_hours_display': productive_hours_display,
        'overtime_today_display': overtime_today_display,
        'employee': employee,

    })



@login_required
@require_POST
def attendance_check_in(request):
    user = request.user
    now = timezone.localtime(timezone.now())
    today = now.date()
    current_time = now.time()

    try:
        employee = Employee.objects.get(user=user)
    except Employee.DoesNotExist:
        messages.error(request, "Employee Profile Not Found.")
        return redirect('mark_attendance')

    

    attendance, created = Attendance.objects.get_or_create(employee=employee, date=today, company=user.company)
    if attendance.check_in_time:
        messages.info(request, "You've already checked in today.")
    else:
        attendance.check_in_time = current_time
        attendance.status = 'Present'
        attendance.save()
        messages.success(request, "Checked in successfully!")

    return redirect('mark_attendance')

@login_required
def attendance_check_out(request):
    user = request.user
    now = timezone.localtime(timezone.now())
    today = now.date()
    current_time = now.time()

    try:
        employee = Employee.objects.get(user=user)
    except Employee.DoesNotExist:
        messages.error(request, "Employee Profile Not Found.")
        return redirect('mark_attendance')

    # 🔴 Removed checkout time restriction
    try:
        attendance = Attendance.objects.get(employee=employee, date=today, company=user.company)
        if not attendance.check_in_time:
            messages.error(request, "You need to check in before checking out.")
        elif attendance.check_out_time:
            messages.info(request, "You've already checked out today.")
        else:
            attendance.check_out_time = current_time
            attendance.save()
            in_dt = datetime.combine(today, attendance.check_in_time)
            out_dt = datetime.combine(today, attendance.check_out_time)
            worked_duration = out_dt - in_dt
            hours, remainder = divmod(worked_duration.total_seconds(), 3600)
            minutes = remainder // 60
            messages.success(request, f"Checked out successfully! Total worked: {int(hours)}h {int(minutes)}m")
    except Attendance.DoesNotExist:
        messages.error(request, "No check-in found for today.")

    return redirect('mark_attendance')

@login_required
def attendance_dashboard(request):
    user = request.user
    today = timezone.localtime().date()
    now = timezone.localtime()
    cutoff_time = now.replace(hour=9, minute=30, second=0, microsecond=0)

    if user.role == "company_owner":
        if now > cutoff_time:
            all_employees = Employee.objects.filter(company=user.company)
            for emp in all_employees:
                if not Attendance.objects.filter(employee=emp, date=today, company=user.company).exists():
                    Attendance.objects.create(
                        employee=emp,
                        date=today,
                        status='Absent',
                        company=user.company,
                        location='Auto-marked Absent',
                    )

        total = Employee.objects.filter(company=user.company).count()
        present = Attendance.objects.filter(company=user.company, date=today, status='Present').count()
        absent = Attendance.objects.filter(company=user.company, date=today, status='Absent').count()
        leave = Attendance.objects.filter(company=user.company, date=today, status='Leave').count()

        return render(request, 'attendance/admin_dashboard.html', {
            'total': total,
            'present': present,
            'absent': absent,
            'leave': leave
        })

    else:
        personal = Attendance.objects.filter(employee=user, company=user.company)
        present = personal.filter(status='Present').count()
        absent = personal.filter(status='Absent').count()
        leave = personal.filter(status='Leave').count()

        return render(request, 'employee_dashboard.html', {
            'present': present,
            'absent': absent,
            'leave': leave
        })



@login_required
def pause_break(request):
    user = request.user
    today = timezone.localtime().date()

    try:
        employee = Employee.objects.get(user=user, company=user.company)
        attendance = Attendance.objects.get(employee=employee, date=today, company=user.company)

        if attendance.check_out_time:
            messages.warning(request, "You have already checked out. Cannot start a break.")
            return redirect('mark_attendance')

        # Check if there is already an ongoing break
        if not BreakTime.objects.filter(attendance=attendance, break_end__isnull=True).exists():
            BreakTime.objects.create(attendance=attendance, break_start=timezone.localtime())
            messages.success(request, "Break started.")
        else:
            messages.warning(request, "Break already active.")
    except Employee.DoesNotExist:
        messages.error(request, "Employee profile not found.")
    except Attendance.DoesNotExist:
        messages.error(request, "You must check-in before starting a break.")

    return redirect('mark_attendance')

@login_required
def resume_break(request):
    user = request.user
    today = timezone.localtime().date()

    try:
        employee = Employee.objects.get(user=user, company=user.company)
        attendance = Attendance.objects.get(employee=employee, date=today, company=user.company)

        if attendance.check_out_time:
            messages.warning(request, "You have already checked out. Cannot resume break.")
            return redirect('mark_attendance')

        # Get ongoing break
        break_entry = BreakTime.objects.filter(attendance=attendance, break_end__isnull=True).first()
        if break_entry:
            break_entry.break_end = timezone.localtime()
            break_entry.save()

            # Sum total break minutes
            total_break_minutes = sum(
                b.duration_minutes() for b in BreakTime.objects.filter(attendance=attendance)
            )
            attendance.break_hours = round(total_break_minutes / 60, 2)
            attendance.save()

            messages.success(request, "Break ended.")
        else:
            messages.warning(request, "No active break found.")
    except Employee.DoesNotExist:
        messages.error(request, "Employee profile not found.")
    except Attendance.DoesNotExist:
        messages.error(request, "You must check-in before resuming from a break.")

    return redirect('mark_attendance')


from django.utils.timezone import make_aware

@login_required
@role_required(["company_owner"])
def attendance_matrix_view(request):
    user = request.user
    employee_name = request.GET.get('employee_name', '').strip()
    selected_month = int(request.GET.get('month', timezone.now().month))
    selected_year = int(request.GET.get('year', timezone.now().year))

    now = localtime()
    today = now.date()

    employees = Employee.objects.filter(company=user.company)

    if employee_name:
        employees = employees.annotate(
            full_name=Concat('first_name', Value(' '), 'last_name')
        ).filter(full_name__icontains=employee_name)

    employees = list(employees)

    def get_attendance_dict(emp_obj, month, year):
        days_in_month = monthrange(year, month)[1]
        data = {}
        for day in range(1, days_in_month + 1):
            d = timezone.datetime(year, month, day).date()
            record = Attendance.objects.filter(employee=emp_obj, date=d, company=user.company).first()
            if record:
                if record.status == 'Present':
                    check_in = record.check_in_time
                    check_out = record.check_out_time
                    if check_in and check_out:
                        worked_hours = (
                            datetime.combine(d, check_out) - datetime.combine(d, check_in)
                        ).total_seconds() / 3600
                        data[day] = 'Half' if worked_hours < 8 else 'Present'
                    else:
                        data[day] = 'Incomplete'
                else:
                    data[day] = record.status
            else:
                if d < today:
                    data[day] = 'Absent'
                elif d == today:
                    cutoff = timezone.make_aware(datetime.combine(today, timezone.datetime.strptime("18:00", "%H:%M").time()))
                    if now > cutoff:
                        data[day] = 'Absent'
                    else:
                        data[day] = 'Not Marked'
                else:
                    data[day] = ''
        return data

    def get_leave_dict(emp_obj, month, year):
        days_in_month = monthrange(year, month)[1]
        data = {}
        for day in range(1, days_in_month + 1):
            d = timezone.datetime(year, month, day).date()
            leave_exists = LeaveRequest.objects.filter(
                employee=emp_obj,
                status='Approved',
                start_date__lte=d,
                end_date__gte=d
            ).exists()
            data[day] = 'Leave' if leave_exists else None
        return data

    for emp in employees:
        emp.attendance = get_attendance_dict(emp, selected_month, selected_year)
        emp.leave = get_leave_dict(emp, selected_month, selected_year)

    context = {
        "employees": employees,
        "selected_month": selected_month,
        "selected_year": selected_year,
        "years": range(2022, timezone.now().year + 2),
    }
    return render(request, 'attendance_matrix.html', context)


@login_required
@role_required(["company_owner"])
def export_attendance_csv(request):
    user = request.user
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="attendance.csv"'
    writer = csv.writer(response)

    writer.writerow(['Employee', 'Date', 'Status', 'Check-In', 'Check-Out', 'Location (Map Link)', 'Image'])

    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    username = request.GET.get('username')

    records = Attendance.objects.select_related('employee').filter(company=user.company)

    if start_date and end_date:
        records = records.filter(date__range=[start_date, end_date])
    if username:
        records = records.filter(employee_userusername_icontains=username)

    for record in records:
        user_obj = getattr(record.employee, 'user', None)
        employee_name = user_obj.username if user_obj else "Unknown"

        location_link = (
            f"https://www.google.com/maps?q={record.location}"
            if record.location else "N/A"
        )

        writer.writerow([
            employee_name,
            record.date.strftime('%Y-%m-%d'),
            record.status,
            record.check_in_time.strftime('%H:%M:%S') if record.check_in_time else '',
            record.check_out_time.strftime('%H:%M:%S') if record.check_out_time else '',
            location_link,
            record.image.url if record.image else "N/A"
        ])

    return response

@login_required
@role_required(["company_owner"])
def delete_attendance(request, pk):
    user = request.user
    attendance = get_object_or_404(Attendance, pk=pk, company=user.company)
    attendance.delete()
    messages.success(request, "Attendance record deleted.")
    return redirect('view_attendance')


@login_required
def view_personal_attendance(request):
    user = request.user
    records = Attendance.objects.filter(employee=user, company=user.company).order_by('-date')
    return render(request, 'view_personal_attendance.html', {'records': records})




from reportlab.pdfgen import canvas 
from reportlab.lib.pagesizes import letter
from django.http import HttpResponse
from datetime import datetime, time
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import redirect

@login_required
@role_required(["company_owner"])
def export_attendance_pdf(request):
    try:
        employee = Employee.objects.get(user=request.user)
    except Employee.DoesNotExist:
        messages.error(request, "No employee profile found for this user.")
        return redirect('attendance_matrix')  # Update with the correct URL name

    records = Attendance.objects.filter(employee=employee).order_by('-date')

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="attendance.pdf"'

    p = canvas.Canvas(response, pagesize=letter)
    width, height = letter

    p.setFont("Helvetica-Bold", 12)
    p.drawString(30, height - 30, f"Attendance Report - {employee.user.get_full_name()}")

    headers = ['Date', 'Check In', 'Check Out', 'Break Hours', 'Overtime', 'Productive', 'Status']
    x_offsets = [30, 100, 160, 230, 300, 370, 440, 500]
    y = height - 60

    # Table Headers
    p.setFont("Helvetica-Bold", 10)
    for i, header in enumerate(headers):
        p.drawString(x_offsets[i], y, header)

    y -= 20
    allowed_checkin_time = time(9, 30)

    # Table Data
    p.setFont("Helvetica", 10)
    for record in records:
        if y < 50:
            p.showPage()
            p.setFont("Helvetica", 10)
            y = height - 40

        if record.check_in_time and record.check_out_time:
            total_seconds = (datetime.combine(record.date, record.check_out_time) -
                             datetime.combine(record.date, record.check_in_time)).total_seconds()
            total_hours = total_seconds / 3600
        else:
            total_hours = 0.0

        break_hours = float(record.break_hours or 0.0)
        productive_hours = round(total_hours - break_hours, 2)

        row = [
            record.date.strftime('%d-%m-%Y'),
            str(record.check_in_time or '--'),
            str(record.check_out_time or '--'),
            str(record.break_hours or '--'),
            str(record.overtime_hours or '--'),
            str(productive_hours),
            str(record.status or '--'),
        ]

        for i, col in enumerate(row):
            p.drawString(x_offsets[i], y, col)

        y -= 20

    p.showPage()
    p.save()
    return response

from django.utils.timezone import localtime
from django.views.decorators.clickjacking import xframe_options_exempt

from datetime import timedelta, datetime

@login_required
@role_required(["company_owner"])
@xframe_options_exempt
def admin_employee_report(request):
    emp_id = request.GET.get("emp_id")
    if not emp_id:
        return HttpResponse("Employee ID is required.")

    try:
        employee = Employee.objects.get(id=emp_id, company=request.user.company)
    except Employee.DoesNotExist:
        return HttpResponse("Employee not found.")

    today = timezone.localtime().date()
    attendance_today = Attendance.objects.filter(employee=employee, date=today, company=request.user.company).first()
    break_total = float(attendance_today.break_hours or 0.0) if attendance_today else 0.0

    if attendance_today and attendance_today.check_in_time and attendance_today.check_out_time:
        in_dt = datetime.combine(today, attendance_today.check_in_time)
        out_dt = datetime.combine(today, attendance_today.check_out_time)
        total_hours_today = round((out_dt - in_dt).total_seconds() / 3600, 2)
        productive_hours = round(total_hours_today - break_total, 2)
        overtime_today = total_hours_today - 8 if total_hours_today > 8 else 0
    else:
        total_hours_today = 0.0
        productive_hours = 0.0
        overtime_today = 0.0

    productive_hours_display = format_hours_and_minutes(productive_hours)
    overtime_today_display = format_hours_and_minutes(overtime_today)
    total_hours_today_display = format_hours_and_minutes(total_hours_today)
    format_break_time = format_hours_and_minutes(break_total)

    # [WEEKLY]
    start_of_week = today - timedelta(days=today.weekday())
    end_of_week = start_of_week + timedelta(days=6)
    week_records = Attendance.objects.filter(
        employee=employee,
        company=request.user.company,
        date__range=[start_of_week, end_of_week],
        check_in_time__isnull=False,
        check_out_time__isnull=False
    )
    total_hours_week = sum(
        (datetime.combine(r.date, r.check_out_time) - datetime.combine(r.date, r.check_in_time)).total_seconds()
        for r in week_records
    ) / 3600
    total_hours_week_display = format_hours_and_minutes(round(total_hours_week, 2))

    # [MONTHLY]
    start_of_month = today.replace(day=1)
    next_month = (start_of_month + timedelta(days=32)).replace(day=1)
    end_of_month = next_month - timedelta(days=1)
    month_records = Attendance.objects.filter(
        employee=employee,
        company=request.user.company,
        date__range=[start_of_month, end_of_month],
        check_in_time__isnull=False,
        check_out_time__isnull=False
    )
    total_hours_month = sum(
        (datetime.combine(r.date, r.check_out_time) - datetime.combine(r.date, r.check_in_time)).total_seconds()
        for r in month_records
    ) / 3600
    total_hours_month_display = format_hours_and_minutes(round(total_hours_month, 2))

    # Timeline Bar
    timeline_segments = []
    total_minutes = 0
    if productive_hours:
        minutes = int(productive_hours * 60)
        timeline_segments.append({"label": "Productive", "color_class": "bg-success", "minutes": minutes})
        total_minutes += minutes
    if break_total:
        minutes = int(break_total * 60)
        timeline_segments.append({"label": "Break", "color_class": "bg-warning", "minutes": minutes})
        total_minutes += minutes
    if overtime_today:
        minutes = int(overtime_today * 60)
        timeline_segments.append({"label": "Overtime", "color_class": "bg-primary", "minutes": minutes})
        total_minutes += minutes

    for s in timeline_segments:
        s["width"] = round((s["minutes"] / total_minutes) * 100, 2) if total_minutes else 0

    # Latest 5 records
    records = Attendance.objects.filter(employee=employee, company=request.user.company).order_by('-date')[:5]
    for r in records:
        if r.check_in_time and r.check_out_time:
            in_dt = datetime.combine(r.date, r.check_in_time)
            out_dt = datetime.combine(r.date, r.check_out_time)
            duration = out_dt - in_dt
            hours, rem = divmod(duration.total_seconds(), 3600)
            minutes = rem // 60
            r.duration_str = f"{int(hours)}h {int(minutes)}m"
        else:
            r.duration_str = "--"

    context = {
        "attendance_today": attendance_today,
        "total_hours_today_display": total_hours_today_display,
        "productive_hours_display": productive_hours_display,
        "format_break_time": format_break_time,
        "overtime_today_display": overtime_today_display,
        "timeline_segments": timeline_segments,
        "records": records,
        "now": timezone.localtime(),
        "total_hours_week_display": total_hours_week_display,
        "total_hours_month_display": total_hours_month_display,
    }

    return render(request, "partials/emp_summary_modal.html", context)


@login_required
@role_required(["company_owner"])
def employee_attendance_detail(request):
    emp_id = request.GET.get('emp_id')
    if not emp_id:
        return HttpResponse("Employee ID required.")

    try:
        employee = Employee.objects.get(id=emp_id, company=request.user.company)
    except Employee.DoesNotExist:
        return HttpResponse("Employee not found.")

    records = Attendance.objects.filter(employee=employee, company=request.user.company).order_by('-date')

    for r in records:
        if r.check_in_time and r.check_out_time:
            in_dt = datetime.combine(r.date, r.check_in_time)
            out_dt = datetime.combine(r.date, r.check_out_time)
            duration = out_dt - in_dt
            hours, rem = divmod(duration.total_seconds(), 3600)
            minutes = rem // 60
            r.duration_str = f"{int(hours)}h {int(minutes)}m"
        else:
            r.duration_str = "--"

    return render(request, "partials/attendance_detail_modal.html", {"records": records, "employee": employee})
