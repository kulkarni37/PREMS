from flask import Blueprint, request, jsonify, current_app
from database.db import db
from models import (
    User, Team, TeamMember, DocumentSubmission, ReviewStatus,
    Notification, DailyDiary, GuideAllocation, StudentReviewMark,
    Department, Institution, ReviewSchedule, AcademicCalendarEvent
)
from constants.domains import FIXED_PROJECT_DOMAINS
from datetime import datetime, timezone
import os

coordinator_bp = Blueprint('coordinator', __name__, url_prefix='/api/coordinator')

CANONICAL_REVIEW_STAGES = {
    (1, 1): {
        'stage_name': 'Phase 1: Review 1 – Synopsis',
        'document_requirement': 'Synopsis'
    },
    (1, 2): {
        'stage_name': 'Phase 1: Review 2 – Project Report and Project PPT',
        'document_requirement': 'Project Report and Project PPT'
    },
    (2, 1): {
        'stage_name': 'Phase 2: Review 1 – Project PPT',
        'document_requirement': 'Project PPT'
    },
    (2, 2): {
        'stage_name': 'Phase 2: Review 2 – Final Project Report and Final Project PPT',
        'document_requirement': 'Final Project Report and Final Project PPT'
    }
}

def parse_time_str(time_str):
    if not time_str or not isinstance(time_str, str):
        return None
    s = time_str.strip()
    for fmt in ('%H:%M', '%I:%M %p', '%I:%M%p', '%H:%M:%S'):
        try:
            return datetime.strptime(s, fmt).time()
        except ValueError:
            pass
    return None

def parse_date_str(date_str):
    if not date_str or not isinstance(date_str, str):
        return None
    s = date_str.strip()
    for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%Y/%m/%d'):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None

def get_current_coordinator():
    email = request.headers.get('X-User-Email') or request.args.get('email')
    if not email and request.is_json:
        data = request.get_json(silent=True) or {}
        email = data.get('email')
    
    if email:
        user = User.query.filter_by(email=email.strip().lower()).first()
        if user and (user.has_role('COORDINATOR') or user.has_role('ADMIN')):
            return user
        return None

    # Fallback only when no email header or param was provided
    user = User.query.filter((User.role == 'COORDINATOR') | (User.role == 'ADMIN')).first()
    return user

def _require_coordinator():
    """Returns (user, None) for authorized Coordinator/Admin callers, else (None, error_tuple)."""
    user = get_current_coordinator()
    if not user or not (user.has_role('COORDINATOR') or user.has_role('ADMIN')):
        return None, (jsonify({
            'success': False,
            'message': 'Unauthorized: Only authorized Coordinators or Administrators can access this resource.'
        }), 403)
    return user, None


def _require_calendar_manager():
    """
    Strictly verifies an authenticated Admin or Coordinator caller for calendar write operations.
    Never falls back to an arbitrary database user when credentials are absent.
    """
    email = (request.headers.get('X-User-Email') or request.args.get('email') or '').strip().lower()
    if not email and request.is_json:
        data = request.get_json(silent=True) or {}
        email = str(data.get('email') or '').strip().lower()
    admin_id = (request.headers.get('X-Admin-ID') or '').strip()

    user = None
    if email:
        user = User.query.filter_by(email=email).first()
    elif admin_id:
        if str(admin_id).isdigit():
            user = User.query.get(int(admin_id))
        else:
            user = User.query.filter_by(student_id=admin_id).first()

    if not user:
        return None, (jsonify({
            'success': False,
            'message': 'Authentication required to manage academic calendar events.'
        }), 401)

    if not (user.has_role('COORDINATOR') or user.has_role('ADMIN')):
        return None, (jsonify({
            'success': False,
            'message': 'Forbidden: Only authorized Admin or Coordinator users can modify academic calendar events.'
        }), 403)

    return user, None

def _compute_batch_stages(teams):
    """Calculates the 8 canonical department batch progress stages from actual MySQL team records."""
    total_teams = len(teams)
    reg_count = total_teams
    formation_count = sum(1 for t in teams if len(t.members) >= 1)
    domain_count = sum(1 for t in teams if t.domain and t.domain.strip())
    guide_allocated_count = sum(1 for t in teams if t.guide_id is not None)
    dev_count = sum(1 for t in teams if t.guide_id is not None and t.status in ['Active', 'Completed'])

    rev1_count = 0
    rev2_count = 0
    final_eval_count = 0

    for t in teams:
        rev_map = {(r.phase_number, r.review_number): r for r in t.reviews}
        doc_types = {d.doc_type for d in t.documents}

        p1r1 = rev_map.get((1, 1))
        p1r2 = rev_map.get((1, 2))
        p2r1 = rev_map.get((2, 1))
        p2r2 = rev_map.get((2, 2))

        is_final_completed = (
            (p2r2 and p2r2.status in ['APPROVED', 'COMPLETED']) or
            t.status == 'Completed' or
            t.current_stage == 'Completed'
        )
        if is_final_completed:
            final_eval_count += 1

        has_rev2 = (
            (p1r2 and p1r2.status in ['OPEN', 'SUBMITTED', 'UNDER_REVIEW', 'APPROVED', 'COMPLETED']) or
            (p2r1 and p2r1.status in ['OPEN', 'SUBMITTED', 'UNDER_REVIEW', 'APPROVED', 'COMPLETED']) or
            any(dt in ['Phase1_Report', 'Review1_Report', 'Project_Report', 'Phase1_PPT', 'Review1_PPT', 'Project_PPT', 'Phase2_Review1_PPT', 'Phase2_PPT'] for dt in doc_types) or
            is_final_completed
        )
        if has_rev2:
            rev2_count += 1

        has_rev1 = (
            (p1r1 and p1r1.status in ['SUBMITTED', 'UNDER_REVIEW', 'APPROVED', 'COMPLETED']) or
            ('Synopsis' in doc_types) or
            has_rev2
        )
        if has_rev1:
            rev1_count += 1

    return [
        {'label': 'Registration', 'count': reg_count, 'total': total_teams},
        {'label': 'Team Formation', 'count': formation_count, 'total': total_teams},
        {'label': 'Domain Selection', 'count': domain_count, 'total': total_teams},
        {'label': 'Guide Allocated', 'count': guide_allocated_count, 'total': total_teams},
        {'label': 'Development', 'count': dev_count, 'total': total_teams},
        {'label': 'Review 1', 'count': rev1_count, 'total': total_teams},
        {'label': 'Review 2', 'count': rev2_count, 'total': total_teams},
        {'label': 'Final Evaluation', 'count': final_eval_count, 'total': total_teams},
    ]

def _get_coordinator_acad_context(coordinator_user):
    dept = coordinator_user.department if (coordinator_user and coordinator_user.department) else 'Computer Science & Engineering'
    latest_sch = ReviewSchedule.query.order_by(ReviewSchedule.created_at.desc()).first()
    acad_year = latest_sch.academic_year if (latest_sch and latest_sch.academic_year) else '2026-27'
    return dept, acad_year

def _build_unified_calendar_events():
    """
    Combines active ReviewSchedule entries (dynamically synchronized with Department Review Schedule)
    and custom AcademicCalendarEvent milestones/deadlines from MySQL, sorted chronologically.
    Zero duplicate copying: updating or deleting a review schedule automatically reflects here.
    """
    today = datetime.now().date()
    events = []

    schedules = ReviewSchedule.query.filter(
        ReviewSchedule.status != 'Cancelled'
    ).order_by(
        ReviewSchedule.review_date.asc(),
        ReviewSchedule.start_time.asc()
    ).all()

    for sch in schedules:
        sch_dict = sch.to_dict()
        date_str = sch.review_date.strftime('%Y-%m-%d') if sch.review_date else ''
        fmt_date = sch.review_date.strftime('%d %b %Y') if sch.review_date else ''
        is_final_defense = (sch.phase_number == 2 and sch.review_number == 2)
        review_stage_label = (
            'Phase 2 – Review 2 (Final Project Evaluation)'
            if is_final_defense
            else f"Phase {sch.phase_number} – Review {sch.review_number}"
        )
        if sch.status == 'Completed' or (sch.review_date and sch.review_date < today):
            status_val = 'Completed'
        elif sch.review_date and (sch.review_date - today).days <= 7:
            status_val = 'Approaching'
        else:
            status_val = 'Upcoming'
        events.append({
            'id': f"sch-{sch.id}",
            'source': 'review_schedule',
            'schedule_id': sch.id,
            'title': sch.stage_name,
            'type': 'Review Schedule',
            'event_type': 'Review Schedule',
            'event_date': date_str,
            'formatted_date': fmt_date,
            'start_time': sch.start_time,
            'end_time': sch.end_time,
            'time': f"{sch.start_time} - {sch.end_time}",
            'date': f"{fmt_date} • {sch.start_time} - {sch.end_time}",
            'phase': f"Phase {sch.phase_number}",
            'phase_number': sch.phase_number,
            'review_number': sch.review_number,
            'review_stage': review_stage_label,
            'document_requirement': sch.document_requirement or '',
            'panel': sch.panel_name or sch.panel_members,
            'panel_name': sch.panel_name or '',
            'panel_members': sch.panel_members,
            'description': sch.instructions or '',
            'instructions': sch.instructions or '',
            'status': status_val,
            'raw_status': sch.status,
            'schedule_data': sch_dict,
        })

    custom_events = AcademicCalendarEvent.query.filter(
        AcademicCalendarEvent.status != 'Cancelled'
    ).order_by(
        AcademicCalendarEvent.event_date.asc(),
        AcademicCalendarEvent.start_time.asc()
    ).all()

    for evt in custom_events:
        events.append(evt.to_calendar_dict())

    events.sort(key=lambda e: (e.get('event_date') or '', e.get('start_time') or ''))
    return events

def build_coordinator_documents_data(teams=None):
    if teams is None:
        teams = Team.query.all()
    teams_map = {t.id: t for t in teams}

    # Query all document submissions ordered by created_at desc
    all_docs = DocumentSubmission.query.order_by(
        DocumentSubmission.created_at.desc(),
        DocumentSubmission.id.desc()
    ).all()

    seen_keys = set()
    documents_data = []

    for d in all_docs:
        # Deduplication: for the same team and document type, only display the latest submission
        # Different submissions belonging to the same team (e.g. Synopsis, Report, PPT) are NOT combined.
        doc_key = (d.team_id, d.doc_type)
        if doc_key in seen_keys:
            continue
        seen_keys.add(doc_key)

        t_obj = teams_map.get(d.team_id)
        sub_user = User.query.get(d.submitted_by) if d.submitted_by else None

        # Format doc type cleanly (e.g. Phase1_Report -> Phase 1 Report)
        formatted_doc_type = d.doc_type.replace('_', ' ')

        # Determine clean status label
        status_raw = (d.status or 'SUBMITTED').upper()
        if status_raw in ['CHANGES_REQUESTED', 'REJECT', 'REJECTED']:
            display_status = 'REJECTED'
        elif status_raw in ['APPROVED', 'COMPLETED']:
            display_status = 'APPROVED'
        elif status_raw == 'UNDER_REVIEW':
            display_status = 'UNDER_REVIEW'
        else:
            display_status = 'SUBMITTED'

        documents_data.append({
            'id': str(d.id),
            'doc_id': d.id,
            'teamId': t_obj.team_id if t_obj else f"TEAM-{d.team_id}",
            'raw_team_id': d.team_id,
            'title': t_obj.title if t_obj else 'Project Submission',
            'docType': formatted_doc_type,
            'raw_doc_type': d.doc_type,
            'review_number': d.review_number,
            'attempt_number': d.attempt_number,
            'date': d.created_at.strftime('%d %b %Y') if d.created_at else 'Recent',
            'created_at': d.created_at.isoformat() if d.created_at else None,
            'status': display_status,
            'feedback': d.feedback or '',
            'filePath': d.file_path,
            'fileName': d.file_name,
            'file_url': f"/api/coordinator/documents/{d.id}/file",
            'submitted_by': sub_user.full_name if sub_user else 'Student'
        })

    # Exact dynamic statistics matching the submission list
    document_metrics = {
        'submitted': len(documents_data),
        'pending': sum(1 for d in documents_data if d['status'] in ['SUBMITTED', 'PENDING']),
        'underReview': sum(1 for d in documents_data if d['status'] == 'UNDER_REVIEW'),
        'approved': sum(1 for d in documents_data if d['status'] in ['APPROVED', 'COMPLETED']),
        'rejected': sum(1 for d in documents_data if d['status'] in ['REJECTED', 'CHANGES_REQUESTED'])
    }

    return documents_data, document_metrics

@coordinator_bp.route('/dashboard', methods=['GET'])
@coordinator_bp.route('/stats', methods=['GET'])
def get_coordinator_dashboard():
    """
    GET /api/coordinator/dashboard
    Returns 100% database-driven metrics, batch progress overview, teams, guides,
    document metrics, domain distribution, and evaluations from actual MySQL records.
    """
    coordinator_user = get_current_coordinator()

    # 1. Real Teams from MySQL
    teams = Team.query.order_by(Team.created_at.desc()).all()
    total_teams = len(teams)

    # Active Projects: status == 'Active'
    active_projects = sum(1 for t in teams if t.status == 'Active')

    # Guides: registered active faculty guides in MySQL
    all_users = User.query.filter_by(status='Active').all()
    registered_guides = [u for u in all_users if u.has_role('GUIDE')]
    guides_count = len(registered_guides)

    # Pending Allocations: teams with selected domain but no guide assigned
    pending_allocations = sum(1 for t in teams if t.guide_id is None and t.domain and t.domain.strip())

    # Upcoming Reviews: actual scheduled review stages in MySQL
    upcoming_reviews = ReviewSchedule.query.filter(ReviewSchedule.status.in_(['Scheduled', 'Active'])).count()

    # Pending Evaluations: actual review records awaiting guide evaluation
    pending_evaluations = ReviewStatus.query.filter(ReviewStatus.status.in_(['SUBMITTED', 'UNDER_REVIEW'])).count()

    stats = {
        'totalTeams': total_teams,
        'activeProjects': active_projects,
        'guides': guides_count,
        'pendingAllocations': pending_allocations,
        'upcomingReviews': upcoming_reviews,
        'pendingEvaluations': pending_evaluations,
    }

    # 2. Department Batch Progress Overview (Calculated from MySQL - 8 canonical stages, Review 3 removed)
    batch_stages = _compute_batch_stages(teams)

    # 3. Teams List
    teams_data = []
    for t in teams:
        leader_user = User.query.get(t.leader_id) if t.leader_id else None
        guide_user = User.query.get(t.guide_id) if t.guide_id else None
        
        status_label = 'On Track'
        if t.status == 'Completed' or t.current_stage == 'Completed':
            status_label = 'Completed'
        elif t.status == 'Inactive':
            status_label = 'At Risk'
        elif any(d.status in ['REJECTED', 'CHANGES_REQUESTED'] for d in t.documents):
            status_label = 'Needs Attention'
        elif t.guide_id is None and t.domain:
            status_label = 'Needs Attention'

        teams_data.append({
            'id': str(t.id),
            'team_id': t.team_id,
            'title': t.title or 'Untitled Project Team',
            'domain': t.domain or 'Unspecified Domain',
            'leader': leader_user.full_name if leader_user else 'Team Leader',
            'guide': guide_user.full_name if guide_user else 'Pending Allocation',
            'guide_id': t.guide_id,
            'membersCount': len(t.members) if t.members else 0,
            'stage': t.current_stage or 'Team Registration',
            'progress': 100 if (t.current_stage == 'Completed' or t.status == 'Completed') else (75 if 'Phase 2' in (t.current_stage or '') else (50 if 'Phase 1 Review 2' in (t.current_stage or '') else (25 if t.guide_id else 10))),
            'status': status_label,
            'members': [m.to_dict() for m in t.members],
            'documents': [d.to_dict() for d in t.documents]
        })

    # 4. Guides Workload & Allocation List
    guides_data = []
    total_guide_capacity = 0
    total_assigned_teams = 0

    for g in registered_guides:
        assigned_teams_count = Team.query.filter(Team.guide_id == g.id, Team.status.notin_(['Inactive', 'Dissolved'])).count()
        cap = 3  # Strict system limit
        available = max(0, cap - assigned_teams_count)
        status = 'Full' if available == 0 else 'Available'

        total_guide_capacity += cap
        total_assigned_teams += assigned_teams_count

        prefs = g.get_specialization_preferences()
        spec = g.specialization or (prefs[0] if prefs else (g.department or 'Computer Science & Engineering'))

        guides_data.append({
            'id': g.id,
            'name': g.full_name,
            'email': g.email,
            'specialization': spec,
            'preference_1': prefs[0] if len(prefs) > 0 else (g.specialization or None),
            'preference_2': prefs[1] if len(prefs) > 1 else None,
            'preference_3': prefs[2] if len(prefs) > 2 else None,
            'preferences': prefs,
            'assignedCount': assigned_teams_count,
            'capacity': cap,
            'availableSlots': available,
            'status': status
        })

    pending_teams_data = []
    for t in teams:
        if t.guide_id is None and t.domain and t.domain.strip():
            leader_user = User.query.get(t.leader_id) if t.leader_id else None
            clean_dom = t.domain.strip()
            matching = [g for g in registered_guides if clean_dom.lower() in [p.lower() for p in g.get_specialization_preferences()]]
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

            pending_teams_data.append({
                'id': str(t.id),
                'team_id': t.team_id,
                'title': t.title or 'Untitled Project Team',
                'domain': t.domain,
                'leader': leader_user.full_name if leader_user else 'Team Leader',
                'status': 'PENDING',
                'pending_reason': p_reason,
                'created_at': t.created_at.strftime('%d %b %Y') if t.created_at else 'Recent'
            })

    guide_metrics = {
        'totalGuides': guides_count,
        'availableSlots': max(0, total_guide_capacity - total_assigned_teams),
        'assignedTeams': total_assigned_teams,
        'pendingAllocations': pending_allocations,
        'pendingTeams': pending_teams_data
    }

    # 5. Document Overview & Metrics (actual database data, deduplicated)
    documents_data, document_metrics = build_coordinator_documents_data(teams=teams)

    # 6. Evaluation Status Monitoring
    p1r1_eval = sum(1 for t in teams if any(r.phase_number == 1 and r.review_number == 1 and r.status in ['APPROVED', 'COMPLETED'] for r in t.reviews))
    p1r2_eval = sum(1 for t in teams if any(r.phase_number == 1 and r.review_number == 2 and r.status in ['APPROVED', 'COMPLETED'] for r in t.reviews))
    p2r1_eval = sum(1 for t in teams if any(r.phase_number == 2 and r.review_number == 1 and r.status in ['APPROVED', 'COMPLETED'] for r in t.reviews))
    p2r2_eval = sum(1 for t in teams if any(r.phase_number == 2 and r.review_number == 2 and r.status in ['APPROVED', 'COMPLETED'] for r in t.reviews))

    stage_evaluations = [
        {'stage': 'Phase 1 — Review 1 (Synopsis)', 'evaluated': p1r1_eval, 'total': total_teams, 'status': 'Active' if total_teams > 0 else 'Scheduled'},
        {'stage': 'Phase 1 — Review 2 (Report & PPT)', 'evaluated': p1r2_eval, 'total': total_teams, 'status': 'Active' if p1r1_eval > 0 else 'Upcoming'},
        {'stage': 'Phase 2 — Review 1 (Project PPT)', 'evaluated': p2r1_eval, 'total': total_teams, 'status': 'Upcoming' if p1r2_eval > 0 else 'Locked'},
        {'stage': 'Phase 2 — Review 2 (Final Defense)', 'evaluated': p2r2_eval, 'total': total_teams, 'status': 'Upcoming' if p2r1_eval > 0 else 'Locked'},
    ]
    total_marks_entered = StudentReviewMark.query.count()

    # 7. Domain Distribution
    domain_counts = {}
    for t in teams:
        if t.domain and t.domain.strip():
            d_name = t.domain.strip()
            domain_counts[d_name] = domain_counts.get(d_name, 0) + 1

    domain_distribution = [
        {'name': d, 'count': domain_counts.get(d, 0)}
        for d in FIXED_PROJECT_DOMAINS[:6]
    ]
    for d, c in domain_counts.items():
        if not any(x['name'] == d for x in domain_distribution):
            domain_distribution.append({'name': d, 'count': c})

    # 8. Projects Requiring Attention (At-Risk)
    at_risk_list = []
    for t in teams:
        rejected_docs = [d for d in t.documents if d.status in ['REJECTED', 'CHANGES_REQUESTED']]
        if rejected_docs:
            for rd in rejected_docs:
                at_risk_list.append({
                    'teamId': t.team_id,
                    'title': t.title or 'Untitled Project Team',
                    'issue': f"{rd.doc_type} rejected: {rd.feedback or 'Revisions requested by faculty guide.'}",
                    'status': 'At Risk'
                })
        elif t.guide_id is None and t.domain:
            at_risk_list.append({
                'teamId': t.team_id,
                'title': t.title or 'Untitled Project Team',
                'issue': 'Pending faculty guide allocation.',
                'status': 'Needs Attention'
            })
        elif t.status == 'Inactive':
            at_risk_list.append({
                'teamId': t.team_id,
                'title': t.title or 'Untitled Project Team',
                'issue': 'Team status marked as Inactive.',
                'status': 'At Risk'
            })

    # 9. Real Notifications for Coordinator (Unread & Persistent History)
    user_id = coordinator_user.id if coordinator_user else None
    from routes.notification_routes import fetch_user_notification_buckets
    notif_buckets = fetch_user_notification_buckets(user_id)
    notifications_data = notif_buckets['notifications']
    unread_notifs_count = notif_buckets['unread_count']

    # 10. Real Activity Log
    recent_notifs = Notification.query.order_by(Notification.created_at.desc()).limit(8).all()
    activity_timeline = []
    for rn in recent_notifs:
        activity_timeline.append({
            'text': f"{rn.title}: {rn.message[:90]}",
            'time': rn.created_at.strftime('%d %b %Y, %H:%M') if rn.created_at else 'Recent'
        })

    # User payload (department-level coordinator profile without student semester)
    if coordinator_user:
        user_data = coordinator_user.to_dict()
        user_data['coordinator_id'] = coordinator_user.student_id or f"CRD-{coordinator_user.id}"
        user_data.pop('semester', None)
        latest_sch = ReviewSchedule.query.order_by(ReviewSchedule.created_at.desc()).first()
        user_data['academic_year'] = latest_sch.academic_year if (latest_sch and latest_sch.academic_year) else '2026–27'
    else:
        user_data = {
            'coordinator_id': '—',
            'full_name': 'Coordinator',
            'department': 'Department',
            'academic_year': '2026–27',
            'email': '',
            'role': 'COORDINATOR'
        }

    return jsonify({
        'success': True,
        'user': user_data,
        'stats': stats,
        'batchProgress': batch_stages,
        'teams': teams_data,
        'guides': guides_data,
        'guideMetrics': guide_metrics,
        'documents': documents_data,
        'documentMetrics': document_metrics,
        'stageEvaluations': stage_evaluations,
        'totalMarksEntered': total_marks_entered,
        'domainDistribution': domain_distribution,
        'atRiskProjects': at_risk_list,
        'notifications': notifications_data,
        'unread_notifications': notif_buckets['unread_notifications'],
        'notification_history': notif_buckets['notification_history'],
        'unreadNotificationsCount': unread_notifs_count,
        'activityTimeline': activity_timeline,
        'reviews': [sch.to_dict() for sch in ReviewSchedule.query.order_by(ReviewSchedule.review_date.asc(), ReviewSchedule.start_time.asc()).all()],
        'calendarEvents': _build_unified_calendar_events()
    }), 200

@coordinator_bp.route('/teams', methods=['GET'])
def get_coordinator_teams():
    teams = Team.query.order_by(Team.created_at.desc()).all()
    teams_data = []
    for t in teams:
        leader_user = User.query.get(t.leader_id) if t.leader_id else None
        guide_user = User.query.get(t.guide_id) if t.guide_id else None
        teams_data.append({
            'id': str(t.id),
            'team_id': t.team_id,
            'title': t.title or 'Untitled Project Team',
            'domain': t.domain or 'Unspecified Domain',
            'leader': leader_user.full_name if leader_user else 'Team Leader',
            'guide': guide_user.full_name if guide_user else 'Pending Allocation',
            'guide_id': t.guide_id,
            'membersCount': len(t.members) if t.members else 0,
            'stage': t.current_stage or 'Team Registration',
            'progress': 100 if (t.current_stage == 'Completed' or t.status == 'Completed') else (75 if 'Phase 2' in (t.current_stage or '') else (50 if 'Phase 1 Review 2' in (t.current_stage or '') else (25 if t.guide_id else 10))),
            'status': 'Completed' if (t.status == 'Completed' or t.current_stage == 'Completed') else ('On Track' if t.status == 'Active' else t.status),
            'members': [m.to_dict() for m in t.members],
            'documents': [d.to_dict() for d in t.documents]
        })
    return jsonify({'success': True, 'teams': teams_data}), 200

@coordinator_bp.route('/teams/<int:team_id>', methods=['GET'])
@coordinator_bp.route('/teams/<string:team_id>', methods=['GET'])
def get_coordinator_team_detail(team_id):
    team = None
    if str(team_id).isdigit():
        team = Team.query.get(int(team_id))
    if not team:
        team = Team.query.filter_by(team_id=str(team_id)).first()
    if not team:
        return jsonify({'success': False, 'message': 'Team not found'}), 404
    return jsonify({'success': True, 'team': team.to_dict()}), 200

@coordinator_bp.route('/guides', methods=['GET'])
def get_coordinator_guides():
    all_users = User.query.filter_by(status='Active').all()
    registered_guides = [u for u in all_users if u.has_role('GUIDE')]
    guides_data = []
    for g in registered_guides:
        assigned_count = Team.query.filter_by(guide_id=g.id).count()
        cap = g.max_team_capacity or 3
        avail = max(0, cap - assigned_count)
        prefs = g.get_specialization_preferences()
        spec = g.specialization or (prefs[0] if prefs else (g.department or 'Computer Science & Engineering'))
        guides_data.append({
            'id': g.id,
            'name': g.full_name,
            'email': g.email,
            'specialization': spec,
            'assignedCount': assigned_count,
            'capacity': cap,
            'availableSlots': avail,
            'status': 'Full' if avail == 0 else 'Available'
        })
    return jsonify({'success': True, 'guides': guides_data}), 200

@coordinator_bp.route('/domains', methods=['GET'])
def get_coordinator_domains():
    teams = Team.query.all()
    domain_counts = {}
    for t in teams:
        if t.domain and t.domain.strip():
            d_name = t.domain.strip()
            domain_counts[d_name] = domain_counts.get(d_name, 0) + 1
    domain_distribution = [
        {'name': d, 'count': domain_counts.get(d, 0)}
        for d in FIXED_PROJECT_DOMAINS
    ]
    return jsonify({'success': True, 'domains': domain_distribution}), 200

@coordinator_bp.route('/documents', methods=['GET'])
def get_coordinator_documents():
    """
    GET /api/coordinator/documents
    Returns actual deduplicated document submissions and dynamic metrics from MySQL.
    """
    coordinator_user = get_current_coordinator()
    if not coordinator_user or not (coordinator_user.has_role('COORDINATOR') or coordinator_user.has_role('ADMIN')):
        return jsonify({
            'success': False,
            'message': 'Unauthorized: Only authorized Coordinators or Administrators can view document submissions.'
        }), 403

    documents_data, document_metrics = build_coordinator_documents_data()
    return jsonify({
        'success': True,
        'count': len(documents_data),
        'documents': documents_data,
        'metrics': document_metrics
    }), 200

@coordinator_bp.route('/documents/<int:doc_id>/file', methods=['GET', 'HEAD'])
def get_coordinator_document_file(doc_id):
    """
    GET/HEAD /api/coordinator/documents/<int:doc_id>/file
    Serves the actual uploaded file from storage after PDF/file integrity verification.
    """
    coordinator_user = get_current_coordinator()
    if not coordinator_user or not (coordinator_user.has_role('COORDINATOR') or coordinator_user.has_role('ADMIN')):
        return jsonify({
            'success': False,
            'error_code': 'FORBIDDEN',
            'message': 'Unauthorized: Only authorized Coordinators or Administrators can access document files.'
        }), 403

    doc = DocumentSubmission.query.get(doc_id)
    if not doc:
        return jsonify({'success': False, 'error_code': 'RECORD_NOT_FOUND', 'message': 'Document submission record not found.'}), 404

    from flask import current_app
    from services.document_service import resolve_upload_path, build_document_response

    uploads_dir = os.path.join(current_app.root_path, 'uploads')
    team = Team.query.get(doc.team_id)
    team_folder = team.team_id if team else ''

    full_path, resolved_name = resolve_upload_path(
        uploads_dir,
        doc.file_path,
        team_folder=team_folder,
        file_name=doc.file_name,
    )
    return build_document_response(full_path, download_name=doc.file_name or resolved_name)

@coordinator_bp.route('/evaluations', methods=['GET'])
def get_coordinator_evaluations():
    reviews = ReviewStatus.query.all()
    return jsonify({'success': True, 'evaluations': [r.to_dict() for r in reviews]}), 200

@coordinator_bp.route('/reviews', methods=['GET', 'POST'])
@coordinator_bp.route('/review-schedules', methods=['GET', 'POST'])
def manage_review_schedules():
    """
    GET: Returns all scheduled review stages from MySQL.
    POST: Schedules a new review stage with validation, duplicate checks, and MySQL persistence.
    """
    coordinator_user = get_current_coordinator()

    if request.method == 'POST':
        if not coordinator_user or not (coordinator_user.has_role('COORDINATOR') or coordinator_user.has_role('ADMIN')):
            return jsonify({
                'success': False,
                'message': 'Unauthorized: Only authorized Coordinators or Administrators can manage department review schedules.'
            }), 403

        data = request.get_json(silent=True) or {}

        # 1. Validate Phase & Review Numbers
        try:
            phase_num = int(data.get('phase_number', 0))
            review_num = int(data.get('review_number', 0))
        except (ValueError, TypeError):
            return jsonify({'success': False, 'message': 'Invalid Phase or Review Stage selection.'}), 400

        if phase_num not in (1, 2) or review_num not in (1, 2):
            return jsonify({'success': False, 'message': 'Phase must be 1 or 2, and Review Stage must be 1 or 2.'}), 400

        stage_meta = CANONICAL_REVIEW_STAGES.get((phase_num, review_num), {})
        stage_name = (data.get('stage_name') or stage_meta.get('stage_name', f"Phase {phase_num}: Review {review_num}")).strip()
        doc_req = (data.get('document_requirement') or stage_meta.get('document_requirement', '')).strip()

        # 2. Validate Review Date
        raw_date = str(data.get('review_date') or data.get('date') or '').strip()
        parsed_date = parse_date_str(raw_date)
        if not parsed_date:
            return jsonify({'success': False, 'message': 'Please provide a valid Review Date (YYYY-MM-DD).'}), 400

        # 3. Validate Start & End Times
        start_time_str = str(data.get('start_time') or '').strip()
        end_time_str = str(data.get('end_time') or '').strip()
        if not start_time_str or not end_time_str:
            return jsonify({'success': False, 'message': 'Start Time and End Time are required.'}), 400

        parsed_start = parse_time_str(start_time_str)
        parsed_end = parse_time_str(end_time_str)
        if not parsed_start or not parsed_end:
            return jsonify({'success': False, 'message': 'Invalid time format. Please provide valid start and end times.'}), 400

        if parsed_start >= parsed_end:
            return jsonify({'success': False, 'message': 'Review Start Time must be earlier than End Time.'}), 400

        # 4. Validate Evaluation Panel
        panel_members = data.get('panel_members')
        if isinstance(panel_members, list):
            panel_members = ', '.join([str(m).strip() for m in panel_members if str(m).strip()])
        else:
            panel_members = str(panel_members or '').strip()

        if not panel_members:
            return jsonify({'success': False, 'message': 'Please assign at least one evaluation panel member.'}), 400

        panel_name = str(data.get('panel_name') or '').strip() or 'Department Evaluation Panel'
        instructions = str(data.get('instructions') or '').strip()
        status = str(data.get('status') or 'Scheduled').strip()

        # 5. Duplicate-Scheduling Check
        existing = ReviewSchedule.query.filter_by(
            phase_number=phase_num,
            review_number=review_num
        ).filter(ReviewSchedule.status != 'Cancelled').first()

        if existing:
            return jsonify({
                'success': False,
                'message': f"A schedule for Phase {phase_num} – Review {review_num} already exists ('{existing.stage_name}' on {existing.review_date.strftime('%d %b %Y')}). Please edit or delete the existing schedule instead."
            }), 409

        # 6. Save Schedule in MySQL
        new_schedule = ReviewSchedule(
            department_id=coordinator_user.department_id,
            coordinator_id=coordinator_user.id,
            phase_number=phase_num,
            review_number=review_num,
            stage_name=stage_name,
            document_requirement=doc_req,
            review_date=parsed_date,
            start_time=start_time_str,
            end_time=end_time_str,
            panel_name=panel_name,
            panel_members=panel_members,
            instructions=instructions,
            status=status,
            academic_year='2026–27'
        )
        db.session.add(new_schedule)
        db.session.commit()

        return jsonify({
            'success': True,
            'message': f"{stage_name} scheduled successfully.",
            'schedule': new_schedule.to_dict()
        }), 201

    # GET: return all schedules from MySQL
    schedules = ReviewSchedule.query.order_by(ReviewSchedule.review_date.asc(), ReviewSchedule.start_time.asc()).all()
    return jsonify({
        'success': True,
        'count': len(schedules),
        'reviews': [s.to_dict() for s in schedules],
        'schedules': [s.to_dict() for s in schedules]
    }), 200

@coordinator_bp.route('/reviews/<int:schedule_id>', methods=['GET', 'PUT', 'DELETE'])
@coordinator_bp.route('/review-schedules/<int:schedule_id>', methods=['GET', 'PUT', 'DELETE'])
def manage_single_review_schedule(schedule_id):
    """
    GET, PUT, or DELETE an individual review schedule record in MySQL.
    """
    coordinator_user = get_current_coordinator()
    schedule = ReviewSchedule.query.get(schedule_id)
    if not schedule:
        return jsonify({'success': False, 'message': 'Review schedule not found.'}), 404

    if request.method == 'GET':
        return jsonify({'success': True, 'schedule': schedule.to_dict()}), 200

    if not coordinator_user or not (coordinator_user.has_role('COORDINATOR') or coordinator_user.has_role('ADMIN')):
        return jsonify({
            'success': False,
            'message': 'Unauthorized: Only authorized Coordinators or Administrators can modify review schedules.'
        }), 403

    if request.method == 'DELETE':
        stage_name = schedule.stage_name
        db.session.delete(schedule)
        db.session.commit()
        return jsonify({
            'success': True,
            'message': f"Review schedule for '{stage_name}' has been deleted successfully."
        }), 200

    # PUT: Update review schedule
    data = request.get_json(silent=True) or {}

    try:
        phase_num = int(data.get('phase_number', schedule.phase_number))
        review_num = int(data.get('review_number', schedule.review_number))
    except (ValueError, TypeError):
        return jsonify({'success': False, 'message': 'Invalid Phase or Review Stage selection.'}), 400

    if phase_num not in (1, 2) or review_num not in (1, 2):
        return jsonify({'success': False, 'message': 'Phase must be 1 or 2, and Review Stage must be 1 or 2.'}), 400

    # Duplicate check if stage was changed
    if phase_num != schedule.phase_number or review_num != schedule.review_number:
        duplicate = ReviewSchedule.query.filter_by(
            phase_number=phase_num,
            review_number=review_num
        ).filter(ReviewSchedule.id != schedule.id, ReviewSchedule.status != 'Cancelled').first()

        if duplicate:
            return jsonify({
                'success': False,
                'message': f"A schedule for Phase {phase_num} – Review {review_num} already exists ('{duplicate.stage_name}' on {duplicate.review_date.strftime('%d %b %Y')})."
            }), 409

    stage_meta = CANONICAL_REVIEW_STAGES.get((phase_num, review_num), {})
    stage_name = (data.get('stage_name') or stage_meta.get('stage_name', schedule.stage_name)).strip()
    doc_req = (data.get('document_requirement') or stage_meta.get('document_requirement', schedule.document_requirement)).strip()

    raw_date = str(data.get('review_date') or data.get('date') or '').strip()
    if raw_date:
        parsed_date = parse_date_str(raw_date)
        if not parsed_date:
            return jsonify({'success': False, 'message': 'Please provide a valid Review Date (YYYY-MM-DD).'}), 400
        schedule.review_date = parsed_date

    start_time_str = str(data.get('start_time') or schedule.start_time).strip()
    end_time_str = str(data.get('end_time') or schedule.end_time).strip()
    parsed_start = parse_time_str(start_time_str)
    parsed_end = parse_time_str(end_time_str)
    if not parsed_start or not parsed_end:
        return jsonify({'success': False, 'message': 'Invalid time format. Please provide valid start and end times.'}), 400

    if parsed_start >= parsed_end:
        return jsonify({'success': False, 'message': 'Review Start Time must be earlier than End Time.'}), 400

    panel_members = data.get('panel_members')
    if panel_members is not None:
        if isinstance(panel_members, list):
            panel_members = ', '.join([str(m).strip() for m in panel_members if str(m).strip()])
        else:
            panel_members = str(panel_members).strip()
        if not panel_members:
            return jsonify({'success': False, 'message': 'Please assign at least one evaluation panel member.'}), 400
        schedule.panel_members = panel_members

    if 'panel_name' in data:
        schedule.panel_name = str(data.get('panel_name') or '').strip()

    if 'instructions' in data:
        schedule.instructions = str(data.get('instructions') or '').strip()

    if 'status' in data:
        new_status = str(data.get('status') or 'Scheduled').strip()
        if new_status in ['Scheduled', 'Active', 'Completed', 'Cancelled']:
            schedule.status = new_status

    schedule.phase_number = phase_num
    schedule.review_number = review_num
    schedule.stage_name = stage_name
    schedule.document_requirement = doc_req
    schedule.start_time = start_time_str
    schedule.end_time = end_time_str
    schedule.updated_at = datetime.now(timezone.utc)

    db.session.commit()

    return jsonify({
        'success': True,
        'message': f"Review schedule for '{schedule.stage_name}' updated successfully.",
        'schedule': schedule.to_dict()
    }), 200

@coordinator_bp.route('/calendar-events', methods=['GET', 'POST'])
def manage_calendar_events():
    """
    GET: Returns unified department academic calendar & review timeline events from MySQL.
    POST: Creates a new department academic calendar event / deadline in MySQL.
    """
    if request.method == 'GET':
        events = _build_unified_calendar_events()
        return jsonify({
            'success': True,
            'count': len(events),
            'events': events,
            'calendarEvents': events
        }), 200

    coordinator_user, err = _require_calendar_manager()
    if err:
        return err

    data = request.get_json(silent=True) or {}
    title = str(data.get('title') or '').strip()
    event_type = str(data.get('event_type') or data.get('type') or '').strip()
    raw_date = str(data.get('event_date') or data.get('date') or '').strip()
    start_time_str = str(data.get('start_time') or '').strip()
    end_time_str = str(data.get('end_time') or '').strip()
    phase_label = str(data.get('phase_label') or data.get('phase') or '').strip()
    review_stage = str(data.get('review_stage') or '').strip()
    instructions = str(data.get('instructions') or '').strip()
    status = str(data.get('status') or 'Scheduled').strip()

    if not title:
        return jsonify({'success': False, 'message': 'Event title is required.'}), 400
    if not event_type:
        return jsonify({'success': False, 'message': 'Please select an academic event category.'}), 400

    parsed_date = parse_date_str(raw_date)
    if not parsed_date:
        return jsonify({'success': False, 'message': 'Please provide a valid Event Date (YYYY-MM-DD).'}), 400

    if start_time_str and end_time_str:
        p_start = parse_time_str(start_time_str)
        p_end = parse_time_str(end_time_str)
        if not p_start or not p_end:
            return jsonify({'success': False, 'message': 'Invalid time format.'}), 400
        if p_start >= p_end:
            return jsonify({'success': False, 'message': 'Start time must be earlier than End time.'}), 400
    elif start_time_str and not parse_time_str(start_time_str):
        return jsonify({'success': False, 'message': 'Invalid start time format.'}), 400
    elif end_time_str and not parse_time_str(end_time_str):
        return jsonify({'success': False, 'message': 'Invalid end time format.'}), 400

    if status not in ['Scheduled', 'Completed', 'Cancelled']:
        status = 'Scheduled'

    # Prevent duplicate calendar event with same title + date + type
    duplicate = AcademicCalendarEvent.query.filter(
        db.func.lower(AcademicCalendarEvent.title) == title.lower(),
        AcademicCalendarEvent.event_date == parsed_date,
        AcademicCalendarEvent.event_type == event_type,
        AcademicCalendarEvent.status != 'Cancelled'
    ).first()
    if duplicate:
        return jsonify({
            'success': False,
            'message': f"An academic event '{title}' ({event_type}) on {parsed_date.strftime('%d %b %Y')} already exists."
        }), 409

    dept, acad_year = _get_coordinator_acad_context(coordinator_user)
    new_evt = AcademicCalendarEvent(
        department_id=coordinator_user.department_id,
        coordinator_id=coordinator_user.id,
        title=title,
        event_type=event_type,
        event_date=parsed_date,
        start_time=start_time_str or None,
        end_time=end_time_str or None,
        phase_label=phase_label or None,
        review_stage=review_stage or None,
        instructions=instructions or None,
        status=status,
        academic_year=acad_year
    )
    db.session.add(new_evt)
    db.session.commit()

    return jsonify({
        'success': True,
        'message': f"Academic event '{title}' added to calendar.",
        'event': new_evt.to_calendar_dict()
    }), 201

@coordinator_bp.route('/calendar-events/<int:event_id>', methods=['PUT', 'DELETE'])
def manage_single_calendar_event(event_id):
    """
    PUT / DELETE an individual custom academic calendar event in MySQL.
    """
    coordinator_user, err = _require_calendar_manager()
    if err:
        return err

    evt = AcademicCalendarEvent.query.get(event_id)
    if not evt:
        return jsonify({'success': False, 'message': 'Calendar event not found.'}), 404

    if request.method == 'DELETE':
        title = evt.title
        db.session.delete(evt)
        db.session.commit()
        return jsonify({
            'success': True,
            'message': f"Academic event '{title}' deleted successfully."
        }), 200

    # PUT update
    data = request.get_json(silent=True) or {}
    title = str(data.get('title', evt.title) or '').strip()
    event_type = str(data.get('event_type') or data.get('type') or evt.event_type or '').strip()
    raw_date = str(data.get('event_date') or data.get('date') or '').strip()
    start_time_str = str(data.get('start_time') if 'start_time' in data else (evt.start_time or '')).strip()
    end_time_str = str(data.get('end_time') if 'end_time' in data else (evt.end_time or '')).strip()

    if not title:
        return jsonify({'success': False, 'message': 'Event title is required.'}), 400
    if not event_type:
        return jsonify({'success': False, 'message': 'Please select an academic event category.'}), 400

    parsed_date = evt.event_date
    if raw_date:
        parsed_date = parse_date_str(raw_date)
        if not parsed_date:
            return jsonify({'success': False, 'message': 'Please provide a valid Event Date (YYYY-MM-DD).'}), 400

    if start_time_str and end_time_str:
        p_start = parse_time_str(start_time_str)
        p_end = parse_time_str(end_time_str)
        if not p_start or not p_end:
            return jsonify({'success': False, 'message': 'Invalid time format.'}), 400
        if p_start >= p_end:
            return jsonify({'success': False, 'message': 'Start time must be earlier than End time.'}), 400
    elif start_time_str and not parse_time_str(start_time_str):
        return jsonify({'success': False, 'message': 'Invalid start time format.'}), 400
    elif end_time_str and not parse_time_str(end_time_str):
        return jsonify({'success': False, 'message': 'Invalid end time format.'}), 400

    duplicate = AcademicCalendarEvent.query.filter(
        AcademicCalendarEvent.id != evt.id,
        db.func.lower(AcademicCalendarEvent.title) == title.lower(),
        AcademicCalendarEvent.event_date == parsed_date,
        AcademicCalendarEvent.event_type == event_type,
        AcademicCalendarEvent.status != 'Cancelled'
    ).first()
    if duplicate:
        return jsonify({
            'success': False,
            'message': f"Another event '{title}' ({event_type}) on {parsed_date.strftime('%d %b %Y')} already exists."
        }), 409

    evt.title = title
    evt.event_type = event_type
    evt.event_date = parsed_date
    evt.start_time = start_time_str or None
    evt.end_time = end_time_str or None
    if 'phase_label' in data or 'phase' in data:
        evt.phase_label = str(data.get('phase_label') or data.get('phase') or '').strip() or None
    if 'review_stage' in data:
        evt.review_stage = str(data.get('review_stage') or '').strip() or None
    if 'instructions' in data:
        evt.instructions = str(data.get('instructions') or '').strip() or None
    if 'status' in data and str(data.get('status')).strip() in ['Scheduled', 'Completed', 'Cancelled']:
        evt.status = str(data.get('status')).strip()
    evt.updated_at = datetime.now(timezone.utc)

    db.session.commit()
    return jsonify({
        'success': True,
        'message': f"Academic event '{evt.title}' updated successfully.",
        'event': evt.to_calendar_dict()
    }), 200

@coordinator_bp.route('/panel-candidates', methods=['GET'])
def get_panel_candidates():
    """
    Returns active faculty guides in the department to assist in panel assignments.
    """
    guides = User.query.filter_by(status='Active').all()
    faculty_guides = [g for g in guides if g.has_role('GUIDE')]
    results = []
    for g in faculty_guides:
        results.append({
            'id': g.id,
            'name': g.full_name,
            'email': g.email,
            'designation': g.designation or 'Assistant Professor',
            'department': g.department or 'Computer Science & Engineering',
            'specialization': g.specialization or ''
        })
    return jsonify({'success': True, 'faculty': results}), 200

@coordinator_bp.route('/reports', methods=['GET'])
def get_coordinator_reports():
    coordinator_user, err = _require_calendar_manager()
    if err:
        return err
    return jsonify({
        'success': True,
        'summary': {
            'teams': Team.query.count(),
            'guides': len([u for u in User.query.filter_by(status='Active').all() if u.has_role('GUIDE')]),
            'marks': StudentReviewMark.query.count(),
            'reviews': ReviewStatus.query.count()
        },
        'generated_at': datetime.now(timezone.utc).isoformat()
    }), 200

@coordinator_bp.route('/reports/comprehensive-pdf', methods=['GET'])
def download_comprehensive_pdf():
    """
    GET /api/coordinator/reports/comprehensive-pdf
    Builds the official multi-page comprehensive evaluation report PDF
    tabulated across Phase 1 & Phase 2 reviews from MySQL student_review_marks.
    """
    coordinator_user, err = _require_calendar_manager()
    if err:
        return err

    from services.comprehensive_pdf_template import build_comprehensive_pdf
    from flask import send_file

    dept, acad_year = _get_coordinator_acad_context(coordinator_user)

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

        # Attach attributes expected by comprehensive_pdf_template
        student.group_no = group_no
        student.seat_no = student.usn or student.student_id or ""
        student.project_guide = guide_name
        student.guide_name = guide_name
        student.project_title = team.title if team else "Project Work"
        mark.total_marks = mark.marks_obtained

        if group_no not in all_data[key]['groups']:
            all_data[key]['groups'][group_no] = []
        all_data[key]['groups'][group_no].append((student, mark))

    pdf_buffer = build_comprehensive_pdf(all_data, academic_year=acad_year, department=dept)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(
        pdf_buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f"PRMES_Comprehensive_Evaluation_Report_{timestamp}.pdf"
    )

@coordinator_bp.route('/reports/export-csv', methods=['GET'])
def export_marks_csv():
    """
    GET /api/coordinator/reports/export-csv
    Exports all student marks and criteria breakdowns from MySQL as a clean CSV file.
    """
    coordinator_user, err = _require_calendar_manager()
    if err:
        return err

    import csv
    import io
    from flask import Response

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        'Team ID', 'Project Title', 'Student Name', 'USN / Seat No',
        'Role In Team', 'Project Guide', 'Phase', 'Review Stage',
        'Criteria 1', 'Criteria 2', 'Criteria 3', 'Criteria 4',
        'Total Marks (Max 100)', 'Academic Year', 'Evaluation Date'
    ])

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
        eval_dt = mark.updated_at or mark.created_at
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
            mark.academic_year or '2026-27',
            eval_date
        ])

    csv_bytes = ('\ufeff' + output.getvalue()).encode('utf-8')
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return Response(
        csv_bytes,
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename=PRMES_Marks_Export_{timestamp}.csv"
        }
    )

@coordinator_bp.route('/reports/project-progress', methods=['GET'])
def download_project_progress_report():
    """
    GET /api/coordinator/reports/project-progress
    Generates a PDF Project Progress Report from actual MySQL Team, Member, and ReviewStatus records.
    """
    coordinator_user, err = _require_calendar_manager()
    if err:
        return err

    from flask import send_file
    from services.coordinator_reports_service import build_project_progress_pdf

    dept, acad_year = _get_coordinator_acad_context(coordinator_user)
    teams = Team.query.order_by(Team.team_id.asc()).all()
    batch_stages = _compute_batch_stages(teams)

    teams_data = []
    progress_sum = 0
    for t in teams:
        guide_user = User.query.get(t.guide_id) if t.guide_id else None
        progress = (
            100 if (t.current_stage == 'Completed' or t.status == 'Completed') else (
                75 if 'Phase 2' in (t.current_stage or '') else (
                    50 if 'Phase 1 Review 2' in (t.current_stage or '') else (
                        25 if t.guide_id else 10
                    )
                )
            )
        )
        progress_sum += progress

        # Calculate real pending milestones for this team
        pending = []
        if not t.domain or not t.domain.strip():
            pending.append('Domain Selection')
        if t.guide_id is None:
            pending.append('Guide Allocation')
        rev_map = {(r.phase_number, r.review_number): r.status for r in t.reviews}
        if rev_map.get((1, 1)) not in ['APPROVED', 'COMPLETED']:
            pending.append('Phase 1 Review 1')
        if rev_map.get((1, 2)) not in ['APPROVED', 'COMPLETED']:
            pending.append('Phase 1 Review 2')
        if rev_map.get((2, 1)) not in ['APPROVED', 'COMPLETED']:
            pending.append('Phase 2 Review 1')
        if rev_map.get((2, 2)) not in ['APPROVED', 'COMPLETED']:
            pending.append('Phase 2 Review 2')

        teams_data.append({
            'team_id': t.team_id,
            'title': t.title or 'Untitled Project',
            'domain': t.domain or 'Unspecified',
            'guide': guide_user.full_name if guide_user else 'Pending Allocation',
            'stage': t.current_stage or 'Registration',
            'progress': progress,
            'pending_milestones': ', '.join(pending) if pending else 'All Completed',
            'status': t.status,
        })

    total_teams = len(teams)
    summary = {
        'total_teams': total_teams,
        'active_projects': sum(1 for t in teams if t.status == 'Active'),
        'completed_projects': sum(1 for t in teams if t.status == 'Completed' or t.current_stage == 'Completed'),
        'avg_progress': round(progress_sum / total_teams) if total_teams > 0 else 0,
    }

    pdf_buffer = build_project_progress_pdf(teams_data, batch_stages, summary, department=dept, academic_year=acad_year)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(
        pdf_buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f"PRMES_Project_Progress_Report_{timestamp}.pdf"
    )

@coordinator_bp.route('/reports/guide-allocation', methods=['GET'])
def download_guide_allocation_report():
    """
    GET /api/coordinator/reports/guide-allocation
    Generates a PDF Guide Allocation & Workload Report from actual MySQL User, GuideSpecialization, and Team records.
    """
    coordinator_user, err = _require_calendar_manager()
    if err:
        return err

    from flask import send_file
    from services.coordinator_reports_service import build_guide_allocation_pdf

    dept, acad_year = _get_coordinator_acad_context(coordinator_user)
    all_users = User.query.filter_by(status='Active').all()
    registered_guides = [u for u in all_users if u.has_role('GUIDE')]
    teams = Team.query.order_by(Team.team_id.asc()).all()

    guides_data = []
    total_assigned = 0
    total_capacity = 0

    for g in registered_guides:
        assigned_teams = [t for t in teams if t.guide_id == g.id and t.status not in ['Inactive', 'Dissolved']]
        assigned_count = len(assigned_teams)
        cap = 3
        total_assigned += assigned_count
        total_capacity += cap

        prefs = g.get_specialization_preferences()
        guides_data.append({
            'name': g.full_name,
            'email': g.email,
            'p1': prefs[0] if len(prefs) > 0 else (g.specialization or None),
            'p2': prefs[1] if len(prefs) > 1 else None,
            'p3': prefs[2] if len(prefs) > 2 else None,
            'assigned_team_ids': [t.team_id for t in assigned_teams],
            'assignedCount': assigned_count,
            'capacity': cap,
            'status': 'FULL' if assigned_count >= cap else 'AVAILABLE',
        })

    pending_teams = []
    for t in teams:
        if t.guide_id is None and t.domain and t.domain.strip():
            clean_dom = t.domain.strip()
            matching = [g for g in registered_guides if clean_dom.lower() in [p.lower() for p in g.get_specialization_preferences()]]
            if not matching:
                reason = f"No guide has '{clean_dom}' saved as a domain preference."
            else:
                reason = f"Matching guides for '{clean_dom}' at maximum capacity (3 teams)."
            pending_teams.append({
                'team_id': t.team_id,
                'title': t.title or 'Untitled Project',
                'domain': clean_dom,
                'reason': reason,
            })

    summary = {
        'total_guides': len(registered_guides),
        'assigned_teams': total_assigned,
        'available_slots': max(0, total_capacity - total_assigned),
        'pending_allocations': len(pending_teams),
    }

    pdf_buffer = build_guide_allocation_pdf(guides_data, pending_teams, summary, department=dept, academic_year=acad_year)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(
        pdf_buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f"PRMES_Guide_Allocation_Report_{timestamp}.pdf"
    )

@coordinator_bp.route('/reports/review-completion', methods=['GET'])
def download_review_completion_report():
    """
    GET /api/coordinator/reports/review-completion
    Generates a PDF Review Completion Rate Report from actual MySQL ReviewStatus, DocumentSubmission, and StudentReviewMark records.
    """
    coordinator_user, err = _require_calendar_manager()
    if err:
        return err

    from flask import send_file
    from services.coordinator_reports_service import build_review_completion_pdf

    dept, acad_year = _get_coordinator_acad_context(coordinator_user)
    teams = Team.query.order_by(Team.team_id.asc()).all()
    total_teams = len(teams)
    docs_data, doc_metrics = build_coordinator_documents_data(teams=teams)

    stage_defs = [
        (1, 1, 'Phase 1 - Review 1 (Synopsis)'),
        (1, 2, 'Phase 1 - Review 2 (Report & PPT)'),
        (2, 1, 'Phase 2 - Review 1 (Project PPT)'),
        (2, 2, 'Phase 2 - Review 2 (Final Defense)'),
    ]

    stage_rows_data = []
    for p_num, r_num, label in stage_defs:
        approved = pending = rejected = open_cnt = locked = 0
        for t in teams:
            st_obj = next((r for r in t.reviews if r.phase_number == p_num and r.review_number == r_num), None)
            st_val = st_obj.status if st_obj else ('OPEN' if (p_num == 1 and r_num == 1) else 'LOCKED')
            if st_val in ['APPROVED', 'COMPLETED']:
                approved += 1
            elif st_val in ['SUBMITTED', 'UNDER_REVIEW']:
                pending += 1
            elif st_val in ['CHANGES_REQUESTED', 'REJECTED']:
                rejected += 1
            elif st_val == 'OPEN':
                open_cnt += 1
            else:
                locked += 1
        stage_rows_data.append({
            'stage': label,
            'approved': approved,
            'pending': pending,
            'rejected': rejected,
            'open': open_cnt,
            'locked': locked,
            'completion_pct': round((approved / total_teams) * 100) if total_teams > 0 else 0,
        })

    team_matrix = []
    for t in teams:
        rmap = {(r.phase_number, r.review_number): r.status for r in t.reviews}
        team_matrix.append({
            'team_id': t.team_id,
            'title': t.title or 'Untitled Project',
            'p1r1': rmap.get((1, 1), 'OPEN'),
            'p1r2': rmap.get((1, 2), 'LOCKED'),
            'p2r1': rmap.get((2, 1), 'LOCKED'),
            'p2r2': rmap.get((2, 2), 'LOCKED'),
        })

    doc_summary = {
        'total_teams': total_teams,
        'pending_evaluations': ReviewStatus.query.filter(ReviewStatus.status.in_(['SUBMITTED', 'UNDER_REVIEW'])).count(),
        'approved_docs': doc_metrics.get('approved', 0),
        'rejected_docs': doc_metrics.get('rejected', 0),
        'total_marks': StudentReviewMark.query.count(),
    }

    pdf_buffer = build_review_completion_pdf(stage_rows_data, team_matrix, doc_summary, department=dept, academic_year=acad_year)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(
        pdf_buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f"PRMES_Review_Completion_Report_{timestamp}.pdf"
    )

@coordinator_bp.route('/reports/domain-distribution', methods=['GET'])
def download_domain_distribution_report():
    """
    GET /api/coordinator/reports/domain-distribution
    Generates a PDF Domain Distribution Report from actual MySQL Team and TeamMember domain records.
    """
    coordinator_user, err = _require_calendar_manager()
    if err:
        return err

    from flask import send_file
    from services.coordinator_reports_service import build_domain_distribution_pdf

    dept, acad_year = _get_coordinator_acad_context(coordinator_user)
    teams = Team.query.order_by(Team.team_id.asc()).all()
    total_teams = len(teams)

    domain_map = {}
    for d in FIXED_PROJECT_DOMAINS:
        domain_map[d] = {'teams': [], 'students': 0}

    unspecified_teams = []
    unspecified_students = 0
    total_students = 0

    for t in teams:
        mem_cnt = len(t.members) if t.members else 0
        total_students += mem_cnt
        dom = (t.domain or '').strip()
        if not dom:
            unspecified_teams.append(t.team_id)
            unspecified_students += mem_cnt
        else:
            if dom not in domain_map:
                domain_map[dom] = {'teams': [], 'students': 0}
            domain_map[dom]['teams'].append(t.team_id)
            domain_map[dom]['students'] += mem_cnt

    domain_rows = []
    active_domains = 0
    for dom_name, info in domain_map.items():
        t_cnt = len(info['teams'])
        if t_cnt > 0:
            active_domains += 1
        domain_rows.append({
            'domain': dom_name,
            'teams_count': t_cnt,
            'share_pct': round((t_cnt / total_teams) * 100) if total_teams > 0 else 0,
            'students_count': info['students'],
            'team_ids': info['teams'],
        })

    if unspecified_teams:
        domain_rows.append({
            'domain': 'Unspecified / Pending Selection',
            'teams_count': len(unspecified_teams),
            'share_pct': round((len(unspecified_teams) / total_teams) * 100) if total_teams > 0 else 0,
            'students_count': unspecified_students,
            'team_ids': unspecified_teams,
        })

    summary = {
        'total_teams': total_teams,
        'total_students': total_students,
        'active_domains': active_domains,
        'unspecified_teams': len(unspecified_teams),
    }

    pdf_buffer = build_domain_distribution_pdf(domain_rows, summary, department=dept, academic_year=acad_year)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(
        pdf_buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f"PRMES_Domain_Distribution_Report_{timestamp}.pdf"
    )

@coordinator_bp.route('/reports/student-pdf/<int:student_id>', methods=['GET'])
def download_student_marks_card_coordinator(student_id):
    """
    GET /api/coordinator/reports/student-pdf/<student_id>?phase=1&review=1
    Generates the official individual student CIE marks card PDF for any student.
    """
    from services.pdf_template import build_review1_pdf
    from flask import send_file

    student = User.query.get(student_id)
    if not student:
        return jsonify({'success': False, 'message': 'Student not found.'}), 404

    try:
        phase = int(request.args.get('phase', 1))
        review = int(request.args.get('review', 1))
    except (ValueError, TypeError):
        phase, review = 1, 1

    tm = TeamMember.query.filter_by(user_id=student.id).first()
    team = tm.team_obj if tm else Team.query.filter_by(leader_id=student.id).first()

    mark = None
    if team:
        mark = StudentReviewMark.query.filter_by(
            student_id=student.id,
            team_id=team.id,
            phase_number=phase,
            review_number=review
        ).first()

    if not mark:
        class BlankEvaluation:
            phase_number = phase
            review_number = review
            criteria1 = 0
            criteria2 = 0
            criteria3 = 0
            criteria4 = 0
            guide_criteria1 = 0
            guide_criteria2 = 0
            guide_criteria3 = 0
            guide_criteria4 = 0
            member1_criteria1 = 0
            member1_criteria2 = 0
            member1_criteria3 = 0
            member1_criteria4 = 0
            member2_criteria1 = 0
            member2_criteria2 = 0
            member2_criteria3 = 0
            member2_criteria4 = 0
            marks_obtained = 0
        mark = BlankEvaluation()

    student.project_title = team.title if team else "Project Work"
    student.group_no = team.team_id if team else "N/A"
    student.seat_no = student.usn or student.student_id or ""

    pdf_buffer = build_review1_pdf(student, mark, phase=phase, review=review)
    clean_usn = (student.usn or student.student_id or f"student_{student.id}").replace('/', '_')
    return send_file(
        pdf_buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f"Marks_Card_P{phase}R{review}_{clean_usn}.pdf"
    )

@coordinator_bp.route('/reports/import-marks-excel', methods=['POST'])
def import_marks_excel():
    """
    POST /api/coordinator/reports/import-marks-excel
    Accepts an uploaded Excel (.xlsx) file, maps columns to criteria,
    and updates/inserts real student review marks in MySQL.
    """
    import io
    from openpyxl import load_workbook
    from services.evaluation_utils import normalize_header, reverse_engineer_components
    from services.upload_helpers import map_excel_columns_to_criteria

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

        mark_record.guide_criteria1 = float(guide_comp.get("criteria1", 0))
        mark_record.guide_criteria2 = float(guide_comp.get("criteria2", 0))
        mark_record.guide_criteria3 = float(guide_comp.get("criteria3", 0))
        mark_record.guide_criteria4 = float(guide_comp.get("criteria4", 0))

        mark_record.member1_criteria1 = float(m1_comp.get("criteria1", 0))
        mark_record.member1_criteria2 = float(m1_comp.get("criteria2", 0))
        mark_record.member1_criteria3 = float(m1_comp.get("criteria3", 0))
        mark_record.member1_criteria4 = float(m1_comp.get("criteria4", 0))

        mark_record.member2_criteria1 = float(m2_comp.get("criteria1", 0))
        mark_record.member2_criteria2 = float(m2_comp.get("criteria2", 0))
        mark_record.member2_criteria3 = float(m2_comp.get("criteria3", 0))
        mark_record.member2_criteria4 = float(m2_comp.get("criteria4", 0))

        mark_record.evaluated_at = datetime.now(timezone.utc)
        coordinator_user = get_current_coordinator()
        if coordinator_user:
            mark_record.evaluator_id = coordinator_user.id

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

@coordinator_bp.route('/allocations/retry-pending', methods=['POST'])
def coordinator_retry_pending_allocations():
    """
    POST /api/coordinator/allocations/retry-pending
    Secure Coordinator action to retry automatic guide allocation for pending department teams.
    """
    user = get_current_user_from_req()
    if not user or (not user.has_role('COORDINATOR') and not user.has_role('ADMIN')):
        return jsonify({'success': False, 'message': 'Coordinator or Admin authorization required.'}), 403

    data = request.get_json(silent=True) or {}
    team_id_raw = data.get('team_id') or data.get('teamId')
    team_id = None
    if team_id_raw:
        if str(team_id_raw).isdigit():
            team_id = int(team_id_raw)
        else:
            t_obj = Team.query.filter_by(team_id=str(team_id_raw)).first()
            if t_obj:
                team_id = t_obj.id

    from services.guide_allocation_service import retry_pending_allocations
    result = retry_pending_allocations(department_id=user.department_id, team_id=team_id)
    return jsonify(result), (200 if result.get('success') else 500)
