from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from datetime import date
import io
import os
try:
    from constants.review_config import get_review_config
except ImportError:
    from review_config import get_review_config

def get_college_logo():
    """Get the college logo image"""
    candidates = [
        os.path.join(os.path.dirname(__file__), 'college_logo.png'),
        os.path.join(os.path.dirname(os.path.dirname(__file__)), 'college_logo.png'),
        os.path.join(os.path.dirname(os.path.dirname(__file__)), 'assets', 'college_logo.png'),
    ]
    for path in candidates:
        if os.path.exists(path):
            return Image(path, width=25*mm, height=25*mm)
    return Paragraph("<b>GNDEC</b>", ParagraphStyle('Logo', fontSize=9, alignment=TA_CENTER))

def get_prmes_logo():
    """Get the PRMES application logo image if present"""
    backend_dir = os.path.dirname(os.path.dirname(__file__))
    project_root = os.path.dirname(backend_dir)
    candidates = [
        os.path.join(os.path.dirname(__file__), 'prmes_logo.png'),
        os.path.join(backend_dir, 'assets', 'prmes_logo.png'),
        os.path.join(project_root, 'frontend', 'src', 'assets', 'logo.png'),
    ]
    for path in candidates:
        if os.path.exists(path):
            return Image(path, width=22*mm, height=22*mm)
    return Paragraph("<b>PRMES</b>", ParagraphStyle('PrmesLogo', fontSize=9, alignment=TA_CENTER, fontName='Helvetica-Bold'))


def _fmt_mark(val):
    try:
        f = float(val or 0.0)
    except (ValueError, TypeError):
        return '0'
    if abs(f - round(f)) < 1e-6:
        return str(int(round(f)))
    return f"{round(f, 2):g}"


def build_review1_pdf(student, ev, phase=None, review=None):
    """
    Build a perfectly formatted PDF matching the exact document layout
    
    Args:
        student: Student object
        ev: Evaluation object
        phase: Phase number (optional, uses ev.phase if not provided)
        review: Review number (optional, uses ev.review_no if not provided)
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, 
        pagesize=A4,
        rightMargin=12*mm, 
        leftMargin=12*mm, 
        topMargin=8*mm, 
        bottomMargin=10*mm
    )
    
    elements = []
    styles = getSampleStyleSheet()
    
    # Create professional styles
    title_style = ParagraphStyle(
        'Title',
        parent=styles['Normal'],
        fontSize=14,
        fontName='Helvetica-Bold',
        alignment=TA_CENTER,
        spaceAfter=3
    )
    
    subtitle_style = ParagraphStyle(
        'Subtitle',
        parent=styles['Normal'],
        fontSize=10,
        fontName='Helvetica',
        alignment=TA_CENTER,
        spaceAfter=2
    )
    
    section_style = ParagraphStyle(
        'Section',
        parent=styles['Normal'],
        fontSize=12,
        fontName='Helvetica-Bold',
        alignment=TA_CENTER,
        spaceAfter=4
    )
    
    info_style = ParagraphStyle(
        'Info',
        parent=styles['Normal'],
        fontSize=9,
        fontName='Helvetica',
        alignment=TA_LEFT,
        leading=14,  # Increased line spacing to prevent text overlap
        spaceAfter=6  # Extra space after paragraph
    )
    
    # Resolve dynamic metadata from student, evaluation & attached team/guide records
    dept_name = getattr(student, 'department', None) or 'Computer Science & Engineering'
    sem_val = getattr(student, 'semester', None) or 'Final Year'
    sec_val = getattr(student, 'section', None) or 'A'
    acad_year = getattr(ev, 'academic_year', None) or '2026–27'
    guide_name = getattr(student, 'guide_name', None) or getattr(student, 'project_guide', None) or 'Assigned Faculty Guide'
    eval_date_str = getattr(ev, 'evaluation_date', None)
    if not eval_date_str:
        dt_src = getattr(ev, 'updated_at', None) or getattr(ev, 'created_at', None)
        eval_date_str = dt_src.strftime('%d %b %Y') if dt_src else date.today().strftime('%d %b %Y')
    result_status = getattr(ev, 'result_status', None) or 'Evaluated'
    review_feedback = getattr(ev, 'review_feedback', None) or getattr(ev, 'feedback', None) or ''

    # Header with GNDEC logo, college & department name, and PRMES logo
    header_data = [[
        get_college_logo(),
        Paragraph("<b>GURU NANAK DEV ENGINEERING COLLEGE, BIDAR 585403</b><br/>"
                 "<font size=9>Affiliated to VTU Belagavi &amp; Approved by AICTE New Delhi</font><br/>"
                 f"<font size=10><b>Department of {dept_name}</b></font><br/>"
                 "<font size=8 color='#0e7490'><b>PRMES — Project Review Management &amp; Evaluation System</b></font>", title_style),
        get_prmes_logo(),
    ]]

    header_table = Table(header_data, colWidths=[26*mm, 134*mm, 24*mm])
    header_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (0, 0), 'LEFT'),
        ('ALIGN', (1, 0), (1, 0), 'CENTER'),
        ('ALIGN', (2, 0), (2, 0), 'RIGHT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))
    elements.append(header_table)
    elements.append(Spacer(1, 5))

    # Academic info from real student / evaluation database values
    academic_data = [[
        f"Academic Year: {acad_year}",
        f"Semester: {sem_val}   |   Section: {sec_val}"
    ]]
    academic_table = Table(academic_data, colWidths=[92*mm, 92*mm])
    academic_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ALIGN', (0, 0), (0, 0), 'LEFT'),
        ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
    ]))
    elements.append(academic_table)
    elements.append(Spacer(1, 5))

    # Main section titles - dynamic phase and review
    phase_val = phase if phase is not None else (getattr(ev, 'phase', None) or getattr(ev, 'phase_number', 1) or 1)
    review_val = review if review is not None else (getattr(ev, 'review_no', None) or getattr(ev, 'review_number', 1) or 1)
    phase_roman = "I" if phase_val == 1 else "II"
    review_roman = "I" if review_val == 1 else "II"

    elements.append(Paragraph(f"FINAL YEAR STUDENTS MAJOR PROJECT WORK PHASE - {phase_roman}", section_style))
    elements.append(Paragraph(f"CONTINUOUS INTERNAL EVALUATION (CIE) — PHASE {phase_val} REVIEW {review_val} ({phase_roman}.{review_roman})", section_style))
    elements.append(Spacer(1, 6))

    # Group, project, guide & evaluation metadata
    project_title = getattr(student, 'project_title', None) or getattr(student, 'title', None) or "Major Project Work"
    group_no = getattr(student, 'group_no', None) or getattr(student, 'team_id', '') or 'N/A'
    student_seat = getattr(student, 'seat_no', None) or getattr(student, 'usn', '') or getattr(student, 'student_id', '')
    student_name = getattr(student, 'name', None) or getattr(student, 'full_name', '')

    meta_table = Table([
        [
            Paragraph(f"<b>Team ID:</b> {group_no}", ParagraphStyle('m1', fontSize=8.5, leading=11)),
            Paragraph(f"<b>Faculty Guide:</b> {guide_name}", ParagraphStyle('m2', fontSize=8.5, leading=11)),
        ],
        [
            Paragraph(f"<b>Evaluation Date:</b> {eval_date_str}", ParagraphStyle('m3', fontSize=8.5, leading=11)),
            Paragraph(f"<b>Result Status:</b> {result_status}", ParagraphStyle('m4', fontSize=8.5, leading=11)),
        ],
        [
            Paragraph(f"<b>Project Title:</b> {project_title}", ParagraphStyle('m5', fontSize=8.5, leading=11)),
            ''
        ]
    ], colWidths=[92*mm, 92*mm])
    meta_table.setStyle(TableStyle([
        ('SPAN', (0, 2), (1, 2)),
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
        ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('INNERGRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#e2e8f0')),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(meta_table)
    elements.append(Spacer(1, 8))
    
    # Get configuration for this phase/review
    config = get_review_config(phase_val, review_val)
    if not config:
        # Fallback if config not found
        config = get_review_config(1, 1)
    
    # Calculate marks dynamically based on criteria count in config (preserving exact numeric scores)
    num_criteria = len(config.get('criteria', []))
    criteria_marks = []
    for i in range(1, num_criteria + 1):
        criterion_config = config['criteria'][i - 1]
        m1 = float(getattr(ev, f'member1_criteria{i}', 0) or 0)
        m2 = float(getattr(ev, f'member2_criteria{i}', 0) or 0)
        m_guide = float(getattr(ev, f'guide_criteria{i}', 0) or getattr(ev, f'criteria{i}', 0) or 0)

        guide_marks_applicable = criterion_config.get('guide_marks', True)

        if m1 > 0 or m2 > 0:
            if guide_marks_applicable:
                avg = round((m1 + m2 + m_guide) / 3, 2)
            else:
                avg = round((m1 + m2) / 2, 2)
        else:
            avg = round(float(getattr(ev, f'criteria{i}', 0) or m_guide or 0), 2)

        criteria_marks.append({
            'index': i,
            'criterion': criterion_config,
            'm1': _fmt_mark(m1),
            'm2': _fmt_mark(m2),
            'guide': _fmt_mark(m_guide),
            'guide_raw': m_guide,
            'avg': _fmt_mark(avg),
            'avg_raw': avg,
            'guide_applicable': guide_marks_applicable
        })

    total_marks_raw = round(sum(c['avg_raw'] for c in criteria_marks), 2)
    if total_marks_raw == 0 and hasattr(ev, 'marks_obtained') and ev.marks_obtained:
        total_marks_raw = round(float(ev.marks_obtained), 2)
    total_marks = _fmt_mark(total_marks_raw)

    stage_max_total = int(round(float(getattr(ev, 'max_marks', None) or config.get('total', 100))))

    guide_items = [c for c in criteria_marks if c['guide_applicable']]
    committee_items = [c for c in criteria_marks if not c['guide_applicable']]
    if not guide_items:
        guide_items = criteria_marks[:1]
        committee_items = criteria_marks[1:]
    
    # Create the main evaluation table with dynamic criteria - using Paragraph for text wrapping
    table_data = [
        # Header row with CIE span
        [Paragraph('<b></b>', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)), 
         Paragraph('<b></b>', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)), 
         Paragraph('<b></b>', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)), 
         Paragraph('<b></b>', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)), 
         Paragraph('<b>Continuous Internal Evaluation (CIE) by</b>', ParagraphStyle('header', fontSize=8, alignment=TA_CENTER, leading=9)), 
         Paragraph('<b></b>', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)), 
         Paragraph('<b></b>', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)), 
         Paragraph(f'<b>Average CIE Marks ({stage_max_total} Marks)</b>', ParagraphStyle('header', fontSize=7, alignment=TA_CENTER, leading=9))],
        
        # Sub-header row with smaller font
        [Paragraph('<b>Sl. No.</b>', ParagraphStyle('header', fontSize=7, alignment=TA_CENTER, leading=9)), 
         Paragraph('<b>Univ. Seat No.</b>', ParagraphStyle('header', fontSize=7, alignment=TA_CENTER, leading=9)), 
         Paragraph('<b>Name of the Student</b>', ParagraphStyle('header', fontSize=7, alignment=TA_CENTER, leading=9)), 
         Paragraph('<b>Aspect for Assessment</b>', ParagraphStyle('header', fontSize=7, alignment=TA_CENTER, leading=9)), 
         Paragraph('<b>Chairperson (Member-1) Marks</b>', ParagraphStyle('header', fontSize=7, alignment=TA_CENTER, leading=9)), 
         Paragraph('<b>Member-2 Marks</b>', ParagraphStyle('header', fontSize=7, alignment=TA_CENTER, leading=9)), 
         Paragraph('<b>Internal Guide Marks</b>', ParagraphStyle('header', fontSize=7, alignment=TA_CENTER, leading=9)), 
         Paragraph('<b></b>', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER))],
        
        # Project Guide section header
        [Paragraph('', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)), 
         Paragraph('', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)), 
         Paragraph('', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)), 
         Paragraph(f"<b>{config.get('guide_section_label', 'Marks allotted by Project Guide')}</b>", ParagraphStyle('section', fontSize=7, alignment=TA_LEFT, leading=9)), 
         Paragraph('', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)), 
         Paragraph('', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)), 
         Paragraph('', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)), 
         Paragraph('', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER))],
    ]
    
    # Create paragraph styles for table cells
    cell_style = ParagraphStyle('cell', fontSize=7, alignment=TA_CENTER, leading=9)
    cell_style_left = ParagraphStyle('cell_left', fontSize=7, alignment=TA_LEFT, leading=9)
    cell_style_bold = ParagraphStyle('cell_bold', fontSize=8, alignment=TA_CENTER, leading=10, fontName='Helvetica-Bold')
    
    # Add guide criteria section dynamically with student info on first row
    first_crit_row = len(table_data)
    for g_pos, item in enumerate(guide_items, 1):
        criterion = item['criterion']
        idx = item['index']
        row = [
            Paragraph('<b>1</b>' if g_pos == 1 else '', cell_style_bold if g_pos == 1 else cell_style),
            Paragraph(f'<b>{student_seat}</b>' if g_pos == 1 else '', cell_style_bold if g_pos == 1 else cell_style),
            Paragraph(f'<b>{student_name}</b>' if g_pos == 1 else '', cell_style_bold if g_pos == 1 else cell_style),
            Paragraph(f"({chr(96+idx)}) {criterion['name']} ({criterion['max_marks']} Marks)", cell_style_left),
            Paragraph('<b>NA</b>', cell_style),
            Paragraph('<b>NA</b>', cell_style),
            Paragraph(f'<b>{item["guide"]}</b>' if item['guide_raw'] > 0 else '', cell_style),
            Paragraph(f'<b>{item["avg"]}</b>', ParagraphStyle('avg', fontSize=9, alignment=TA_CENTER, leading=11, fontName='Helvetica-Bold', textColor=colors.HexColor('#059669')))
        ]
        table_data.append(row)

    # Committee section header
    comm_hdr_row = len(table_data)
    table_data.append([
        Paragraph('', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)),
        Paragraph('', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)),
        Paragraph('', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)),
        Paragraph(f"<b>{config.get('committee_section_label', 'Marks allotted by Committee')}</b>", ParagraphStyle('section', fontSize=7, alignment=TA_LEFT, leading=9)),
        Paragraph('', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)),
        Paragraph('', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)),
        Paragraph('', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER)),
        Paragraph('', ParagraphStyle('tiny', fontSize=7, alignment=TA_CENTER))
    ])

    for item in committee_items:
        criterion = item['criterion']
        idx = item['index']
        row = [
            Paragraph('', cell_style),
            Paragraph('', cell_style),
            Paragraph('', cell_style),
            Paragraph(f"({chr(96+idx)}) {criterion['name']} ({criterion['max_marks']} Marks)", cell_style_left),
            Paragraph(f'<b>{item["m1"]}</b>', cell_style),
            Paragraph(f'<b>{item["m2"]}</b>', cell_style),
            Paragraph(f'<b>{item["guide"]}</b>' if item['guide_raw'] > 0 else '', cell_style),
            Paragraph(f'<b>{item["avg"]}</b>', ParagraphStyle('avg', fontSize=9, alignment=TA_CENTER, leading=11, fontName='Helvetica-Bold', textColor=colors.HexColor('#059669')))
        ]
        table_data.append(row)

    last_crit_row = len(table_data) - 1

    # Total row
    table_data.append([
        Paragraph('', cell_style),
        Paragraph('', cell_style),
        Paragraph('', cell_style),
        Paragraph(f'<b>Total Marks ({stage_max_total} Marks)</b>', ParagraphStyle('total', fontSize=8, alignment=TA_LEFT, leading=10, fontName='Helvetica-Bold')),
        Paragraph('', cell_style),
        Paragraph('', cell_style),
        Paragraph('', cell_style),
        Paragraph(f'<b>{total_marks}</b>', ParagraphStyle('total_val', fontSize=10, alignment=TA_CENTER, leading=12, fontName='Helvetica-Bold', textColor=colors.HexColor('#059669')))
    ])

    col_widths = [10*mm, 20*mm, 32*mm, 60*mm, 18*mm, 16*mm, 18*mm, 18*mm]

    row_heights = [
        16*mm,  # Header row 1
        16*mm,  # Header row 2
        12*mm,  # Project Guide section header
    ]
    for g_pos in range(len(guide_items)):
        row_heights.append(20*mm if g_pos == 0 else 14*mm)
    row_heights.append(12*mm)  # Committee section header
    for _ in range(len(committee_items)):
        row_heights.append(14*mm)
    row_heights.append(14*mm)  # Total row

    main_table = Table(table_data, colWidths=col_widths, rowHeights=row_heights)

    # Apply enhanced styling with dynamic row indices
    main_table.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.75, colors.HexColor('#404040')),

        ('BACKGROUND', (0, 0), (-1, 1), colors.HexColor('#1e3a8a')),
        ('TEXTCOLOR', (0, 0), (-1, 1), colors.white),
        ('TOPPADDING', (0, 0), (-1, 1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, 1), 8),

        ('BACKGROUND', (0, 2), (-1, 2), colors.HexColor('#fef3c7')),
        ('BACKGROUND', (0, comm_hdr_row), (-1, comm_hdr_row), colors.HexColor('#fef3c7')),

        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#dbeafe')),

        ('BACKGROUND', (0, first_crit_row), (2, last_crit_row), colors.HexColor('#e0f2fe')),

        ('SPAN', (4, 0), (6, 0)),
        ('SPAN', (0, first_crit_row), (0, last_crit_row)),
        ('SPAN', (1, first_crit_row), (1, last_crit_row)),
        ('SPAN', (2, first_crit_row), (2, last_crit_row)),

        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),

        ('LEFTPADDING', (0, 0), (-1, -1), 2),
        ('RIGHTPADDING', (0, 0), (-1, -1), 2),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, 1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, 1), 6),

        ('LINEABOVE', (0, 2), (-1, 2), 1.5, colors.HexColor('#666666')),
        ('LINEABOVE', (0, comm_hdr_row), (-1, comm_hdr_row), 1.5, colors.HexColor('#666666')),
        ('LINEABOVE', (0, -1), (-1, -1), 2, colors.HexColor('#1e3a8a')),
    ]))
    
    elements.append(main_table)
    elements.append(Spacer(1, 10))

    if review_feedback:
        fb_box = Table(
            [[Paragraph(f"<b>Faculty Guide Feedback:</b> {review_feedback}", ParagraphStyle('fb', fontSize=8.5, leading=11))]],
            colWidths=[184*mm]
        )
        fb_box.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
            ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ]))
        elements.append(fb_box)
        elements.append(Spacer(1, 12))
    else:
        elements.append(Spacer(1, 6))
    
    # Professional signature section - smaller to fit on single page
    sig_data = [[
        'Project coordinator', 'Chairperson\n(Member – 1)', 'Member – 2', 'Guide'
    ]]
    
    sig_table = Table(sig_data, colWidths=[45*mm, 45*mm, 45*mm, 45*mm])
    sig_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'BOTTOM'),
        ('TOPPADDING', (0, 0), (-1, -1), 20),  # Reduced padding
        ('LINEABOVE', (0, 0), (-1, -1), 1, colors.black),
    ]))
    
    elements.append(sig_table)
    
    # Build the beautiful PDF
    doc.build(elements)
    buffer.seek(0)
    return buffer


def build_summary_pdf(students_evaluations):
    """
    Build a beautifully formatted summary PDF document for all students with college branding
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, 
        pagesize=A4,
        rightMargin=15*mm, 
        leftMargin=15*mm, 
        topMargin=15*mm, 
        bottomMargin=20*mm
    )
    
    elements = []
    styles = getSampleStyleSheet()
    
    # Enhanced custom styles
    college_title_style = ParagraphStyle(
        'CollegeTitle',
        parent=styles['Normal'],
        fontSize=16,
        fontName='Helvetica-Bold',
        alignment=TA_CENTER,
        spaceAfter=4,
        textColor=colors.black
    )
    
    affiliation_style = ParagraphStyle(
        'Affiliation',
        parent=styles['Normal'],
        fontSize=11,
        fontName='Helvetica',
        alignment=TA_CENTER,
        spaceAfter=4,
        textColor=colors.darkblue
    )
    
    department_style = ParagraphStyle(
        'Department',
        parent=styles['Normal'],
        fontSize=12,
        fontName='Helvetica-Bold',
        alignment=TA_CENTER,
        spaceAfter=10,
        textColor=colors.black
    )
    
    title_style = ParagraphStyle(
        'Title',
        parent=styles['Normal'],
        fontSize=18,
        fontName='Helvetica-Bold',
        alignment=TA_CENTER,
        spaceAfter=12,
        textColor=colors.darkred
    )
    
    # Header with logo and college info
    header_data = [[
        get_college_logo(),
        Paragraph("<b>GURU NANAK DEV ENGINEERING COLLEGE, BIDAR 585403</b><br/>"
                 "<font size=10>Affiliated to VTU Belagavi & Approved by AICTE New Delhi</font><br/>"
                 "<font size=11><b>Department of Computer Science Engineering</b></font>", college_title_style)
    ]]
    
    header_table = Table(header_data, colWidths=[30*mm, 150*mm])
    header_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (0, 0), 'LEFT'),
        ('ALIGN', (1, 0), (1, 0), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))
    elements.append(header_table)
    
    # Report title
    elements.append(Paragraph("FINAL YEAR PROJECT REVIEW-I SUMMARY REPORT", title_style))
    elements.append(Paragraph(f"Academic Year: 2024-25 | Generated on: {date.today().strftime('%d/%m/%Y')}", affiliation_style))
    elements.append(Spacer(1, 20))
    
    # Summary statistics
    total_students = len(students_evaluations)
    avg_score = sum(ev.total_marks for _, ev in students_evaluations) / total_students if total_students > 0 else 0
    
    stats_data = [[
        f"Total Students: {total_students}",
        f"Average Score: {avg_score:.1f}/100",
        f"Pass Rate: {sum(1 for _, ev in students_evaluations if ev.total_marks >= 50)/total_students*100:.1f}%" if total_students > 0 else "Pass Rate: 0%"
    ]]
    
    stats_table = Table(stats_data, colWidths=[60*mm, 60*mm, 60*mm])
    stats_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('BACKGROUND', (0, 0), (-1, -1), colors.lightyellow),
        ('BOX', (0, 0), (-1, -1), 1, colors.black),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    
    elements.append(stats_table)
    elements.append(Spacer(1, 20))
    
    # Main summary table
    table_data = [
        ['Sl.\nNo.', 'Group\nNo.', 'Seat No.', 'Student Name', 'Project Title', 
         'Literature\n(40)', 'Problem\n(20)', 'Presentation\n(20)', 'Q&A\n(20)', 'Total\n(100)', 'Grade']
    ]
    
    # Add student data with proper formatting
    for idx, (student, evaluation) in enumerate(students_evaluations, 1):
        # Calculate grade
        total = evaluation.total_marks or 0
        if total >= 80:
            grade = 'A'
        elif total >= 70:
            grade = 'B'
        elif total >= 60:
            grade = 'C'
        elif total >= 50:
            grade = 'D'
        else:
            grade = 'F'
            
        # Wrap long project titles in same column (2 lines)
        project_title = student.project_title or ""
        if len(project_title) > 35:  # If longer than column width
            # Find natural break point
            mid_point = 35
            break_point = mid_point
            
            # Look backwards for space, comma, etc.
            for i in range(mid_point, max(0, mid_point - 10), -1):
                if i < len(project_title) and project_title[i] in [' ', ',', '-', ':', '.']:
                    break_point = i + (1 if project_title[i] != '-' else 0)
                    break
            
            # Create wrapped title using Paragraph for proper line breaks
            line1 = project_title[:break_point].strip()
            line2 = project_title[break_point:].strip()
            
            # If second line is still too long, truncate it
            if len(line2) > 35:
                line2 = line2[:32] + "..."
            
            # Create paragraph with line breaks  
            project_title_para = Paragraph(f"<font size=7>{line1}<br/>{line2}</font>", 
                                         ParagraphStyle('ProjectTitle', fontSize=7, leading=9))
        else:
            # Short title - use as is
            project_title_para = project_title
            
        table_data.append([
            str(idx),
            student.group_no or "-",
            student.seat_no,
            student.name,
            project_title_para,  # Use paragraph for wrapped titles
            str(evaluation.literature_survey or 0),
            str(evaluation.problem_identification or 0),
            str(evaluation.presentation or 0),
            str(evaluation.question_answer or 0),
            str(total),
            grade
        ])
    
    # Create table with optimized widths for A4 and dynamic row heights
    col_widths = [10*mm, 12*mm, 18*mm, 35*mm, 45*mm, 12*mm, 12*mm, 16*mm, 12*mm, 12*mm, 12*mm]
    summary_table = Table(table_data, colWidths=col_widths, repeatRows=1, rowHeights=None)  # Allow dynamic row heights
    
    # Apply beautiful styling
    summary_table.setStyle(TableStyle([
        # Header styling
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 9),
        ('BACKGROUND', (0, 0), (-1, 0), colors.darkblue),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        ('VALIGN', (0, 0), (-1, 0), 'MIDDLE'),
        
        # Data styling
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('ALIGN', (0, 1), (0, -1), 'CENTER'),    # Serial number
        ('ALIGN', (1, 1), (2, -1), 'CENTER'),    # Group and seat
        ('ALIGN', (3, 1), (4, -1), 'LEFT'),      # Name and project
        ('ALIGN', (5, 1), (-1, -1), 'CENTER'),   # Marks and grade
        ('VALIGN', (0, 1), (-1, -1), 'MIDDLE'),
        
        # Alternating row colors
        ('BACKGROUND', (0, 1), (-1, -1), colors.white),
        
        # Grid and borders
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('LINEBELOW', (0, 0), (-1, 0), 2, colors.darkblue),
        
        # Padding - extra for project title column
        ('LEFTPADDING', (0, 0), (-1, -1), 3),
        ('RIGHTPADDING', (0, 0), (-1, -1), 3),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        # Extra padding for project title column to accommodate wrapped text
        ('TOPPADDING', (4, 1), (4, -1), 2),
        ('BOTTOMPADDING', (4, 1), (4, -1), 2),
        
        # Special formatting for grades
        ('FONTNAME', (-1, 1), (-1, -1), 'Helvetica-Bold'),
    ]))
    
    # Add alternating row colors
    for i in range(1, len(table_data)):
        if i % 2 == 0:
            summary_table.setStyle(TableStyle([
                ('BACKGROUND', (0, i), (-1, i), colors.lightgrey)
            ]))
    
    elements.append(summary_table)
    elements.append(Spacer(1, 30))
    
    # Footer with summary statistics
    footer_style = ParagraphStyle(
        'Footer',
        parent=styles['Normal'],
        fontSize=10,
        fontName='Helvetica',
        alignment=TA_CENTER,
        textColor=colors.darkblue
    )
    
    elements.append(Paragraph(
        f"Report Generated on {date.today().strftime('%d/%m/%Y')} | "
        f"Total Students Evaluated: {total_students} | "
        f"Class Average: {avg_score:.1f}/100",
        footer_style
    ))
    
    # Build PDF
    doc.build(elements)
    buffer.seek(0)
    return buffer
