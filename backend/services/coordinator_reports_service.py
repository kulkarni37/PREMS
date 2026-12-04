import io
from datetime import date
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.units import mm
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

from services.comprehensive_pdf_template import get_college_logo


def _init_report_story(report_title, department='Computer Science & Engineering', academic_year='2026-27'):
    """Builds the standard GNDEC institutional header and metadata block for Coordinator PDF reports."""
    styles = getSampleStyleSheet()

    college_title_style = ParagraphStyle(
        'RepCollegeTitle',
        parent=styles['Normal'],
        fontSize=12.5,
        fontName='Helvetica-Bold',
        alignment=TA_CENTER,
        leading=15,
        spaceAfter=4,
    )
    title_style = ParagraphStyle(
        'RepMainTitle',
        parent=styles['Normal'],
        fontSize=13.5,
        fontName='Helvetica-Bold',
        alignment=TA_CENTER,
        textColor=colors.HexColor('#003366'),
        spaceAfter=4,
        leading=17,
    )
    subtitle_style = ParagraphStyle(
        'RepSubTitle',
        parent=styles['Normal'],
        fontSize=9,
        fontName='Helvetica',
        alignment=TA_CENTER,
        textColor=colors.HexColor('#475569'),
        spaceAfter=10,
    )
    section_heading_style = ParagraphStyle(
        'RepSectionHeading',
        parent=styles['Normal'],
        fontSize=11,
        fontName='Helvetica-Bold',
        alignment=TA_LEFT,
        textColor=colors.HexColor('#1e3a8a'),
        spaceBefore=8,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        'RepBody',
        parent=styles['Normal'],
        fontSize=9,
        fontName='Helvetica',
        alignment=TA_LEFT,
        leading=12,
    )
    empty_style = ParagraphStyle(
        'RepEmpty',
        parent=styles['Normal'],
        fontSize=10,
        fontName='Helvetica-Bold',
        alignment=TA_CENTER,
        textColor=colors.HexColor('#64748b'),
        spaceBefore=14,
        spaceAfter=14,
    )

    story = []
    dept_label = department or 'Computer Science & Engineering'
    acad_label = (academic_year or '2026-27').replace('–', '-')

    header_data = [[
        get_college_logo(),
        Paragraph(
            "<b>GURU NANAK DEV ENGINEERING COLLEGE, BIDAR 585403</b><br/>"
            "<font size=9>Affiliated to VTU Belagavi &amp; Approved by AICTE New Delhi</font><br/>"
            f"<font size=10><b>Department of {dept_label}</b></font>",
            college_title_style
        ),
    ]]
    header_table = Table(header_data, colWidths=[28 * mm, 152 * mm])
    header_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (0, 0), 'LEFT'),
        ('ALIGN', (1, 0), (1, 0), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 6))

    meta_table = Table(
        [[f"Academic Year: {acad_label}", f"Generated on: {date.today().strftime('%d %b %Y')}"]],
        colWidths=[90 * mm, 90 * mm],
    )
    meta_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#334155')),
        ('ALIGN', (0, 0), (0, 0), 'LEFT'),
        ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
        ('LINEBELOW', (0, 0), (-1, 0), 0.75, colors.HexColor('#cbd5e1')),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 5),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 10))

    story.append(Paragraph(f"<b>{report_title.upper()}</b>", title_style))
    story.append(Paragraph("PRMES Coordinator Portal — Official Database-Generated Academic Report", subtitle_style))

    return story, {
        'section': section_heading_style,
        'body': body_style,
        'empty': empty_style,
    }


def _styled_table(rows, col_widths):
    """Creates a clean ReportLab table with dark navy header and alternating row backgrounds."""
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    style_cmds = [
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e3a8a')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 8.5),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]
    for r_idx in range(1, len(rows)):
        bg = colors.HexColor('#f8fafc') if r_idx % 2 == 1 else colors.white
        style_cmds.append(('BACKGROUND', (0, r_idx), (-1, r_idx), bg))
    table.setStyle(TableStyle(style_cmds))
    return table


def _append_signatures(story):
    story.append(Spacer(1, 24))
    sig_style = ParagraphStyle('RepSig', fontSize=9, alignment=TA_CENTER, leading=12)
    sig_table = Table(
        [[
            Paragraph("__________________________<br/><b>Project Coordinator</b>", sig_style),
            Paragraph("__________________________<br/><b>Head of Department</b>", sig_style),
        ]],
        colWidths=[90 * mm, 90 * mm],
    )
    sig_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    story.append(sig_table)


def _render_pdf(story):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=12 * mm,
        bottomMargin=15 * mm,
    )
    doc.build(story)
    buffer.seek(0)
    return buffer


def _cell(text, align=TA_LEFT, bold=False, size=8):
    font_name = 'Helvetica-Bold' if bold else 'Helvetica'
    st = ParagraphStyle('Cell', fontName=font_name, fontSize=size, alignment=align, leading=10.5)
    safe = str(text if text is not None else '—').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    return Paragraph(safe, st)


def build_project_progress_pdf(teams_data, batch_stages, summary, department='Computer Science & Engineering', academic_year='2026-27'):
    story, st = _init_report_story('Project Progress Report', department=department, academic_year=academic_year)

    # 1. Summary KPIs
    story.append(Paragraph("1. Batch Progress Summary", st['section']))
    sum_rows = [
        [_cell('Total Teams', TA_CENTER, True), _cell('Active Projects', TA_CENTER, True), _cell('Completed Projects', TA_CENTER, True), _cell('Average Progress', TA_CENTER, True)],
        [_cell(summary['total_teams'], TA_CENTER, True, 9), _cell(summary['active_projects'], TA_CENTER, True, 9), _cell(summary['completed_projects'], TA_CENTER, True, 9), _cell(f"{summary['avg_progress']}%", TA_CENTER, True, 9)],
    ]
    story.append(_styled_table(sum_rows, [45 * mm, 45 * mm, 45 * mm, 45 * mm]))
    story.append(Spacer(1, 10))

    # 2. 8 Canonical Batch Stages
    story.append(Paragraph("2. Stage-Wise Batch Completion Overview", st['section']))
    stage_rows = [[
        _cell('Stage', TA_LEFT, True),
        _cell('Teams Completed / Reached', TA_CENTER, True),
        _cell('Total Teams', TA_CENTER, True),
        _cell('Completion Rate', TA_CENTER, True),
    ]]
    for s in batch_stages:
        pct = round((s['count'] / s['total']) * 100) if s['total'] > 0 else 0
        stage_rows.append([
            _cell(s['label'], TA_LEFT, True),
            _cell(s['count'], TA_CENTER),
            _cell(s['total'], TA_CENTER),
            _cell(f"{pct}%", TA_CENTER, True),
        ])
    story.append(_styled_table(stage_rows, [65 * mm, 45 * mm, 35 * mm, 35 * mm]))
    story.append(Spacer(1, 12))

    # 3. Team-by-Team Progress Table
    story.append(Paragraph("3. Team-Wise Project Progress & Pending Milestones", st['section']))
    if not teams_data:
        story.append(Paragraph("No project teams registered in the database yet.", st['empty']))
    else:
        t_rows = [[
            _cell('#', TA_CENTER, True),
            _cell('Team ID', TA_LEFT, True),
            _cell('Project Title & Domain', TA_LEFT, True),
            _cell('Guide', TA_LEFT, True),
            _cell('Current Stage', TA_CENTER, True),
            _cell('Progress', TA_CENTER, True),
            _cell('Pending Milestones', TA_LEFT, True),
        ]]
        for idx, t in enumerate(teams_data, 1):
            title_dom = f"{t['title']}\n({t['domain']})"
            t_rows.append([
                _cell(idx, TA_CENTER),
                _cell(t['team_id'], TA_LEFT, True, 7.5),
                _cell(title_dom, TA_LEFT, False, 7.5),
                _cell(t['guide'], TA_LEFT, False, 7.5),
                _cell(t['stage'], TA_CENTER, False, 7.5),
                _cell(f"{t['progress']}%", TA_CENTER, True),
                _cell(t['pending_milestones'], TA_LEFT, False, 7.5),
            ])
        story.append(_styled_table(t_rows, [8 * mm, 28 * mm, 42 * mm, 26 * mm, 24 * mm, 16 * mm, 36 * mm]))

    _append_signatures(story)
    return _render_pdf(story)


def build_guide_allocation_pdf(guides_data, pending_teams, summary, department='Computer Science & Engineering', academic_year='2026-27'):
    story, st = _init_report_story('Guide Allocation Report', department=department, academic_year=academic_year)

    story.append(Paragraph("1. Faculty Guide Allocation Summary", st['section']))
    sum_rows = [
        [_cell('Total Guides', TA_CENTER, True), _cell('Assigned Teams', TA_CENTER, True), _cell('Available Slots', TA_CENTER, True), _cell('Pending Allocations', TA_CENTER, True)],
        [_cell(summary['total_guides'], TA_CENTER, True, 9), _cell(summary['assigned_teams'], TA_CENTER, True, 9), _cell(summary['available_slots'], TA_CENTER, True, 9), _cell(summary['pending_allocations'], TA_CENTER, True, 9)],
    ]
    story.append(_styled_table(sum_rows, [45 * mm, 45 * mm, 45 * mm, 45 * mm]))
    story.append(Spacer(1, 10))

    story.append(Paragraph("2. Faculty Guide Workload & Domain Specializations", st['section']))
    if not guides_data:
        story.append(Paragraph("No active faculty guides registered in the database yet.", st['empty']))
    else:
        g_rows = [[
            _cell('#', TA_CENTER, True),
            _cell('Faculty Guide', TA_LEFT, True),
            _cell('Domain Preferences (P1 / P2 / P3)', TA_LEFT, True),
            _cell('Assigned Teams', TA_LEFT, True),
            _cell('Workload', TA_CENTER, True),
            _cell('Status', TA_CENTER, True),
        ]]
        for idx, g in enumerate(guides_data, 1):
            prefs_text = f"P1: {g.get('p1') or '—'}\nP2: {g.get('p2') or '—'}\nP3: {g.get('p3') or '—'}"
            assigned_list = ', '.join(g.get('assigned_team_ids', [])) or 'None'
            g_rows.append([
                _cell(idx, TA_CENTER),
                _cell(f"{g['name']}\n{g['email']}", TA_LEFT, False, 7.5),
                _cell(prefs_text, TA_LEFT, False, 7.5),
                _cell(assigned_list, TA_LEFT, False, 7.5),
                _cell(f"{g['assignedCount']} / {g['capacity']}", TA_CENTER, True),
                _cell(g['status'], TA_CENTER, True),
            ])
        story.append(_styled_table(g_rows, [8 * mm, 38 * mm, 54 * mm, 38 * mm, 20 * mm, 22 * mm]))

    story.append(Spacer(1, 12))
    story.append(Paragraph("3. Teams Pending Guide Allocation", st['section']))
    if not pending_teams:
        story.append(Paragraph("All teams with a selected project domain currently have an assigned faculty guide.", st['body']))
    else:
        p_rows = [[
            _cell('Team ID', TA_LEFT, True),
            _cell('Project Title', TA_LEFT, True),
            _cell('Selected Domain', TA_LEFT, True),
            _cell('Reason / Status', TA_LEFT, True),
        ]]
        for pt in pending_teams:
            p_rows.append([
                _cell(pt['team_id'], TA_LEFT, True, 7.5),
                _cell(pt['title'], TA_LEFT, False, 7.5),
                _cell(pt['domain'], TA_LEFT, False, 7.5),
                _cell(pt['reason'], TA_LEFT, False, 7.5),
            ])
        story.append(_styled_table(p_rows, [32 * mm, 48 * mm, 42 * mm, 58 * mm]))

    _append_signatures(story)
    return _render_pdf(story)


def build_review_completion_pdf(stage_rows_data, team_matrix, doc_summary, department='Computer Science & Engineering', academic_year='2026-27'):
    story, st = _init_report_story('Review Completion Rate Report', department=department, academic_year=academic_year)

    story.append(Paragraph("1. Department Review & Submission Metrics", st['section']))
    sum_rows = [
        [
            _cell('Total Teams', TA_CENTER, True),
            _cell('Pending Evaluations', TA_CENTER, True),
            _cell('Approved Docs', TA_CENTER, True),
            _cell('Rejected Docs', TA_CENTER, True),
            _cell('Marks Recorded', TA_CENTER, True),
        ],
        [
            _cell(doc_summary['total_teams'], TA_CENTER, True, 9),
            _cell(doc_summary['pending_evaluations'], TA_CENTER, True, 9),
            _cell(doc_summary['approved_docs'], TA_CENTER, True, 9),
            _cell(doc_summary['rejected_docs'], TA_CENTER, True, 9),
            _cell(doc_summary['total_marks'], TA_CENTER, True, 9),
        ],
    ]
    story.append(_styled_table(sum_rows, [36 * mm, 36 * mm, 36 * mm, 36 * mm, 36 * mm]))
    story.append(Spacer(1, 10))

    story.append(Paragraph("2. Stage-Wise Review Completion Rates", st['section']))
    s_rows = [[
        _cell('Review Stage', TA_LEFT, True),
        _cell('Approved', TA_CENTER, True),
        _cell('Pending', TA_CENTER, True),
        _cell('Rejected', TA_CENTER, True),
        _cell('Open', TA_CENTER, True),
        _cell('Locked', TA_CENTER, True),
        _cell('Completion %', TA_CENTER, True),
    ]]
    for sr in stage_rows_data:
        s_rows.append([
            _cell(sr['stage'], TA_LEFT, True, 7.5),
            _cell(sr['approved'], TA_CENTER),
            _cell(sr['pending'], TA_CENTER),
            _cell(sr['rejected'], TA_CENTER),
            _cell(sr['open'], TA_CENTER),
            _cell(sr['locked'], TA_CENTER),
            _cell(f"{sr['completion_pct']}%", TA_CENTER, True),
        ])
    story.append(_styled_table(s_rows, [56 * mm, 20 * mm, 20 * mm, 20 * mm, 18 * mm, 20 * mm, 26 * mm]))
    story.append(Spacer(1, 12))

    story.append(Paragraph("3. Team-Wise Review Status Matrix", st['section']))
    if not team_matrix:
        story.append(Paragraph("No review status or evaluation records found in the database yet.", st['empty']))
    else:
        m_rows = [[
            _cell('Team ID', TA_LEFT, True),
            _cell('Project Title', TA_LEFT, True),
            _cell('P1 Review 1', TA_CENTER, True),
            _cell('P1 Review 2', TA_CENTER, True),
            _cell('P2 Review 1', TA_CENTER, True),
            _cell('P2 Review 2', TA_CENTER, True),
        ]]
        for tm in team_matrix:
            m_rows.append([
                _cell(tm['team_id'], TA_LEFT, True, 7.5),
                _cell(tm['title'], TA_LEFT, False, 7.5),
                _cell(tm['p1r1'], TA_CENTER, False, 7.5),
                _cell(tm['p1r2'], TA_CENTER, False, 7.5),
                _cell(tm['p2r1'], TA_CENTER, False, 7.5),
                _cell(tm['p2r2'], TA_CENTER, False, 7.5),
            ])
        story.append(_styled_table(m_rows, [30 * mm, 50 * mm, 25 * mm, 25 * mm, 25 * mm, 25 * mm]))

    _append_signatures(story)
    return _render_pdf(story)


def build_domain_distribution_pdf(domain_rows, summary, department='Computer Science & Engineering', academic_year='2026-27'):
    story, st = _init_report_story('Domain Distribution Report', department=department, academic_year=academic_year)

    story.append(Paragraph("1. Department Domain Summary", st['section']))
    sum_rows = [
        [_cell('Total Teams', TA_CENTER, True), _cell('Total Enrolled Students', TA_CENTER, True), _cell('Active Domains', TA_CENTER, True), _cell('Teams Without Domain', TA_CENTER, True)],
        [_cell(summary['total_teams'], TA_CENTER, True, 9), _cell(summary['total_students'], TA_CENTER, True, 9), _cell(summary['active_domains'], TA_CENTER, True, 9), _cell(summary['unspecified_teams'], TA_CENTER, True, 9)],
    ]
    story.append(_styled_table(sum_rows, [45 * mm, 45 * mm, 45 * mm, 45 * mm]))
    story.append(Spacer(1, 10))

    story.append(Paragraph("2. Domain-Wise Team & Student Distribution", st['section']))
    if summary['total_teams'] == 0:
        story.append(Paragraph("No teams or project domain allocations found in the database yet.", st['empty']))
    else:
        d_rows = [[
            _cell('#', TA_CENTER, True),
            _cell('Project Domain Category', TA_LEFT, True),
            _cell('Teams Count', TA_CENTER, True),
            _cell('Share (%)', TA_CENTER, True),
            _cell('Students Enrolled', TA_CENTER, True),
            _cell('Assigned Team Numbers', TA_LEFT, True),
        ]]
        for idx, dr in enumerate(domain_rows, 1):
            d_rows.append([
                _cell(idx, TA_CENTER),
                _cell(dr['domain'], TA_LEFT, True, 8),
                _cell(dr['teams_count'], TA_CENTER, True),
                _cell(f"{dr['share_pct']}%", TA_CENTER),
                _cell(dr['students_count'], TA_CENTER),
                _cell(', '.join(dr['team_ids']) if dr['team_ids'] else '—', TA_LEFT, False, 7.5),
            ])
        story.append(_styled_table(d_rows, [8 * mm, 52 * mm, 22 * mm, 20 * mm, 26 * mm, 52 * mm]))

    _append_signatures(story)
    return _render_pdf(story)
