from datetime import datetime
from flask import Blueprint, request, jsonify, send_file, Response
import csv
import io

from database.db import db
from models import (
    User, Team, TeamMember, DocumentSubmission, ReviewStatus,
    Department, StudentReviewMark, Notification, AcademicCalendarEvent,
    GuideAllocation
)
from services.auth_guard import hod_required
from services.comprehensive_pdf_template import build_comprehensive_pdf
from routes.admin_routes import (
    _get_department_teams,
    _build_domain_stats_list,
    _build_domain_details_payload,
)

hod_bp = Blueprint('hod', __name__, url_prefix='/api/hod')


def _require_password_changed(hod_user):
    """Return a 403 JSON response tuple if the HOD still must replace their temporary password."""
    if bool(getattr(hod_user, 'must_change_password', False)):
        return jsonify({
            'success': False,
            'password_change_required': True,
            'message': 'You must change your temporary password on first login before accessing department resources.'
        }), 403
    return None


@hod_bp.route('/change-password', methods=['POST'])
@hod_required
def change_hod_password():
    """
    POST /api/hod/change-password
    Allows the authenticated HOD to replace their temporary password with a personal password.
    """
    hod_user = request.current_hod_user
    data = request.get_json() or {}
    current_password = str(data.get('current_password') or '')
    new_password = str(data.get('new_password') or '')
    confirm_password = data.get('confirm_password')

    if not current_password or not new_password:
        return jsonify({
            'success': False,
            'message': 'Current password and new password are required.'
        }), 400

    pw_trimmed = current_password.strip(' \t\r\n\u00a0')
    if not (hod_user.check_password(current_password) or (pw_trimmed != current_password and hod_user.check_password(pw_trimmed))):
        return jsonify({
            'success': False,
            'message': 'Current temporary password is incorrect.'
        }), 401

    effective_new = new_password.strip(' \t\r\n\u00a0')
    if len(effective_new) < 8:
        return jsonify({
            'success': False,
            'message': 'New password must be at least 8 characters long.'
        }), 400

    if effective_new == pw_trimmed:
        return jsonify({
            'success': False,
            'message': 'New password must be different from your temporary password.'
        }), 400

    if confirm_password is not None and str(confirm_password).strip(' \t\r\n\u00a0') != effective_new:
        return jsonify({
            'success': False,
            'message': 'New password and confirm password do not match.'
        }), 400

    hod_user.set_password(effective_new)
    hod_user.must_change_password = False
    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Password updated successfully. You now have full access to your HOD Portal.',
        'user': hod_user.to_dict(),
    }), 200


@hod_bp.route('/dashboard', methods=['GET'])
@hod_required
def get_hod_dashboard():
    """
    GET /api/hod/dashboard
    Returns 100% database-driven department data strictly scoped to the logged-in HOD's department_id.
    """
    from routes.student_routes import ALLOWED_DOC_TYPES
    from routes.guide_routes import (
        get_stage_document_approval_state,
        get_stage_marks_completion_state,
    )

    hod_user = request.current_hod_user
    dept = Department.query.get(hod_user.department_id)
    if not dept:
        return jsonify({'success': False, 'message': 'Assigned department record not found.'}), 404

    if bool(getattr(hod_user, 'must_change_password', False)):
        return jsonify({
            'success': True,
            'password_change_required': True,
            'hod': hod_user.to_dict(),
            'department': {
                'id': dept.id,
                'name': dept.department_name,
                'code': dept.department_code,
                'status': dept.status or 'Active',
            },
        }), 200

    dept_users = User.query.filter_by(department_id=dept.id).order_by(User.full_name.asc()).all()

    students_list = []
    guides_list = []
    coordinators_list = []

    for u in dept_users:
        if u.has_role('STUDENT') or u.has_role('TEAM_LEADER') or u.role in ('STUDENT', 'TEAM_LEADER'):
            students_list.append({
                'id': u.id,
                'student_id': u.student_id,
                'full_name': u.full_name or 'Student',
                'usn': u.usn or u.student_id or '—',
                'email': u.email or '',
                'semester': u.semester or '—',
                'section': u.section or '—',
                'role': 'TEAM_LEADER' if (u.role == 'TEAM_LEADER' or u.has_role('TEAM_LEADER')) else 'STUDENT',
                'status': u.status or 'Active',
            })
        if u.role == 'GUIDE' or u.has_role('GUIDE'):
            prefs = u.get_specialization_preferences() if hasattr(u, 'get_specialization_preferences') else []
            spec_str = prefs[0] if prefs else (u.specialization or 'General')
            assigned_teams = Team.query.filter(
                Team.guide_id == u.id,
                Team.status.notin_(['Inactive', 'Dissolved'])
            ).all()
            guides_list.append({
                'id': u.id,
                'faculty_id': u.student_id,
                'full_name': u.full_name or 'Faculty Guide',
                'email': u.email or '',
                'designation': u.designation or 'Faculty Guide',
                'specialization': spec_str,
                'preferences': prefs,
                'assigned_teams_count': len(assigned_teams),
                'assigned_team_codes': [t.team_id for t in assigned_teams],
                'capacity': 3,
                'status': u.status or 'Active',
            })
        if u.role == 'COORDINATOR' or u.has_role('COORDINATOR'):
            coordinators_list.append({
                'id': u.id,
                'full_name': u.full_name,
                'email': u.email,
                'status': u.status or 'Active',
            })

    dept_teams = _get_department_teams(dept.id)

    STAGE_DEFS = [
        (1, 1, 'P1R1', 'Phase 1 – Review 1', 'Synopsis'),
        (1, 2, 'P1R2', 'Phase 1 – Review 2', 'Project Report + Project PPT'),
        (2, 1, 'P2R1', 'Phase 2 – Review 1', 'Project PPT'),
        (2, 2, 'P2R2', 'Phase 2 – Review 2', 'Final Project Report + Final Project PPT'),
    ]

    stage_aggregates = {
        key: {
            'stage_key': key,
            'phase_number': p,
            'review_number': r,
            'title': title,
            'required_docs': req_docs,
            'total_teams': len(dept_teams),
            'submitted_count': 0,
            'approved_count': 0,
            'evaluated_count': 0,
        }
        for p, r, key, title, req_docs in STAGE_DEFS
    }

    projects_list = []
    pending_teams_list = []
    active_projects_count = 0
    completed_projects_count = 0
    pending_guide_count = 0

    for t in dept_teams:
        leader_user = User.query.get(t.leader_id) if t.leader_id else None
        alloc_obj = GuideAllocation.query.filter_by(team_id=t.id).order_by(
            GuideAllocation.allocated_at.desc(), GuideAllocation.id.desc()
        ).first()
        eff_guide_id = None
        if alloc_obj and alloc_obj.status == 'ALLOCATED' and alloc_obj.guide_id:
            eff_guide_id = alloc_obj.guide_id
        elif (not alloc_obj or alloc_obj.status != 'PENDING') and t.guide_id:
            eff_guide_id = t.guide_id
        guide_user = User.query.get(eff_guide_id) if eff_guide_id else None
        alloc_status = 'ALLOCATED' if guide_user else (alloc_obj.status if alloc_obj else 'PENDING')
        if not guide_user:
            pending_guide_count += 1
            pending_teams_list.append({
                'id': t.id,
                'team_id': t.team_id,
                'title': t.title or 'Untitled Project Team',
                'domain': t.domain or 'Unassigned Domain',
                'leader_name': leader_user.full_name if leader_user else 'Team Leader',
                'leader_usn': (leader_user.usn or leader_user.student_id) if leader_user else '—',
                'members_count': len(t.members) if t.members else 0,
                'allocation_status': alloc_status,
                'note': 'Awaiting eligible faculty guide in domain' if (t.domain and t.domain.strip()) else 'Domain not selected yet',
            })

        r_map = {(rv.phase_number, rv.review_number): rv for rv in (t.reviews or [])}
        team_docs = DocumentSubmission.query.filter_by(team_id=t.id).order_by(
            DocumentSubmission.created_at.desc(), DocumentSubmission.id.desc()
        ).all()

        completed_stages = 0
        team_reviews = []
        for p, r, key, title, req_docs in STAGE_DEFS:
            r_obj = r_map.get((p, r))
            stage_docs_ok, _latest_docs = get_stage_document_approval_state(t.id, p, r)
            m_state = get_stage_marks_completion_state(t, p, r, review_obj=r_obj, stage_docs_approved=stage_docs_ok)
            stage_docs = [d for d in team_docs if ALLOWED_DOC_TYPES.get(d.doc_type, (None, None)) == (p, r)]
            raw_status = r_obj.status if r_obj else 'LOCKED'

            if m_state['marks_completed']:
                eval_status = 'Evaluated'
                completed_stages += 1
                stage_aggregates[key]['submitted_count'] += 1
                stage_aggregates[key]['approved_count'] += 1
                stage_aggregates[key]['evaluated_count'] += 1
            elif stage_docs_ok or raw_status == 'DOCUMENT_APPROVED':
                eval_status = 'Marks Pending'
                stage_aggregates[key]['submitted_count'] += 1
                stage_aggregates[key]['approved_count'] += 1
            elif stage_docs or raw_status in ('SUBMITTED', 'UNDER_REVIEW'):
                eval_status = 'Submitted'
                stage_aggregates[key]['submitted_count'] += 1
            else:
                eval_status = 'Open' if raw_status == 'OPEN' else 'Locked'

            team_reviews.append({
                'stage_key': key,
                'title': title,
                'evaluation_status': eval_status,
                'marks': m_state['awarded_marks'],
            })

        is_done = (completed_stages == 4) or (t.status == 'Completed')
        if is_done:
            completed_projects_count += 1
            proj_status = 'Completed'
        else:
            if (t.status or 'Active') != 'Inactive':
                active_projects_count += 1
            proj_status = t.status or 'Active'

        projects_list.append({
            'id': t.id,
            'team_id': t.team_id,
            'title': t.title or 'Untitled Project Team',
            'domain': t.domain or 'Unassigned Domain',
            'leader': leader_user.full_name if leader_user else 'Team Leader',
            'leader_name': leader_user.full_name if leader_user else 'Team Leader',
            'leader_usn': (leader_user.usn or leader_user.student_id) if leader_user else '—',
            'guide': guide_user.full_name if guide_user else 'Pending Allocation',
            'guide_name': guide_user.full_name if guide_user else 'Pending Allocation',
            'guide_id': guide_user.id if guide_user else None,
            'allocation_status': alloc_status,
            'matched_preference': alloc_obj.matched_preference if (alloc_obj and guide_user) else None,
            'stage': t.current_stage or 'Team Registration',
            'status': proj_status,
            'members_count': len(t.members) if t.members else 0,
            'members': [m.to_dict() for m in (t.members or [])],
            'documents': [d.to_dict() for d in team_docs],
            'reviews': team_reviews,
        })

    review_progress_list = []
    for _, _, key, _, _ in STAGE_DEFS:
        agg = stage_aggregates[key]
        tot = agg['total_teams']
        if tot == 0:
            agg['overall_status'] = 'No Projects'
        elif agg['evaluated_count'] == tot:
            agg['overall_status'] = 'Completed'
        elif agg['submitted_count'] > 0 or agg['approved_count'] > 0 or agg['evaluated_count'] > 0:
            agg['overall_status'] = 'In Progress'
        else:
            agg['overall_status'] = 'Pending'
        review_progress_list.append(agg)

    notifs = Notification.query.filter_by(user_id=hod_user.id).order_by(Notification.created_at.desc()).limit(30).all()
    events = AcademicCalendarEvent.query.filter(
        (AcademicCalendarEvent.department_id == dept.id) |
        (AcademicCalendarEvent.department_id.is_(None))
    ).order_by(AcademicCalendarEvent.event_date.asc()).all()

    return jsonify({
        'success': True,
        'password_change_required': False,
        'hod': hod_user.to_dict(),
        'department': {
            'id': dept.id,
            'name': dept.department_name,
            'code': dept.department_code,
            'status': dept.status or 'Active',
            'total_students': len(students_list),
            'total_faculty': len(guides_list),
            'total_coordinators': len(coordinators_list),
            'total_projects': len(projects_list),
            'total_active_projects': active_projects_count,
            'total_completed_projects': completed_projects_count,
            'pending_allocations': pending_guide_count,
        },
        'students': students_list,
        'faculty_guides': guides_list,
        'coordinators': coordinators_list,
        'projects': projects_list,
        'pending_teams': pending_teams_list,
        'domains': _build_domain_stats_list(dept.id),
        'review_progress': review_progress_list,
        'notifications': [n.to_dict() for n in notifs],
        'calendar_events': [e.to_calendar_dict() for e in events],
    }), 200


@hod_bp.route('/domains', methods=['GET'])
@hod_required
def get_hod_domains():
    """Return predefined project domains with real team counts for the logged-in HOD's department."""
    hod_user = request.current_hod_user
    blocked = _require_password_changed(hod_user)
    if blocked:
        return blocked
    dept = Department.query.get(hod_user.department_id)
    if not dept:
        return jsonify({'success': False, 'message': 'Assigned department record not found.'}), 404
    return jsonify({
        'success': True,
        'department_id': dept.id,
        'department_name': dept.department_name,
        'department_code': dept.department_code,
        'domains': _build_domain_stats_list(dept.id),
    }), 200


@hod_bp.route('/domains/details', methods=['GET'])
@hod_required
def get_hod_domain_details():
    """
    GET /api/hod/domains/details?domain=<name>
    Strictly scoped to the logged-in HOD's department_id.
    """
    hod_user = request.current_hod_user
    blocked = _require_password_changed(hod_user)
    if blocked:
        return blocked
    payload, status_code = _build_domain_details_payload(
        request.args.get('domain'),
        dept_id=hod_user.department_id,
    )
    return jsonify(payload), status_code


@hod_bp.route('/students', methods=['GET'])
@hod_required
def get_hod_students():
    """Return students belonging ONLY to the authenticated HOD's assigned department."""
    from services.account_management_service import list_managed_students

    hod_user = request.current_hod_user
    blocked = _require_password_changed(hod_user)
    if blocked:
        return blocked
    payload, code = list_managed_students(
        hod_user,
        search=request.args.get('search', ''),
        dept_filter=request.args.get('department', ''),
        sem_filter=request.args.get('semester', ''),
        status_filter=request.args.get('status', ''),
    )
    return jsonify(payload), code


@hod_bp.route('/students/<int:student_id>/status', methods=['PATCH', 'POST'])
@hod_required
def update_hod_student_status(student_id):
    """HOD safely deactivates or reactivates a Student strictly within their assigned department."""
    from services.account_management_service import update_student_account_status

    hod_user = request.current_hod_user
    blocked = _require_password_changed(hod_user)
    if blocked:
        return blocked
    data = request.get_json(silent=True) or {}
    payload, code = update_student_account_status(
        hod_user,
        student_id,
        new_status=data.get('status'),
        new_leader_id=data.get('new_leader_id'),
    )
    return jsonify(payload), code


@hod_bp.route('/guides', methods=['GET'])
@hod_bp.route('/faculty', methods=['GET'])
@hod_required
def get_hod_guides():
    """Return project guides belonging ONLY to the authenticated HOD's assigned department."""
    from services.account_management_service import list_managed_guides

    hod_user = request.current_hod_user
    blocked = _require_password_changed(hod_user)
    if blocked:
        return blocked
    payload, code = list_managed_guides(
        hod_user,
        search=request.args.get('search', ''),
        dept_filter=request.args.get('department', ''),
        status_filter=request.args.get('status', ''),
    )
    return jsonify(payload), code


@hod_bp.route('/guides/<int:guide_id>/status', methods=['PATCH', 'POST'])
@hod_required
def update_hod_guide_status(guide_id):
    """HOD safely deactivates or reactivates a Project Guide in their department (with active-team reassignment)."""
    from services.account_management_service import update_guide_account_status

    hod_user = request.current_hod_user
    blocked = _require_password_changed(hod_user)
    if blocked:
        return blocked
    data = request.get_json(silent=True) or {}
    payload, code = update_guide_account_status(
        hod_user,
        guide_id,
        new_status=data.get('status'),
        replacement_guide_id=data.get('replacement_guide_id'),
        reassignments=data.get('reassignments'),
    )
    return jsonify(payload), code


@hod_bp.route('/students/<int:target_id>', methods=['DELETE'])
@hod_bp.route('/guides/<int:target_id>', methods=['DELETE'])
@hod_required
def block_hod_permanent_delete(target_id):
    """Explicitly reject permanent account deletion from HOD endpoints."""
    return jsonify({
        'success': False,
        'message': 'Forbidden: Only the System Administrator can permanently delete accounts. HODs may deactivate accounts within their department.'
    }), 403


@hod_bp.route('/reports/comprehensive-pdf', methods=['GET'])
@hod_required
def hod_download_comprehensive_pdf():
    """Export official evaluation PDF report scoped strictly to the logged-in HOD's department."""
    hod_user = request.current_hod_user
    blocked = _require_password_changed(hod_user)
    if blocked:
        return blocked
    dept_team_ids = [t.id for t in _get_department_teams(hod_user.department_id)]
    all_marks = (
        StudentReviewMark.query.filter(StudentReviewMark.team_id.in_(dept_team_ids))
        .order_by(
            StudentReviewMark.phase_number,
            StudentReviewMark.review_number,
            StudentReviewMark.team_id,
            StudentReviewMark.student_id,
        ).all()
        if dept_team_ids
        else []
    )

    all_data = {(p, r): {'guides': {}, 'groups': {}} for p in (1, 2) for r in (1, 2)}
    for mark in all_marks:
        key = (mark.phase_number, mark.review_number)
        if key not in all_data:
            all_data[key] = {'guides': {}, 'groups': {}}
        student = User.query.get(mark.student_id)
        if not student:
            continue
        team = Team.query.get(mark.team_id) if mark.team_id else None
        group_no = team.team_id if team else f"TEAM-{mark.team_id}"
        guide = User.query.get(team.guide_id) if team and team.guide_id else None
        guide_name = guide.full_name if guide else "Not Assigned"

        student.group_no = group_no
        student.seat_no = student.usn or student.student_id or ""
        student.project_guide = guide_name
        student.guide_name = guide_name
        student.project_title = team.title if team else "Project Work"
        mark.total_marks = mark.marks_obtained

        all_data[key]['groups'].setdefault(group_no, []).append((student, mark))

    pdf_buffer = build_comprehensive_pdf(all_data)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(
        pdf_buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f"PRMES_HOD_Department_Report_{timestamp}.pdf",
    )


@hod_bp.route('/reports/export-csv', methods=['GET'])
@hod_required
def hod_export_marks_csv():
    """Export evaluation marks CSV scoped strictly to the logged-in HOD's department."""
    hod_user = request.current_hod_user
    blocked = _require_password_changed(hod_user)
    if blocked:
        return blocked
    dept_team_ids = [t.id for t in _get_department_teams(hod_user.department_id)]
    all_marks = (
        StudentReviewMark.query.filter(StudentReviewMark.team_id.in_(dept_team_ids))
        .order_by(
            StudentReviewMark.team_id,
            StudentReviewMark.phase_number,
            StudentReviewMark.review_number,
            StudentReviewMark.student_id,
        ).all()
        if dept_team_ids
        else []
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        'Team ID', 'Project Title', 'Student Name', 'USN / Seat No',
        'Role In Team', 'Project Guide', 'Phase', 'Review Stage',
        'Criteria 1', 'Criteria 2', 'Criteria 3', 'Criteria 4',
        'Total Marks (Max 100)', 'Evaluation Date'
    ])

    for mark in all_marks:
        student = User.query.get(mark.student_id)
        team = Team.query.get(mark.team_id) if mark.team_id else None
        guide = User.query.get(team.guide_id) if team and team.guide_id else None
        member_record = TeamMember.query.filter_by(team_id=team.id, user_id=student.id).first() if team and student else None
        role_label = member_record.role_in_team if member_record else (
            'LEADER' if team and team.leader_id == (student.id if student else None) else 'MEMBER'
        )
        eval_dt = getattr(mark, 'evaluated_at', None) or mark.updated_at or mark.created_at
        writer.writerow([
            team.team_id if team else '',
            team.title if team else '',
            student.full_name if student else 'Unknown',
            student.usn or student.student_id if student else '',
            role_label,
            guide.full_name if guide else 'Not Assigned',
            f"Phase {mark.phase_number}",
            f"Phase {mark.phase_number} Review {mark.review_number}",
            mark.criteria1 or mark.guide_criteria1 or 0,
            mark.criteria2 or mark.guide_criteria2 or 0,
            mark.criteria3 or mark.guide_criteria3 or 0,
            mark.criteria4 or mark.guide_criteria4 or 0,
            mark.marks_obtained,
            eval_dt.strftime('%Y-%m-%d %H:%M') if eval_dt else '',
        ])

    output.seek(0)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=PRMES_HOD_Marks_Export_{timestamp}.csv"},
    )
