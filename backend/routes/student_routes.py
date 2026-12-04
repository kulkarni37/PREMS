from flask import Blueprint, request, jsonify
from database.db import db
from models import User, Team, TeamMember, DocumentSubmission, ReviewStatus, Notification, DailyDiary, Institution, Department, GuideAllocation, ActivityLog, ReviewSchedule, AcademicCalendarEvent
from models.activity_log import log_activity
from services.guide_allocation_service import allocate_guide_for_team
from datetime import datetime, date as date_cls, timezone
import os
from constants.domains import FIXED_PROJECT_DOMAINS

student_bp = Blueprint('student', __name__, url_prefix='/api/student')

def _iso_utc(dt):
    if not dt:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc).isoformat()
    return dt.isoformat()

def _build_student_activities(user, team):
    """
    Builds a chronological (newest-first) audit activity list strictly from MySQL records
    belonging to this student and their authorized team. Read-only: never inserts dummy logs.
    """
    if not user:
        return []

    if team:
        logs = ActivityLog.query.filter(
            (ActivityLog.user_id == user.id) | (ActivityLog.team_id == team.id)
        ).order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()).all()
    else:
        logs = ActivityLog.query.filter_by(user_id=user.id).order_by(
            ActivityLog.created_at.desc(), ActivityLog.id.desc()
        ).all()

    activities = []
    recorded_refs = set()
    recorded_types = set()

    for lg in logs:
        if lg.reference_key:
            recorded_refs.add(lg.reference_key)
        recorded_types.add(lg.action_type)
        activities.append({
            'id': f"act-{lg.id}",
            'action_type': lg.action_type,
            'text': lg.description,
            'created_at': _iso_utc(lg.created_at),
            'sort_ts': lg.created_at.replace(tzinfo=None) if lg.created_at else datetime.min,
        })

    # Reconstruct pre-existing historical MySQL events (only if not already logged in activity_logs)
    stu_ident = user.usn or user.student_id or f"ID-{user.id}"
    if f"user_reg:{user.id}" not in recorded_refs and 'ACCOUNT_REGISTERED' not in recorded_types and user.created_at:
        activities.append({
            'id': f"hist-user-{user.id}",
            'action_type': 'ACCOUNT_REGISTERED',
            'text': f"Student account registered ({stu_ident})",
            'created_at': _iso_utc(user.created_at),
            'sort_ts': user.created_at.replace(tzinfo=None),
        })

    if team:
        if f"team_reg:{team.id}" not in recorded_refs and 'TEAM_REGISTERED' not in recorded_types and team.created_at:
            m_count = len(team.members) if team.members else 1
            activities.append({
                'id': f"hist-team-{team.id}",
                'action_type': 'TEAM_REGISTERED',
                'text': f"Team registered: {team.team_id} ({m_count} / 4 Members)",
                'created_at': _iso_utc(team.created_at),
                'sort_ts': team.created_at.replace(tzinfo=None),
            })

        alloc_obj = GuideAllocation.query.filter_by(team_id=team.id).order_by(
            GuideAllocation.allocated_at.desc(), GuideAllocation.id.desc()
        ).first()

        if 'DOMAIN_SELECTED' not in recorded_types and team.domain and team.domain.strip():
            dom_dt = (alloc_obj.allocated_at if (alloc_obj and alloc_obj.allocated_at) else team.created_at)
            if dom_dt:
                activities.append({
                    'id': f"hist-domain-{team.id}",
                    'action_type': 'DOMAIN_SELECTED',
                    'text': f"Project domain selected ({team.domain.strip()})",
                    'created_at': _iso_utc(dom_dt),
                    'sort_ts': dom_dt.replace(tzinfo=None),
                })

        if alloc_obj and alloc_obj.status == 'ALLOCATED' and alloc_obj.guide_id:
            guide_u = User.query.get(alloc_obj.guide_id)
            ref_k = f"guide_alloc:{team.id}:{alloc_obj.guide_id}"
            if guide_u and ref_k not in recorded_refs and 'GUIDE_ALLOCATED' not in recorded_types:
                alloc_dt = alloc_obj.allocated_at or team.created_at
                pref_txt = f" (Preference {alloc_obj.matched_preference})" if alloc_obj.matched_preference else ""
                if alloc_dt:
                    activities.append({
                        'id': f"hist-alloc-{alloc_obj.id}",
                        'action_type': 'GUIDE_ALLOCATED',
                        'text': f"Guide allocated: Prof. {guide_u.full_name}{pref_txt}",
                        'created_at': _iso_utc(alloc_dt),
                        'sort_ts': alloc_dt.replace(tzinfo=None),
                    })

        # Historical Document Submissions (deduplicate identical doc_type + file_name within 5 mins if re-uploaded)
        team_docs = DocumentSubmission.query.filter_by(team_id=team.id).order_by(
            DocumentSubmission.created_at.desc(), DocumentSubmission.id.desc()
        ).all()
        for doc in team_docs:
            if f"doc:{doc.id}" not in recorded_refs and doc.created_at:
                doc_label = doc.doc_type.replace('_', ' ')
                activities.append({
                    'id': f"hist-doc-{doc.id}",
                    'action_type': 'DOCUMENT_SUBMITTED',
                    'text': f"Document submitted: {doc_label} ({doc.file_name})",
                    'created_at': _iso_utc(doc.created_at),
                    'sort_ts': doc.created_at.replace(tzinfo=None),
                })

        # Historical Daily Diary entries
        team_diaries = DailyDiary.query.filter_by(team_id=team.id).order_by(
            DailyDiary.created_at.desc()
        ).all()
        for d in team_diaries:
            if f"diary:{d.id}" not in recorded_refs and d.created_at:
                author = d.student.full_name if d.student else 'Student'
                activities.append({
                    'id': f"hist-diary-{d.id}",
                    'action_type': 'DIARY_SUBMITTED',
                    'text': f"Daily diary logged by {author}: {d.work_category} ({d.date})",
                    'created_at': _iso_utc(d.created_at),
                    'sort_ts': d.created_at.replace(tzinfo=None),
                })

        # Historical Review completions
        team_reviews = ReviewStatus.query.filter_by(team_id=team.id).all()
        for rv in team_reviews:
            ref_k = f"rev_done:{team.id}:{rv.phase_number}:{rv.review_number}"
            if rv.status in ['APPROVED', 'COMPLETED'] and rv.completed_at and ref_k not in recorded_refs:
                score_txt = f" (Score: {rv.marks}/100)" if rv.marks is not None else ""
                activities.append({
                    'id': f"hist-rev-{rv.id}",
                    'action_type': 'REVIEW_APPROVED',
                    'text': f"Phase {rv.phase_number} Review {rv.review_number} approved & evaluated{score_txt}",
                    'created_at': _iso_utc(rv.completed_at),
                    'sort_ts': rv.completed_at.replace(tzinfo=None),
                })

    activities.sort(key=lambda x: x['sort_ts'], reverse=True)
    for item in activities:
        item.pop('sort_ts', None)
    return activities[:30]

REVIEW_MILESTONE_META = {
    (1, 1): {
        'phase_stage': 'Phase 1 – Review 1',
        'title': 'Phase 1 – Review 1: Synopsis Submission',
        'required_format': 'Synopsis (.pdf, .doc, .docx)',
    },
    (1, 2): {
        'phase_stage': 'Phase 1 – Review 2',
        'title': 'Phase 1 – Review 2: Project Report & Project PPT Submission',
        'required_format': 'Project Report (.pdf, .doc, .docx) & Project PPT (.ppt, .pptx)',
    },
    (2, 1): {
        'phase_stage': 'Phase 2 – Review 1',
        'title': 'Phase 2 – Review 1: Project PPT Submission',
        'required_format': 'Project PPT (.ppt, .pptx)',
    },
    (2, 2): {
        'phase_stage': 'Phase 2 – Review 2',
        'title': 'Phase 2 – Review 2: Final Project Report & Final Project PPT Submission',
        'required_format': 'Final Project Report (.pdf, .doc, .docx) & Final Project PPT (.ppt, .pptx)',
    },
}

def _infer_review_stage_from_event(evt):
    etype = (evt.event_type or '').strip().lower()
    if etype in ('project registration', 'team formation', 'domain selection', 'guide allocation'):
        return None

    combined = f"{evt.phase_label or ''} {evt.review_stage or ''} {evt.event_type or ''} {evt.title or ''}".lower()
    if (
        ('phase 2' in combined and 'review 2' in combined)
        or 'p2r2' in combined
        or 'final project evaluation' in combined
        or 'final evaluation' in combined
        or 'final project report' in combined
        or 'final ppt' in combined
    ):
        return (2, 2)
    if (
        ('phase 2' in combined and 'review 1' in combined)
        or 'p2r1' in combined
        or ('phase 2' in combined and 'ppt' in combined)
    ):
        return (2, 1)
    if (
        ('phase 1' in combined and 'review 2' in combined)
        or 'p1r2' in combined
        or ('project report' in combined and 'final' not in combined)
    ):
        return (1, 2)
    if (
        ('phase 1' in combined and 'review 1' in combined)
        or 'p1r1' in combined
        or 'synopsis' in combined
    ):
        return (1, 1)

    stage_only = (evt.review_stage or '').strip().lower()
    if 'review 2' in stage_only:
        return (2, 2) if 'phase 2' in combined else (1, 2)
    if 'review 1' in stage_only:
        return (2, 1) if 'phase 2' in combined else (1, 1)
    return None

def _compute_deadline_status(deadline_date, is_submitted=False):
    if is_submitted:
        return 'Submitted'
    today = date_cls.today()
    days_left = (deadline_date - today).days
    if days_left < 0:
        return 'Overdue'
    if days_left <= 3:
        return 'Due Soon'
    return 'Upcoming'

def _build_student_upcoming_milestones(user, team, review_map, eff_guide_id):
    """
    Fetches real Coordinator-scheduled ReviewSchedule and AcademicCalendarEvent records
    from MySQL, filtering strictly to stages applicable and unlocked for this team.
    Never generates fake milestones or shows completed/locked review stages as upcoming.
    """
    today = date_cls.today()
    dept_id = getattr(team, 'department_id', None) or (getattr(user, 'department_id', None) if user else None)

    sched_q = ReviewSchedule.query.filter(ReviewSchedule.status.notin_(['Cancelled', 'Completed']))
    evt_q = AcademicCalendarEvent.query.filter(AcademicCalendarEvent.status.notin_(['Cancelled', 'Completed']))

    if dept_id:
        sched_q = sched_q.filter((ReviewSchedule.department_id == dept_id) | (ReviewSchedule.department_id.is_(None)))
        evt_q = evt_q.filter((AcademicCalendarEvent.department_id == dept_id) | (AcademicCalendarEvent.department_id.is_(None)))

    schedules = sched_q.order_by(ReviewSchedule.review_date.asc(), ReviewSchedule.id.asc()).all()
    cal_events = evt_q.order_by(AcademicCalendarEvent.event_date.asc(), AcademicCalendarEvent.id.asc()).all()

    stage_submission_events = {}
    stage_eval_events = {}
    general_events = []

    for evt in cal_events:
        stage_key = _infer_review_stage_from_event(evt)
        if stage_key is None:
            general_events.append(evt)
            continue

        if not team or stage_key not in review_map:
            continue
        rv = review_map[stage_key]
        if not rv or rv.status in ('LOCKED', 'COMPLETED', 'APPROVED'):
            continue

        etype_l = (evt.event_type or '').strip().lower()
        title_l = (evt.title or '').strip().lower()
        if etype_l == 'document submission' or 'submission' in title_l or 'deadline' in title_l:
            stage_submission_events.setdefault(stage_key, []).append(evt)
        else:
            stage_eval_events.setdefault(stage_key, []).append(evt)

    milestones = []
    covered_stages = set()

    for sched in schedules:
        stage_key = (sched.phase_number, sched.review_number)
        if not team or stage_key not in review_map:
            continue
        rv = review_map[stage_key]
        if not rv or rv.status in ('LOCKED', 'COMPLETED', 'APPROVED'):
            continue

        covered_stages.add(stage_key)
        meta = REVIEW_MILESTONE_META.get(stage_key, {})
        sub_evts = stage_submission_events.get(stage_key, [])
        sub_evt = sub_evts[0] if sub_evts else None

        deadline_date = sub_evt.event_date if sub_evt and sub_evt.event_date else sched.review_date
        eval_date = sched.review_date
        eval_time = f"{sched.start_time} - {sched.end_time}" if sched.start_time and sched.end_time else (sched.start_time or '')
        eval_display = eval_date.strftime('%d %b %Y') if eval_date else None
        if eval_display and eval_time:
            eval_display = f"{eval_display} • {eval_time}"

        deadline_display = deadline_date.strftime('%d %b %Y') if deadline_date else None
        if sub_evt and (sub_evt.start_time or sub_evt.end_time):
            sub_t = sub_evt.end_time or sub_evt.start_time
            deadline_display = f"{deadline_display} • {sub_t}" if deadline_display else sub_t

        is_submitted = rv.status in ('SUBMITTED', 'UNDER_REVIEW')
        status = _compute_deadline_status(deadline_date, is_submitted=is_submitted)

        req_fmt = meta.get('required_format') or (sched.document_requirement or '')
        if sched.document_requirement and sched.document_requirement.strip().lower() not in req_fmt.lower():
            req_fmt = f"{sched.document_requirement} ({req_fmt})" if req_fmt else sched.document_requirement

        instructions = sched.instructions or (sub_evt.instructions if sub_evt else '') or ''

        milestones.append({
            'id': f"sched-{sched.id}",
            'source': 'combined' if sub_evt else 'review_schedule',
            'schedule_id': sched.id,
            'title': sched.stage_name or meta.get('title', f"Phase {sched.phase_number} – Review {sched.review_number}"),
            'phase_number': sched.phase_number,
            'review_number': sched.review_number,
            'phase_stage': meta.get('phase_stage', f"Phase {sched.phase_number} – Review {sched.review_number}"),
            'required_format': req_fmt,
            'submission_deadline': deadline_date.strftime('%Y-%m-%d') if deadline_date else None,
            'submission_deadline_display': deadline_display,
            'evaluation_date': eval_date.strftime('%Y-%m-%d') if eval_date else None,
            'evaluation_date_display': eval_display,
            'panel': sched.panel_name or sched.panel_members or '',
            'instructions': instructions,
            'status': status,
            'days_remaining': (deadline_date - today).days if deadline_date else None,
        })

    # Calendar events for unlocked review stages that do not have a ReviewSchedule yet
    for stage_key in sorted(set(stage_submission_events.keys()) | set(stage_eval_events.keys())):
        if stage_key in covered_stages:
            continue
        rv = review_map.get(stage_key)
        if not rv or rv.status in ('LOCKED', 'COMPLETED', 'APPROVED'):
            continue

        meta = REVIEW_MILESTONE_META.get(stage_key, {})
        sub_evt = (stage_submission_events.get(stage_key) or [None])[0]
        eval_evt = (stage_eval_events.get(stage_key) or [None])[0]
        primary_evt = sub_evt or eval_evt

        deadline_date = sub_evt.event_date if sub_evt else eval_evt.event_date
        eval_date = eval_evt.event_date if eval_evt else None

        deadline_display = deadline_date.strftime('%d %b %Y') if deadline_date else None
        if primary_evt and (primary_evt.start_time or primary_evt.end_time):
            t_lbl = f"{primary_evt.start_time} - {primary_evt.end_time}" if primary_evt.start_time and primary_evt.end_time else (primary_evt.start_time or primary_evt.end_time)
            deadline_display = f"{deadline_display} • {t_lbl}" if deadline_display else t_lbl

        eval_display = None
        if eval_date:
            eval_display = eval_date.strftime('%d %b %Y')
            if eval_evt.start_time and eval_evt.end_time:
                eval_display = f"{eval_display} • {eval_evt.start_time} - {eval_evt.end_time}"
            elif eval_evt.start_time:
                eval_display = f"{eval_display} • {eval_evt.start_time}"

        is_submitted = rv.status in ('SUBMITTED', 'UNDER_REVIEW')
        status = _compute_deadline_status(deadline_date, is_submitted=is_submitted)

        milestones.append({
            'id': f"evt-{primary_evt.id}",
            'source': 'calendar_event',
            'event_id': primary_evt.id,
            'title': primary_evt.title or meta.get('title', ''),
            'phase_number': stage_key[0],
            'review_number': stage_key[1],
            'phase_stage': meta.get('phase_stage', f"Phase {stage_key[0]} – Review {stage_key[1]}"),
            'required_format': meta.get('required_format', ''),
            'submission_deadline': deadline_date.strftime('%Y-%m-%d') if deadline_date else None,
            'submission_deadline_display': deadline_display,
            'evaluation_date': eval_date.strftime('%Y-%m-%d') if eval_date else None,
            'evaluation_date_display': eval_display,
            'panel': '',
            'instructions': primary_evt.instructions or '',
            'status': status,
            'days_remaining': (deadline_date - today).days if deadline_date else None,
        })

    # Non-review academic calendar milestones applicable to the student's current progress
    for evt in general_events:
        etype_l = (evt.event_type or '').strip().lower()
        if etype_l in ('project registration', 'team formation'):
            if team:
                continue
        elif etype_l == 'domain selection':
            if team and team.domain:
                continue
        elif etype_l == 'guide allocation':
            if team and eff_guide_id:
                continue
        elif etype_l == 'document submission':
            if not team:
                continue

        deadline_date = evt.event_date
        if not deadline_date:
            continue

        t_lbl = ''
        if evt.start_time and evt.end_time:
            t_lbl = f"{evt.start_time} - {evt.end_time}"
        elif evt.start_time:
            t_lbl = evt.start_time

        deadline_display = deadline_date.strftime('%d %b %Y')
        if t_lbl:
            deadline_display = f"{deadline_display} • {t_lbl}"

        status = _compute_deadline_status(deadline_date, is_submitted=False)
        stage_label = evt.review_stage or (f"{evt.phase_label} – {evt.event_type}" if evt.phase_label else evt.event_type)

        milestones.append({
            'id': f"evt-{evt.id}",
            'source': 'calendar_event',
            'event_id': evt.id,
            'title': evt.title,
            'phase_number': 2 if (evt.phase_label or '').strip().lower() == 'phase 2' else (1 if (evt.phase_label or '').strip().lower() == 'phase 1' else None),
            'review_number': None,
            'phase_stage': stage_label,
            'required_format': '',
            'submission_deadline': deadline_date.strftime('%Y-%m-%d'),
            'submission_deadline_display': deadline_display,
            'evaluation_date': None,
            'evaluation_date_display': None,
            'panel': '',
            'instructions': evt.instructions or '',
            'status': status,
            'days_remaining': (deadline_date - today).days,
        })

    milestones.sort(key=lambda m: (
        0 if m['status'] == 'Overdue' else 1,
        m.get('submission_deadline') or '9999-12-31',
        m.get('phase_number') or 9,
        m.get('review_number') or 9,
    ))
    return milestones

@student_bp.route('/check-similarity', methods=['POST'])
def check_similarity():
    """
    POST /api/student/check-similarity
    Analyzes proposed project title against 5-year Past Project Repository in MySQL DB.
    """
    data = request.get_json() or {}
    title = data.get('title', '').strip()
    threshold = float(data.get('threshold', 40.0))

    if not title:
        return jsonify({'success': False, 'message': 'Project title is required for similarity analysis.'}), 400

    from services.past_project_service import check_project_similarity
    result = check_project_similarity(title, threshold=threshold)

    return jsonify({
        'success': True,
        'proposed_title': title,
        'is_similar': result['is_similar'],
        'threshold': result['threshold'],
        'count': len(result['matches']),
        'matches': result['matches'],
        'message': (
            "Your proposed project appears similar to one or more projects in the previous project repository. Please consider a different project idea or a substantially different approach."
            if result['is_similar']
            else "No sufficiently similar project was found in the available 5-year project repository."
        )
    }), 200

def verify_team_leader_ownership(identifier, team_id_param=None):
    """
    Verifies that the user specified by identifier (email, student_id, or usn)
    is authenticated and owns the team as Team Leader.
    Optionally matches against a specific team_id_param if provided.
    Returns (leader_user, team_obj, error_tuple)
    """
    if not identifier:
        return None, None, (jsonify({'success': False, 'message': 'Leader identification required.'}), 400)

    ident_str = str(identifier).strip().lower()
    leader = User.query.filter(
        (User.email == ident_str) |
        (User.student_id == ident_str.upper()) |
        (User.usn == ident_str.upper())
    ).first()

    if not leader:
        return None, None, (jsonify({'success': False, 'message': f"Leader user '{identifier}' not found in PRMES database."}), 404)

    team = None
    if team_id_param:
        team_str = str(team_id_param).strip()
        if team_str.isdigit():
            team = Team.query.get(int(team_str))
        if not team:
            team = Team.query.filter_by(team_id=team_str).first()

    if not team:
        # Check 1: Find team where user is leader_id
        team = Team.query.filter_by(leader_id=leader.id).first()

    # Check 2: Check TeamMember relationship
    if not team:
        lead_membership = TeamMember.query.filter_by(user_id=leader.id).first()
        if lead_membership:
            team = lead_membership.team_obj

    if not team:
        return None, None, (jsonify({'success': False, 'message': 'No project team associated with your account. Please register your project team first.'}), 404)

    # Authorized if team.leader_id == leader.id OR leader.role in ['TEAM_LEADER', 'ADMIN'] OR lead_membership is LEADER
    lead_membership = TeamMember.query.filter_by(team_id=team.id, user_id=leader.id).first()
    is_authorized = (
        team.leader_id == leader.id or
        leader.role in ['TEAM_LEADER', 'ADMIN'] or
        (lead_membership and lead_membership.role_in_team == 'LEADER')
    )

    if not is_authorized:
        return None, None, (jsonify({'success': False, 'message': 'You are not authorized to perform Team Leader actions on this team.'}), 403)

    # Sync role to TEAM_LEADER in DB if user is the team leader
    if leader.role == 'STUDENT' and (team.leader_id == leader.id or (lead_membership and lead_membership.role_in_team == 'LEADER')):
        leader.role = 'TEAM_LEADER'
        db.session.commit()

    return leader, team, None

MAX_UPLOAD_ATTEMPTS = 2

DOC_SLOT_ALIASES = {
    'Synopsis': ('Synopsis',),
    'Phase1_Report': ('Phase1_Report', 'Review1_Report', 'Project_Report'),
    'Review1_Report': ('Phase1_Report', 'Review1_Report', 'Project_Report'),
    'Project_Report': ('Phase1_Report', 'Review1_Report', 'Project_Report'),
    'Phase1_PPT': ('Phase1_PPT', 'Review1_PPT', 'Project_PPT'),
    'Review1_PPT': ('Phase1_PPT', 'Review1_PPT', 'Project_PPT'),
    'Project_PPT': ('Phase1_PPT', 'Review1_PPT', 'Project_PPT'),
    'Phase2_Review1_PPT': ('Phase2_Review1_PPT', 'Phase2_PPT'),
    'Phase2_PPT': ('Phase2_Review1_PPT', 'Phase2_PPT'),
    'Final_Project_Report': ('Final_Project_Report', 'Phase2_Final_Report', 'Final_Report'),
    'Phase2_Final_Report': ('Final_Project_Report', 'Phase2_Final_Report', 'Final_Report'),
    'Final_Report': ('Final_Project_Report', 'Phase2_Final_Report', 'Final_Report'),
    'Final_Project_PPT': ('Final_Project_PPT', 'Phase2_Final_PPT', 'Final_PPT'),
    'Phase2_Final_PPT': ('Final_Project_PPT', 'Phase2_Final_PPT', 'Final_PPT'),
    'Final_PPT': ('Final_Project_PPT', 'Phase2_Final_PPT', 'Final_PPT'),
}

def _compute_slot_attempts_used(rows):
    if not rows:
        return 0
    return max(len(rows), max((r.attempt_number or 0) for r in rows))

ALLOWED_DOC_TYPES = {
    'Synopsis': (1, 1),
    'Phase1_Report': (1, 2),
    'Review1_Report': (1, 2),
    'Project_Report': (1, 2),
    'Phase1_PPT': (1, 2),
    'Review1_PPT': (1, 2),
    'Project_PPT': (1, 2),
    'Phase2_Review1_PPT': (2, 1),
    'Phase2_PPT': (2, 1),
    'Final_Project_Report': (2, 2),
    'Phase2_Final_Report': (2, 2),
    'Final_Report': (2, 2),
    'Final_Project_PPT': (2, 2),
    'Phase2_Final_PPT': (2, 2),
    'Final_PPT': (2, 2)
}

def get_team_review_statuses(team_id):
    """
    Ensures exactly 4 review status records exist for the team in MySQL DB:
    - Phase 1 Review 1 (P1R1): OPEN initially
    - Phase 1 Review 2 (P1R2): LOCKED initially
    - Phase 2 Review 1 (P2R1): LOCKED initially
    - Phase 2 Review 2 (P2R2): LOCKED initially

    Enforces strict sequential locking progression:
    - Reviews without actual approved MySQL document submissions CANNOT be marked COMPLETED.
    - P1R2 unlocks to OPEN ONLY when P1R1 status is 'COMPLETED' or 'APPROVED'.
    - P2R1 unlocks to OPEN ONLY when P1R2 status is 'COMPLETED' or 'APPROVED'.
    - P2R2 unlocks to OPEN ONLY when P2R1 status is 'COMPLETED' or 'APPROVED'.
    - Project marks Completed ONLY when all 4 stages are 'COMPLETED' or 'APPROVED'.
    """
    reviews = ReviewStatus.query.filter_by(team_id=team_id).all()
    review_map = {}
    for r in reviews:
        p = getattr(r, 'phase_number', 1) or 1
        num = r.review_number
        review_map[(p, num)] = r

    needed = [(1, 1), (1, 2), (2, 1), (2, 2)]
    created_any = False
    for p, num in needed:
        if (p, num) not in review_map:
            init_status = 'OPEN' if (p == 1 and num == 1) else 'LOCKED'
            r_new = ReviewStatus(
                team_id=team_id,
                phase_number=p,
                review_number=num,
                status=init_status,
                current_attempt=1
            )
            db.session.add(r_new)
            review_map[(p, num)] = r_new
            created_any = True

    if created_any:
        db.session.commit()

    changed = False

    # Check document submission validity: a review cannot be COMPLETED if 0 documents exist for it
    for (p, num), r in review_map.items():
        if r.status in ['COMPLETED', 'APPROVED']:
            doc_count = DocumentSubmission.query.filter_by(team_id=team_id, review_number=num).count()
            if doc_count == 0:
                init_st = 'OPEN' if (p == 1 and num == 1) else 'LOCKED'
                r.status = init_st
                r.marks = None
                r.guide_feedback = None
                changed = True

    p1r1 = review_map.get((1, 1))
    p1r2 = review_map.get((1, 2))
    p2r1 = review_map.get((2, 1))
    p2r2 = review_map.get((2, 2))

    # Sequential unlock synchronization
    if p1r1 and p1r1.status in ['COMPLETED', 'APPROVED']:
        if p1r2 and p1r2.status == 'LOCKED':
            p1r2.status = 'OPEN'
            changed = True
    else:
        # If P1R1 is not approved, all subsequent reviews MUST be LOCKED
        for sub_r in [p1r2, p2r1, p2r2]:
            if sub_r and sub_r.status != 'LOCKED':
                sub_r.status = 'LOCKED'
                sub_r.marks = None
                changed = True

    if p1r2 and p1r2.status in ['COMPLETED', 'APPROVED']:
        if p2r1 and p2r1.status == 'LOCKED':
            p2r1.status = 'OPEN'
            changed = True
    else:
        for sub_r in [p2r1, p2r2]:
            if sub_r and sub_r.status != 'LOCKED':
                sub_r.status = 'LOCKED'
                sub_r.marks = None
                changed = True

    if p2r1 and p2r1.status in ['COMPLETED', 'APPROVED']:
        if p2r2 and p2r2.status == 'LOCKED':
            p2r2.status = 'OPEN'
            changed = True
    else:
        if p2r2 and p2r2.status != 'LOCKED':
            p2r2.status = 'LOCKED'
            p2r2.marks = None
            changed = True

    # Project completion check
    team = Team.query.get(team_id)
    all_completed = (
        p1r1 and p1r1.status in ['COMPLETED', 'APPROVED'] and
        p1r2 and p1r2.status in ['COMPLETED', 'APPROVED'] and
        p2r1 and p2r1.status in ['COMPLETED', 'APPROVED'] and
        p2r2 and p2r2.status in ['COMPLETED', 'APPROVED']
    )
    if all_completed:
        if team and (team.status != 'Completed' or team.current_stage != 'Completed'):
            team.status = 'Completed'
            team.current_stage = 'Completed'
            changed = True
    else:
        if team and (team.status == 'Completed' or team.current_stage == 'Completed'):
            team.status = 'Active'
            if p2r1 and p2r1.status in ['COMPLETED', 'APPROVED']:
                team.current_stage = 'Phase 2 Review 2'
            elif p1r2 and p1r2.status in ['COMPLETED', 'APPROVED']:
                team.current_stage = 'Phase 2 Review 1'
            elif p1r1 and p1r1.status in ['COMPLETED', 'APPROVED']:
                team.current_stage = 'Phase 1 Review 2'
            else:
                team.current_stage = 'Phase 1 Review 1'
            changed = True

    if changed:
        db.session.commit()

    return review_map

@student_bp.route('/dashboard', methods=['GET'])
def get_dashboard():
    """
    GET /api/student/dashboard?email=... or user_id=...
    Retrieves dynamic student dashboard details from the database.
    """
    email = (request.args.get('email') or request.headers.get('X-User-Email') or '').strip().lower()
    student_id = request.args.get('student_id', '').strip()

    user = None
    if email:
        user = User.query.filter((User.email == email) | (User.student_id == email.upper())).first()
    elif student_id:
        user = User.query.filter_by(student_id=student_id).first()

    if not user:
        user = User.query.filter_by(role='STUDENT').first()

    if not user:
        return jsonify({'success': False, 'message': 'Student record not found.'}), 404

    membership = TeamMember.query.filter_by(user_id=user.id).first()
    team = membership.team_obj if membership else None

    # Clean up duplicate TeamMember rows if any exist in DB (Bug Fix #9)
    if team:
        seen_uids = set()
        clean_members = []
        for m in team.members:
            if m.user_id not in seen_uids:
                seen_uids.add(m.user_id)
                clean_members.append(m)
            else:
                db.session.delete(m)
        if len(clean_members) != len(team.members):
            db.session.commit()

        # If user is the leader of team, ensure role is TEAM_LEADER
        if team.leader_id == user.id and user.role == 'STUDENT':
            user.role = 'TEAM_LEADER'
            db.session.commit()

    guide = None
    allocation = None
    eff_guide_id = None
    if team:
        alloc_obj = GuideAllocation.query.filter_by(team_id=team.id).order_by(
            GuideAllocation.allocated_at.desc(), GuideAllocation.id.desc()
        ).first()
        if alloc_obj:
            allocation = alloc_obj.to_dict()
            if alloc_obj.status == 'ALLOCATED' and alloc_obj.guide_id:
                eff_guide_id = alloc_obj.guide_id
        if not eff_guide_id and (not alloc_obj or alloc_obj.status != 'PENDING') and team.guide_id:
            eff_guide_id = team.guide_id

    if team and eff_guide_id:
        guide_user = User.query.get(eff_guide_id)
        if guide_user:
            guide = guide_user.to_dict()
            guide['name'] = guide_user.full_name
            guide['allocation_status'] = allocation.get('status') if allocation else 'ALLOCATED'
            if allocation and allocation.get('matched_preference'):
                guide['matched_preference'] = allocation['matched_preference']
            if not allocation:
                allocation = {
                    'team_id': team.id,
                    'guide_id': guide_user.id,
                    'domain': team.domain,
                    'matched_preference': None,
                    'status': 'ALLOCATED',
                }
    elif team and not eff_guide_id and team.domain:
        if not allocation:
            allocation = {'status': 'PENDING', 'domain': team.domain}
        clean_domain = team.domain.strip()
        all_guides = [u for u in User.query.all() if u.has_role('GUIDE')]
        if not all_guides:
            allocation['pending_reason'] = "No faculty guides are currently registered in the system."
        else:
            from services.guide_allocation_service import get_guide_preferences, get_guide_active_team_count
            matching_guides = []
            active_matching = []
            at_capacity = []
            for g in all_guides:
                prefs = get_guide_preferences(g)
                matched = any(p[1].lower() == clean_domain.lower() for p in prefs)
                if matched:
                    matching_guides.append(g)
                    if g.status == 'Active':
                        active_matching.append(g)
                        if get_guide_active_team_count(g.id, exclude_team_id=team.id) >= 3:
                            at_capacity.append(g)
            if not matching_guides:
                allocation['pending_reason'] = f"No faculty guide has chosen '{clean_domain}' as a domain preference (Preferences 1, 2, or 3)."
            elif not active_matching:
                allocation['pending_reason'] = f"All faculty guides specializing in '{clean_domain}' are currently inactive."
            elif len(at_capacity) == len(active_matching):
                allocation['pending_reason'] = f"All faculty guides specializing in '{clean_domain}' have reached their maximum capacity of 3 teams."
            else:
                allocation['pending_reason'] = "Guide allocation is currently pending system assignment."

    documents = []
    if team:
        docs = DocumentSubmission.query.filter_by(team_id=team.id).order_by(
            DocumentSubmission.attempt_number.asc(),
            DocumentSubmission.created_at.asc(),
            DocumentSubmission.id.asc(),
        ).all()
        slot_groups = {}
        for d in docs:
            aliases = DOC_SLOT_ALIASES.get(d.doc_type, (d.doc_type,))
            slot_groups.setdefault(aliases, []).append(d)
        slot_counts = {
            aliases: _compute_slot_attempts_used(rows)
            for aliases, rows in slot_groups.items()
        }
        for d in docs:
            d_dict = d.to_dict()
            aliases = DOC_SLOT_ALIASES.get(d.doc_type, (d.doc_type,))
            used = slot_counts.get(aliases, d.attempt_number or 1)
            d_dict['attempts_used'] = used
            d_dict['max_attempts'] = MAX_UPLOAD_ATTEMPTS
            d_dict['limit_reached'] = used >= MAX_UPLOAD_ATTEMPTS
            documents.append(d_dict)

    from models import StudentReviewMark
    from routes.guide_routes import get_stage_document_approval_state, get_stage_marks_completion_state

    review_map = get_team_review_statuses(team.id) if team else {}
    user_marks = {}
    if team:
        st_marks = StudentReviewMark.query.filter_by(student_id=user.id, team_id=team.id).all()
        for sm in st_marks:
            user_marks[(sm.phase_number, sm.review_number)] = {
                'marks_obtained': sm.marks_obtained,
                'max_marks': sm.max_marks if sm.max_marks is not None else 100.0,
                'criteria1': sm.criteria1 if sm.criteria1 is not None else sm.guide_criteria1,
                'criteria2': sm.criteria2 if sm.criteria2 is not None else sm.guide_criteria2,
                'criteria3': sm.criteria3 if sm.criteria3 is not None else sm.guide_criteria3,
                'criteria4': sm.criteria4 if sm.criteria4 is not None else sm.guide_criteria4,
            }

    reviews_data = {}
    key_map = {(1, 1): 'p1r1', (1, 2): 'p1r2', (2, 1): 'p2r1', (2, 2): 'p2r2'}
    guide_display_name = guide['name'] if guide and guide.get('name') else None
    for k, label in key_map.items():
        if k in review_map and review_map[k]:
            p_k, r_k = k
            r_obj = review_map[k]
            r_dict = r_obj.to_dict()
            r_dict['review_id'] = r_obj.id
            r_dict['guide_name'] = guide_display_name

            stage_docs_ok, _ = get_stage_document_approval_state(team.id, p_k, r_k) if team else (False, [])
            m_state = get_stage_marks_completion_state(
                team, p_k, r_k, review_obj=r_obj, stage_docs_approved=stage_docs_ok
            ) if team else {'marks_completed': False, 'criteria': []}
            r_dict['document_approved'] = bool(stage_docs_ok)

            # Do NOT expose marks or totals to students until Guide has saved & finalized all marks
            if m_state['marks_completed'] and k in user_marks and (user_marks[k]['marks_obtained'] or 0) > 0:
                r_dict['marks'] = user_marks[k]['marks_obtained']
                r_dict['marks_obtained'] = user_marks[k]['marks_obtained']
                r_dict['max_marks'] = user_marks[k]['max_marks']
                r_dict['criteria1'] = user_marks[k]['criteria1']
                r_dict['criteria2'] = user_marks[k]['criteria2']
                r_dict['criteria3'] = user_marks[k]['criteria3']
                r_dict['criteria4'] = user_marks[k]['criteria4']
                r_dict['criteria'] = m_state['criteria']
                r_dict['marks_finalized'] = True
                r_dict['evaluation_date'] = r_obj.completed_at.strftime('%d %b %Y') if r_obj.completed_at else (r_obj.created_at.strftime('%d %b %Y') if r_obj.created_at else None)
                r_dict['result_status'] = 'Evaluated'
            else:
                r_dict['marks'] = None
                r_dict['marks_obtained'] = None
                r_dict['max_marks'] = 100.0
                r_dict['criteria'] = m_state['criteria']
                r_dict['marks_finalized'] = False
                r_dict['evaluation_date'] = None
                r_dict['result_status'] = 'Approved – Marks Pending' if (stage_docs_ok or r_obj.status == 'DOCUMENT_APPROVED') else ('Locked' if r_obj.status == 'LOCKED' else 'Pending')
            reviews_data[label] = r_dict
        else:
            reviews_data[label] = None

    from routes.notification_routes import fetch_user_notification_buckets
    from routes.coordinator_routes import _build_unified_calendar_events
    notif_buckets = fetch_user_notification_buckets(user.id)
    calendar_events = _build_unified_calendar_events()

    today_str = datetime.now().strftime('%Y-%m-%d')
    today_diary = DailyDiary.query.filter_by(student_id=user.id, date=today_str).order_by(DailyDiary.created_at.desc()).first()

    stage_index = 0
    if team:
        if not team.domain:
            stage_index = 1
        elif not eff_guide_id:
            stage_index = 2
        else:
            p1r1 = review_map.get((1, 1))
            p1r2 = review_map.get((1, 2))
            p2r1 = review_map.get((2, 1))
            p2r2 = review_map.get((2, 2))

            if not p1r1 or p1r1.status not in ['COMPLETED', 'APPROVED']:
                stage_index = 3
            elif not p1r2 or p1r2.status not in ['COMPLETED', 'APPROVED']:
                stage_index = 4
            elif not p2r1 or p2r1.status not in ['COMPLETED', 'APPROVED']:
                stage_index = 5
            elif not p2r2 or p2r2.status not in ['COMPLETED', 'APPROVED']:
                stage_index = 6
            else:
                stage_index = 7

    activities = _build_student_activities(user, team)
    upcoming_milestones = _build_student_upcoming_milestones(user, team, review_map, eff_guide_id)

    return jsonify({
        'success': True,
        'user': user.to_dict(),
        'team': team.to_dict() if team else None,
        'domain': team.domain if team else None,
        'guide': guide,
        'allocation': allocation,
        'documents': documents,
        'reviews': reviews_data,
        'review1': reviews_data['p1r1'],
        'review2': reviews_data['p1r2'],
        'review2_1': reviews_data['p2r1'],
        'review2_2': reviews_data['p2r2'],
        'stage_index': stage_index,
        'notifications': notif_buckets['notifications'],
        'unread_notifications': notif_buckets['unread_notifications'],
        'notification_history': notif_buckets['notification_history'],
        'unread_notification_count': notif_buckets['unread_count'],
        'activities': activities,
        'upcoming_milestones': upcoming_milestones,
        'calendarEvents': calendar_events,
        'today_diary': today_diary.to_dict() if today_diary else None
    }), 200

def _authorize_student_team_scope(resource_label='student logs'):
    """Verifies student identity and ensures any requested team_id/user_id belongs to the caller."""
    caller_email = (request.headers.get('X-User-Email') or request.args.get('email') or '').strip().lower()
    caller_sid = (request.args.get('student_id') or '').strip()

    if not caller_email and not caller_sid:
        return None, None, (jsonify({'success': False, 'message': f'Authentication required to access {resource_label}.'}), 401)

    if caller_email:
        user = User.query.filter((User.email == caller_email) | (User.student_id == caller_email.upper())).first()
    else:
        user = User.query.filter((User.student_id == caller_sid.upper()) | (User.usn == caller_sid.upper())).first()

    if not user:
        return None, None, (jsonify({'success': False, 'message': 'Student account not found.'}), 404)

    if not (user.has_role('STUDENT') or user.has_role('TEAM_LEADER')):
        return None, None, (jsonify({'success': False, 'message': 'Forbidden: Student access only.'}), 403)

    membership = TeamMember.query.filter_by(user_id=user.id).first()
    team = membership.team_obj if membership else Team.query.filter_by(leader_id=user.id).first()

    req_team_id = request.args.get('team_id')
    if req_team_id and (not team or (str(req_team_id) != str(team.id) and str(req_team_id) != str(team.team_id))):
        return None, None, (jsonify({'success': False, 'message': f"Forbidden: You are not authorized to view another team's {resource_label}."}), 403)

    req_user_id = request.args.get('user_id')
    if req_user_id and str(req_user_id) != str(user.id):
        return None, None, (jsonify({'success': False, 'message': f"Forbidden: You are not authorized to view another student's {resource_label}."}), 403)

    return user, team, None

def _resolve_effective_guide_id(team):
    if not team:
        return None
    alloc_obj = GuideAllocation.query.filter_by(team_id=team.id).order_by(
        GuideAllocation.allocated_at.desc(), GuideAllocation.id.desc()
    ).first()
    if alloc_obj and alloc_obj.status == 'ALLOCATED' and alloc_obj.guide_id:
        return alloc_obj.guide_id
    if (not alloc_obj or alloc_obj.status != 'PENDING') and team.guide_id:
        return team.guide_id
    return None

@student_bp.route('/activities', methods=['GET'])
def get_student_activities():
    """
    GET /api/student/activities
    Returns authorized real-time audit activity history for the authenticated student & their team.
    Rejects cross-student or cross-team access with HTTP 403.
    """
    user, team, err = _authorize_student_team_scope('activities')
    if err:
        return err

    activities = _build_student_activities(user, team)
    return jsonify({
        'success': True,
        'count': len(activities),
        'activities': activities
    }), 200

@student_bp.route('/upcoming-milestones', methods=['GET'])
def get_student_upcoming_milestones():
    """
    GET /api/student/upcoming-milestones
    Returns real Coordinator-scheduled review deadlines and academic calendar milestones
    filtered to the student's actual team and unlocked sequential stage.
    """
    user, team, err = _authorize_student_team_scope('upcoming milestones')
    if err:
        return err

    review_map = get_team_review_statuses(team.id) if team else {}
    eff_guide_id = _resolve_effective_guide_id(team)
    milestones = _build_student_upcoming_milestones(user, team, review_map, eff_guide_id)
    return jsonify({
        'success': True,
        'count': len(milestones),
        'milestones': milestones
    }), 200

@student_bp.route('/eligible-members', methods=['GET'])
def get_eligible_members():
    """
    GET /api/student/eligible-members?q=...&leader_email=...
    Searches registered students who do NOT belong to any project team.
    """
    q = request.args.get('q', '').strip().lower()
    leader_email = request.args.get('leader_email', '').strip()

    leader = None
    if leader_email:
        leader = User.query.filter(
            (User.email == leader_email.lower()) |
            (User.student_id == leader_email.upper()) |
            (User.usn == leader_email.upper())
        ).first()

    query = User.query.filter(User.role.in_(['STUDENT', 'TEAM_LEADER']))
    if leader and leader.institution_id:
        query = query.filter_by(institution_id=leader.institution_id)

    if q:
        query = query.filter(
            (User.full_name.ilike(f"%{q}%")) |
            (User.usn.ilike(f"%{q}%")) |
            (User.email.ilike(f"%{q}%")) |
            (User.student_id.ilike(f"%{q}%"))
        )

    all_students = query.all()

    eligible = []
    for s in all_students:
        if leader and s.id == leader.id:
            continue
        in_team = TeamMember.query.filter_by(user_id=s.id).first()
        if not in_team:
            eligible.append(s.to_dict())

    return jsonify({'success': True, 'students': eligible}), 200

@student_bp.route('/team', methods=['POST'])
def register_team():
    """
    POST /api/student/team
    Registers a new project team with EXACTLY 4 MEMBERS (1 Leader + 3 Members).
    """
    data = request.get_json() or {}
    leader_email = data.get('leaderEmail', '').strip()
    title = data.get('title', '').strip()
    member_emails = data.get('memberEmails', [])

    if not leader_email:
        return jsonify({'success': False, 'message': 'Team leader identification required.'}), 400

    leader = User.query.filter(
        (User.email == leader_email.lower()) |
        (User.student_id == leader_email.upper()) |
        (User.usn == leader_email.upper())
    ).first()

    if not leader:
        return jsonify({'success': False, 'message': 'Team leader user account not found.'}), 404

    existing_lead_member = TeamMember.query.filter_by(user_id=leader.id).first()
    if existing_lead_member:
        return jsonify({'success': False, 'message': 'You are already a member of an existing project team.'}), 400

    clean_members = [m.strip().lower() for m in member_emails if m.strip()]
    if len(clean_members) != 3:
        return jsonify({'success': False, 'message': 'A team must have EXACTLY 4 members (1 Team Leader + 3 Team Members).'}), 400

    resolved_users = []
    seen_ids = {leader.id}

    for identifier in clean_members:
        member_user = User.query.filter(
            (User.email == identifier) |
            (User.usn == identifier.upper()) |
            (User.student_id == identifier.upper())
        ).first()

        if not member_user:
            return jsonify({'success': False, 'message': f"Student '{identifier}' is not a registered student on PRMES."}), 400
        
        if member_user.id in seen_ids:
            return jsonify({'success': False, 'message': f"Duplicate member '{member_user.full_name}' ({member_user.usn}) cannot be added twice."}), 400
        seen_ids.add(member_user.id)

        in_team = TeamMember.query.filter_by(user_id=member_user.id).first()
        if in_team:
            return jsonify({'success': False, 'message': f"Student {member_user.full_name} ({member_user.usn}) is already registered in another project team."}), 400

        resolved_users.append(member_user)

    count = Team.query.count() + 1
    team_id = f"PRMES-TEAM-2026-{count:03d}"

    # Sync leader role to TEAM_LEADER
    leader.role = 'TEAM_LEADER'

    team = Team(
        team_id=team_id,
        title=title or 'Final Year Major Project',
        leader_id=leader.id,
        status='Active',
        current_stage='Domain Selection'
    )
    db.session.add(team)
    db.session.flush()

    leader_member = TeamMember(team_id=team.id, user_id=leader.id, role_in_team='LEADER')
    db.session.add(leader_member)

    for member_user in resolved_users:
        tm = TeamMember(team_id=team.id, user_id=member_user.id, role_in_team='MEMBER')
        db.session.add(tm)

    r1_1 = ReviewStatus(team_id=team.id, phase_number=1, review_number=1, status='OPEN', current_attempt=1)
    r1_2 = ReviewStatus(team_id=team.id, phase_number=1, review_number=2, status='LOCKED', current_attempt=1)
    r2_1 = ReviewStatus(team_id=team.id, phase_number=2, review_number=1, status='LOCKED', current_attempt=1)
    r2_2 = ReviewStatus(team_id=team.id, phase_number=2, review_number=2, status='LOCKED', current_attempt=1)
    db.session.add_all([r1_1, r1_2, r2_1, r2_2])

    for user_obj in [leader] + resolved_users:
        notif = Notification(
            user_id=user_obj.id,
            team_id=team.id,
            title="Team Registration Completed",
            message=f"Your team {team_id} (4 / 4 Members) has been registered successfully."
        )
        db.session.add(notif)

    log_activity(
        'TEAM_REGISTERED',
        f"Team registered: {team_id} ({1 + len(resolved_users)} / 4 Members)",
        user_id=leader.id,
        team_id=team.id,
        actor_id=leader.id,
        reference_key=f"team_reg:{team.id}",
    )

    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Team registered successfully with 4 members!',
        'team': team.to_dict()
    }), 201

@student_bp.route('/team', methods=['PUT'])
def edit_team():
    """
    PUT /api/student/team
    Team Leader edits project title / domain.
    """
    data = request.get_json() or {}
    leader_email = data.get('leaderEmail', '').strip()
    title = data.get('title', '').strip()
    domain = data.get('domain', '').strip()

    leader, team, err = verify_team_leader_ownership(leader_email)
    if err:
        return err[0], err[1]

    if title and title != team.title:
        team.title = title
        log_activity(
            'TEAM_UPDATED',
            f"Project title updated to '{title}'",
            user_id=leader.id,
            team_id=team.id,
            actor_id=leader.id,
        )

    if domain:
        if domain not in FIXED_PROJECT_DOMAINS:
            return jsonify({
                'success': False,
                'message': f"Invalid domain '{domain}'. Please select one of the predefined project domains."
            }), 400
        if team.guide_id:
            return jsonify({
                'success': False,
                'message': 'This information is locked after guide allocation. Contact the Coordinator for changes.'
            }), 403
        team.domain = domain
        log_activity(
            'DOMAIN_SELECTED',
            f"Project domain selected ({domain})",
            user_id=leader.id,
            team_id=team.id,
            actor_id=leader.id,
        )

    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Team information updated successfully.',
        'team': team.to_dict()
    }), 200

@student_bp.route('/team/remove-member', methods=['POST'])
def remove_team_member():
    """
    POST /api/student/team/remove-member
    Removes a team member relationship (does NOT delete student user account).
    """
    data = request.get_json() or {}
    leader_email = data.get('leaderEmail', '').strip()
    member_user_id = data.get('memberUserId')

    if not leader_email or not member_user_id:
        return jsonify({'success': False, 'message': 'Leader identification and member user ID required.'}), 400

    leader, team, err = verify_team_leader_ownership(leader_email)
    if err:
        return err[0], err[1]

    if team.guide_id:
        return jsonify({
            'success': False,
            'message': 'Team changes are locked after guide allocation. Please contact the Coordinator.'
        }), 403

    target_memberships = TeamMember.query.filter_by(team_id=team.id, user_id=member_user_id).all()
    if not target_memberships:
        return jsonify({'success': False, 'message': 'Target student does not belong to your team.'}), 404

    target_membership = target_memberships[0]

    if target_membership.role_in_team == 'LEADER' or member_user_id == leader.id or member_user_id == team.leader_id:
        return jsonify({'success': False, 'message': 'Team Leader cannot remove themselves from the team.'}), 400

    target_user = target_membership.user

    for tm in target_memberships:
        db.session.delete(tm)

    notif_student = Notification(
        user_id=target_user.id,
        team_id=team.id,
        title="Removed from Project Team",
        message=f"You have been removed from Team {team.team_id}."
    )
    db.session.add(notif_student)

    notif_leader = Notification(
        user_id=leader.id,
        team_id=team.id,
        title="Team Member Removed",
        message=f"Student {target_user.full_name} ({target_user.usn}) was removed from your project team."
    )
    db.session.add(notif_leader)

    log_activity(
        'TEAM_MEMBER_REMOVED',
        f"Team member removed: {target_user.full_name} ({target_user.usn or target_user.student_id})",
        user_id=target_user.id,
        team_id=team.id,
        actor_id=leader.id,
    )

    db.session.commit()

    remaining_members = TeamMember.query.filter_by(team_id=team.id).all()

    return jsonify({
        'success': True,
        'message': 'Team member removed successfully.',
        'team_size': len(remaining_members),
        'team': team.to_dict()
    }), 200

@student_bp.route('/team/add-member', methods=['POST'])
def add_team_member():
    """
    POST /api/student/team/add-member
    Adds an eligible student to an incomplete team (< 4 members).
    """
    data = request.get_json() or {}
    leader_email = data.get('leaderEmail', '').strip()
    member_identifier = data.get('memberEmailOrUsn', '').strip()

    if not leader_email or not member_identifier:
        return jsonify({'success': False, 'message': 'Leader identification and new member identifier required.'}), 400

    leader, team, err = verify_team_leader_ownership(leader_email)
    if err:
        return err[0], err[1]

    if team.guide_id:
        return jsonify({
            'success': False,
            'message': 'Team changes are locked after guide allocation. Please contact the Coordinator.'
        }), 403

    existing_members = TeamMember.query.filter_by(team_id=team.id).all()
    unique_existing_uids = {m.user_id for m in existing_members}

    if len(unique_existing_uids) >= 4:
        return jsonify({'success': False, 'message': 'Team is already full. Maximum 4 members allowed.'}), 400

    new_user = User.query.filter(
        (User.email == member_identifier.lower()) |
        (User.usn == member_identifier.upper()) |
        (User.student_id == member_identifier.upper())
    ).first()

    if not new_user:
        return jsonify({'success': False, 'message': f"Student '{member_identifier}' is not a registered student on PRMES."}), 404

    # Bug Fix #9: Prevent adding student who is ALREADY in this team
    if new_user.id in unique_existing_uids or new_user.id == leader.id:
        return jsonify({'success': False, 'message': f"Student {new_user.full_name} ({new_user.usn}) is already a member of this project team."}), 400

    # Bug Fix #9: Prevent adding student who already belongs to another team
    in_team = TeamMember.query.filter_by(user_id=new_user.id).first()
    if in_team:
        return jsonify({'success': False, 'message': f"Student {new_user.full_name} ({new_user.usn}) is already registered in another project team."}), 400

    new_membership = TeamMember(team_id=team.id, user_id=new_user.id, role_in_team='MEMBER')
    db.session.add(new_membership)

    from services.email_service import EmailService

    notif = Notification(
        user_id=new_user.id,
        team_id=team.id,
        title="You Have Been Added to a Project Team",
        message=f"You have been added to Team {team.team_id} by {leader.full_name}."
    )
    db.session.add(notif)

    # Send Email Notification to the added student
    EmailService.send_team_added_email(
        to_email=new_user.email,
        student_name=new_user.full_name,
        team_id=team.team_id,
        project_title=team.title or 'Final Year Major Project',
        leader_name=leader.full_name,
        department=new_user.department or 'Computer Science & Engineering',
        college=new_user.college or 'Guru Nanak Dev Engineering College'
    )

    log_activity(
        'TEAM_MEMBER_ADDED',
        f"Team member added: {new_user.full_name} ({new_user.usn or new_user.student_id})",
        user_id=new_user.id,
        team_id=team.id,
        actor_id=leader.id,
    )

    db.session.commit()

    return jsonify({
        'success': True,
        'message': f"Student {new_user.full_name} added to team successfully.",
        'team': team.to_dict()
    }), 200

@student_bp.route('/domain', methods=['POST'])
def select_domain():
    data = request.get_json() or {}
    team_id_str = data.get('teamId', '')
    domain_name = data.get('domain', '').strip()
    leader_email = data.get('leaderEmail', '').strip() or data.get('email', '').strip() or data.get('student_id', '').strip()
    user_id = data.get('user_id')

    if not domain_name:
        return jsonify({'success': False, 'message': 'Domain name is required.'}), 400

    if domain_name not in FIXED_PROJECT_DOMAINS:
        return jsonify({
            'success': False,
            'message': f"Invalid domain '{domain_name}'. Please select one of the predefined project domains."
        }), 400

    leader = None
    team = None

    if leader_email or user_id:
        leader, team, err = verify_team_leader_ownership(leader_email or user_id)
        if err:
            return err[0], err[1]
    elif team_id_str:
        team = Team.query.filter_by(team_id=team_id_str).first()
        if not team:
            return jsonify({'success': False, 'message': 'Team record not found.'}), 404
        return jsonify({'success': False, 'message': 'Team Leader identification required to select project domain.'}), 403
    else:
        return jsonify({'success': False, 'message': 'Team Leader identification required.'}), 400

    if not team:
        return jsonify({'success': False, 'message': 'Team record not found.'}), 404

    # Save domain selection
    team.domain = domain_name
    log_activity(
        'DOMAIN_SELECTED',
        f"Project domain selected ({domain_name})",
        user_id=leader.id if leader else team.leader_id,
        team_id=team.id,
        actor_id=leader.id if leader else team.leader_id,
    )

    # Trigger Server-Side Automatic Guide Allocation System
    alloc_res = allocate_guide_for_team(team, domain_name)

    db.session.commit()

    return jsonify({
        'success': True,
        'message': alloc_res.get('message', f"Domain '{domain_name}' selected successfully!"),
        'team': team.to_dict(),
        'allocated': alloc_res.get('allocated', False),
        'guide': alloc_res.get('guide'),
        'matched_preference': alloc_res.get('matched_preference'),
        'reason': alloc_res.get('reason')
    }), 200

@student_bp.route('/documents/upload', methods=['POST'])
def upload_document():
    doc_type = request.form.get('doc_type', '').strip()
    team_id_str = request.form.get('team_id', '')
    student_id = request.form.get('student_id', '')
    user_email = (request.form.get('user_email') or request.form.get('email') or request.form.get('leaderEmail') or '').strip().lower()

    file = request.files.get('file')

    if not file or not doc_type:
        return jsonify({'success': False, 'message': 'File and Document Type are required.'}), 400

    # 1. Strict doc_type validation
    if doc_type not in ALLOWED_DOC_TYPES:
        return jsonify({
            'success': False,
            'message': f"Invalid document type '{doc_type}'. The ONLY allowed submissions are: Phase 1 Review 1 (Synopsis), Phase 1 Review 2 (Project Report, Project PPT), Phase 2 Review 1 (Project PPT), Phase 2 Review 2 (Final Project Report, Final Project PPT)."
        }), 400

    # 2. Security: Verify calling user is Team Leader using verify_team_leader_ownership
    user_identifier = user_email or student_id
    if not user_identifier:
        return jsonify({'success': False, 'message': 'Team Leader identification required for document uploads.'}), 400

    leader, team, err = verify_team_leader_ownership(user_identifier, team_id_param=team_id_str)
    if err:
        return err[0], err[1]

    if not team:
        return jsonify({'success': False, 'message': 'Project team record not found.'}), 404

    # 3. Stage Locking Validation
    phase_num, review_num = ALLOWED_DOC_TYPES[doc_type]
    review_map = get_team_review_statuses(team.id)
    target_review = review_map.get((phase_num, review_num))

    if not target_review or target_review.status == 'LOCKED':
        return jsonify({
            'success': False,
            'message': f"Phase {phase_num} Review {review_num} is LOCKED. You cannot upload documents for this review until the previous review stage is completed and approved by your Guide."
        }), 403

    # 4. Strict file extension, size, MIME & binary content validation
    from flask import current_app
    from services.document_service import validate_document_upload

    file_bytes = file.read()
    max_bytes = current_app.config.get('MAX_DOCUMENT_UPLOAD_BYTES', 20 * 1024 * 1024)
    is_valid, safe_filename, val_err = validate_document_upload(
        doc_type,
        file.filename,
        file_bytes,
        content_type=file.content_type or '',
        max_bytes=max_bytes,
    )
    if not is_valid:
        return jsonify({'success': False, 'message': val_err}), 400

    filename = safe_filename
    file.stream.seek(0)

    # 5. Strict Database-Backed Attempt Limit Check (Max 2 attempts per team + logical document slot)
    # Close any prior read snapshot so InnoDB locking reads see the latest committed rows,
    # then lock parent team row and matching document rows to serialize simultaneous requests.
    db.session.commit()
    team = Team.query.filter_by(id=team.id).with_for_update().first()
    review_map = get_team_review_statuses(team.id)
    target_review = review_map.get((phase_num, review_num))

    slot_aliases = DOC_SLOT_ALIASES.get(doc_type, (doc_type,))
    existing_attempts = DocumentSubmission.query.filter(
        DocumentSubmission.team_id == team.id,
        DocumentSubmission.doc_type.in_(slot_aliases),
    ).order_by(
        DocumentSubmission.attempt_number.desc(),
        DocumentSubmission.created_at.desc(),
        DocumentSubmission.id.desc(),
    ).with_for_update().all()

    used_attempts = _compute_slot_attempts_used(existing_attempts)
    if used_attempts >= MAX_UPLOAD_ATTEMPTS:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error_code': 'UPLOAD_LIMIT_REACHED',
            'attempts_used': used_attempts,
            'max_attempts': MAX_UPLOAD_ATTEMPTS,
            'message': 'You have used both upload attempts. Further uploads are not allowed.'
        }), 400

    attempt_num = used_attempts + 1

    # Save physical uploaded file cleanly per attempt so historical files are never overwritten
    upload_dir = os.path.join(current_app.root_path, 'uploads', team.team_id)
    os.makedirs(upload_dir, exist_ok=True)
    stored_filename = f"attempt{attempt_num}_{filename}"
    dest_path = os.path.join(upload_dir, stored_filename)
    file.save(dest_path)

    doc_sub = DocumentSubmission(
        team_id=team.id,
        doc_type=doc_type,
        review_number=review_num,
        attempt_number=attempt_num,
        file_name=filename,
        file_path=f"/uploads/{team.team_id}/{stored_filename}",
        status='SUBMITTED',
        submitted_by=team.leader_id
    )
    db.session.add(doc_sub)

    # Update target review status & current_attempt cleanly
    if target_review:
        target_review.current_attempt = attempt_num
        if target_review.status in ['OPEN', 'CHANGES_REQUESTED', 'REJECTED']:
            target_review.status = 'SUBMITTED'

    db.session.flush()
    log_activity(
        'DOCUMENT_SUBMITTED',
        f"Document submitted (Attempt {attempt_num} of {MAX_UPLOAD_ATTEMPTS}): {doc_type.replace('_', ' ')} ({filename}) for Phase {phase_num} Review {review_num}",
        user_id=leader.id if leader else team.leader_id,
        team_id=team.id,
        actor_id=leader.id if leader else team.leader_id,
        reference_key=f"doc:{doc_sub.id}",
    )

    db.session.commit()

    doc_payload = doc_sub.to_dict()
    doc_payload['attempts_used'] = attempt_num
    doc_payload['max_attempts'] = MAX_UPLOAD_ATTEMPTS
    doc_payload['limit_reached'] = attempt_num >= MAX_UPLOAD_ATTEMPTS

    return jsonify({
        'success': True,
        'message': f"Document '{filename}' (Attempt {attempt_num} of {MAX_UPLOAD_ATTEMPTS}) uploaded successfully for Phase {phase_num} Review {review_num}!",
        'document': doc_payload
    }), 201

@student_bp.route('/documents/<int:doc_id>/file', methods=['GET', 'HEAD'])
def get_student_document_file(doc_id):
    """
    GET/HEAD /api/student/documents/<int:doc_id>/file
    Serves an uploaded document binary to authorized team members, leader, assigned guide,
    or coordinator/admin with PDF structural validation, Content-Length, and Byte-Range support.
    """
    from flask import current_app
    from services.document_service import serve_document_submission

    uploads_dir = os.path.join(current_app.root_path, 'uploads')
    return serve_document_submission(doc_id, uploads_dir)

# ===================================================================
# DAILY DIARY API ENDPOINTS
# ===================================================================

# DAILY DIARY API ENDPOINTS
# ===================================================================

@student_bp.route('/diary', methods=['GET'])
def get_student_diary():
    email = request.args.get('email', '').strip().lower()
    user_id = request.args.get('user_id')

    user = None
    if email:
        user = User.query.filter((User.email == email) | (User.student_id == email.upper())).first()
    elif user_id:
        user = User.query.get(user_id)

    if not user:
        user = User.query.filter_by(role='STUDENT').first()

    if not user:
        return jsonify({'success': False, 'message': 'Student record not found.'}), 404

    # Get user's project team
    membership = TeamMember.query.filter_by(user_id=user.id).first()
    team = membership.team_obj if membership else None
    if not team:
        team = Team.query.filter_by(leader_id=user.id).first()

    if team:
        # Self-repair any unlinked legacy diary entries for team members
        member_ids = [m.user_id for m in team.members]
        if member_ids:
            unlinked = DailyDiary.query.filter(DailyDiary.student_id.in_(member_ids), (DailyDiary.team_id == None) | (DailyDiary.team_id == 0)).all()
            if unlinked:
                for un in unlinked:
                    un.team_id = team.id
                db.session.commit()

        entries = DailyDiary.query.filter_by(team_id=team.id).order_by(DailyDiary.date.desc(), DailyDiary.created_at.desc()).all()
    else:
        entries = DailyDiary.query.filter_by(student_id=user.id).order_by(DailyDiary.date.desc(), DailyDiary.created_at.desc()).all()

    return jsonify({
        'success': True,
        'team_id': team.team_id if team else None,
        'entries': [e.to_dict() for e in entries]
    }), 200

@student_bp.route('/diary', methods=['POST'])
def create_diary_entry():
    data = request.get_json() or {}
    email = (data.get('user_email') or data.get('email') or '').strip().lower()
    student_id_param = data.get('user_id') or data.get('student_id')
    
    user = None
    if email:
        user = User.query.filter((User.email == email) | (User.student_id == email.upper())).first()
    elif student_id_param:
        user = User.query.filter((User.id == student_id_param) | (User.student_id == str(student_id_param).upper())).first()

    if not user:
        return jsonify({'success': False, 'message': 'Authenticated student not found.'}), 404

    membership = TeamMember.query.filter_by(user_id=user.id).first()
    team = membership.team_obj if membership else None
    if not team:
        team = Team.query.filter_by(leader_id=user.id).first()

    if not team:
        return jsonify({'success': False, 'message': 'You must belong to a project team to post daily diary entries.'}), 400

    entry_date = (data.get('date') or datetime.now().strftime('%Y-%m-%d')).strip()
    work_category = (data.get('work_category') or 'Other').strip()
    work_description = (data.get('work_description') or '').strip()
    challenges = (data.get('challenges') or '').strip()
    tomorrow_plan = (data.get('tomorrow_plan') or '').strip()
    status = (data.get('status') or 'Completed').strip()

    if not entry_date:
        return jsonify({'success': False, 'message': 'Entry date is required.'}), 400
    if not work_description:
        return jsonify({'success': False, 'message': "Today's work description is required."}), 400

    try:
        hours_worked = float(data.get('hours_worked', 1.0))
    except (ValueError, TypeError):
        return jsonify({'success': False, 'message': 'Hours worked must be a valid number.'}), 400

    if hours_worked <= 0 or hours_worked > 24:
        return jsonify({'success': False, 'message': 'Hours worked must be between 0.5 and 24.'}), 400

    diary = DailyDiary(
        student_id=user.id,
        team_id=team.id,
        date=entry_date,
        work_category=work_category,
        work_description=work_description,
        hours_worked=hours_worked,
        challenges=challenges,
        tomorrow_plan=tomorrow_plan,
        status=status
    )
    db.session.add(diary)
    db.session.flush()
    log_activity(
        'DIARY_SUBMITTED',
        f"Daily diary logged by {user.full_name}: {work_category} ({entry_date})",
        user_id=user.id,
        team_id=team.id,
        actor_id=user.id,
        reference_key=f"diary:{diary.id}",
    )
    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Daily diary entry saved successfully!',
        'entry': diary.to_dict()
    }), 201

@student_bp.route('/diary/<int:entry_id>', methods=['PUT'])
def update_diary_entry(entry_id):
    data = request.get_json() or {}
    email = (data.get('user_email') or data.get('email') or '').strip().lower()
    user_id = data.get('user_id')

    user = None
    if email:
        user = User.query.filter((User.email == email) | (User.student_id == email.upper())).first()
    elif user_id:
        user = User.query.get(user_id)

    if not user:
        return jsonify({'success': False, 'message': 'Authenticated user not found.'}), 404

    diary = DailyDiary.query.get(entry_id)
    if not diary:
        return jsonify({'success': False, 'message': 'Diary entry not found.'}), 404

    if diary.student_id != user.id:
        return jsonify({'success': False, 'message': 'Security Error: You are not authorized to edit another student\'s diary entry.'}), 403

    if 'work_category' in data: diary.work_category = data['work_category']
    if 'work_description' in data: diary.work_description = data['work_description']
    if 'hours_worked' in data: diary.hours_worked = float(data['hours_worked'])
    if 'challenges' in data: diary.challenges = data['challenges']
    if 'tomorrow_plan' in data: diary.tomorrow_plan = data['tomorrow_plan']
    if 'status' in data: diary.status = data['status']
    if 'date' in data: diary.date = data['date']

    log_activity(
        'DIARY_UPDATED',
        f"Daily diary updated by {user.full_name}: {diary.work_category} ({diary.date})",
        user_id=user.id,
        team_id=diary.team_id,
        actor_id=user.id,
    )

    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Diary entry updated successfully!',
        'entry': diary.to_dict()
    }), 200

@student_bp.route('/diary/<int:entry_id>', methods=['DELETE'])
def delete_diary_entry(entry_id):
    email = (request.args.get('user_email') or request.args.get('email') or '').strip().lower()
    user_id = request.args.get('user_id')

    user = None
    if email:
        user = User.query.filter((User.email == email) | (User.student_id == email.upper())).first()
    elif user_id:
        user = User.query.get(user_id)

    if not user:
        return jsonify({'success': False, 'message': 'Authenticated user not found.'}), 404

    diary = DailyDiary.query.get(entry_id)
    if not diary:
        return jsonify({'success': False, 'message': 'Diary entry not found.'}), 404

    if diary.student_id != user.id:
        return jsonify({'success': False, 'message': 'Security Error: You are not authorized to delete another student\'s diary entry.'}), 403

    db.session.delete(diary)
    db.session.commit()

    return jsonify({'success': True, 'message': 'Diary entry deleted successfully.'}), 200

@student_bp.route('/team-diary', methods=['GET'])
def get_team_diary():
    team_id_param = request.args.get('team_id')
    user_email = request.args.get('email', '').strip().lower()
    user_id = request.args.get('user_id')

    user = None
    if user_email:
        user = User.query.filter((User.email == user_email) | (User.student_id == user_email.upper())).first()
    elif user_id:
        user = User.query.get(user_id)

    team = None
    if team_id_param:
        team = Team.query.filter((Team.team_id == team_id_param) | (Team.id == team_id_param)).first()

    if not team and user:
        membership = TeamMember.query.filter_by(user_id=user.id).first()
        if membership:
            team = membership.team_obj
        if not team:
            team = Team.query.filter_by(leader_id=user.id).first()

    if not team:
        return jsonify({'success': False, 'message': 'Project team not found.'}), 404

    if user:
        user_memberships = TeamMember.query.filter_by(user_id=user.id, team_id=team.id).first()
        is_leader = (team.leader_id == user.id)
        if not user_memberships and not is_leader and user.role not in ['ADMIN', 'GUIDE', 'COORDINATOR']:
            return jsonify({'success': False, 'message': 'Security Error: You are not authorized to view another team\'s diary entries.'}), 403

    entries = DailyDiary.query.filter_by(team_id=team.id).order_by(DailyDiary.date.desc(), DailyDiary.created_at.desc()).all()
    return jsonify({
        'success': True,
        'team_id': team.team_id,
        'entries': [e.to_dict() for e in entries]
    }), 200

def _resolve_authenticated_student_user():
    """Resolves strictly the logged-in Student/Team Leader user and blocks cross-user spoofing."""
    header_email = (request.headers.get('X-User-Email') or '').strip().lower()
    param_email = (request.args.get('email') or request.args.get('user_email') or '').strip().lower()
    req_user_id = (request.args.get('user_id') or request.args.get('student_id') or '').strip()

    email_to_lookup = header_email or param_email
    if not email_to_lookup:
        return None, None, (jsonify({'success': False, 'message': 'Authentication required.'}), 401)

    user = User.query.filter((User.email == email_to_lookup) | (User.student_id == email_to_lookup.upper())).first()
    if not user:
        return None, None, (jsonify({'success': False, 'message': 'Student record not found.'}), 404)

    if not (user.has_role('STUDENT') or user.has_role('TEAM_LEADER')):
        return None, None, (jsonify({'success': False, 'message': 'Access denied: Student role required.'}), 403)

    if param_email and header_email and param_email != header_email:
        return None, None, (jsonify({'success': False, 'message': 'Unauthorized: Cannot access another student record.'}), 403)

    if req_user_id and str(req_user_id).isdigit() and int(req_user_id) != user.id:
        return None, None, (jsonify({'success': False, 'message': 'Unauthorized: Cannot access another student marks.'}), 403)

    membership = TeamMember.query.filter_by(user_id=user.id).first()
    team = membership.team_obj if membership else Team.query.filter_by(leader_id=user.id).first()
    return user, team, None


@student_bp.route('/marks', methods=['GET'])
def get_student_own_marks():
    """
    GET /api/student/marks
    Returns only the logged-in student's own finalized MySQL review marks across all 4 stages.
    Never returns unfinalized/zero marks or another student's marks.
    """
    from models import StudentReviewMark
    from routes.guide_routes import get_stage_document_approval_state, get_stage_marks_completion_state

    user, team, err = _resolve_authenticated_student_user()
    if err:
        return err

    if not team:
        return jsonify({'success': True, 'team_id': None, 'marks': []}), 200

    review_map = get_team_review_statuses(team.id)
    guide_user = User.query.get(team.guide_id) if team.guide_id else None
    guide_name = guide_user.full_name if guide_user else None

    stages = [(1, 1), (1, 2), (2, 1), (2, 2)]
    results = []
    for p_k, r_k in stages:
        r_obj = review_map.get((p_k, r_k))
        if not r_obj:
            continue
        stage_docs_ok, _ = get_stage_document_approval_state(team.id, p_k, r_k)
        m_state = get_stage_marks_completion_state(
            team, p_k, r_k, review_obj=r_obj, stage_docs_approved=stage_docs_ok
        )
        mark = StudentReviewMark.query.filter_by(
            student_id=user.id,
            team_id=team.id,
            phase_number=p_k,
            review_number=r_k
        ).first()
        finalized = bool(m_state['marks_completed'] and mark and (mark.marks_obtained or 0) > 0)
        eval_dt = (r_obj.completed_at or (mark.updated_at if mark else None) or (mark.created_at if mark else None))
        results.append({
            'review_id': r_obj.id,
            'phase_number': p_k,
            'review_number': r_k,
            'status': r_obj.status,
            'document_approved': bool(stage_docs_ok),
            'marks_finalized': finalized,
            'marks_obtained': mark.marks_obtained if finalized else None,
            'max_marks': float(mark.max_marks or 100.0) if (finalized and mark) else 100.0,
            'criteria': m_state['criteria'],
            'criteria1': mark.criteria1 if finalized else None,
            'criteria2': mark.criteria2 if finalized else None,
            'criteria3': mark.criteria3 if finalized else None,
            'feedback': (mark.feedback if (finalized and mark and mark.feedback) else r_obj.guide_feedback),
            'guide_name': guide_name,
            'evaluation_date': eval_dt.strftime('%d %b %Y') if (finalized and eval_dt) else None,
            'result_status': 'Evaluated' if finalized else ('Approved' if stage_docs_ok else r_obj.status),
        })

    return jsonify({
        'success': True,
        'student_id': user.id,
        'team_id': team.team_id,
        'marks': results
    }), 200


@student_bp.route('/marks-card-pdf', methods=['GET'])
def download_student_marks_card():
    """
    GET /api/student/marks-card-pdf?phase=1&review=1&review_id=...
    Generates and downloads the logged-in student's own individual CIE marks card PDF ONLY after
    the Faculty Guide has saved and finalized marks for that review stage.
    """
    from services.pdf_template import build_review1_pdf
    from routes.guide_routes import get_stage_document_approval_state, get_stage_marks_completion_state
    from models import StudentReviewMark
    from flask import send_file

    user, team, err = _resolve_authenticated_student_user()
    if err:
        return err

    if not team:
        return jsonify({'success': False, 'message': 'No project team found for your account.'}), 404

    req_review_id = request.args.get('review_id')
    if req_review_id and str(req_review_id).isdigit():
        r_obj = ReviewStatus.query.get(int(req_review_id))
        if not r_obj or r_obj.team_id != team.id:
            return jsonify({'success': False, 'message': 'Unauthorized: Review record does not belong to your team.'}), 403
        phase = r_obj.phase_number or 1
        review = r_obj.review_number or 1
    else:
        try:
            phase = int(request.args.get('phase', 1))
            review = int(request.args.get('review', 1))
        except (ValueError, TypeError):
            return jsonify({'success': False, 'message': 'Invalid phase or review number.'}), 400
        r_map = get_team_review_statuses(team.id)
        r_obj = r_map.get((phase, review))

    if not r_obj:
        return jsonify({'success': False, 'message': 'Review stage not found.'}), 404

    stage_docs_ok, _ = get_stage_document_approval_state(team.id, phase, review)
    marks_state = get_stage_marks_completion_state(
        team, phase, review, review_obj=r_obj, stage_docs_approved=stage_docs_ok
    )
    mark = StudentReviewMark.query.filter_by(
        student_id=user.id,
        team_id=team.id,
        phase_number=phase,
        review_number=review
    ).first()

    if not marks_state['marks_completed'] or not mark or float(mark.marks_obtained or 0) <= 0:
        return jsonify({
            'success': False,
            'message': 'Marks Card PDF is locked until your Faculty Guide saves and finalizes evaluation marks.'
        }), 403

    guide_user = User.query.get(team.guide_id) if team.guide_id else None
    user.project_title = team.title or 'Final Year Major Project'
    user.group_no = team.team_id
    user.seat_no = user.usn or user.student_id or ''
    user.guide_name = guide_user.full_name if guide_user else 'Assigned Faculty Guide'

    eval_dt = r_obj.completed_at or mark.updated_at or mark.created_at
    mark.review_feedback = (mark.feedback or r_obj.guide_feedback or '').strip()
    mark.evaluation_date = eval_dt.strftime('%d %b %Y') if eval_dt else None
    mark.result_status = 'Evaluated'

    pdf_buffer = build_review1_pdf(user, mark, phase=phase, review=review)
    clean_usn = (user.usn or user.student_id or f"student_{user.id}").replace('/', '_')
    response = send_file(
        pdf_buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f"CIE_Marks_Card_Phase{phase}_Review{review}_{clean_usn}.pdf"
    )
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate'
    return response

