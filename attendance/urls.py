from django.urls import path
from . import views

urlpatterns = [
    path('mark/', views.mark_attendance, name='mark_attendance'),
    path('check-in/', views.attendance_check_in, name='check_in'),  # ✅ Correct name
    path('check-out/', views.attendance_check_out, name='check_out'),  # ✅ Correct name
    path('dashboard/', views.attendance_dashboard, name='attendance_dashboard'),
    
    path('export/', views.export_attendance_csv, name='export_attendance_csv'),
    path('delete/<int:pk>/', views.delete_attendance, name='delete_attendance'),
    path('personal/', views.view_personal_attendance, name='view_personal_attendance'),
    path('attendance/', views.attendance_matrix_view, name='attendance_matrix'),
    path('pause-break/', views.pause_break, name='pause_break'),
    path('resume-break/', views.resume_break, name='resume_break'),
    path('attendance/export/csv/', views.export_attendance_csv, name='export_attendance_csv'),
    path('attendance/export/pdf/', views.export_attendance_pdf, name='export_attendance_pdf'),

    path('admin-employee-report/', views.admin_employee_report, name='admin_employee_report'),
    path('employee/attendance/detail/', views.employee_attendance_detail, name='employee_attendance_detail'),


]
