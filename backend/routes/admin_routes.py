from flask import Blueprint, request, jsonify, current_app, send_file, Response
from database.db import db
from models import (
    User, Team, TeamMember, DocumentSubmission, ReviewStatus,
    Notification, DailyDiary, Institution, Department,
    StudentReviewMark, GuideAllocation, UserRole, PastProject,
    Announcement
)
from constants.domains import FIXED_PROJECT_DOMAINS
from services.auth_guard import admin_required
from services.past_project_service import check_project_similarity
from services.pdf_template import build_review1_pdf
from services.comprehensive_pdf_template import build_comprehensive_pdf
from services.evaluation_utils import normalize_header, reverse_engineer_components
from services.upload_helpers import map_excel_columns_to_criteria
from sqlalchemy import text
from datetime import datetime, timezone
import io
import csv
import os

admin_bp = Blueprint('admin', __name__, url_prefix='/api/admin')

def get_authenticated_admin(identifier):
    """
    Lookup Admin user by email or student_id. Fallback to first ADMIN in database if available.
    """
    if identifier:
        ident = str(identifier).strip().lower()
        user = User.query.filter(
            (User.email == ident) |
            (User.student_id == ident.upper())
        ).first()
        if user and (user.role == 'ADMIN' or user.has_role('ADMIN')):
            return user

    # Fallback to any ADMIN user in database
    return User.query.filter_by(role='ADMIN').first()


def _resolve_department_id(raw_dept):
    """Resolve optional department_id (numeric ID or department code) to integer ID, or None."""
    if raw_dept is None:
        return None
    val = str(raw_dept).strip()
    if not val:
        return None
    if val.isdigit():
        return int(val)
    dept = Department.query.filter_by(department_code=val.upper()).first()
    return dept.id if dept else -1


def _get_department_teams(dept_id, all_teams=None):
    """Return teams whose leader or any team member belongs to the given department_id."""
    dept_users = User.query.filter_by(department_id=dept_id).all()
    dept_user_ids = {u.id for u in dept_users}
    teams_pool = all_teams if all_teams is not None else Team.query.order_by(Team.created_at.desc()).all()
    return [
        t for t in teams_pool
        if (t.leader_id in dept_user_ids)
        or any(tm.user_id in dept_user_ids for tm in (t.members or []))
    ]


def _build_real_system_alerts():
    """Derive active system alerts strictly from verified MySQL records."""
    from datetime import date
    from models.review_schedule import ReviewSchedule
    from routes.student_routes import ALLOWED_DOC_TYPES

    alerts = []

    # 1. Pending guide allocations
    pending_alloc_count = Team.query.filter(
        Team.guide_id.is_(None),
        Team.domain.isnot(None),
        Team.domain != '',
        Team.status.notin_(['Inactive', 'Dissolved', 'Completed'])
    ).count()
    if pending_alloc_count > 0:
        alerts.append({
            'id': 'pending-guide-allocations',
            'category': 'Allocation',
            'count': pending_alloc_count,
            'text': f"{pending_alloc_count} project team{'s' if pending_alloc_count != 1 else ''} awaiting automatic guide allocation.",
            'priority': 'Critical' if pending_alloc_count >= 5 else 'Warning',
        })

    # 2. Faculty pending activation / inactive faculty guides
    all_guides = [u for u in User.query.all() if (u.role == 'GUIDE' or u.has_role('GUIDE'))]
    pending_faculty = [
        g for g in all_guides
        if (g.status or '').strip().lower() in ('pending', 'pending activation', 'inactive')
    ]
    if pending_faculty:
        pending_only = sum(1 for g in pending_faculty if 'pending' in (g.status or '').strip().lower())
        inactive_only = len(pending_faculty) - pending_only
        if pending_only > 0 and inactive_only == 0:
            label = f"{pending_only} faculty account{'s' if pending_only != 1 else ''} pending activation."
        elif inactive_only > 0 and pending_only == 0:
            label = f"{inactive_only} faculty guide account{'s' if inactive_only != 1 else ''} currently inactive."
        else:
            label = f"{len(pending_faculty)} faculty accounts pending activation or inactive ({pending_only} pending, {inactive_only} inactive)."
        alerts.append({
            'id': 'faculty-pending-activation',
            'category': 'Account',
            'count': len(pending_faculty),
            'text': label,
            'priority': 'Warning' if pending_only > 0 else 'Normal',
        })

    # 3 & 4. Overdue reviews & missed document deadlines from actual ReviewSchedule deadlines
    today = date.today()
    past_schedules = ReviewSchedule.query.filter(
        ReviewSchedule.review_date < today,
        ReviewSchedule.status != 'Cancelled'
    ).all()

    if past_schedules:
        all_active_teams = Team.query.filter(Team.status.notin_(['Inactive', 'Dissolved'])).all()
        all_users_by_dept = {}
        for u in User.query.all():
            if u.department_id is not None:
                all_users_by_dept.setdefault(u.department_id, set()).add(u.id)

        overdue_review_pairs = set()
        missed_doc_pairs = set()
        max_days_overdue = 0

        for sched in past_schedules:
            days_late = (today - sched.review_date).days
            if sched.department_id is not None:
                dept_uids = all_users_by_dept.get(sched.department_id, set())
                scoped_teams = [
                    t for t in all_active_teams
                    if (t.leader_id in dept_uids) or any(tm.user_id in dept_uids for tm in (t.members or []))
                ]
            else:
                scoped_teams = all_active_teams

            for t in scoped_teams:
                rv = next(
                    (r for r in (t.reviews or [])
                     if r.phase_number == sched.phase_number and r.review_number == sched.review_number),
                    None
                )
                is_completed = rv is not None and rv.status == 'COMPLETED'
                if not is_completed:
                    overdue_review_pairs.add((t.id, sched.phase_number, sched.review_number))
                    if days_late > max_days_overdue:
                        max_days_overdue = days_late

                stage_docs = [
                    d for d in (t.documents or [])
                    if ALLOWED_DOC_TYPES.get(d.doc_type, (None, None)) == (sched.phase_number, sched.review_number)
                ]
                if not stage_docs and not is_completed:
                    missed_doc_pairs.add((t.id, sched.phase_number, sched.review_number))

        if overdue_review_pairs:
            cnt = len(overdue_review_pairs)
            alerts.append({
                'id': 'overdue-reviews',
                'category': 'Review',
                'count': cnt,
                'text': f"{cnt} scheduled team review{'s' if cnt != 1 else ''} past deadline and not yet completed.",
                'priority': 'Critical' if (max_days_overdue >= 3 or cnt >= 5) else 'Warning',
            })

        if missed_doc_pairs:
            cnt = len(missed_doc_pairs)
            alerts.append({
                'id': 'missed-document-deadlines',
                'category': 'Submission',
                'count': cnt,
                'text': f"{cnt} team stage submission{'s' if cnt != 1 else ''} missed past review document deadlines.",
                'priority': 'Critical' if cnt >= 5 else 'Warning',
            })

    return alerts


def _measure_system_health():
    """Measure real operational status and latencies for backend subsystems."""
    import time

    db_operational = False
    db_ping = 'Unavailable'
    try:
        t0 = time.perf_counter()
        db.session.execute(text('SELECT 1'))
        elapsed_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))
        db_operational = True
        db_ping = f"{elapsed_ms}ms"
    except Exception:
        db_operational = False

    uploads_dir = os.path.join(current_app.root_path, 'uploads') if hasattr(current_app, 'root_path') else 'uploads'
    storage_operational = os.path.exists(uploads_dir)
    mail_configured = bool(
        current_app.config.get('MAIL_SERVER') and (current_app.config.get('MAIL_USERNAME') or os.environ.get('MAIL_USERNAME'))
    )

    return [
        {'name': 'Backend Flask API', 'icon': 'PiCpu', 'status': 'Operational', 'ping': 'Live', 'ok': True},
        {'name': 'Database Engine (MySQL)', 'icon': 'PiDatabase', 'status': 'Connected' if db_operational else 'Disconnected', 'ping': db_ping, 'ok': db_operational},
        {'name': 'SMTP Email Service', 'icon': 'PiEnvelopeSimple', 'status': 'Configured' if mail_configured else 'Not Configured', 'ping': 'SMTP' if mail_configured else 'Unset', 'ok': mail_configured},
        {'name': 'Auth & Security Guard', 'icon': 'PiLock', 'status': 'Operational', 'ping': 'Active', 'ok': True},
        {'name': 'Document Storage Service', 'icon': 'PiHardDrive', 'status': 'Operational' if storage_operational else 'Directory Missing', 'ping': 'Local FS' if storage_operational else 'Missing', 'ok': storage_operational},
    ]

# ===================================================================
# 1. DASHBOARD OVERVIEW (REAL MYSQL METRICS)
# ===================================================================

@admin_bp.route('/dashboard', methods=['GET'])
@admin_bp.route('/dashboard/stats', methods=['GET'])
@admin_required
def get_admin_dashboard():
    """
    GET /api/admin/dashboard
    Returns 100% database-driven metrics across the entire PRMES system.
    If database is empty, returns 0 for all metrics.
    """
    try:
        email = request.args.get('email', '').strip()
        admin_id = request.args.get('admin_id', '').strip()
        admin_user = get_authenticated_admin(email or admin_id)

        # 1. Real MySQL System Statistics (role + user_roles multi-role aware)
        all_users = User.query.all()
        total_students = sum(1 for u in all_users if u.role in ('STUDENT', 'TEAM_LEADER') or u.has_role('STUDENT') or u.has_role('TEAM_LEADER'))
        total_guides = sum(1 for u in all_users if u.role == 'GUIDE' or u.has_role('GUIDE'))
        total_coordinators = sum(1 for u in all_users if u.role == 'COORDINATOR' or u.has_role('COORDINATOR'))

        teams = Team.query.order_by(Team.created_at.desc()).all()
        total_teams = len(teams)
        active_projects = sum(1 for t in teams if (t.status or 'Active') == 'Active')
        pending_allocations = sum(
            1 for t in teams
            if t.guide_id is None and t.domain and t.domain.strip() and (t.status or 'Active') not in ('Inactive', 'Dissolved', 'Completed')
        )

        upcoming_reviews = ReviewStatus.query.filter(
            ReviewStatus.status.in_(['OPEN', 'SUBMITTED', 'UNDER_REVIEW'])
        ).count()

        pending_evaluations = (
            ReviewStatus.query.filter(ReviewStatus.status.in_(['SUBMITTED', 'UNDER_REVIEW', 'DOCUMENT_APPROVED'])).count() +
            DocumentSubmission.query.filter(DocumentSubmission.status.in_(['SUBMITTED', 'UNDER_REVIEW'])).count()
        )

        guides_assigned = sum(1 for t in teams if t.guide_id is not None)

        # 2. Batch Progress Overview (Calculated from MySQL)
        reg_count = total_teams
        formation_count = sum(1 for t in teams if len(t.members) >= 1)
        domain_count = sum(1 for t in teams if t.domain and t.domain.strip())
        guide_allocated_count = guides_assigned
        dev_count = sum(1 for t in teams if t.guide_id is not None and t.status == 'Active')

        rev1_count = 0
        rev2_count = 0
        rev3_count = 0
        final_eval_count = 0

        for t in teams:
            rev_map = {(r.phase_number, r.review_number): r for r in t.reviews}
            doc_types = {d.doc_type for d in t.documents}

            p1r1 = rev_map.get((1, 1))
            if (p1r1 and p1r1.status in ['SUBMITTED', 'UNDER_REVIEW', 'APPROVED', 'COMPLETED']) or ('Synopsis' in doc_types):
                rev1_count += 1

            p1r2 = rev_map.get((1, 2))
            if p1r2 and p1r2.status in ['OPEN', 'SUBMITTED', 'UNDER_REVIEW', 'APPROVED', 'COMPLETED']:
                rev2_count += 1

            p2r1 = rev_map.get((2, 1))
            if p2r1 and p2r1.status in ['OPEN', 'SUBMITTED', 'UNDER_REVIEW', 'APPROVED', 'COMPLETED']:
                rev3_count += 1

            p2r2 = rev_map.get((2, 2))
            if (p2r2 and p2r2.status in ['APPROVED', 'COMPLETED']) or (t.status == 'Completed' or t.current_stage == 'Completed'):
                final_eval_count += 1

        batch_stages = [
            {'label': 'Registration', 'count': reg_count, 'total': total_teams},
            {'label': 'Team Formation', 'count': formation_count, 'total': total_teams},
            {'label': 'Domain Selection', 'count': domain_count, 'total': total_teams},
            {'label': 'Guide Allocated', 'count': guide_allocated_count, 'total': total_teams},
            {'label': 'Development', 'count': dev_count, 'total': total_teams},
            {'label': 'Review 1', 'count': rev1_count, 'total': total_teams},
            {'label': 'Review 2', 'count': rev2_count, 'total': total_teams},
            {'label': 'Review 3', 'count': rev3_count, 'total': total_teams},
            {'label': 'Final Evaluation', 'count': final_eval_count, 'total': total_teams},
        ]

        # 3. System Architecture Health & Real System Alerts
        system_health = _measure_system_health()
        real_alerts = _build_real_system_alerts()
        db_connected = any(h.get('name', '').startswith('Database Engine') and h.get('ok') for h in system_health)

        # 4. Departments from MySQL
        depts = Department.query.order_by(Department.department_name.asc()).all()
        depts_list = []
        for d in depts:
            dept_users = User.query.filter_by(department_id=d.id).all()
            dept_students = sum(1 for u in dept_users if u.has_role('STUDENT') or u.has_role('TEAM_LEADER'))
            dept_faculty = sum(1 for u in dept_users if u.has_role('GUIDE'))
            dept_hod = next((u for u in dept_users if u.role == 'HOD' or u.has_role('HOD')), None)
            dept_coord = next((u for u in dept_users if u.has_role('COORDINATOR')), None)
            depts_list.append({
                'id': d.id,
                'name': d.department_name,
                'code': d.department_code,
                'status': d.status,
                'studentsCount': dept_students,
                'facultyCount': dept_faculty,
                'has_hod': bool(dept_hod),
                'hod': _serialize_hod_summary(dept_hod, d),
                'head': dept_hod.full_name if dept_hod else (dept_coord.full_name if dept_coord else 'Department Admin')
            })

        # 5. Teams serialized with existing Team Number (e.g. PRMES-TEAM-2026-001)
        teams_data = []
        for t in teams:
            leader_user = User.query.get(t.leader_id) if t.leader_id else None
            guide_user = User.query.get(t.guide_id) if t.guide_id else None

            teams_data.append({
                'id': t.id,
                'team_id': t.team_id,
                'title': t.title or 'Untitled Project Team',
                'domain': t.domain or 'Unassigned Domain',
                'leader': leader_user.full_name if leader_user else 'Team Leader',
                'leader_usn': leader_user.usn if leader_user else '',
                'guide': guide_user.full_name if guide_user else 'Pending Allocation',
                'guide_id': t.guide_id,
                'membersCount': len(t.members) if t.members else 0,
                'stage': t.current_stage or 'Team Registration',
                'status': t.status or 'Active',
                'created_at': t.created_at.strftime('%Y-%m-%d') if t.created_at else ''
            })

        inst = Institution.query.first()
        user_info = admin_user.to_dict() if admin_user else {
            'full_name': 'System Administrator',
            'email': 'admin@gndec.edu.in',
            'role': 'ADMIN',
            'college': inst.institution_name if inst else 'Guru Nanak Dev Engineering College',
            'department': 'Administration',
            'institution_code': inst.institution_code if inst else 'GNDEC'
        }

        return jsonify({
            'success': True,
            'database_connected': db_connected,
            'user': user_info,
            'stats': {
                'totalStudents': total_students,
                'totalGuides': total_guides,
                'totalCoordinators': total_coordinators,
                'totalTeams': total_teams,
                'activeProjects': active_projects,
                'pendingAllocations': pending_allocations,
                'upcomingReviews': upcoming_reviews,
                'pendingEvaluations': pending_evaluations,
                # Backward compatibility aliases
                'students': total_students,
                'faculty': total_guides,
                'coordinators': total_coordinators,
                'teams': total_teams,
                'guidesAssigned': guides_assigned,
            },
            'batchProgress': batch_stages,
            'health': system_health,
            'alerts': real_alerts,
            'teams': teams_data,
            'projects': teams_data,
            'departments': depts_list
        }), 200
    except Exception as exc:
        current_app.logger.exception('Failed to load Admin Dashboard metrics from MySQL')
        return jsonify({
            'success': False,
            'database_connected': False,
            'message': f'Unable to load Admin Dashboard metrics from MySQL: {str(exc)}',
        }), 500

# ===================================================================
# 2. STUDENT MANAGEMENT
# ===================================================================

@admin_bp.route('/students', methods=['GET'])
@admin_required
def get_admin_students():
    """
    GET /api/admin/students
    Query params: search, department, semester, status
    Returns real registered students from MySQL with team membership & academic history safety metadata.
    """
    from services.account_management_service import list_managed_students

    actor = getattr(request, 'current_admin_user', None) or get_authenticated_admin(
        request.headers.get('X-User-Email') or request.args.get('email', '')
    )
    payload, code = list_managed_students(
        actor,
        search=request.args.get('search', ''),
        dept_filter=request.args.get('department', ''),
        sem_filter=request.args.get('semester', ''),
        status_filter=request.args.get('status', ''),
    )
    return jsonify(payload), code

@admin_bp.route('/students', methods=['POST'])
@admin_required
def create_admin_student():
    """
    POST /api/admin/students
    Admin creates a new student user in MySQL.
    """
    data = request.get_json() or {}
    full_name = data.get('full_name', '').strip()
    email = data.get('email', '').strip().lower()
    usn = data.get('usn', '').strip().upper()
    password = data.get('password', '').strip() or 'StudentPass123!'
    department = data.get('department', 'Computer Science & Engineering').strip()
    semester = data.get('semester', '7th Semester').strip()
    section = data.get('section', 'A').strip().upper()

    if not full_name or not email:
        return jsonify({'success': False, 'message': 'Student Name and Email are required.'}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({'success': False, 'message': f"A user with email '{email}' already exists."}), 400

    if usn and User.query.filter_by(usn=usn).first():
        return jsonify({'success': False, 'message': f"A student with USN '{usn}' already exists."}), 400

    count = User.query.count() + 1
    student_id = f"PRMES-STU-2026-{count:04d}"

    inst = Institution.query.first()
    dept_obj = Department.query.filter_by(department_name=department).first()

    student = User(
        role='STUDENT',
        student_id=student_id,
        full_name=full_name,
        email=email,
        usn=usn or None,
        phone=data.get('phone', '').strip() or None,
        department=department,
        semester=semester,
        section=section,
        institution_id=inst.id if inst else None,
        department_id=dept_obj.id if dept_obj else None,
        status='Active'
    )
    student.set_password(password)
    db.session.add(student)
    db.session.flush()

    db.session.add(UserRole(user_id=student.id, role='STUDENT'))
    db.session.commit()

    return jsonify({
        'success': True,
        'message': f"Student {full_name} ({usn or student_id}) registered successfully.",
        'student': student.to_dict()
    }), 201

@admin_bp.route('/students/<int:student_id>', methods=['PUT'])
@admin_required
def update_admin_student(student_id):
    """
    PUT /api/admin/students/<id>
    Admin updates a student's profile information.
    """
    student = User.query.get(student_id)
    if not student or student.role not in ['STUDENT', 'TEAM_LEADER']:
        return jsonify({'success': False, 'message': 'Student record not found.'}), 404

    data = request.get_json() or {}
    if 'full_name' in data: student.full_name = data['full_name'].strip()
    if 'usn' in data: student.usn = data['usn'].strip().upper()
    if 'email' in data: student.email = data['email'].strip().lower()
    if 'phone' in data: student.phone = data['phone'].strip()
    if 'department' in data: student.department = data['department'].strip()
    if 'semester' in data: student.semester = data['semester'].strip()
    if 'section' in data: student.section = data['section'].strip()
    if 'status' in data: student.status = data['status'].strip()
    if 'password' in data and data['password'].strip():
        student.set_password(data['password'].strip())

    db.session.commit()
    return jsonify({
        'success': True,
        'message': f"Student record for {student.full_name} updated successfully.",
        'student': student.to_dict()
    }), 200

@admin_bp.route('/students/<int:student_id>/status', methods=['PATCH', 'POST'])
@admin_required
def update_admin_student_status(student_id):
    """Safely deactivate or reactivate a Student account while preserving project history."""
    from services.account_management_service import update_student_account_status

    actor = getattr(request, 'current_admin_user', None) or get_authenticated_admin(
        request.headers.get('X-User-Email') or request.args.get('email', '')
    )
    data = request.get_json(silent=True) or {}
    payload, code = update_student_account_status(
        actor,
        student_id,
        new_status=data.get('status'),
        new_leader_id=data.get('new_leader_id'),
    )
    return jsonify(payload), code


@admin_bp.route('/students/<int:student_id>', methods=['DELETE'])
@admin_required
def delete_admin_student(student_id):
    """
    DELETE /api/admin/students/<id>
    Admin permanently deletes a student account ONLY when zero historical academic records exist
    and explicit confirmation is provided.
    """
    from services.account_management_service import permanently_delete_account

    actor = getattr(request, 'current_admin_user', None) or get_authenticated_admin(
        request.headers.get('X-User-Email') or request.args.get('email', '')
    )
    data = request.get_json(silent=True) or {}
    confirmed = bool(
        data.get('confirm')
        or str(request.args.get('confirm', '')).strip().lower() in ('true', '1', 'yes')
    )
    payload, code = permanently_delete_account(actor, student_id, 'student', confirmed=confirmed)
    return jsonify(payload), code

# ===================================================================
# 3. GUIDE / FACULTY MANAGEMENT (MAX 3 TEAMS ENFORCED)
# ===================================================================

@admin_bp.route('/guides', methods=['GET'])
@admin_bp.route('/faculty', methods=['GET'])
@admin_required
def get_admin_guides():
    """
    GET /api/admin/guides
    Returns real faculty guides from MySQL with workload (Assigned Teams: X / 3),
    available capacity slots, active teams, and eligible replacement guides.
    """
    from services.account_management_service import list_managed_guides

    actor = getattr(request, 'current_admin_user', None) or get_authenticated_admin(
        request.headers.get('X-User-Email') or request.args.get('email', '')
    )
    payload, code = list_managed_guides(
        actor,
        search=request.args.get('search', ''),
        dept_filter=request.args.get('department', ''),
        status_filter=request.args.get('status', ''),
    )
    return jsonify(payload), code

@admin_bp.route('/guides', methods=['POST'])
@admin_bp.route('/faculty', methods=['POST'])
@admin_required
def create_admin_guide():
    """
    POST /api/admin/guides
    Admin creates a new faculty guide with max_team_capacity=3.
    """
    data = request.get_json() or {}
    full_name = data.get('full_name', '').strip()
    email = data.get('email', '').strip().lower()
    password = data.get('password', '').strip() or 'GuidePass123!'
    department = data.get('department', 'Computer Science & Engineering').strip()
    designation = data.get('designation', 'Assistant Professor').strip()
    specialization = data.get('specialization', 'General').strip()

    if not full_name or not email:
        return jsonify({'success': False, 'message': 'Faculty Name and Email are required.'}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({'success': False, 'message': f"A user with email '{email}' already exists."}), 400

    count = User.query.filter_by(role='GUIDE').count() + 1
    guide_id_str = f"PRMES-GDE-2026-{count:03d}"

    inst = Institution.query.first()
    dept_obj = Department.query.filter_by(department_name=department).first()

    # Extract 3-level domain preferences
    pref1 = (data.get('preference_1') or data.get('preference1') or '').strip()
    pref2 = (data.get('preference_2') or data.get('preference2') or '').strip()
    pref3 = (data.get('preference_3') or data.get('preference3') or '').strip()

    if not pref1 or not pref2 or not pref3:
        prefs_arr = data.get('specialization_preferences') or data.get('specializationPreferences') or []
        if isinstance(prefs_arr, list) and len(prefs_arr) >= 3:
            pref1 = str(prefs_arr[0]).strip()
            pref2 = str(prefs_arr[1]).strip()
            pref3 = str(prefs_arr[2]).strip()

    # Fallback to defaults from FIXED_PROJECT_DOMAINS if not fully provided
    if not pref1:
        pref1 = specialization if specialization in FIXED_PROJECT_DOMAINS else FIXED_PROJECT_DOMAINS[0]
    if not pref2:
        for d in FIXED_PROJECT_DOMAINS:
            if d != pref1:
                pref2 = d
                break
    if not pref3:
        for d in FIXED_PROJECT_DOMAINS:
            if d != pref1 and d != pref2:
                pref3 = d
                break

    for p in [pref1, pref2, pref3]:
        if p not in FIXED_PROJECT_DOMAINS:
            return jsonify({
                'success': False,
                'message': f"Invalid domain preference '{p}'. Must be one of the predefined project domains."
            }), 400

    guide = User(
        role='GUIDE',
        student_id=guide_id_str,
        full_name=full_name,
        email=email,
        phone=data.get('phone', '').strip() or None,
        department=department,
        designation=designation,
        specialization=pref1,
        max_team_capacity=3,  # Strict cap: 3 teams
        institution_id=inst.id if inst else None,
        department_id=dept_obj.id if dept_obj else None,
        status='Active'
    )
    guide.set_password(password)
    db.session.add(guide)
    db.session.flush()

    db.session.add(UserRole(user_id=guide.id, role='GUIDE'))

    # Save 3 preferences in guide_specializations
    spec1 = GuideSpecialization(guide_id=guide.id, domain_name=pref1, preference_order=1)
    spec2 = GuideSpecialization(guide_id=guide.id, domain_name=pref2, preference_order=2)
    spec3 = GuideSpecialization(guide_id=guide.id, domain_name=pref3, preference_order=3)
    db.session.add_all([spec1, spec2, spec3])

    db.session.commit()

    # Automatically retry pending teams that may match newly registered guide
    from services.guide_allocation_service import retry_pending_allocations
    try:
        retry_pending_allocations()
    except Exception as e:
        print("Auto-retry pending allocations on admin guide creation notice:", e)

    return jsonify({
        'success': True,
        'message': f"Faculty Guide {full_name} registered successfully.",
        'guide': guide.to_dict()
    }), 201

@admin_bp.route('/guides/<int:guide_id>', methods=['PUT'])
@admin_required
def update_admin_guide(guide_id):
    """
    PUT /api/admin/guides/<id>
    Admin updates faculty guide information and domain preferences.
    """
    guide = User.query.get(guide_id)
    if not guide or guide.role != 'GUIDE':
        return jsonify({'success': False, 'message': 'Faculty Guide record not found.'}), 404

    data = request.get_json() or {}
    prev_status = guide.status

    if 'full_name' in data: guide.full_name = data['full_name'].strip()
    if 'email' in data: guide.email = data['email'].strip().lower()
    if 'phone' in data: guide.phone = data['phone'].strip()
    if 'department' in data: guide.department = data['department'].strip()
    if 'designation' in data: guide.designation = data['designation'].strip()
    if 'specialization' in data: guide.specialization = data['specialization'].strip()
    if 'status' in data: guide.status = data['status'].strip()
    if 'password' in data and data['password'].strip():
        guide.set_password(data['password'].strip())

    # Ensure capacity remains capped at 3
    guide.max_team_capacity = 3

    # Update preferences if provided
    pref1 = (data.get('preference_1') or data.get('preference1') or '').strip()
    pref2 = (data.get('preference_2') or data.get('preference2') or '').strip()
    pref3 = (data.get('preference_3') or data.get('preference3') or '').strip()

    if not pref1 or not pref2 or not pref3:
        prefs_arr = data.get('specialization_preferences') or data.get('specializationPreferences') or []
        if isinstance(prefs_arr, list) and len(prefs_arr) >= 3:
            pref1 = str(prefs_arr[0]).strip()
            pref2 = str(prefs_arr[1]).strip()
            pref3 = str(prefs_arr[2]).strip()

    prefs_changed = False
    if pref1 and pref2 and pref3:
        if len({pref1, pref2, pref3}) < 3:
            return jsonify({
                'success': False,
                'message': 'Please select three different specialization preferences.'
            }), 400

        for p in [pref1, pref2, pref3]:
            if p not in FIXED_PROJECT_DOMAINS:
                return jsonify({
                    'success': False,
                    'message': f"Invalid specialization preference selected: {p}."
                }), 400

        GuideSpecialization.query.filter_by(guide_id=guide.id).delete()
        db.session.add(GuideSpecialization(guide_id=guide.id, domain_name=pref1, preference_order=1))
        db.session.add(GuideSpecialization(guide_id=guide.id, domain_name=pref2, preference_order=2))
        db.session.add(GuideSpecialization(guide_id=guide.id, domain_name=pref3, preference_order=3))
        guide.specialization = pref1
        prefs_changed = True

    db.session.commit()

    # If guide became active or preferences changed, retry pending teams
    if (prev_status != 'Active' and guide.status == 'Active') or prefs_changed:
        from services.guide_allocation_service import retry_pending_allocations
        try:
            retry_pending_allocations()
        except Exception as e:
            print("Auto-retry pending allocations on guide update notice:", e)

    return jsonify({
        'success': True,
        'message': f"Guide details for {guide.full_name} updated successfully.",
        'guide': guide.to_dict()
    }), 200

@admin_bp.route('/guides/<int:guide_id>/status', methods=['PATCH', 'POST'])
@admin_required
def update_admin_guide_status(guide_id):
    """Safely deactivate/reactivate a Project Guide with active-team reassignment enforcement."""
    from services.account_management_service import update_guide_account_status

    actor = getattr(request, 'current_admin_user', None) or get_authenticated_admin(
        request.headers.get('X-User-Email') or request.args.get('email', '')
    )
    data = request.get_json(silent=True) or {}
    payload, code = update_guide_account_status(
        actor,
        guide_id,
        new_status=data.get('status'),
        replacement_guide_id=data.get('replacement_guide_id'),
        reassignments=data.get('reassignments'),
    )
    return jsonify(payload), code


@admin_bp.route('/guides/<int:guide_id>', methods=['DELETE'])
@admin_required
def delete_admin_guide(guide_id):
    """
    DELETE /api/admin/guides/<id>
    Admin permanently deletes a faculty guide account ONLY when zero historical records exist
    and explicit confirmation is provided.
    """
    from services.account_management_service import permanently_delete_account

    actor = getattr(request, 'current_admin_user', None) or get_authenticated_admin(
        request.headers.get('X-User-Email') or request.args.get('email', '')
    )
    data = request.get_json(silent=True) or {}
    confirmed = bool(
        data.get('confirm')
        or str(request.args.get('confirm', '')).strip().lower() in ('true', '1', 'yes')
    )
    payload, code = permanently_delete_account(actor, guide_id, 'guide', confirmed=confirmed)
    return jsonify(payload), code

# ===================================================================
# 4. COORDINATOR MANAGEMENT (ADMIN-ONLY ACCESS)
# ===================================================================

@admin_bp.route('/coordinators', methods=['GET'])
@admin_required
def get_admin_coordinators():
    """
    GET /api/admin/coordinators
    Admin retrieves all Project Coordinators.
    """
    search = request.args.get('search', '').strip()
    query = User.query.filter_by(role='COORDINATOR')

    if search:
        s = f"%{search}%"
        query = query.filter((User.full_name.ilike(s)) | (User.email.ilike(s)))

    coordinators = query.order_by(User.full_name.asc()).all()
    results = []

    for c in coordinators:
        results.append({
            'id': c.id,
            'name': c.full_name,
            'full_name': c.full_name,
            'email': c.email,
            'phone': c.phone or 'N/A',
            'department': c.department or 'Computer Science & Engineering',
            'responsibilities': 'Academic Workflow & Project Review Coordinator',
            'status': c.status or 'Active',
            'created_at': c.created_at.strftime('%Y-%m-%d') if c.created_at else ''
        })

    return jsonify({
        'success': True,
        'count': len(results),
        'coordinators': results
    }), 200

@admin_bp.route('/coordinators', methods=['POST'])
@admin_required
def create_admin_coordinator():
    """
    POST /api/admin/coordinators
    Admin registers a new Project Coordinator.
    """
    data = request.get_json() or {}
    full_name = data.get('full_name', '').strip()
    email = data.get('email', '').strip().lower()
    phone = data.get('phone', '').strip()
    department = data.get('department', 'Computer Science & Engineering').strip()
    password = data.get('password', '').strip() or 'CoordPass123!'

    if not full_name or not email:
        return jsonify({'success': False, 'message': 'Coordinator Name and Email are required.'}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({'success': False, 'message': f"A user with email '{email}' already exists."}), 400

    count = User.query.filter_by(role='COORDINATOR').count() + 1
    coord_id_str = f"PRMES-CRD-2026-{count:03d}"

    inst = Institution.query.first()
    dept_obj = Department.query.filter_by(department_name=department).first()

    coord = User(
        role='COORDINATOR',
        student_id=coord_id_str,
        full_name=full_name,
        email=email,
        phone=phone or None,
        department=department,
        institution_id=inst.id if inst else None,
        department_id=dept_obj.id if dept_obj else None,
        status='Active'
    )
    coord.set_password(password)
    db.session.add(coord)
    db.session.flush()

    db.session.add(UserRole(user_id=coord.id, role='COORDINATOR'))
    db.session.commit()

    return jsonify({
        'success': True,
        'message': f"Project Coordinator {full_name} registered successfully.",
        'coordinator': coord.to_dict()
    }), 201

@admin_bp.route('/coordinators/<int:coord_id>', methods=['PUT'])
@admin_required
def update_admin_coordinator(coord_id):
    """
    PUT /api/admin/coordinators/<id>
    Admin edits a Project Coordinator account.
    """
    coord = User.query.get(coord_id)
    if not coord or coord.role != 'COORDINATOR':
        return jsonify({'success': False, 'message': 'Coordinator record not found.'}), 404

    data = request.get_json() or {}
    if 'full_name' in data: coord.full_name = data['full_name'].strip()
    if 'email' in data: coord.email = data['email'].strip().lower()
    if 'phone' in data: coord.phone = data['phone'].strip()
    if 'department' in data: coord.department = data['department'].strip()
    if 'status' in data: coord.status = data['status'].strip()
    if 'password' in data and data['password'].strip():
        coord.set_password(data['password'].strip())

    db.session.commit()
    return jsonify({
        'success': True,
        'message': f"Coordinator {coord.full_name} updated successfully.",
        'coordinator': coord.to_dict()
    }), 200

@admin_bp.route('/coordinators/<int:coord_id>', methods=['DELETE'])
@admin_required
def delete_admin_coordinator(coord_id):
    """
    DELETE /api/admin/coordinators/<id>
    Admin disables or deletes a Project Coordinator account.
    """
    coord = User.query.get(coord_id)
    if not coord or coord.role != 'COORDINATOR':
        return jsonify({'success': False, 'message': 'Coordinator record not found.'}), 404

    coord.status = 'Inactive'
    db.session.commit()
    return jsonify({
        'success': True,
        'message': f"Coordinator {coord.full_name} account deactivated."
    }), 200

# ===================================================================
# 5. TEAM MANAGEMENT (REAL TEAM NUMBERS E.G. PRMES-TEAM-2026-001)
# ===================================================================

@admin_bp.route('/teams', methods=['GET'])
@admin_bp.route('/projects', methods=['GET'])
@admin_required
def get_admin_teams():
    """
    GET /api/admin/teams
    Returns all real project teams using existing generated Team Numbers.
    """
    teams = Team.query.order_by(Team.created_at.desc()).all()
    results = []

    for t in teams:
        leader_user = User.query.get(t.leader_id) if t.leader_id else None
        guide_user = User.query.get(t.guide_id) if t.guide_id else None

        members_list = []
        for tm in t.members:
            m_user = User.query.get(tm.user_id)
            if m_user:
                members_list.append({
                    'id': m_user.id,
                    'full_name': m_user.full_name,
                    'usn': m_user.usn or m_user.student_id or 'N/A',
                    'email': m_user.email,
                    'role_in_team': tm.role_in_team
                })

        results.append({
            'id': t.id,
            'team_id': t.team_id,
            'title': t.title or 'Untitled Project Team',
            'domain': t.domain or 'Unassigned Domain',
            'leader': {
                'id': leader_user.id if leader_user else None,
                'name': leader_user.full_name if leader_user else 'Team Leader',
                'usn': leader_user.usn if leader_user else 'N/A',
                'email': leader_user.email if leader_user else ''
            },
            'members': members_list,
            'membersCount': len(members_list),
            'guide': {
                'id': guide_user.id if guide_user else None,
                'name': guide_user.full_name if guide_user else 'Pending Allocation',
                'email': guide_user.email if guide_user else ''
            },
            'guide_id': t.guide_id,
            'status': t.status or 'Active',
            'current_stage': t.current_stage or 'Team Registration',
            'created_at': t.created_at.strftime('%Y-%m-%d') if t.created_at else ''
        })

    return jsonify({
        'success': True,
        'count': len(results),
        'teams': results,
        'projects': results
    }), 200

@admin_bp.route('/teams/<int:team_id>', methods=['PUT'])
@admin_required
def update_admin_team(team_id):
    """
    PUT /api/admin/teams/<id>
    Admin updates project title, domain, or status.
    """
    team = Team.query.get(team_id)
    if not team:
        return jsonify({'success': False, 'message': 'Team record not found.'}), 404

    data = request.get_json() or {}
    if 'title' in data: team.title = data['title'].strip()
    if 'domain' in data: team.domain = data['domain'].strip()
    if 'status' in data: team.status = data['status'].strip()
    if 'current_stage' in data: team.current_stage = data['current_stage'].strip()

    db.session.commit()
    return jsonify({
        'success': True,
        'message': f"Team {team.team_id} updated successfully.",
        'team': team.to_dict()
    }), 200

@admin_bp.route('/teams/<int:team_id>', methods=['DELETE'])
@admin_required
def delete_admin_team(team_id):
    """
    DELETE /api/admin/teams/<id>
    Admin disbands a project team safely.
    """
    team = Team.query.get(team_id)
    if not team:
        return jsonify({'success': False, 'message': 'Team record not found.'}), 404

    TeamMember.query.filter_by(team_id=team.id).delete()
    ReviewStatus.query.filter_by(team_id=team.id).delete()
    DocumentSubmission.query.filter_by(team_id=team.id).delete()
    DailyDiary.query.filter_by(team_id=team.id).delete()
    GuideAllocation.query.filter_by(team_id=team.id).delete()
    StudentReviewMark.query.filter_by(team_id=team.id).delete()

    db.session.delete(team)
    db.session.commit()

    return jsonify({
        'success': True,
        'message': f"Team {team.team_id} disbanded and removed successfully."
    }), 200

# ===================================================================
# 6. PROJECT & DOMAIN MANAGEMENT (WITH 5-YEAR SIMILARITY CHECK)
# ===================================================================

@admin_bp.route('/domains', methods=['GET'])
@admin_bp.route('/domain-stats', methods=['GET'])
@admin_required
def get_admin_domains():
    """
    GET /api/admin/domains
    Returns predefined project domains with real MySQL team counts (optionally scoped by department_id).
    """
    dept_id = _resolve_department_id(request.args.get('department_id'))
    teams = _get_department_teams(dept_id) if dept_id is not None else Team.query.all()
    domain_counts = {}
    for t in teams:
        if t.domain and t.domain.strip():
            d = t.domain.strip()
            domain_counts[d] = domain_counts.get(d, 0) + 1

    domain_list = []
    for d in FIXED_PROJECT_DOMAINS:
        domain_list.append({
            'name': d,
            'domain': d,
            'count': domain_counts.get(d, 0),
            'teamsCount': domain_counts.get(d, 0),
            'status': 'Active'
        })

    return jsonify({
        'success': True,
        'department_id': dept_id,
        'domains': domain_list,
        'domain_stats': domain_list,
        'fixed_domains': FIXED_PROJECT_DOMAINS
    }), 200


def _serialize_hod_summary(hod_user, dept=None):
    """Serialize an HOD user with account status, password status, and email delivery status."""
    if not hod_user:
        return None
    return {
        'id': hod_user.id,
        'full_name': hod_user.full_name,
        'email': hod_user.email,
        'employee_id': hod_user.student_id,
        'phone': hod_user.phone,
        'designation': hod_user.designation or 'Head of Department (HOD)',
        'department_id': dept.id if dept else hod_user.department_id,
        'department_name': dept.department_name if dept else hod_user.department,
        'department_code': dept.department_code if dept else None,
        'status': hod_user.status or 'Active',
        'must_change_password': bool(getattr(hod_user, 'must_change_password', False)),
        'email_delivery_status': getattr(hod_user, 'invite_email_status', None) or 'Not Recorded',
        'created_at': hod_user.created_at.isoformat() if hod_user.created_at else None,
    }


def _build_domain_stats_list(dept_id=None):
    """Return predefined project domains with real team counts (optionally scoped by department_id)."""
    teams = _get_department_teams(dept_id) if dept_id is not None else Team.query.all()
    domain_counts = {}
    for t in teams:
        if t.domain and t.domain.strip():
            d = t.domain.strip()
            domain_counts[d] = domain_counts.get(d, 0) + 1

    domain_list = []
    for d in FIXED_PROJECT_DOMAINS:
        domain_list.append({
            'name': d,
            'domain': d,
            'count': domain_counts.get(d, 0),
            'teamsCount': domain_counts.get(d, 0),
            'status': 'Active'
        })
    return domain_list


def _build_domain_details_payload(raw_domain, dept_id=None):
    """Build real MySQL domain breakdown payload (optionally scoped by department_id)."""
    from routes.student_routes import ALLOWED_DOC_TYPES
    from routes.guide_routes import (
        get_stage_document_approval_state,
        get_stage_marks_completion_state,
    )

    raw_domain = (raw_domain or '').strip()
    if not raw_domain:
        return {'success': False, 'message': 'Domain name parameter is required.'}, 400

    canonical_domain = next(
        (d for d in FIXED_PROJECT_DOMAINS if d.lower() == raw_domain.lower()),
        raw_domain
    )
    is_fixed = canonical_domain in FIXED_PROJECT_DOMAINS

    teams_pool = _get_department_teams(dept_id) if dept_id is not None else Team.query.order_by(Team.created_at.desc()).all()
    domain_teams = [
        t for t in teams_pool
        if (t.domain or '').strip().lower() == canonical_domain.lower()
    ]

    if not is_fixed and not domain_teams:
        return {'success': False, 'message': f"Domain '{raw_domain}' not found."}, 404

    dept_obj = Department.query.get(dept_id) if (dept_id is not None and dept_id > 0) else None
    dept_name_map = {d.id: d.department_name for d in Department.query.all()}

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
            'total_teams': len(domain_teams),
            'submitted_count': 0,
            'approved_count': 0,
            'evaluated_count': 0,
            'rejected_count': 0,
            'open_count': 0,
            'locked_count': 0,
        }
        for p, r, key, title, req_docs in STAGE_DEFS
    }

    teams_list = []
    students_list = []
    unique_student_ids = set()
    assigned_guides_map = {}
    active_projects_count = 0
    allocated_teams_count = 0
    pending_allocation_teams_count = 0

    for t in domain_teams:
        leader_user = User.query.get(t.leader_id) if t.leader_id else None

        # Determine actual allocated guide strictly from GuideAllocation / Team.guide_id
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
        matched_pref = alloc_obj.matched_preference if (alloc_obj and guide_user) else None
        allocated_at_str = (
            alloc_obj.allocated_at.strftime('%d %b %Y')
            if (alloc_obj and alloc_obj.allocated_at and guide_user)
            else None
        )

        if guide_user:
            allocated_teams_count += 1
        else:
            pending_allocation_teams_count += 1

        # Compute 4-stage review & evaluation status for this team
        r_map = {(r.phase_number, r.review_number): r for r in (t.reviews or [])}
        team_docs = DocumentSubmission.query.filter_by(team_id=t.id).order_by(
            DocumentSubmission.created_at.desc(),
            DocumentSubmission.id.desc()
        ).all()

        team_review_stages = []
        completed_stages_for_team = 0

        for p, r, key, title, req_docs in STAGE_DEFS:
            r_obj = r_map.get((p, r))
            stage_docs_ok, latest_docs = get_stage_document_approval_state(t.id, p, r)
            m_state = get_stage_marks_completion_state(
                t, p, r, review_obj=r_obj, stage_docs_approved=stage_docs_ok
            )
            stage_doc_rows = [
                d for d in team_docs
                if ALLOWED_DOC_TYPES.get(d.doc_type, (None, None)) == (p, r)
            ]
            has_submitted = len(stage_doc_rows) > 0
            latest_rejected = any(d.status in ('REJECTED', 'CHANGES_REQUESTED') for d in latest_docs)
            raw_status = r_obj.status if r_obj else 'LOCKED'

            if m_state['marks_completed']:
                submission_status = 'Submitted'
                approval_status = 'Approved'
                evaluation_status = 'Evaluated'
                completed_stages_for_team += 1
                stage_aggregates[key]['submitted_count'] += 1
                stage_aggregates[key]['approved_count'] += 1
                stage_aggregates[key]['evaluated_count'] += 1
            elif stage_docs_ok or raw_status == 'DOCUMENT_APPROVED':
                submission_status = 'Submitted'
                approval_status = 'Approved'
                evaluation_status = 'Marks Pending'
                stage_aggregates[key]['submitted_count'] += 1
                stage_aggregates[key]['approved_count'] += 1
            elif raw_status in ('CHANGES_REQUESTED', 'REJECTED') or (latest_rejected and not any(d.status in ('SUBMITTED', 'UNDER_REVIEW') for d in latest_docs)):
                submission_status = 'Revision Required'
                approval_status = 'Rejected'
                evaluation_status = 'Pending'
                stage_aggregates[key]['submitted_count'] += 1
                stage_aggregates[key]['rejected_count'] += 1
            elif has_submitted or raw_status in ('SUBMITTED', 'UNDER_REVIEW'):
                submission_status = 'Submitted'
                approval_status = 'Pending Review'
                evaluation_status = 'Pending'
                stage_aggregates[key]['submitted_count'] += 1
            elif raw_status == 'LOCKED':
                submission_status = 'Locked'
                approval_status = 'Locked'
                evaluation_status = 'Locked'
                stage_aggregates[key]['locked_count'] += 1
            else:
                submission_status = 'Pending Submission'
                approval_status = 'Pending'
                evaluation_status = 'Open'
                stage_aggregates[key]['open_count'] += 1

            team_review_stages.append({
                'stage_key': key,
                'phase_number': p,
                'review_number': r,
                'title': title,
                'submission_status': submission_status,
                'approval_status': approval_status,
                'evaluation_status': evaluation_status,
                'marks_completed': bool(m_state['marks_completed']),
                'marks': m_state['awarded_marks'],
            })

        t_status = t.status or 'Active'
        is_completed = (completed_stages_for_team == 4) or (t_status == 'Completed') or (t.current_stage == 'Completed')
        if not is_completed and t_status not in ('Inactive', 'Dissolved'):
            active_projects_count += 1
        eff_team_status = 'Completed' if is_completed else t_status

        proj_desc = getattr(t, 'description', None) or getattr(t, 'abstract', None) or ''

        teams_list.append({
            'id': t.id,
            'team_id': t.team_id,
            'title': t.title or 'Untitled Project Team',
            'description': proj_desc,
            'domain': t.domain or canonical_domain,
            'leader_id': t.leader_id,
            'leader_name': leader_user.full_name if leader_user else 'Team Leader',
            'leader_usn': (leader_user.usn or leader_user.student_id) if leader_user else '—',
            'guide_id': guide_user.id if guide_user else None,
            'guide_name': guide_user.full_name if guide_user else 'Pending Allocation',
            'guide': guide_user.full_name if guide_user else 'Pending Allocation',
            'allocation_status': alloc_status,
            'matched_preference': matched_pref,
            'allocated_at': allocated_at_str,
            'status': eff_team_status,
            'current_stage': t.current_stage or 'Team Registration',
            'members': [m.to_dict() for m in (t.members or [])],
            'documents': [d.to_dict() for d in team_docs],
            'reviews': team_review_stages,
        })

        # Track unique students belonging to teams under this domain
        seen_in_team = set()
        for tm in (t.members or []):
            stu = tm.user or User.query.get(tm.user_id)
            if not stu or stu.id in seen_in_team:
                continue
            seen_in_team.add(stu.id)
            if stu.id not in unique_student_ids:
                unique_student_ids.add(stu.id)
                is_ldr = (tm.role_in_team == 'LEADER') or (stu.id == t.leader_id)
                stu_dept = dept_name_map.get(stu.department_id) or stu.department or '—'
                students_list.append({
                    'row_key': f"{t.id}-{stu.id}",
                    'user_id': stu.id,
                    'full_name': stu.full_name or 'Student',
                    'usn': stu.usn or stu.student_id or '—',
                    'email': stu.email or '—',
                    'department': stu_dept,
                    'semester': stu.semester or '—',
                    'section': stu.section or '—',
                    'team_id': t.team_id,
                    'role': 'TEAM LEADER' if is_ldr else 'TEAM MEMBER',
                })

        if leader_user and leader_user.id not in seen_in_team and leader_user.id not in unique_student_ids:
            unique_student_ids.add(leader_user.id)
            ldr_dept = dept_name_map.get(leader_user.department_id) or leader_user.department or '—'
            students_list.append({
                'row_key': f"{t.id}-{leader_user.id}",
                'user_id': leader_user.id,
                'full_name': leader_user.full_name or 'Student',
                'usn': leader_user.usn or leader_user.student_id or '—',
                'email': leader_user.email or '—',
                'department': ldr_dept,
                'semester': leader_user.semester or '—',
                'section': leader_user.section or '—',
                'team_id': t.team_id,
                'role': 'TEAM LEADER',
            })

        # Track ONLY faculty guides actually assigned to teams under this domain
        if guide_user:
            if guide_user.id not in assigned_guides_map:
                prefs = guide_user.get_specialization_preferences() if hasattr(guide_user, 'get_specialization_preferences') else []
                spec_str = prefs[0] if prefs else (guide_user.specialization or 'General')
                assigned_guides_map[guide_user.id] = {
                    'id': guide_user.id,
                    'full_name': guide_user.full_name or 'Faculty Guide',
                    'email': guide_user.email or '—',
                    'designation': guide_user.designation or 'Faculty Guide',
                    'specialization': spec_str,
                    'assigned_team_ids': [],
                    'assigned_teams_count': 0,
                }
            if t.team_id not in assigned_guides_map[guide_user.id]['assigned_team_ids']:
                assigned_guides_map[guide_user.id]['assigned_team_ids'].append(t.team_id)
                assigned_guides_map[guide_user.id]['assigned_teams_count'] = len(
                    assigned_guides_map[guide_user.id]['assigned_team_ids']
                )

    assigned_guides_list = sorted(
        assigned_guides_map.values(),
        key=lambda g: (-g['assigned_teams_count'], g['full_name'].lower())
    )

    review_progress_list = []
    for _, _, key, _, _ in STAGE_DEFS:
        agg = stage_aggregates[key]
        tot = agg['total_teams']
        if tot == 0:
            agg['overall_status'] = 'No Teams'
        elif agg['evaluated_count'] == tot:
            agg['overall_status'] = 'Completed'
        elif agg['submitted_count'] > 0 or agg['approved_count'] > 0 or agg['evaluated_count'] > 0 or agg['open_count'] > 0:
            agg['overall_status'] = 'In Progress'
        else:
            agg['overall_status'] = 'Locked'
        review_progress_list.append(agg)

    eligible_guides_count = sum(
        1 for u in User.query.all()
        if (u.role == 'GUIDE' or u.has_role('GUIDE'))
        and (dept_id is None or u.department_id == dept_id)
        and (
            canonical_domain.lower() in [p.lower() for p in (u.get_specialization_preferences() if hasattr(u, 'get_specialization_preferences') else [])]
            or (u.specialization or '').strip().lower() == canonical_domain.lower()
        )
    )

    return {
        'success': True,
        'department_id': dept_id,
        'department_name': dept_obj.department_name if dept_obj else None,
        'department_code': dept_obj.department_code if dept_obj else None,
        'domain': {
            'name': canonical_domain,
            'total_registered_teams': len(teams_list),
            'total_students': len(unique_student_ids),
            'total_assigned_guides': len(assigned_guides_list),
            'total_active_projects': active_projects_count,
            'allocated_teams_count': allocated_teams_count,
            'pending_allocation_teams_count': pending_allocation_teams_count,
            'eligible_guides_count': eligible_guides_count,
        },
        'teams': teams_list,
        'students': students_list,
        'assigned_guides': assigned_guides_list,
        'review_progress': review_progress_list,
    }, 200


@admin_bp.route('/domains/details', methods=['GET'])
@admin_required
def get_admin_domain_details():
    """
    GET /api/admin/domains/details?domain=<name>&department_id=<optional>
    Returns real MySQL teams, enrolled team members, actually allocated faculty guides,
    guide allocation info, and 4-stage review & evaluation progress for the selected domain.
    """
    dept_id = _resolve_department_id(request.args.get('department_id'))
    payload, status_code = _build_domain_details_payload(request.args.get('domain'), dept_id=dept_id)
    return jsonify(payload), status_code

@admin_bp.route('/past-projects/check-similarity', methods=['POST'])
@admin_required
def admin_check_similarity():
    """
    POST /api/admin/past-projects/check-similarity
    Analyzes project title against 5-year past project repository.
    """
    data = request.get_json() or {}
    title = data.get('title', '').strip()
    threshold = float(data.get('threshold', 40.0))

    if not title:
        return jsonify({'success': False, 'message': 'Project title is required.'}), 400

    result = check_project_similarity(title, threshold=threshold)
    is_similar = result.get('is_similar', False)

    message = (
        "Similar project found. Please choose a different project idea."
        if is_similar
        else "No sufficiently similar project was found in the available 5-year project repository."
    )

    return jsonify({
        'success': True,
        'proposed_title': title,
        'is_similar': is_similar,
        'threshold': result.get('threshold', threshold),
        'count': len(result.get('matches', [])),
        'matches': result.get('matches', []),
        'message': message
    }), 200

# ===================================================================
# 7. GUIDE ALLOCATION (MAX 3 TEAMS ENFORCED)
# ===================================================================

@admin_bp.route('/allocations', methods=['GET'])
@admin_bp.route('/guides/workload', methods=['GET'])
@admin_required
def get_admin_allocations():
    """
    GET /api/admin/allocations
    Returns teams with guide allocation status, guides with workload & preferences,
    and pending teams awaiting guide allocation (optionally scoped by department_id).
    """
    dept_id = _resolve_department_id(request.args.get('department_id'))
    all_guides_query = User.query.order_by(User.full_name.asc())
    if dept_id is not None:
        all_guides_query = all_guides_query.filter_by(department_id=dept_id)
    guides = [g for g in all_guides_query.all() if (g.role == 'GUIDE' or g.has_role('GUIDE'))]
    guides_list = []

    for g in guides:
        current_workload = Team.query.filter(Team.guide_id == g.id, Team.status.notin_(['Inactive', 'Dissolved'])).count()
        capacity = 3
        available_slots = max(0, capacity - current_workload)
        prefs = g.get_specialization_preferences()

        assigned_team_objs = Team.query.filter_by(guide_id=g.id).all()
        assigned_team_codes = [t.team_id for t in assigned_team_objs]

        guides_list.append({
            'id': g.id,
            'name': g.full_name,
            'email': g.email,
            'department': g.department,
            'department_id': g.department_id,
            'specialization': g.specialization or (prefs[0] if prefs else 'General'),
            'preference_1': prefs[0] if len(prefs) > 0 else (g.specialization or None),
            'preference_2': prefs[1] if len(prefs) > 1 else None,
            'preference_3': prefs[2] if len(prefs) > 2 else None,
            'specialization_preferences': prefs,
            'assignedCount': current_workload,
            'assigned_teams': assigned_team_codes,
            'capacity': capacity,
            'availableSlots': available_slots,
            'status': 'FULL CAPACITY' if available_slots == 0 else ('INACTIVE' if g.status == 'Inactive' else 'AVAILABLE')
        })

    teams = _get_department_teams(dept_id) if dept_id is not None else Team.query.all()
    teams_alloc = []
    pending_teams = []

    for t in teams:
        guide_user = User.query.get(t.guide_id) if t.guide_id else None
        leader_user = User.query.get(t.leader_id) if t.leader_id else None
        alloc = GuideAllocation.query.filter_by(team_id=t.id).first()

        item = {
            'team_id': t.id,
            'team_code': t.team_id,
            'title': t.title or 'Untitled Project Team',
            'domain': t.domain,
            'leader_name': leader_user.full_name if leader_user else 'Team Leader',
            'guide_id': t.guide_id,
            'guide_name': guide_user.full_name if guide_user else 'Pending Allocation',
            'allocated': t.guide_id is not None,
            'matched_preference': alloc.matched_preference if alloc else None,
            'alloc_status': alloc.status if alloc else ('ALLOCATED' if t.guide_id else 'NOT_SELECTED')
        }
        teams_alloc.append(item)

        if t.guide_id is None and t.domain and t.domain.strip():
            # Determine specific pending reason
            clean_dom = t.domain.strip()
            matching = [g for g in guides if clean_dom.lower() in [p.lower() for p in g.get_specialization_preferences()]]
            active_m = [g for g in matching if g.status == 'Active']
            at_cap = [g for g in active_m if Team.query.filter(Team.guide_id == g.id, Team.status.notin_(['Inactive', 'Dissolved'])).count() >= 3]

            if not matching:
                p_reason = f"No faculty guide has chosen '{clean_dom}' as a domain preference."
            elif not active_m:
                p_reason = f"All faculty guides specializing in '{clean_dom}' are currently inactive."
            elif len(at_cap) == len(active_m):
                p_reason = f"All faculty guides specializing in '{clean_dom}' have reached maximum capacity of 3 teams."
            else:
                p_reason = "Pending automatic system assignment."

            pending_teams.append({
                'id': t.id,
                'team_id': t.id,
                'team_code': t.team_id,
                'title': t.title or 'Untitled Project Team',
                'domain': t.domain,
                'leader_name': leader_user.full_name if leader_user else 'Team Leader',
                'status': 'PENDING',
                'pending_reason': p_reason,
                'created_at': t.created_at.strftime('%d %b %Y') if t.created_at else 'Recent'
            })

    total_faculty = len(guides_list)
    available_faculty = sum(1 for g in guides_list if g['availableSlots'] > 0 and g['status'] == 'AVAILABLE')
    full_capacity = sum(1 for g in guides_list if g['availableSlots'] == 0)
    assigned_teams_count = sum(g['assignedCount'] for g in guides_list)
    pending_alloc_count = len(pending_teams)

    return jsonify({
        'success': True,
        'guides': guides_list,
        'teams': teams_alloc,
        'pending_teams': pending_teams,
        'stats': {
            'total_faculty': total_faculty,
            'available_faculty': available_faculty,
            'full_capacity': full_capacity,
            'assigned_teams': assigned_teams_count,
            'pending_allocation': pending_alloc_count
        }
    }), 200

@admin_bp.route('/allocations/assign', methods=['POST'])
@admin_required
def assign_guide_to_team():
    """
    POST /api/admin/allocations/assign
    Assigns or changes a faculty guide for a team.
    Enforces STRICT limit: Maximum 3 teams per guide.
    """
    data = request.get_json() or {}
    team_id_raw = data.get('team_id') or data.get('teamId')
    guide_id_raw = data.get('guide_id') or data.get('guideId')

    if not team_id_raw or not guide_id_raw:
        return jsonify({'success': False, 'message': 'Team ID and Guide ID are required.'}), 400

    team = Team.query.get(int(team_id_raw)) if str(team_id_raw).isdigit() else Team.query.filter_by(team_id=str(team_id_raw)).first()
    if not team:
        return jsonify({'success': False, 'message': 'Team record not found.'}), 404

    guide = User.query.get(int(guide_id_raw))
    if not guide or not guide.has_role('GUIDE'):
        return jsonify({'success': False, 'message': 'Faculty Guide not found.'}), 404

    # Strict Guide Capacity Limit: 3 Teams
    current_assigned = Team.query.filter(
        Team.guide_id == guide.id,
        Team.id != team.id,
        Team.status.notin_(['Inactive', 'Dissolved'])
    ).count()

    if current_assigned >= 3:
        return jsonify({
            'success': False,
            'message': f"Maximum team limit reached: Guide {guide.full_name} is already assigned to {current_assigned} teams (Maximum: 3). A Guide cannot be assigned to more than 3 teams."
        }), 400

    team.guide_id = guide.id
    team.current_stage = 'Proposal Submission' if team.current_stage == 'Guide Allocation' else team.current_stage

    # Determine matched preference if any
    matched_tier = 1
    prefs = guide.get_specialization_preferences()
    if team.domain:
        for idx, p in enumerate(prefs):
            if p.lower() == team.domain.strip().lower():
                matched_tier = idx + 1
                break

    # Record in GuideAllocation table
    alloc = GuideAllocation.query.filter_by(team_id=team.id).first()
    if not alloc:
        alloc = GuideAllocation(
            team_id=team.id,
            guide_id=guide.id,
            domain=team.domain or 'Unspecified',
            matched_preference=matched_tier,
            status='ALLOCATED'
        )
        db.session.add(alloc)
    else:
        alloc.guide_id = guide.id
        alloc.domain = team.domain or alloc.domain or 'Unspecified'
        alloc.matched_preference = matched_tier
        alloc.status = 'ALLOCATED'
        alloc.allocated_at = datetime.now(timezone.utc)

    db.session.commit()

    return jsonify({
        'success': True,
        'message': f"Guide {guide.full_name} assigned to Team {team.team_id} successfully (Workload: {current_assigned + 1} / 3).",
        'team_id': team.team_id,
        'guide_name': guide.full_name,
        'workload': f"{current_assigned + 1} / 3"
    }), 200

@admin_bp.route('/allocations/remove', methods=['POST'])
@admin_required
def remove_guide_allocation():
    """
    POST /api/admin/allocations/remove
    Admin removes guide allocation from team.
    Updates GuideAllocation to PENDING and automatically retries pending teams.
    """
    data = request.get_json() or {}
    team_id_raw = data.get('team_id') or data.get('teamId')

    team = Team.query.get(int(team_id_raw)) if str(team_id_raw).isdigit() else Team.query.filter_by(team_id=str(team_id_raw)).first()
    if not team:
        return jsonify({'success': False, 'message': 'Team record not found.'}), 404

    previous_guide_id = team.guide_id
    team.guide_id = None
    team.current_stage = 'Guide Allocation'

    alloc = GuideAllocation.query.filter_by(team_id=team.id).first()
    if alloc:
        alloc.guide_id = None
        alloc.status = 'PENDING'
        alloc.matched_preference = None
        alloc.allocated_at = datetime.now(timezone.utc)

    db.session.commit()

    # Automatically retry pending teams as a slot may have opened
    from services.guide_allocation_service import retry_pending_allocations
    try:
        retry_pending_allocations()
    except Exception as e:
        print("Auto-retry pending allocations on guide removal notice:", e)

    return jsonify({
        'success': True,
        'message': f"Guide unallocated from Team {team.team_id}. Team returned to pending allocation."
    }), 200

@admin_bp.route('/allocations/retry-pending', methods=['POST'])
@admin_required
def admin_retry_pending_allocations():
    """
    POST /api/admin/allocations/retry-pending
    Secure Admin action to retry guide allocation for pending teams.
    """
    data = request.get_json(silent=True) or {}
    team_id_raw = data.get('team_id') or data.get('teamId')
    dept_id = _resolve_department_id(data.get('department_id') or data.get('departmentId') or request.args.get('department_id'))
    team_id = None
    if team_id_raw:
        if str(team_id_raw).isdigit():
            team_id = int(team_id_raw)
        else:
            t_obj = Team.query.filter_by(team_id=str(team_id_raw)).first()
            if t_obj:
                team_id = t_obj.id

    from services.guide_allocation_service import retry_pending_allocations
    result = retry_pending_allocations(department_id=dept_id, team_id=team_id)
    return jsonify(result), (200 if result.get('success') else 500)

# ===================================================================
# 8. REVIEW MANAGEMENT
# ===================================================================

@admin_bp.route('/reviews', methods=['GET'])
@admin_required
def get_admin_reviews():
    """
    GET /api/admin/reviews
    Returns review stages across teams from MySQL (optionally scoped by department_id).
    """
    dept_id = _resolve_department_id(request.args.get('department_id'))
    if dept_id is not None:
        dept_teams = _get_department_teams(dept_id)
        dept_team_map = {t.id: t for t in dept_teams}
        reviews = (
            ReviewStatus.query.filter(ReviewStatus.team_id.in_(list(dept_team_map.keys())))
            .order_by(ReviewStatus.team_id.asc(), ReviewStatus.phase_number.asc(), ReviewStatus.review_number.asc())
            .all()
            if dept_team_map
            else []
        )
    else:
        dept_team_map = None
        reviews = ReviewStatus.query.order_by(
            ReviewStatus.team_id.asc(), ReviewStatus.phase_number.asc(), ReviewStatus.review_number.asc()
        ).all()

    from routes.student_routes import ALLOWED_DOC_TYPES
    from models.review_schedule import ReviewSchedule
    sched_rows = (
        ReviewSchedule.query.filter_by(department_id=dept_id).all()
        if dept_id is not None
        else ReviewSchedule.query.all()
    )
    sched_map = {(s.department_id, s.phase_number, s.review_number): s for s in sched_rows}

    results = []
    for r in reviews:
        t = dept_team_map.get(r.team_id) if dept_team_map is not None else Team.query.get(r.team_id)
        if not t:
            continue

        doc_count = sum(
            1 for d in (t.documents or [])
            if ALLOWED_DOC_TYPES.get(d.doc_type, (None, None)) == (r.phase_number, r.review_number)
        )
        t_dept_id = dept_id
        if t_dept_id is None and t.leader_id:
            ldr = User.query.get(t.leader_id)
            t_dept_id = ldr.department_id if ldr else None
        sched = sched_map.get((t_dept_id, r.phase_number, r.review_number)) or sched_map.get((None, r.phase_number, r.review_number))

        results.append({
            'id': r.id,
            'team_id': t.id,
            'team_number': t.team_id,
            'project_title': t.title or 'Untitled Project Team',
            'phase_number': r.phase_number,
            'review_number': r.review_number,
            'stage_key': f"P{r.phase_number}R{r.review_number}",
            'stage_label': f"Phase {r.phase_number} — Review {r.review_number}",
            'status': r.status,
            'current_attempt': r.current_attempt,
            'document_count': doc_count,
            'feedback': r.guide_feedback or '',
            'scheduled_date': sched.review_date.strftime('%Y-%m-%d') if (sched and sched.review_date) else 'TBD'
        })

    return jsonify({
        'success': True,
        'department_id': dept_id,
        'count': len(results),
        'reviews': results
    }), 200

@admin_bp.route('/reviews/unlock', methods=['POST'])
@admin_required
def unlock_admin_review():
    """
    POST /api/admin/reviews/unlock
    Admin force-unlocks or updates/schedules a review stage.
    """
    from models.review_schedule import ReviewSchedule
    data = request.get_json() or {}
    review_id = data.get('review_id')
    new_status = str(data.get('status', 'OPEN')).strip()
    sched_raw = data.get('scheduled_date')

    r = ReviewStatus.query.get(review_id) if review_id else None
    if not r:
        return jsonify({'success': False, 'message': 'Review record not found.'}), 404

    if new_status:
        r.status = new_status

    sched_date_str = 'TBD'
    t = Team.query.get(r.team_id)
    ldr = User.query.get(t.leader_id) if (t and t.leader_id) else None
    t_dept_id = ldr.department_id if ldr else None
    existing_sched = ReviewSchedule.query.filter_by(
        department_id=t_dept_id, phase_number=r.phase_number, review_number=r.review_number
    ).first()

    if sched_raw is not None:
        s_val = str(sched_raw).strip()
        if s_val:
            try:
                parsed_date = datetime.strptime(s_val[:10], '%Y-%m-%d').date()
            except ValueError:
                return jsonify({'success': False, 'message': 'Invalid scheduled_date format. Use YYYY-MM-DD.'}), 400
            if existing_sched:
                existing_sched.review_date = parsed_date
            else:
                existing_sched = ReviewSchedule(
                    department_id=t_dept_id,
                    phase_number=r.phase_number,
                    review_number=r.review_number,
                    stage_name=f"Phase {r.phase_number} – Review {r.review_number}",
                    review_date=parsed_date,
                    start_time='10:00 AM',
                    end_time='01:00 PM',
                    panel_members='Department Evaluation Panel',
                    status='Scheduled',
                )
                db.session.add(existing_sched)
            sched_date_str = parsed_date.strftime('%Y-%m-%d')
    elif existing_sched and existing_sched.review_date:
        sched_date_str = existing_sched.review_date.strftime('%Y-%m-%d')

    db.session.commit()

    return jsonify({
        'success': True,
        'message': f"Review stage status updated to {r.status}.",
        'review': {
            'id': r.id,
            'status': r.status,
            'scheduled_date': sched_date_str,
        }
    }), 200

# ===================================================================
# 9. DOCUMENT MANAGEMENT
# ===================================================================

@admin_bp.route('/documents', methods=['GET'])
@admin_required
def get_admin_documents():
    """
    GET /api/admin/documents
    Returns all real submitted project documents from MySQL.
    """
    docs = DocumentSubmission.query.order_by(DocumentSubmission.created_at.desc()).all()
    results = []

    for d in docs:
        team = Team.query.get(d.team_id)
        results.append({
            'id': d.id,
            'team_number': team.team_id if team else f"TEAM-{d.team_id}",
            'project_title': team.title if team else '',
            'phase_number': d.phase_number,
            'review_number': d.review_number,
            'doc_type': d.doc_type,
            'status': d.status,
            'file_name': d.file_name,
            'file_path': d.file_path,
            'file_url': f"/api/uploads/{d.file_path}" if d.file_path else '',
            'attempt_number': d.attempt_number,
            'submission_date': d.created_at.strftime('%Y-%m-%d %H:%M') if d.created_at else ''
        })

    return jsonify({
        'success': True,
        'count': len(results),
        'documents': results
    }), 200

# ===================================================================
# 10. EVALUATION & INDIVIDUAL MARKS (MAX 100 MARKS PER STUDENT)
# ===================================================================

@admin_bp.route('/evaluations', methods=['GET'])
@admin_required
def get_admin_evaluations():
    """
    GET /api/admin/evaluations
    Returns individual student marks (out of 100; historical records retain their stored max_marks) across teams and reviews (optionally scoped by department_id).
    """
    dept_id = _resolve_department_id(request.args.get('department_id'))
    if dept_id is not None:
        dept_team_ids = [t.id for t in _get_department_teams(dept_id)]
        marks = (
            StudentReviewMark.query.filter(StudentReviewMark.team_id.in_(dept_team_ids))
            .order_by(
                StudentReviewMark.team_id.asc(),
                StudentReviewMark.phase_number.asc(),
                StudentReviewMark.review_number.asc(),
                StudentReviewMark.student_id.asc()
            ).all()
            if dept_team_ids
            else []
        )
    else:
        marks = StudentReviewMark.query.order_by(
            StudentReviewMark.team_id.asc(),
            StudentReviewMark.phase_number.asc(),
            StudentReviewMark.review_number.asc(),
            StudentReviewMark.student_id.asc()
        ).all()

    results = []
    for m in marks:
        student = User.query.get(m.student_id)
        team = Team.query.get(m.team_id) if m.team_id else None
        evaluator = User.query.get(m.evaluator_id) if m.evaluator_id else None
        eval_dt = getattr(m, 'evaluated_at', None) or m.updated_at or m.created_at

        results.append({
            'id': m.id,
            'team_number': team.team_id if team else f"TEAM-{m.team_id}",
            'project_title': team.title if team else '',
            'student_name': student.full_name if student else 'Unknown',
            'student_usn': student.usn or student.student_id if student else '',
            'phase_number': m.phase_number,
            'review_number': m.review_number,
            'criteria1': m.criteria1 or m.guide_criteria1 or 0,
            'criteria2': m.criteria2 or m.guide_criteria2 or 0,
            'criteria3': m.criteria3 or m.guide_criteria3 or 0,
            'criteria4': m.criteria4 or m.guide_criteria4 or 0,
            'total_marks': m.marks_obtained,
            'max_marks': m.max_marks or 100.0,
            'evaluator': evaluator.full_name if evaluator else 'Faculty Guide',
            'feedback': m.feedback or '',
            'evaluation_date': eval_dt.strftime('%Y-%m-%d') if eval_dt else ''
        })

    return jsonify({
        'success': True,
        'count': len(results),
        'evaluations': results
    }), 200

@admin_bp.route('/evaluations/<int:mark_id>', methods=['PUT'])
@admin_required
def update_admin_evaluation(mark_id):
    """
    PUT /api/admin/evaluations/<id>
    Admin updates an evaluation record.
    """
    mark = StudentReviewMark.query.get(mark_id)
    if not mark:
        return jsonify({'success': False, 'message': 'Evaluation record not found.'}), 404

    data = request.get_json() or {}
    if 'total_marks' in data:
        tot = max(0.0, min(float(data['total_marks']), 100.0))
        mark.marks_obtained = tot
        mark.max_marks = 100.0
        # Reverse engineer components
        comp = reverse_engineer_components(int(round(tot)), mark.phase_number, mark.review_number)
        mark.criteria1 = float(comp.get('criteria1', 0))
        mark.criteria2 = float(comp.get('criteria2', 0))
        mark.criteria3 = float(comp.get('criteria3', 0))
        mark.criteria4 = float(comp.get('criteria4', 0))

    if 'feedback' in data:
        mark.feedback = str(data['feedback']).strip()

    db.session.commit()
    return jsonify({
        'success': True,
        'message': 'Evaluation updated successfully.',
        'evaluation': mark.to_dict()
    }), 200

# ===================================================================
# 11. REPORTS & ANALYTICS (REUSING OFFICIAL TEMPLATES)
# ===================================================================

@admin_bp.route('/reports', methods=['GET'])
@admin_required
def get_admin_reports():
    """
    GET /api/admin/reports
    Returns live MySQL analytics summary across institution or scoped to a single department_id.
    """
    dept_id = _resolve_department_id(request.args.get('department_id'))
    if dept_id is not None:
        users_pool = User.query.filter_by(department_id=dept_id).all()
        teams_pool = _get_department_teams(dept_id)
        dept_obj = Department.query.get(dept_id)
        scope_label = f"{dept_obj.department_name} ({dept_obj.department_code})" if dept_obj else f"Department #{dept_id}"
    else:
        users_pool = User.query.all()
        teams_pool = Team.query.all()
        scope_label = "All Institutional Departments"

    students_pool = [u for u in users_pool if u.role in ['STUDENT', 'TEAM_LEADER'] or u.has_role('STUDENT') or u.has_role('TEAM_LEADER')]
    guides_pool = [u for u in users_pool if u.role == 'GUIDE' or u.has_role('GUIDE')]
    active_students = sum(1 for u in students_pool if (u.status or 'Active') == 'Active')

    team_ids = [t.id for t in teams_pool]
    marks_pool = StudentReviewMark.query.filter(StudentReviewMark.team_id.in_(team_ids)).all() if team_ids else []
    reviews_pool = ReviewStatus.query.filter(ReviewStatus.team_id.in_(team_ids)).all() if team_ids else []

    avg_score = round(sum(float(m.marks_obtained or 0) for m in marks_pool) / len(marks_pool), 1) if marks_pool else 0.0
    assigned_teams = sum(1 for t in teams_pool if t.guide_id is not None)
    pending_guide = sum(1 for t in teams_pool if t.guide_id is None and t.domain)
    completed_teams = sum(1 for t in teams_pool if t.status == 'Completed' or t.current_stage == 'Completed')
    active_teams = sum(1 for t in teams_pool if (t.status or 'Active') not in ('Completed', 'Inactive', 'Dissolved') and t.current_stage != 'Completed')

    domain_counts = {}
    for t in teams_pool:
        if t.domain and t.domain.strip():
            d_name = t.domain.strip()
            domain_counts[d_name] = domain_counts.get(d_name, 0) + 1

    stage_summary = []
    for p, r, label in [(1, 1, 'Phase 1 – Review 1'), (1, 2, 'Phase 1 – Review 2'), (2, 1, 'Phase 2 – Review 1'), (2, 2, 'Phase 2 – Review 2')]:
        stage_rows = [rv for rv in reviews_pool if rv.phase_number == p and rv.review_number == r]
        completed_cnt = sum(1 for rv in stage_rows if rv.status == 'COMPLETED')
        approved_cnt = sum(1 for rv in stage_rows if rv.status in ('DOCUMENT_APPROVED', 'COMPLETED'))
        stage_summary.append({
            'stage': label,
            'total_teams': len(teams_pool),
            'approved_count': approved_cnt,
            'completed_count': completed_cnt,
            'completion_pct': round((completed_cnt / len(teams_pool)) * 100, 1) if teams_pool else 0.0,
        })

    return jsonify({
        'success': True,
        'department_id': dept_id,
        'scope_label': scope_label,
        'message': f'Academic Reports generated from MySQL database records ({scope_label}).',
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'analytics': {
            'total_students': len(students_pool),
            'active_students': active_students,
            'inactive_students': len(students_pool) - active_students,
            'total_guides': len(guides_pool),
            'total_teams': len(teams_pool),
            'active_teams': active_teams,
            'completed_teams': completed_teams,
            'assigned_teams': assigned_teams,
            'pending_guide_teams': pending_guide,
            'evaluation_records': len(marks_pool),
            'average_marks': avg_score,
            'domain_distribution': [{'domain': k, 'count': v} for k, v in sorted(domain_counts.items())],
            'stage_completion': stage_summary,
        }
    }), 200

@admin_bp.route('/reports/comprehensive-pdf', methods=['GET'])
@admin_required
def admin_download_comprehensive_pdf():
    """
    GET /api/admin/reports/comprehensive-pdf
    Builds the official multi-page comprehensive evaluation report PDF (optionally scoped by department_id).
    """
    dept_id = _resolve_department_id(request.args.get('department_id'))
    if dept_id is not None:
        dept_team_ids = [t.id for t in _get_department_teams(dept_id)]
        all_marks = (
            StudentReviewMark.query.filter(StudentReviewMark.team_id.in_(dept_team_ids))
            .order_by(
                StudentReviewMark.phase_number,
                StudentReviewMark.review_number,
                StudentReviewMark.team_id,
                StudentReviewMark.student_id
            ).all()
            if dept_team_ids
            else []
        )
    else:
        all_marks = StudentReviewMark.query.order_by(
            StudentReviewMark.phase_number,
            StudentReviewMark.review_number,
            StudentReviewMark.team_id,
            StudentReviewMark.student_id
        ).all()

    all_data = {}
    for phase_num in (1, 2):
        for rev_num in (1, 2):
            all_data[(phase_num, rev_num)] = {'guides': {}, 'groups': {}}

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

        if group_no not in all_data[key]['groups']:
            all_data[key]['groups'][group_no] = []
        all_data[key]['groups'][group_no].append((student, mark))

    pdf_buffer = build_comprehensive_pdf(all_data)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(
        pdf_buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f"PRMES_Admin_Comprehensive_Report_{timestamp}.pdf"
    )

@admin_bp.route('/reports/export-csv', methods=['GET'])
@admin_required
def admin_export_marks_csv():
    """
    GET /api/admin/reports/export-csv
    Exports student marks and criteria breakdowns as a clean CSV file (optionally scoped by department_id).
    """
    dept_id = _resolve_department_id(request.args.get('department_id'))
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        'Team ID', 'Project Title', 'Student Name', 'USN / Seat No',
        'Role In Team', 'Project Guide', 'Phase', 'Review Stage',
        'Criteria 1', 'Criteria 2', 'Criteria 3', 'Criteria 4',
        'Total Marks (Max 100)', 'Evaluation Date'
    ])

    if dept_id is not None:
        dept_team_ids = [t.id for t in _get_department_teams(dept_id)]
        all_marks = (
            StudentReviewMark.query.filter(StudentReviewMark.team_id.in_(dept_team_ids))
            .order_by(
                StudentReviewMark.team_id,
                StudentReviewMark.phase_number,
                StudentReviewMark.review_number,
                StudentReviewMark.student_id
            ).all()
            if dept_team_ids
            else []
        )
    else:
        all_marks = StudentReviewMark.query.order_by(
            StudentReviewMark.team_id,
            StudentReviewMark.phase_number,
            StudentReviewMark.review_number,
            StudentReviewMark.student_id
        ).all()

    for mark in all_marks:
        student = User.query.get(mark.student_id)
        team = Team.query.get(mark.team_id) if mark.team_id else None
        guide = User.query.get(team.guide_id) if team and team.guide_id else None
        member_record = TeamMember.query.filter_by(team_id=team.id, user_id=student.id).first() if team and student else None

        role_label = member_record.role_in_team if member_record else (
            'LEADER' if team and team.leader_id == (student.id if student else None) else 'MEMBER'
        )

        stage_label = f"Phase {mark.phase_number} Review {mark.review_number}"
        eval_dt = getattr(mark, 'evaluated_at', None) or mark.updated_at or mark.created_at
        eval_date = eval_dt.strftime('%Y-%m-%d %H:%M') if eval_dt else ''

        c1 = mark.criteria1 if mark.criteria1 is not None else (mark.guide_criteria1 or 0)
        c2 = mark.criteria2 if mark.criteria2 is not None else (mark.guide_criteria2 or 0)
        c3 = mark.criteria3 if mark.criteria3 is not None else (mark.guide_criteria3 or 0)
        c4 = mark.criteria4 if mark.criteria4 is not None else (mark.guide_criteria4 or 0)

        writer.writerow([
            team.team_id if team else '',
            team.title if team else '',
            student.full_name if student else 'Unknown',
            student.usn or student.student_id if student else '',
            role_label,
            guide.full_name if guide else 'Not Assigned',
            f"Phase {mark.phase_number}",
            stage_label,
            c1, c2, c3, c4,
            mark.marks_obtained,
            eval_date
        ])

    output.seek(0)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=PRMES_Admin_Marks_Export_{timestamp}.csv"
        }
    )

@admin_bp.route('/reports/import-marks-excel', methods=['POST'])
@admin_required
def admin_import_marks_excel():
    """
    POST /api/admin/reports/import-marks-excel
    Admin imports marks from .xlsx Excel file into MySQL.
    """
    try:
        phase = int(request.form.get("phase", 1))
        review_no = int(request.form.get("review", 1))
    except (ValueError, TypeError):
        return jsonify({'success': False, 'message': 'Invalid phase or review number.'}), 400

    if phase not in [1, 2] or review_no not in [1, 2]:
        return jsonify({'success': False, 'message': 'Phase and Review must be 1 or 2.'}), 400

    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({'success': False, 'message': 'Please choose an .xlsx file.'}), 400

    filename = file.filename.lower().strip()
    if not filename.endswith(".xlsx"):
        return jsonify({'success': False, 'message': 'Only .xlsx Excel files are supported.'}), 400

    raw = file.stream.read()
    try:
        wb = load_workbook(io.BytesIO(raw), data_only=True)
    except Exception as e:
        return jsonify({'success': False, 'message': f'Could not read Excel file: {str(e)}'}), 400

    ws = wb.active
    header_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), tuple())
    fieldnames = [str(v) if v is not None else "" for v in header_row]

    key_map = {}
    for raw_header in fieldnames or []:
        h = normalize_header(raw_header)
        key_map[h] = raw_header

        if h in ("name", "student_name", "candidate_name"):
            key_map["name"] = raw_header
        elif h in ("seat_no", "seatno", "usn", "univ_seat_no", "student_id", "roll_no"):
            key_map["seat_no"] = raw_header
        elif h in ("total", "total_marks", "average", "avg", "marks", "score"):
            key_map["total"] = raw_header
        elif h in ("group", "group_no", "group_number", "team", "team_id", "team_number"):
            key_map["group_no"] = raw_header
        elif h in ("project_title", "title"):
            key_map["project_title"] = raw_header
        elif h in ("project_guide", "guide", "guide_name"):
            key_map["project_guide"] = raw_header
        elif h in ("member1", "member_1", "chairperson"):
            key_map["member1"] = raw_header
        elif h in ("member2", "member_2"):
            key_map["member2"] = raw_header
        elif h in ("internal_guide", "internal_guide_marks"):
            key_map["internal_guide"] = raw_header
        elif h in ("literature", "literature_survey"):
            key_map["literature_survey"] = raw_header
        elif h in ("problem", "problem_identification"):
            key_map["problem_identification"] = raw_header
        elif h in ("presentation", "project_presentation_skill", "presentation_skill"):
            key_map["presentation"] = raw_header
        elif h in ("qa", "qna", "question_answer", "question_and_answer_session", "q_a"):
            key_map["question_and_answer_session"] = raw_header

    if "name" not in key_map and "seat_no" not in key_map:
        return jsonify({'success': False, 'message': 'Excel file must contain at least Student Name or USN/Seat No.'}), 400

    updated_count = 0
    matched_students = []
    unmatched_rows = []

    for vals in ws.iter_rows(min_row=2, values_only=True):
        row = {}
        for i, key in enumerate(fieldnames):
            row[key] = vals[i] if i < len(vals) else None

        name = str(row.get(key_map.get("name", ""), "") or "").strip()
        seat_no = str(row.get(key_map.get("seat_no", ""), "") or "").strip()

        if not name and not seat_no:
            continue

        student = None
        if seat_no:
            student = User.query.filter(
                (User.usn == seat_no.upper()) |
                (User.student_id == seat_no.upper()) |
                (User.email == seat_no.lower())
            ).first()

        if not student and name:
            student = User.query.filter(
                (User.full_name.ilike(f"%{name}%")) &
                (User.role.in_(['STUDENT', 'TEAM_LEADER']))
            ).first()

        if not student:
            unmatched_rows.append(f"{name or 'Unknown'} ({seat_no or 'No USN'})")
            continue

        tm = TeamMember.query.filter_by(user_id=student.id).first()
        team = tm.team_obj if tm else Team.query.filter_by(leader_id=student.id).first()
        team_id = team.id if team else None

        try:
            comp, m1_comp, m2_comp, guide_comp = map_excel_columns_to_criteria(
                row, key_map, phase, review_no
            )
            total = sum(comp.values())
        except Exception:
            raw_tot = row.get(key_map.get("total", ""))
            try:
                tot_val = float(raw_tot) if raw_tot is not None else 0.0
            except (ValueError, TypeError):
                tot_val = 0.0
            comp = reverse_engineer_components(int(round(tot_val)), phase, review_no)
            m1_comp = comp.copy()
            m2_comp = comp.copy()
            guide_comp = comp.copy()
            total = sum(comp.values())

        mark_record = StudentReviewMark.query.filter_by(
            student_id=student.id,
            phase_number=phase,
            review_number=review_no
        ).first()

        if not mark_record:
            mark_record = StudentReviewMark(
                student_id=student.id,
                team_id=team_id,
                phase_number=phase,
                review_number=review_no,
                attempt_number=1,
                max_marks=100.0
            )
            db.session.add(mark_record)

        mark_record.marks_obtained = float(total)
        mark_record.max_marks = 100.0
        mark_record.criteria1 = float(comp.get("criteria1", 0))
        mark_record.criteria2 = float(comp.get("criteria2", 0))
        mark_record.criteria3 = float(comp.get("criteria3", 0))
        mark_record.criteria4 = float(comp.get("criteria4", 0))

        mark_record.evaluated_at = datetime.now(timezone.utc)
        updated_count += 1
        matched_students.append(f"{student.full_name} ({student.usn or student.student_id})")

    db.session.commit()

    return jsonify({
        'success': True,
        'message': f"Successfully imported marks for {updated_count} students in Phase {phase} Review {review_no}.",
        'updated_count': updated_count,
        'matched_students': matched_students,
        'unmatched_rows': unmatched_rows
    }), 200

# ===================================================================
# 12. NOTIFICATIONS
# ===================================================================

@admin_bp.route('/notifications', methods=['GET'])
@admin_required
def get_admin_notifications():
    """
    GET /api/admin/notifications
    Admin views all recent system notifications.
    """
    notifs = Notification.query.order_by(Notification.created_at.desc()).limit(50).all()
    return jsonify({
        'success': True,
        'count': len(notifs),
        'notifications': [n.to_dict() for n in notifs]
    }), 200

@admin_bp.route('/notifications', methods=['POST'])
@admin_required
def create_admin_notification():
    """
    POST /api/admin/notifications
    Admin broadcasts an announcement or alert to system users.
    """
    data = request.get_json() or {}
    title = data.get('title', '').strip()
    message = data.get('message', '').strip()
    target_role = data.get('target_role', 'ALL').strip().upper()

    if not title or not message:
        return jsonify({'success': False, 'message': 'Title and Message are required.'}), 400

    query = User.query
    if target_role != 'ALL':
        query = query.filter_by(role=target_role)

    users = query.all()
    created_count = 0
    for u in users:
        n = Notification(
            user_id=u.id,
            title=title,
            message=message
        )
        db.session.add(n)
        created_count += 1

    db.session.commit()
    return jsonify({
        'success': True,
        'message': f"Notification broadcasted to {created_count} users successfully."
    }), 201

# ===================================================================
# 13. USER & ROLE MANAGEMENT
# ===================================================================

@admin_bp.route('/users', methods=['GET'])
@admin_required
def get_all_users():
    """
    GET /api/admin/users
    Query params: role, search, department_id
    """
    role = request.args.get('role', 'ALL').strip()
    search = request.args.get('search', '').strip()
    dept_id = _resolve_department_id(request.args.get('department_id'))

    base_query = User.query
    if dept_id is not None:
        base_query = base_query.filter_by(department_id=dept_id)

    base_users = base_query.order_by(User.full_name.asc()).all()

    def _matches_role(u, target_role):
        if target_role in ['Students', 'STUDENT']:
            return u.role in ['STUDENT', 'TEAM_LEADER'] or u.has_role('STUDENT') or u.has_role('TEAM_LEADER')
        if target_role in ['Faculty', 'GUIDE']:
            return u.role == 'GUIDE' or u.has_role('GUIDE')
        if target_role in ['Coordinators', 'COORDINATOR']:
            return u.role == 'COORDINATOR' or u.has_role('COORDINATOR')
        if target_role in ['Administrators', 'ADMIN']:
            return u.role == 'ADMIN' or u.has_role('ADMIN')
        return True

    students_count = sum(1 for u in base_users if _matches_role(u, 'Students'))
    faculty_count = sum(1 for u in base_users if _matches_role(u, 'Faculty'))
    coordinators_count = sum(1 for u in base_users if _matches_role(u, 'Coordinators'))
    admins_count = sum(1 for u in base_users if _matches_role(u, 'Administrators'))

    search_lower = search.lower()
    users = []
    for u in base_users:
        if not _matches_role(u, role):
            continue
        if search_lower:
            haystack = ' '.join(filter(None, [u.full_name, u.email, u.usn, u.student_id])).lower()
            if search_lower not in haystack:
                continue
        users.append(u)

    results = []
    for u in users:
        tm = TeamMember.query.filter_by(user_id=u.id).first()
        team_obj = tm.team_obj if tm else Team.query.filter_by(leader_id=u.id).first()
        team_code = team_obj.team_id if team_obj else ('Not Assigned' if u.role in ['STUDENT', 'TEAM_LEADER'] else '-')

        results.append({
            'user_db_id': u.id,
            'id': u.student_id or f"PRMES-USR-{u.id:04d}",
            'name': u.full_name,
            'full_name': u.full_name,
            'usn': u.usn or 'N/A',
            'email': u.email,
            'phone': u.phone or 'N/A',
            'role': u.role,
            'department_id': u.department_id,
            'dept': u.department or 'Computer Science & Engineering',
            'department': u.department or 'Computer Science & Engineering',
            'semester': u.semester or '7th Semester',
            'section': u.section or 'A',
            'team': team_code,
            'desig': u.designation or ('Faculty Guide' if u.role == 'GUIDE' else '-'),
            'spec': u.specialization or ('Computer Science' if u.role == 'GUIDE' else '-'),
            'status': u.status or 'Active',
            'date': u.created_at.strftime('%d %b %Y') if u.created_at else 'N/A'
        })

    return jsonify({
        'success': True,
        'department_id': dept_id,
        'total_users': len(base_users) if dept_id is not None else len(results),
        'filtered_count': len(results),
        'counts': {
            'Students': students_count,
            'Faculty': faculty_count,
            'Coordinators': coordinators_count,
            'Administrators': admins_count
        },
        'users': results
    }), 200

@admin_bp.route('/users/<int:user_id>/status', methods=['PATCH', 'POST'])
@admin_required
def toggle_user_status(user_id):
    """
    PATCH /api/admin/users/<id>/status
    Admin toggles or updates user status (Active / Inactive).
    """
    from models.activity_log import log_activity

    data = request.get_json() or {}
    new_status = data.get('status', '').strip()

    u = User.query.get(user_id)
    if not u:
        return jsonify({'success': False, 'message': 'User record not found.'}), 404

    if u.role == 'ADMIN' or u.has_role('ADMIN'):
        return jsonify({'success': False, 'message': 'Security Restriction: System Administrator accounts cannot be deactivated or deleted.'}), 403

    if not new_status:
        new_status = 'Inactive' if u.status == 'Active' else 'Active'

    actor = getattr(request, 'current_admin_user', None) or get_authenticated_admin(
        request.headers.get('X-User-Email') or request.args.get('email', '')
    )
    u.status = new_status
    log_activity(
        action_type='ACCOUNT_DEACTIVATED' if new_status == 'Inactive' else 'ACCOUNT_REACTIVATED',
        description=f"{actor.role if actor else 'ADMIN'} updated status of {u.role} account {u.full_name} ({u.email}) to {new_status}.",
        user_id=u.id,
        actor_id=actor.id if actor else None,
        reference_key=f"user:{u.id}",
    )
    db.session.commit()

    return jsonify({
        'success': True,
        'message': f"User status updated to {new_status}.",
        'user_id': u.id,
        'status': u.status
    }), 200

@admin_bp.route('/users/<int:user_id>/role', methods=['POST'])
@admin_required
def update_user_role(user_id):
    """
    POST /api/admin/users/<id>/role
    Admin changes user role (STUDENT, TEAM_LEADER, GUIDE, COORDINATOR, ADMIN).
    """
    data = request.get_json() or {}
    new_role = data.get('role', '').strip().upper()

    from models.user import VALID_ROLES
    if new_role not in VALID_ROLES:
        return jsonify({'success': False, 'message': f"Invalid role '{new_role}'. Must be one of {VALID_ROLES}."}), 400

    u = User.query.get(user_id)
    if not u:
        return jsonify({'success': False, 'message': 'User record not found.'}), 404

    u.role = new_role
    # Also sync UserRole
    if not UserRole.query.filter_by(user_id=u.id, role=new_role).first():
        db.session.add(UserRole(user_id=u.id, role=new_role))

    db.session.commit()

    return jsonify({
        'success': True,
        'message': f"Role for {u.full_name} updated to {new_role}.",
        'user_id': u.id,
        'role': u.role
    }), 200

@admin_bp.route('/departments', methods=['GET'])
@admin_required
def get_departments():
    depts = Department.query.order_by(Department.department_name.asc()).all()
    result = []
    for d in depts:
        dept_users = User.query.filter_by(department_id=d.id).all()
        dept_students = sum(1 for u in dept_users if u.has_role('STUDENT') or u.has_role('TEAM_LEADER'))
        dept_faculty = sum(1 for u in dept_users if u.has_role('GUIDE'))
        dept_hod = next((u for u in dept_users if u.role == 'HOD' or u.has_role('HOD')), None)
        dept_coord = next((u for u in dept_users if u.has_role('COORDINATOR')), None)
        result.append({
            'id': d.id,
            'name': d.department_name,
            'code': d.department_code,
            'status': d.status,
            'has_hod': bool(dept_hod),
            'hod': _serialize_hod_summary(dept_hod, d),
            'head': dept_hod.full_name if dept_hod else (dept_coord.full_name if dept_coord else 'Department Admin'),
            'studentsCount': dept_students,
            'facultyCount': dept_faculty
        })
    return jsonify({'success': True, 'departments': result}), 200


@admin_bp.route('/departments/<int:dept_id>', methods=['GET'])
@admin_required
def get_department_details(dept_id):
    """
    GET /api/admin/departments/<dept_id>
    Returns complete database-driven metrics, enrolled students, faculty guides,
    projects/teams, and 4-stage review progress strictly filtered by dept_id.
    """
    from routes.student_routes import get_team_review_statuses, ALLOWED_DOC_TYPES
    from routes.guide_routes import (
        STAGE_REQUIRED_DOCS,
        get_stage_document_approval_state,
        get_stage_marks_completion_state,
    )

    dept = Department.query.get(dept_id)
    if not dept:
        return jsonify({'success': False, 'message': 'Department not found.'}), 404

    dept_users = User.query.filter_by(department_id=dept.id).order_by(User.full_name.asc()).all()
    dept_user_ids = {u.id for u in dept_users}
    dept_hod = next((u for u in dept_users if u.role == 'HOD' or u.has_role('HOD')), None)
    dept_coord = next((u for u in dept_users if u.has_role('COORDINATOR')), None)

    # 1. Enrolled Students in Department
    students_list = []
    student_ids = set()
    for u in dept_users:
        if u.has_role('STUDENT') or u.has_role('TEAM_LEADER'):
            student_ids.add(u.id)
            students_list.append({
                'id': u.id,
                'student_id': u.student_id,
                'full_name': u.full_name or 'Student',
                'usn': u.usn or u.student_id or '—',
                'email': u.email or '',
                'semester': u.semester or '—',
                'section': u.section or '—',
                'role': 'TEAM_LEADER' if u.has_role('TEAM_LEADER') else 'STUDENT',
                'status': u.status or 'Active',
            })

    # 2. Faculty Guides in Department
    guides_list = []
    for u in dept_users:
        if u.has_role('GUIDE'):
            prefs = u.get_specialization_preferences() if hasattr(u, 'get_specialization_preferences') else []
            spec_str = prefs[0] if prefs else (u.specialization or 'General')
            assigned_cnt = Team.query.filter_by(guide_id=u.id).count()
            guides_list.append({
                'id': u.id,
                'faculty_id': u.student_id,
                'full_name': u.full_name or 'Faculty Guide',
                'email': u.email or '',
                'designation': u.designation or 'Faculty Guide',
                'specialization': spec_str,
                'assigned_teams_count': assigned_cnt,
                'status': u.status or 'Active',
            })

    # 3. Projects (Teams) belonging to Department (leader or members in dept_id)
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
            'rejected_count': 0,
            'open_count': 0,
            'locked_count': 0,
        }
        for p, r, key, title, req_docs in STAGE_DEFS
    }

    projects_list = []
    active_projects_count = 0
    completed_projects_count = 0

    for t in dept_teams:
        leader_user = User.query.get(t.leader_id) if t.leader_id else None
        guide_user = User.query.get(t.guide_id) if t.guide_id else None
        r_map = get_team_review_statuses(t.id)
        team_docs = DocumentSubmission.query.filter_by(team_id=t.id).order_by(
            DocumentSubmission.attempt_number.desc(),
            DocumentSubmission.created_at.desc(),
            DocumentSubmission.id.desc()
        ).all()

        team_review_stages = []
        completed_stages_for_team = 0

        for p, r, key, title, req_docs in STAGE_DEFS:
            r_obj = r_map.get((p, r))
            stage_docs_ok, latest_docs = get_stage_document_approval_state(t.id, p, r)
            m_state = get_stage_marks_completion_state(
                t, p, r, review_obj=r_obj, stage_docs_approved=stage_docs_ok
            )

            # Check submitted docs in this stage
            stage_doc_rows = [
                d for d in team_docs
                if ALLOWED_DOC_TYPES.get(d.doc_type, (None, None)) == (p, r)
            ]
            has_submitted = len(stage_doc_rows) > 0
            latest_rejected = any(d.status in ('REJECTED', 'CHANGES_REQUESTED') for d in latest_docs)
            raw_status = r_obj.status if r_obj else 'LOCKED'

            if m_state['marks_completed']:
                submission_status = 'Submitted'
                approval_status = 'Approved'
                evaluation_status = 'Evaluated'
                completed_stages_for_team += 1
                stage_aggregates[key]['submitted_count'] += 1
                stage_aggregates[key]['approved_count'] += 1
                stage_aggregates[key]['evaluated_count'] += 1
            elif stage_docs_ok or raw_status == 'DOCUMENT_APPROVED':
                submission_status = 'Submitted'
                approval_status = 'Approved'
                evaluation_status = 'Marks Pending'
                stage_aggregates[key]['submitted_count'] += 1
                stage_aggregates[key]['approved_count'] += 1
            elif raw_status in ('CHANGES_REQUESTED', 'REJECTED') or (latest_rejected and not any(d.status in ('SUBMITTED', 'UNDER_REVIEW') for d in latest_docs)):
                submission_status = 'Revision Required'
                approval_status = 'Rejected'
                evaluation_status = 'Pending'
                stage_aggregates[key]['submitted_count'] += 1
                stage_aggregates[key]['rejected_count'] += 1
            elif has_submitted or raw_status in ('SUBMITTED', 'UNDER_REVIEW'):
                submission_status = 'Submitted'
                approval_status = 'Pending Review'
                evaluation_status = 'Pending'
                stage_aggregates[key]['submitted_count'] += 1
            elif raw_status == 'LOCKED':
                submission_status = 'Locked'
                approval_status = 'Locked'
                evaluation_status = 'Locked'
                stage_aggregates[key]['locked_count'] += 1
            else:
                submission_status = 'Pending Submission'
                approval_status = 'Pending'
                evaluation_status = 'Open'
                stage_aggregates[key]['open_count'] += 1

            team_review_stages.append({
                'stage_key': key,
                'phase_number': p,
                'review_number': r,
                'title': title,
                'submission_status': submission_status,
                'approval_status': approval_status,
                'evaluation_status': evaluation_status,
                'marks_completed': bool(m_state['marks_completed']),
                'marks': m_state['awarded_marks'],
            })

        is_team_completed = (completed_stages_for_team == 4) or (t.status == 'Completed')
        if is_team_completed:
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
            'leader': leader_user.full_name if leader_user else 'Team Leader',
            'leader_id': t.leader_id,
            'leader_name': leader_user.full_name if leader_user else 'Team Leader',
            'leader_usn': (leader_user.usn or leader_user.student_id) if leader_user else '—',
            'guide': guide_user.full_name if guide_user else 'Pending Allocation',
            'guide_name': guide_user.full_name if guide_user else 'Pending Allocation',
            'guide_id': t.guide_id,
            'coordinator': dept_coord.full_name if dept_coord else 'Department Coordinator',
            'domain': t.domain or 'Unassigned Domain',
            'stage': t.current_stage or 'Team Registration',
            'current_stage': t.current_stage or 'Team Registration',
            'status': proj_status,
            'members_count': len(t.members) if t.members else 0,
            'members': [m.to_dict() for m in (t.members or [])],
            'documents': [d.to_dict() for d in team_docs],
            'reviews': team_review_stages,
        })

    # Compute overall status per review stage across department teams
    review_progress_list = []
    for _, _, key, _, _ in STAGE_DEFS:
        agg = stage_aggregates[key]
        tot = agg['total_teams']
        if tot == 0:
            agg['overall_status'] = 'No Projects'
        elif agg['evaluated_count'] == tot:
            agg['overall_status'] = 'Completed'
        elif agg['submitted_count'] > 0 or agg['approved_count'] > 0 or agg['evaluated_count'] > 0 or agg['open_count'] > 0:
            agg['overall_status'] = 'In Progress'
        else:
            agg['overall_status'] = 'Locked'
        review_progress_list.append(agg)

    return jsonify({
        'success': True,
        'department': {
            'id': dept.id,
            'name': dept.department_name,
            'code': dept.department_code,
            'status': dept.status or 'Active',
            'has_hod': bool(dept_hod),
            'hod': _serialize_hod_summary(dept_hod, dept),
            'head': dept_hod.full_name if dept_hod else (dept_coord.full_name if dept_coord else 'Department Admin'),
            'total_students': len(students_list),
            'total_faculty': len(guides_list),
            'total_projects': len(projects_list),
            'total_active_projects': active_projects_count,
            'total_completed_projects': completed_projects_count,
        },
        'students': students_list,
        'faculty_guides': guides_list,
        'projects': projects_list,
        'review_progress': review_progress_list,
    }), 200

@admin_bp.route('/departments', methods=['POST'])
@admin_required
def create_department():
    data = request.get_json() or {}
    name = (data.get('department_name') or data.get('name', '')).strip()
    code = (data.get('department_code') or data.get('code', '')).strip().upper()

    if not name or not code:
        return jsonify({'success': False, 'message': 'Department Name and Code required.'}), 400

    inst = Institution.query.first()
    dept = Department(
        institution_id=inst.id if inst else None,
        department_name=name,
        department_code=code,
        status='Active'
    )
    db.session.add(dept)
    db.session.commit()

    return jsonify({
        'success': True,
        'message': f"Department '{name}' ({code}) created.",
        'department': dept.to_dict()
    }), 201

@admin_bp.route('/past-projects', methods=['GET'])
@admin_required
def get_past_projects():
    from services.past_project_service import normalize_source_period

    q = request.args.get('q', '').strip()
    source_period = normalize_source_period(request.args.get('source_period', '').strip())
    review_filter = request.args.get('needs_manual_review', '').strip().lower()

    query = PastProject.query
    if source_period:
        query = query.filter(PastProject.source_period == source_period)
    if review_filter in ('true', '1', 'yes'):
        query = query.filter(PastProject.needs_manual_review == True)
    elif review_filter in ('false', '0', 'no'):
        query = query.filter(PastProject.needs_manual_review == False)

    if q:
        like_pat = f"%{q}%"
        query = query.filter(
            (PastProject.project_title.ilike(like_pat)) |
            (PastProject.guide_name.ilike(like_pat)) |
            (PastProject.group_no.ilike(like_pat)) |
            (PastProject.broad_area.ilike(like_pat)) |
            (PastProject.department.ilike(like_pat)) |
            (PastProject.academic_year.ilike(like_pat)) |
            (PastProject.students_json.ilike(like_pat))
        )

    def _sort_key(p):
        g_num = 0
        if p.group_no and p.group_no.strip().upper().startswith('G') and p.group_no.strip()[1:].isdigit():
            g_num = int(p.group_no.strip()[1:])
        return (p.source_period or '', -g_num if g_num else 0, p.id)

    projects = query.order_by(PastProject.source_period.desc(), PastProject.id.asc()).all()
    if source_period:
        projects.sort(key=lambda p: (
            int(p.group_no[1:]) if (p.group_no and p.group_no.upper().startswith('G') and p.group_no[1:].isdigit()) else 9999,
            p.id
        ))

    total_count = PastProject.query.count()
    manual_review_count = PastProject.query.filter_by(needs_manual_review=True).count()
    distinct_periods = sorted(
        {r[0] for r in db.session.query(PastProject.source_period).distinct().all() if r[0]},
        reverse=True
    )

    return jsonify({
        'success': True,
        'count': len(projects),
        'total_count': total_count,
        'manual_review_count': manual_review_count,
        'periods': distinct_periods,
        'projects': [p.to_dict() for p in projects]
    }), 200

@admin_bp.route('/past-projects', methods=['POST'])
@admin_required
def add_past_project():
    from services.past_project_service import normalize_source_period

    data = request.get_json() or {}
    title = data.get('project_title', '').strip()
    if not title:
        return jsonify({'success': False, 'message': 'Project title is required.'}), 400

    period = normalize_source_period(data.get('source_period', '2022-25')) or '2022-25'
    existing = PastProject.query.filter(
        PastProject.source_period == period,
        db.func.lower(PastProject.project_title) == title.lower()
    ).first()
    if existing:
        return jsonify({'success': False, 'message': f"Project '{title}' already exists for period {period}."}), 409

    p = PastProject(
        project_title=title,
        source_period=period,
        group_no=data.get('group_no'),
        guide_name=data.get('guide_name'),
        broad_area=data.get('broad_area') or data.get('domain'),
        department=data.get('department'),
        academic_year=data.get('academic_year') or period,
        semester=data.get('semester'),
        needs_manual_review=False,
    )
    db.session.add(p)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Past project added.', 'project': p.to_dict()}), 201


@admin_bp.route('/past-projects/<int:p_id>', methods=['PUT', 'PATCH'])
@admin_required
def update_past_project(p_id):
    p = PastProject.query.get(p_id)
    if not p:
        return jsonify({'success': False, 'message': 'Past project not found.'}), 404

    data = request.get_json() or {}
    if 'project_title' in data:
        new_title = str(data.get('project_title') or '').strip()
        if not new_title:
            return jsonify({'success': False, 'message': 'Project title cannot be empty.'}), 400
        p.project_title = new_title
        p.needs_manual_review = False
        p.review_note = None
    if 'broad_area' in data or 'domain' in data:
        p.broad_area = str(data.get('broad_area') or data.get('domain') or '').strip() or p.broad_area
    if 'guide_name' in data:
        p.guide_name = str(data.get('guide_name') or '').strip() or p.guide_name

    db.session.commit()
    return jsonify({'success': True, 'message': 'Past project updated.', 'project': p.to_dict()}), 200


@admin_bp.route('/past-projects/import-pdf', methods=['POST'])
@admin_required
def admin_import_past_projects_pdf():
    """
    POST /api/admin/past-projects/import-pdf
    Idempotently extracts and imports past project group records from an uploaded PDF file.
    """
    from services.past_project_service import import_past_projects_from_pdf

    file = request.files.get('file')
    if not file or not file.filename:
        return jsonify({'success': False, 'message': 'Please upload a .pdf project list file.'}), 400
    if not file.filename.lower().strip().endswith('.pdf'):
        return jsonify({'success': False, 'message': 'Only .pdf files are supported for this import.'}), 400

    source_period = (request.form.get('source_period') or '').strip() or None
    try:
        summary = import_past_projects_from_pdf(file.stream.read(), source_period=source_period)
        return jsonify(summary), 200
    except Exception as exc:
        db.session.rollback()
        return jsonify({'success': False, 'message': f'Failed to import PDF: {str(exc)}'}), 400

@admin_bp.route('/past-projects/<int:p_id>', methods=['DELETE'])
@admin_required
def delete_past_project(p_id):
    p = PastProject.query.get(p_id)
    if not p:
        return jsonify({'success': False, 'message': 'Past project not found.'}), 404
    db.session.delete(p)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Past project deleted.'}), 200


@admin_bp.route('/departments/<int:dept_id>', methods=['PUT', 'PATCH'])
@admin_required
def update_department(dept_id):
    """Update department name, code, or active status persistently in MySQL."""
    dept = Department.query.get(dept_id)
    if not dept:
        return jsonify({'success': False, 'message': 'Department not found.'}), 404

    data = request.get_json() or {}
    new_name = data.get('department_name') or data.get('name')
    new_code = data.get('department_code') or data.get('code')
    new_status = data.get('status')

    if new_name is not None and str(new_name).strip():
        dept.department_name = str(new_name).strip()
    if new_code is not None and str(new_code).strip():
        dept.department_code = str(new_code).strip().upper()
    if new_status is not None and str(new_status).strip():
        dept.status = str(new_status).strip()

    db.session.commit()
    return jsonify({
        'success': True,
        'message': f"Department '{dept.department_name}' updated.",
        'department': {
            'id': dept.id,
            'name': dept.department_name,
            'code': dept.department_code,
            'status': dept.status,
            **dept.to_dict(),
        }
    }), 200


@admin_bp.route('/hods', methods=['GET'])
@admin_required
def list_department_hods():
    """List all registered HOD accounts with department info, email delivery status, and account status."""
    depts_by_id = {d.id: d for d in Department.query.all()}
    all_users = User.query.order_by(User.created_at.desc(), User.id.desc()).all()
    hods = [
        _serialize_hod_summary(u, depts_by_id.get(u.department_id))
        for u in all_users
        if u.role == 'HOD' or u.has_role('HOD')
    ]
    return jsonify({'success': True, 'hods': hods}), 200


@admin_bp.route('/hods', methods=['POST'])
@admin_required
def register_department_hod():
    """
    POST /api/admin/hods
    Admin-only registration of a Department Head (HOD) assigned to a single department.
    Enforces: one HOD per department (prevents duplicates), stores in existing users table,
    and sends invitation/temporary credentials via EmailService.
    """
    import secrets
    import string
    from services.email_service import EmailService

    data = request.get_json() or {}
    dept_id_raw = data.get('department_id') or data.get('departmentId')
    full_name = str(data.get('full_name') or data.get('name') or '').strip()
    email = str(data.get('email') or '').strip().lower()
    employee_id = str(data.get('employee_id') or data.get('employeeId') or data.get('student_id') or '').strip().upper()
    phone = str(data.get('phone') or '').strip() or None
    designation = str(data.get('designation') or '').strip() or 'Head of Department (HOD)'
    raw_password = str(data.get('password') or '').strip()

    if not dept_id_raw or not full_name or not email or not employee_id:
        return jsonify({
            'success': False,
            'message': 'Department, HOD Full Name, Email, and Employee ID are required.'
        }), 400

    dept = Department.query.get(int(dept_id_raw)) if str(dept_id_raw).isdigit() else Department.query.filter_by(department_code=str(dept_id_raw).strip().upper()).first()
    if not dept:
        return jsonify({'success': False, 'message': 'Selected department not found.'}), 404

    # Prevent duplicate HOD accounts for the same department
    dept_users = User.query.filter_by(department_id=dept.id).all()
    existing_dept_hod = next((u for u in dept_users if u.role == 'HOD' or u.has_role('HOD')), None)
    if existing_dept_hod:
        return jsonify({
            'success': False,
            'message': f"An HOD account ({existing_dept_hod.full_name} / {existing_dept_hod.email}) is already registered for {dept.department_name} ({dept.department_code}). Duplicate HOD accounts for the same department are not allowed."
        }), 409

    # Prevent duplicate email or employee ID across users table
    dup_user = User.query.filter(
        (User.email == email) |
        (User.student_id == employee_id)
    ).first()
    if dup_user:
        return jsonify({
            'success': False,
            'message': 'An account with this Email or Employee ID already exists in PRMES.'
        }), 400

    if raw_password:
        temp_password = raw_password
    else:
        # Exclude visually ambiguous characters (0/O, 1/I/l) so manual typing from email is error-free
        alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'
        temp_password = 'HOD@' + ''.join(secrets.choice(alphabet) for _ in range(8))

    inst = Institution.query.get(dept.institution_id) if dept.institution_id else Institution.query.first()
    college_name = inst.institution_name if inst else 'Guru Nanak Dev Engineering College, Bidar'

    hod_user = User(
        role='HOD',
        student_id=employee_id,
        full_name=full_name,
        email=email,
        phone=phone,
        institution_id=inst.id if inst else dept.institution_id,
        department_id=dept.id,
        college=college_name,
        department=dept.department_name,
        designation=designation,
        semester=None,
        section=None,
        status='Active',
        must_change_password=True,
    )
    hod_user.set_password(temp_password)
    db.session.add(hod_user)
    db.session.flush()
    db.session.add(UserRole(user_id=hod_user.id, role='HOD'))
    db.session.commit()

    email_sent = EmailService.send_hod_credentials_email(
        to_email=hod_user.email,
        full_name=hod_user.full_name,
        employee_id=hod_user.student_id,
        temp_password=temp_password,
        department_name=dept.department_name,
        department_code=dept.department_code,
        college=college_name,
    )

    delivery_status = 'Sent' if email_sent else 'Delivery Pending (SMTP)'
    hod_user.invite_email_status = delivery_status
    db.session.commit()

    return jsonify({
        'success': True,
        'message': (
            f"HOD account registered for {dept.department_name} ({dept.department_code}). Credentials sent to {hod_user.email}."
            if email_sent
            else f"HOD account registered for {dept.department_name} ({dept.department_code}). SMTP email not configured — please share temporary credentials directly."
        ),
        'email_sent': bool(email_sent),
        'email_delivery_status': delivery_status,
        'temporary_password': temp_password,
        'hod': _serialize_hod_summary(hod_user, dept),
    }), 201


@admin_bp.route('/alerts', methods=['GET'])
@admin_required
def get_admin_alerts():
    """Return real MySQL-derived system alerts."""
    alerts = _build_real_system_alerts()
    return jsonify({
        'success': True,
        'count': len(alerts),
        'alerts': alerts,
    }), 200


@admin_bp.route('/system-health', methods=['GET'])
@admin_required
def get_admin_system_health():
    """Return real operational status and measured latencies for backend subsystems."""
    health = _measure_system_health()
    return jsonify({
        'success': True,
        'health': health,
    }), 200


@admin_bp.route('/announcements', methods=['GET'])
@admin_required
def get_admin_announcements():
    """Return published announcements stored in MySQL (newest first)."""
    rows = Announcement.query.order_by(Announcement.created_at.desc(), Announcement.id.desc()).all()
    return jsonify({
        'success': True,
        'count': len(rows),
        'announcements': [a.to_dict() for a in rows],
    }), 200


@admin_bp.route('/announcements', methods=['POST'])
@admin_required
def create_admin_announcement():
    """Persist an Admin announcement in MySQL and notify matching target audience users."""
    data = request.get_json() or {}
    title = str(data.get('title', '')).strip()
    message = str(data.get('message', '')).strip()
    audience = str(data.get('audience', 'All Students & Faculty')).strip() or 'All Students & Faculty'
    priority = str(data.get('priority', 'Normal')).strip() or 'Normal'

    if not title or not message:
        return jsonify({'success': False, 'message': 'Announcement title and message are required.'}), 400

    email = (request.headers.get('X-User-Email') or data.get('email') or '').strip()
    admin_user = get_authenticated_admin(email)

    ann = Announcement(
        title=title,
        message=message,
        audience=audience,
        priority=priority,
        status='Published',
        created_by=admin_user.full_name if admin_user else 'System Administrator',
        creator_id=admin_user.id if admin_user else None,
    )
    db.session.add(ann)
    db.session.flush()

    aud_low = audience.lower()
    if 'coordinator' in aud_low and 'student' not in aud_low and 'faculty' not in aud_low:
        target_roles = {'COORDINATOR'}
    elif 'faculty' in aud_low or 'guide' in aud_low:
        if 'student' in aud_low:
            target_roles = {'STUDENT', 'TEAM_LEADER', 'GUIDE', 'COORDINATOR'}
        else:
            target_roles = {'GUIDE'}
    elif 'student' in aud_low:
        target_roles = {'STUDENT', 'TEAM_LEADER'}
    else:
        target_roles = {'STUDENT', 'TEAM_LEADER', 'GUIDE', 'COORDINATOR'}

    recipients = [
        u for u in User.query.filter_by(status='Active').all()
        if any(u.has_role(r) or u.role == r for r in target_roles)
    ]
    for u in recipients:
        db.session.add(Notification(
            user_id=u.id,
            title=title,
            message=message,
            notif_type='Announcement',
            sender_name=ann.created_by,
        ))

    db.session.commit()
    return jsonify({
        'success': True,
        'message': f"Announcement published to {len(recipients)} user(s).",
        'recipient_count': len(recipients),
        'announcement': ann.to_dict(),
    }), 201


@admin_bp.route('/faculty/import', methods=['POST'])
@admin_required
def import_admin_faculty():
    """
    Import or update faculty guide accounts in MySQL from an uploaded CSV or Excel file,
    generate secure temporary passwords, and dispatch invitation emails via SMTP.
    """
    from services.faculty_import_service import process_faculty_import
    from services.guide_allocation_service import retry_pending_allocations

    file = request.files.get('file')
    if not file or not file.filename:
        return jsonify({'success': False, 'message': 'Please upload a .csv or .xlsx faculty file.'}), 400

    raw = file.stream.read()
    payload, status_code = process_faculty_import(file.filename, raw)

    if status_code == 200 and (
        payload.get('stats', {}).get('newFaculty', 0) > 0
        or payload.get('stats', {}).get('updatedFaculty', 0) > 0
    ):
        try:
            retry_pending_allocations()
        except Exception as alloc_exc:
            current_app.logger.warning('Auto-retry pending allocations after faculty import failed: %s', alloc_exc)

    return jsonify(payload), status_code


@admin_bp.route('/faculty/<int:user_id>/resend-credentials', methods=['POST'])
@admin_required
def resend_admin_faculty_credentials(user_id):
    """Regenerate temporary password and resend login credentials to a Faculty Guide via SMTP."""
    from services.faculty_import_service import resend_faculty_invite

    payload, status_code = resend_faculty_invite(user_id)
    return jsonify(payload), status_code
