"""Live DB-backed reports & academic transcripts with HTML, PDF, and Excel exports."""
from io import BytesIO

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.academics.models import CourseOffering, Department, Semester
from apps.accounts.decorators import permission_required
from apps.attendance.services import get_offering_attendance_report
from apps.core.services import get_setting
from apps.grading.models import Grade, StudentSemesterSummary
from apps.registration.models import CourseRegistration
from apps.students.models import Student

from .exporters import build_excel_response, build_pdf_table_response


def _inst_name() -> str:
    return get_setting("institution_name", settings.INSTITUTION_NAME)


@login_required
def reports_home_view(request):
    can_generate = request.user.has_perm_code("reports.generate")
    can_own = request.user.has_perm_code("reports.own_transcript")
    if not (can_generate or can_own):
        raise PermissionDenied("You do not have access to reports.")

    student = Student.objects.filter(user=request.user).first()
    offerings = (
        CourseOffering.objects.select_related("course", "semester").order_by(
            "-semester__start_date", "course__course_code"
        )
        if can_generate
        else []
    )
    return render(
        request,
        "reports/index.html",
        {
            "can_generate": can_generate,
            "can_own": can_own,
            "own_student": student,
            "departments": Department.objects.all() if can_generate else [],
            "semesters": Semester.objects.select_related("academic_year") if can_generate else [],
            "offerings": offerings,
            "students": Student.objects.active().select_related("user").order_by("student_id_number")[:200] if can_generate else [],
            "page_title": "Reports & Transcripts",
            "breadcrumb": "Insights / Reports & Exports",
        },
    )


@permission_required("reports.generate")
def student_list_report_view(request):
    fmt = request.GET.get("format", "html").lower()
    dept_id = request.GET.get("department", "").strip()
    status = request.GET.get("status", "").strip()

    qs = Student.objects.active().select_related("user", "department", "program").order_by("student_id_number")
    if dept_id.isdigit():
        qs = qs.filter(department_id=int(dept_id))
    if status:
        qs = qs.filter(academic_status=status)

    headers = ["Student ID", "Full Name", "Email", "Department", "Program", "Year", "Status"]
    rows = [
        [
            s.student_id_number,
            s.user.full_display_name,
            s.user.email,
            s.department.name,
            f"{s.program.name} ({s.program.degree_level})",
            s.current_year_level,
            s.get_academic_status_display(),
        ]
        for s in qs
    ]
    if fmt == "xlsx":
        return build_excel_response(
            filename="amu_students_report.xlsx", title="Student Directory Report", headers=headers, rows=rows
        )
    if fmt == "pdf":
        return build_pdf_table_response(
            filename="amu_students_report.pdf",
            institution_name=_inst_name(),
            title="Student Directory Report",
            subtitle=f"Generated {timezone.now():%Y-%m-%d %H:%M} | Total: {len(rows)}",
            headers=headers,
            rows=rows,
            use_landscape=True,
        )
    return render(
        request,
        "reports/table_report.html",
        {
            "report_title": "Student Directory Report",
            "report_subtitle": f"Total active records: {len(rows)}",
            "headers": headers,
            "rows": rows,
            "page_title": "Student Report",
        },
    )


@permission_required("reports.generate")
def department_report_view(request):
    fmt = request.GET.get("format", "html").lower()
    qs = Department.objects.select_related("college").annotate(
        total_students=Count("students", filter=Q(students__deleted_at__isnull=True), distinct=True),
        active_students=Count(
            "students",
            filter=Q(students__deleted_at__isnull=True, students__academic_status="active"),
            distinct=True,
        ),
        program_count=Count("programs", distinct=True),
        course_count=Count("courses", distinct=True),
    ).order_by("college__name", "name")

    headers = ["Code", "Department", "College", "Programs", "Courses", "Total Students", "Active Students"]
    rows = [
        [d.code, d.name, d.college.name, d.program_count, d.course_count, d.total_students, d.active_students]
        for d in qs
    ]
    if fmt == "xlsx":
        return build_excel_response(
            filename="amu_department_report.xlsx", title="Department Summary Report", headers=headers, rows=rows
        )
    if fmt == "pdf":
        return build_pdf_table_response(
            filename="amu_department_report.pdf",
            institution_name=_inst_name(),
            title="Department Summary Report",
            subtitle=f"Generated {timezone.now():%Y-%m-%d %H:%M}",
            headers=headers,
            rows=rows,
            use_landscape=True,
        )
    return render(
        request,
        "reports/table_report.html",
        {"report_title": "Department Summary Report", "headers": headers, "rows": rows, "page_title": "Department Report"},
    )


@permission_required("reports.generate")
def registration_report_view(request):
    fmt = request.GET.get("format", "html").lower()
    sem_id = request.GET.get("semester", "").strip()
    qs = CourseRegistration.objects.select_related(
        "student__user", "course_offering__course", "semester"
    ).order_by("semester__start_date", "student__student_id_number")
    if sem_id.isdigit():
        qs = qs.filter(semester_id=int(sem_id))

    headers = ["Student ID", "Student Name", "Course", "Section", "Semester", "Credits", "Status"]
    rows = [
        [
            r.student.student_id_number,
            r.student.user.full_display_name,
            f"{r.course_offering.course.course_code} - {r.course_offering.course.title}",
            r.course_offering.section_code,
            r.semester.name,
            str(r.course_offering.course.credit_hours),
            r.get_status_display(),
        ]
        for r in qs
    ]
    if fmt == "xlsx":
        return build_excel_response(
            filename="amu_registration_report.xlsx", title="Course Registration Report", headers=headers, rows=rows
        )
    if fmt == "pdf":
        return build_pdf_table_response(
            filename="amu_registration_report.pdf",
            institution_name=_inst_name(),
            title="Course Registration Report",
            subtitle=f"Generated {timezone.now():%Y-%m-%d %H:%M} | Rows: {len(rows)}",
            headers=headers,
            rows=rows,
            use_landscape=True,
        )
    return render(
        request,
        "reports/table_report.html",
        {"report_title": "Course Registration Report", "headers": headers, "rows": rows, "page_title": "Registration Report"},
    )


@permission_required("reports.generate")
def semester_results_report_view(request):
    fmt = request.GET.get("format", "html").lower()
    sem_id = request.GET.get("semester", "").strip()
    qs = StudentSemesterSummary.objects.select_related("student__user", "semester").order_by(
        "-semester__start_date", "student__student_id_number"
    )
    if sem_id.isdigit():
        qs = qs.filter(semester_id=int(sem_id))

    headers = ["Student ID", "Student Name", "Semester", "Cr Attempted", "Cr Earned", "Term GPA", "CGPA", "Standing"]
    rows = [
        [
            s.student.student_id_number,
            s.student.user.full_display_name,
            s.semester.name,
            str(s.semester_credits_attempted),
            str(s.semester_credits_earned),
            str(s.semester_gpa),
            str(s.cgpa),
            s.standing_status,
        ]
        for s in qs
    ]
    if fmt == "xlsx":
        return build_excel_response(
            filename="amu_semester_results.xlsx", title="Semester Results Report", headers=headers, rows=rows
        )
    if fmt == "pdf":
        return build_pdf_table_response(
            filename="amu_semester_results.pdf",
            institution_name=_inst_name(),
            title="Semester Results & GPA Summary",
            subtitle=f"Generated {timezone.now():%Y-%m-%d %H:%M}",
            headers=headers,
            rows=rows,
            use_landscape=True,
        )
    return render(
        request,
        "reports/table_report.html",
        {"report_title": "Semester Results & GPA Summary", "headers": headers, "rows": rows, "page_title": "Semester Results"},
    )


@permission_required("reports.generate")
def attendance_report_view(request, offering_id: int):
    fmt = request.GET.get("format", "html").lower()
    offering = get_object_or_404(CourseOffering.objects.select_related("course", "semester"), pk=offering_id)
    data = get_offering_attendance_report(offering)

    headers = ["Student ID", "Student Name", "Sessions Recorded", "Attended", "Absent", "Percentage", "Status"]
    rows = [
        [
            r["registration"].student.student_id_number,
            r["registration"].student.user.full_display_name,
            r["total"],
            r["attended"],
            r["absent"],
            f"{r['percentage']}%",
            "Below Threshold" if r["is_low"] else "Satisfactory",
        ]
        for r in data["rows"]
    ]
    title = f"Attendance Report: {offering.course.course_code} [Sec {offering.section_code}]"
    if fmt == "xlsx":
        return build_excel_response(filename=f"attendance_{offering.pk}.xlsx", title=title, headers=headers, rows=rows)
    if fmt == "pdf":
        return build_pdf_table_response(
            filename=f"attendance_{offering.pk}.pdf",
            institution_name=_inst_name(),
            title=title,
            subtitle=f"{offering.semester.name} | Minimum Threshold: {data['threshold']}%",
            headers=headers,
            rows=rows,
        )
    return render(
        request,
        "reports/table_report.html",
        {"report_title": title, "report_subtitle": f"{offering.semester.name} | Min: {data['threshold']}%", "headers": headers, "rows": rows, "page_title": title},
    )


@login_required
def transcript_view(request, student_id: int):
    student = get_object_or_404(
        Student.objects.select_related("user", "department", "department__college", "program"),
        pk=student_id,
    )
    is_official_viewer = request.user.has_perm_code("reports.generate")
    is_owner = request.user.has_perm_code("reports.own_transcript") and student.user_id == request.user.pk
    if not (is_official_viewer or is_owner):
        raise PermissionDenied("You are not authorized to view this academic transcript.")

    is_unofficial = not is_official_viewer
    summaries = list(
        StudentSemesterSummary.objects.filter(student=student)
        .select_related("semester", "semester__academic_year", "grading_scale")
        .order_by("semester__start_date", "semester__term_number")
    )
    summary_map = {s.semester_id: s for s in summaries}
    published_grades = (
        Grade.objects.filter(
            registration__student=student,
            status__in=[Grade.Status.PUBLISHED, Grade.Status.LOCKED],
        )
        .select_related(
            "registration__semester",
            "registration__semester__academic_year",
            "registration__course_offering__course",
        )
        .order_by("registration__semester__start_date", "registration__course_offering__course__course_code")
    )

    blocks = []
    grouped: dict[int, tuple] = {}
    for g in published_grades:
        sem = g.registration.semester
        grouped.setdefault(sem.pk, (sem, []))[1].append(g)
    for sem_id, (sem, glist) in grouped.items():
        blocks.append({"semester": sem, "grades": glist, "summary": summary_map.get(sem_id)})

    latest_summary = summaries[-1] if summaries else None
    fmt = request.GET.get("format", "html").lower()

    if fmt == "pdf":
        buf = BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm)
        styles = getSampleStyleSheet()
        navy = colors.HexColor("#0B2545")
        story = [
            Paragraph(_inst_name(), ParagraphStyle("Inst", parent=styles["Heading1"], fontSize=14, textColor=navy)),
            Paragraph(
                "UNOFFICIAL STUDENT COPY" if is_unofficial else "OFFICIAL ACADEMIC TRANSCRIPT",
                ParagraphStyle("CopyType", parent=styles["Normal"], fontSize=9, textColor=colors.red if is_unofficial else colors.HexColor("#C89B3C"), spaceAfter=8),
            ),
            Paragraph(
                f"<b>Student:</b> {student.user.full_display_name} &nbsp;&nbsp; <b>ID:</b> {student.student_id_number}<br/>"
                f"<b>College:</b> {student.department.college.name} &nbsp;&nbsp; <b>Department:</b> {student.department.name}<br/>"
                f"<b>Program:</b> {student.program.name} ({student.program.degree_level}) &nbsp;&nbsp; "
                f"<b>Cumulative CGPA:</b> {latest_summary.cgpa if latest_summary else '0.00'}",
                ParagraphStyle("Meta", parent=styles["Normal"], fontSize=8.5, leading=13, spaceAfter=10),
            ),
        ]
        for blk in blocks:
            story.append(Paragraph(f"<b>{blk['semester'].academic_year.label} — {blk['semester'].name}</b>", styles["Heading4"]))
            tdata = [["Code", "Title", "Credits", "Score", "Grade", "GP"]]
            for g in blk["grades"]:
                c = g.registration.course_offering.course
                tdata.append([c.course_code, c.title, str(c.credit_hours), str(g.total_score or "-"), g.letter_grade or g.special_mark, str(g.grade_point or "-")])
            t = Table(tdata, colWidths=[24 * mm, 76 * mm, 18 * mm, 18 * mm, 18 * mm, 18 * mm])
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), navy),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(t)
            if blk["summary"]:
                s = blk["summary"]
                story.append(Paragraph(f"Term GPA: <b>{s.semester_gpa}</b> | Credits Earned: <b>{s.semester_credits_earned}</b> | CGPA: <b>{s.cgpa}</b>", ParagraphStyle("Sum", parent=styles["Normal"], fontSize=8, spaceBefore=3, spaceAfter=8)))
            else:
                story.append(Spacer(1, 5 * mm))
        if not blocks:
            story.append(Paragraph("No published academic results on record.", styles["Normal"]))
        story.append(Spacer(1, 8 * mm))
        story.append(Paragraph(f"Generated on {timezone.now():%Y-%m-%d %H:%M} — {'Unofficial student copy unless verified by the Office of the Registrar.' if is_unofficial else 'Official academic transcript issued by the Office of the Registrar.'}", ParagraphStyle("Foot", parent=styles["Normal"], fontSize=7.5, textColor=colors.grey)))
        doc.build(story)
        buf.seek(0)
        resp = HttpResponse(buf.getvalue(), content_type="application/pdf")
        resp["Content-Disposition"] = f'inline; filename="transcript_{student.pk}.pdf"'
        resp["X-Content-Type-Options"] = "nosniff"
        return resp

    return render(
        request,
        "reports/transcript.html",
        {
            "student": student,
            "blocks": blocks,
            "latest_summary": latest_summary,
            "is_unofficial": is_unofficial,
            "generated_at": timezone.now(),
            "page_title": f"Transcript: {student.student_id_number}",
        },
    )
