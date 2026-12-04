from flask import Blueprint, request, jsonify
from database.db import db
from models import User, Team, TeamMember, DocumentSubmission, ReviewStatus, Notification, DailyDiary, GuideSpecialization, StudentReviewMark, GuideAllocation

guide_bp = Blueprint('guide', __name__, url_prefix='/api')

STAGE_REQUIRED_DOCS = {
    (1, 1): [['Synopsis']],
    (1, 2): [['Phase1_Report', 'Review1_Report', 'Project_Report'], ['Phase1_PPT', 'Review1_PPT', 'Project_PPT']],
    (2, 1): [['Phase2_Review1_PPT', 'Phase2_PPT']],
    (2, 2): [['Final_Project_Report', 'Phase2_Final_Report', 'Final_Report'], ['Final_Project_PPT', 'Phase2_Final_PPT', 'Final_PPT']]
}

STAGE_MAX_MARKS = {
    (1, 1): 100.0,
    (1, 2): 100.0,
    (2, 1): 100.0,
    (2, 2): 100.0
}


def get_stage_document_approval_state(team_id, phase_number, review_number):
    """
    Inspects actual MySQL DocumentSubmission records for (team_id, phase_number, review_number).
    For each required document slot in STAGE_REQUIRED_DOCS, finds the latest attempt and checks
    whether it is APPROVED/COMPLETED.
    Returns (all_required_approved: bool, latest_docs: list[DocumentSubmission]).
    """
    required_groups = STAGE_REQUIRED_DOCS.get((phase_number, review_number), [])
    all_team_docs = DocumentSubmission.query.filter_by(team_id=team_id).order_by(
        DocumentSubmission.attempt_number.desc(),
        DocumentSubmission.created_at.desc(),
        DocumentSubmission.id.desc(),
    ).all()

    latest_docs = []
    if not required_groups:
        return True, latest_docs

    all_approved = True
    for group in required_groups:
        latest_for_slot = next((d for d in all_team_docs if d.doc_type in group), None)
        if not latest_for_slot:
            all_approved = False
        else:
            latest_docs.append(latest_for_slot)
            if latest_for_slot.status not in ('APPROVED', 'COMPLETED'):
                all_approved = False

    return all_approved, latest_docs


def get_stage_marks_completion_state(team, phase_number, review_number, review_obj=None, stage_docs_approved=None):
    """
    Determines whether marks allocation is strictly completed in MySQL for a team and review stage.
    Document approval alone, zero marks, or partial student marks NEVER count as completed.
    """
    try:
        from constants.review_config import get_review_config
    except ImportError:
        from review_config import get_review_config

    max_marks = STAGE_MAX_MARKS.get((phase_number, review_number), 100.0)
    rev_cfg = get_review_config(phase_number, review_number)
    criteria_list = rev_cfg.get('criteria', []) if rev_cfg else [
        {'name': 'Project Report / Document Quality', 'db_field': 'criteria1', 'max_marks': 50, 'is_common': True},
        {'name': 'Project Presentation', 'db_field': 'criteria2', 'max_marks': 25, 'is_common': False},
        {'name': 'Question and Answer (Viva)', 'db_field': 'criteria3', 'max_marks': 25, 'is_common': False},
    ]

    if stage_docs_approved is None:
        stage_docs_approved, _ = get_stage_document_approval_state(team.id, phase_number, review_number)

    if review_obj is None:
        review_obj = ReviewStatus.query.filter_by(
            team_id=team.id,
            phase_number=phase_number,
            review_number=review_number
        ).first()

    expected_member_ids = []
    for tm in (team.members or []):
        if tm.user_id and tm.user_id not in expected_member_ids:
            expected_member_ids.append(tm.user_id)
    if team.leader_id and team.leader_id not in expected_member_ids:
        expected_member_ids.insert(0, team.leader_id)

    rev_status = review_obj.status if review_obj else None
    rev_completed_flag = rev_status in ('COMPLETED', 'APPROVED')

    mark_rows = StudentReviewMark.query.filter_by(
        team_id=team.id,
        phase_number=phase_number,
        review_number=review_number
    ).all()
    marks_by_uid = {row.student_id: row for row in mark_rows}

    all_members_have_nonzero_marks = bool(expected_member_ids) and all(
        uid in marks_by_uid
        and marks_by_uid[uid].marks_obtained is not None
        and float(marks_by_uid[uid].marks_obtained) > 0
        for uid in expected_member_ids
    )

    if not (stage_docs_approved and rev_completed_flag and all_members_have_nonzero_marks):
        return {
            'marks_completed': False,
            'awarded_marks': None,
            'max_marks': max_marks,
            'criteria': criteria_list,
            'student_marks': []
        }

    student_marks = []
    totals = []
    for uid in expected_member_ids:
        st_user = User.query.get(uid)
        m_rec = marks_by_uid[uid]
        is_leader = (uid == team.leader_id) or (st_user and st_user.role == 'TEAM_LEADER')
        total_val = round(float(m_rec.marks_obtained), 2)
        totals.append(total_val)
        student_marks.append({
            'student_id': uid,
            'full_name': st_user.full_name if st_user else f"Student #{uid}",
            'usn': (st_user.usn or st_user.student_id or 'USN Not Set') if st_user else 'USN Not Set',
            'role': 'TEAM LEADER' if is_leader else 'TEAM MEMBER',
            'is_leader': bool(is_leader),
            'marks_obtained': total_val,
            'max_marks': float(m_rec.max_marks or max_marks),
            'criteria1': round(float(m_rec.criteria1 or 0.0), 2),
            'criteria2': round(float(m_rec.criteria2 or 0.0), 2),
            'criteria3': round(float(m_rec.criteria3 or 0.0), 2),
            'criteria4': round(float(m_rec.criteria4 or 0.0), 2),
            'feedback': (m_rec.feedback or '').strip(),
            'updated_at': m_rec.updated_at.strftime('%d %b %Y') if m_rec.updated_at else None
        })

    student_marks.sort(key=lambda m: 0 if m['is_leader'] else 1)
    avg_awarded = round(sum(totals) / len(totals), 2) if totals else None
    if not avg_awarded or avg_awarded <= 0:
        return {
            'marks_completed': False,
            'awarded_marks': None,
            'max_marks': max_marks,
            'criteria': criteria_list,
            'student_marks': []
        }

    return {
        'marks_completed': True,
        'awarded_marks': avg_awarded,
        'max_marks': max_marks,
        'criteria': criteria_list,
        'student_marks': student_marks
    }

def get_current_user_from_req():
    email = request.args.get('email')
    if not email and request.is_json:
        data = request.get_json(silent=True) or {}
        email = data.get('email')
    if not email:
        email = request.headers.get('X-User-Email')
    if not email:
        return None
    return User.query.filter_by(email=email.strip().lower()).first()

@guide_bp.route('/guide/dashboard', methods=['GET'])
def get_guide_dashboard():
    """
    GET /api/guide/dashboard
    Returns real authenticated Guide profile, saved 3-level specialization preferences,
    assigned teams, document submissions, reviews, health counts, and notifications from MySQL.
    """
    user = get_current_user_from_req()
    if not user:
        return jsonify({'success': False, 'message': 'Authentication required. Please log in.'}), 401

    if not user.is_guide:
        return jsonify({'success': False, 'message': 'Access denied: Guide role required.'}), 403

    # 1. Specialization preferences from MySQL
    prefs = user.get_specialization_preferences()
    pref_1 = prefs[0] if len(prefs) > 0 else (user.specialization or None)
    pref_2 = prefs[1] if len(prefs) > 1 else None
    pref_3 = prefs[2] if len(prefs) > 2 else None

    # 2. Assigned Teams
    assigned_teams = Team.query.filter_by(guide_id=user.id).order_by(Team.created_at.desc()).all()
    assigned_team_ids = [t.id for t in assigned_teams]

    # 3. Documents to Review (SUBMITTED or UNDER_REVIEW)
    documents_query = DocumentSubmission.query.filter(
        DocumentSubmission.team_id.in_(assigned_team_ids)
    ).order_by(DocumentSubmission.created_at.desc()).all() if assigned_team_ids else []

    docs_to_review_count = len([d for d in documents_query if d.status in ['SUBMITTED', 'UNDER_REVIEW']])

    # 4. Reviews & Evaluations
    reviews_query = ReviewStatus.query.filter(
        ReviewStatus.team_id.in_(assigned_team_ids)
    ).order_by(ReviewStatus.created_at.desc()).all() if assigned_team_ids else []

    pending_reviews_count = len([r for r in reviews_query if r.status in ['SUBMITTED', 'UNDER_REVIEW', 'CHANGES_REQUESTED']])
    upcoming_evaluations_count = len([r for r in reviews_query if r.status == 'OPEN'])
    completed_evaluations_count = len([r for r in reviews_query if r.status == 'COMPLETED'])

    # 5. Project Health Breakdown & Assigned Teams Data (100% Real MySQL Records)
    from routes.student_routes import get_team_review_statuses, ALLOWED_DOC_TYPES

    health = {
        'ontrack': 0,
        'attention': 0,
        'atrisk': 0,
        'completed': 0
    }

    STAGES_ORDER = [(1, 1), (1, 2), (2, 1), (2, 2)]

    # 6. Real Notifications & Unread/History Buckets + Centralized Calendar Events from MySQL
    from routes.notification_routes import fetch_user_notification_buckets
    from routes.coordinator_routes import _build_unified_calendar_events
    notif_buckets = fetch_user_notification_buckets(user.id)
    unread_notif_count = notif_buckets['unread_count']
    calendar_events = _build_unified_calendar_events()

    # Structure response teams, documents, and evaluations dicts
    teams_data = []
    team_review_maps = {}
    team_stage_marks_cache = {}
    for t in assigned_teams:
        leader_user = User.query.get(t.leader_id) if t.leader_id else None
        members_count = len(t.members) if t.members else 0

        r_map = get_team_review_statuses(t.id)
        team_review_maps[t.id] = r_map

        team_stage_marks_cache[t.id] = {}
        for p_k, r_k in STAGES_ORDER:
            s_docs_ok, _ = get_stage_document_approval_state(t.id, p_k, r_k)
            m_state = get_stage_marks_completion_state(
                t, p_k, r_k, review_obj=r_map.get((p_k, r_k)), stage_docs_approved=s_docs_ok
            )
            team_stage_marks_cache[t.id][(p_k, r_k)] = (s_docs_ok, m_state)

        completed_stages_count = sum(
            1 for k in STAGES_ORDER
            if team_stage_marks_cache[t.id][k][1]['marks_completed']
        )

        active_stage_key = next(
            (k for k in STAGES_ORDER if not team_stage_marks_cache[t.id][k][1]['marks_completed']),
            None
        )
        active_rev = r_map.get(active_stage_key) if active_stage_key else None

        if completed_stages_count == 4:
            computed_stage = 'Completed'
            computed_progress = 100
            computed_status = 'Completed'
            health['completed'] += 1
        else:
            p_cur, r_cur = active_stage_key
            computed_stage = f"Phase {p_cur} – Review {r_cur}"
            has_active_sub = bool(active_rev and active_rev.status in ('SUBMITTED', 'UNDER_REVIEW', 'DOCUMENT_APPROVED'))
            computed_progress = min(100, completed_stages_count * 25 + (10 if has_active_sub else 0))

            has_changes = any(
                d.status in ('CHANGES_REQUESTED', 'REJECTED') for d in (t.documents or [])
            ) or any(
                r_map.get(k) and r_map[k].status in ('CHANGES_REQUESTED', 'REJECTED') for k in STAGES_ORDER
            )

            if t.status == 'Inactive':
                computed_status = 'At Risk'
                health['atrisk'] += 1
            elif has_changes:
                computed_status = 'Needs Attention'
                health['attention'] += 1
            else:
                computed_status = 'On Track'
                health['ontrack'] += 1

        alloc_obj = GuideAllocation.query.filter_by(team_id=t.id).order_by(
            GuideAllocation.allocated_at.desc(), GuideAllocation.id.desc()
        ).first()
        if alloc_obj and alloc_obj.status == 'ALLOCATED':
            assignment_status = 'Assigned'
            if alloc_obj.matched_preference:
                pref_labels = {1: '1st Preference', 2: '2nd Preference', 3: '3rd Preference'}
                pref_txt = pref_labels.get(alloc_obj.matched_preference, str(alloc_obj.matched_preference))
                assignment_status = f"Assigned ({pref_txt})"
        elif t.guide_id:
            assignment_status = 'Assigned'
        else:
            assignment_status = 'Pending'

        ordered_team_docs = sorted(
            t.documents or [],
            key=lambda d: ((d.attempt_number or 0), d.created_at.timestamp() if d.created_at else 0, d.id or 0),
            reverse=True,
        )
        enriched_docs = []
        for d in ordered_team_docs:
            d_dict = d.to_dict()
            submitter = User.query.get(d.submitted_by) if d.submitted_by else leader_user
            d_dict['submitted_by_name'] = submitter.full_name if submitter else (leader_user.full_name if leader_user else 'Team Leader')
            d_dict['submitted_by_usn'] = (submitter.usn or submitter.student_id) if submitter else None
            d_dict['team_code'] = t.team_id
            d_dict['team_title'] = t.title or 'Untitled Project Team'
            d_dict['submitted_date'] = d.created_at.strftime('%d %b %Y') if d.created_at else 'Recent'
            d_dict['file_url'] = f"/api/guide/documents/{d.id}/file"
            enriched_docs.append(d_dict)

        teams_data.append({
            'id': str(t.id),
            'team_id': t.team_id,
            'title': t.title or 'Untitled Project Team',
            'domain': t.domain or 'Unspecified Domain',
            'leader': leader_user.full_name if leader_user else 'Team Leader',
            'membersCount': members_count,
            'stage': computed_stage,
            'progress': computed_progress,
            'assignment_status': assignment_status,
            'status': computed_status,
            'members': [m.to_dict() for m in t.members],
            'documents': enriched_docs
        })

    docs_data = []
    for d in documents_query:
        if d.status in ['SUBMITTED', 'UNDER_REVIEW']:
            team_obj = next((t for t in assigned_teams if t.id == d.team_id), None)
            docs_data.append({
                'id': d.id,
                'teamId': team_obj.team_id if team_obj else f"TEAM-{d.team_id}",
                'teamTitle': team_obj.title if team_obj else 'Project Team',
                'docTitle': d.doc_type,
                'submittedDate': d.created_at.strftime('%d %b %Y') if d.created_at else 'Recent',
                'status': d.status,
                'fileName': d.file_name,
                'filePath': d.file_path,
                'review_number': d.review_number,
                'feedback': d.feedback
            })

    STAGE_SPECS = [
        {
            'phase_number': 1,
            'review_number': 1,
            'phase_title': 'PHASE 1',
            'review_label': 'Review 1 – Synopsis',
            'doc_requirements_label': 'Synopsis',
            'required_docs': ['Synopsis'],
            'matches': ['synopsis']
        },
        {
            'phase_number': 1,
            'review_number': 2,
            'phase_title': 'PHASE 1',
            'review_label': 'Review 2 – Project Report + Project PPT',
            'doc_requirements_label': 'Project Report + Project PPT',
            'required_docs': ['Project Report', 'Project PPT'],
            'matches': ['phase1_report', 'review1_report', 'project_report', 'phase1_ppt', 'review1_ppt', 'project_ppt']
        },
        {
            'phase_number': 2,
            'review_number': 1,
            'phase_title': 'PHASE 2',
            'review_label': 'Review 1 – Project PPT',
            'doc_requirements_label': 'Project PPT',
            'required_docs': ['Project PPT'],
            'matches': ['phase2_review1_ppt', 'phase2_ppt', 'project_ppt']
        },
        {
            'phase_number': 2,
            'review_number': 2,
            'phase_title': 'PHASE 2',
            'review_label': 'Review 2 – Final Project Report + Final Project PPT',
            'doc_requirements_label': 'Final Project Report + Final Project PPT',
            'required_docs': ['Final Project Report', 'Final Project PPT'],
            'matches': ['final_project_report', 'phase2_final_report', 'final_report', 'final_project_ppt', 'phase2_final_ppt', 'final_ppt']
        }
    ]

    evals_data = []
    for t in assigned_teams:
        r_map = team_review_maps.get(t.id) or get_team_review_statuses(t.id)
        team_all_docs = DocumentSubmission.query.filter_by(team_id=t.id).order_by(
            DocumentSubmission.attempt_number.desc(),
            DocumentSubmission.created_at.desc(),
            DocumentSubmission.id.desc()
        ).all()

        t_stage_cache = team_stage_marks_cache.get(t.id, {})
        project_completed = all(
            t_stage_cache.get(k, (False, {'marks_completed': False}))[1]['marks_completed']
            for k in STAGES_ORDER
        )

        for spec in STAGE_SPECS:
            p = spec['phase_number']
            num = spec['review_number']
            r_obj = r_map.get((p, num))
            if not r_obj:
                continue

            # Find matching submitted documents for this exact stage
            submitted_stage_docs = []
            for d in team_all_docs:
                doc_p, doc_r = ALLOWED_DOC_TYPES.get(d.doc_type, (None, None))
                if (doc_p == p and doc_r == num) or (doc_p is None and d.review_number == num and any(m in d.doc_type.lower() for m in spec['matches'])):
                    submitted_stage_docs.append({
                        'id': d.id,
                        'doc_id': d.id,
                        'doc_type': d.doc_type,
                        'file_name': d.file_name,
                        'file_path': d.file_path,
                        'status': d.status,
                        'submitted_date': d.created_at.strftime('%d %b %Y') if d.created_at else 'Recent',
                        'feedback': d.feedback
                    })

            # Check latest submission status per required document slot (so re-upload Attempt 2 overrides Attempt 1 rejection)
            latest_by_slot = {}
            for sd in submitted_stage_docs:
                slot_aliases = tuple(
                    next(
                        (grp for grp in STAGE_REQUIRED_DOCS.get((p, num), []) if sd['doc_type'] in grp),
                        [sd['doc_type']]
                    )
                )
                if slot_aliases not in latest_by_slot:
                    latest_by_slot[slot_aliases] = sd

            latest_docs = list(latest_by_slot.values())
            req_groups_count = len(STAGE_REQUIRED_DOCS.get((p, num), []))
            has_submitted_docs = len(latest_docs) > 0
            has_pending_docs = any(d['status'] in ['SUBMITTED', 'UNDER_REVIEW'] for d in latest_docs)
            has_rejected_docs = any(d['status'] in ['REJECTED', 'CHANGES_REQUESTED'] for d in latest_docs)
            all_approved_docs = (
                len(latest_docs) >= max(1, req_groups_count)
                and all(d['status'] in ['APPROVED', 'COMPLETED'] for d in latest_docs)
            )

            marks_state = t_stage_cache.get((p, num), (all_approved_docs, None))[1] or get_stage_marks_completion_state(
                t, p, num, review_obj=r_obj, stage_docs_approved=all_approved_docs
            )
            marks_completed = bool(marks_state['marks_completed'])

            # Determine precise, database-driven display status & document/evaluation status labels
            if r_obj.status == 'LOCKED':
                display_status = 'LOCKED'
                document_status = 'LOCKED'
                evaluation_status = 'LOCKED'
            elif marks_completed:
                display_status = 'EVALUATION COMPLETED'
                document_status = 'APPROVED'
                evaluation_status = 'COMPLETED'
            elif all_approved_docs and r_obj.status in ['DOCUMENT_APPROVED', 'APPROVED', 'COMPLETED', 'OPEN', 'SUBMITTED', 'UNDER_REVIEW']:
                display_status = 'MARKS ALLOCATION PENDING'
                document_status = 'APPROVED'
                evaluation_status = 'Marks Allocation Pending'
            elif r_obj.status in ['CHANGES_REQUESTED', 'REJECTED'] and not has_pending_docs:
                display_status = 'REJECTED'
                document_status = 'REJECTED'
                evaluation_status = 'REJECTED'
            elif has_pending_docs or r_obj.status in ['SUBMITTED', 'UNDER_REVIEW', 'PENDING_APPROVAL']:
                display_status = 'PENDING APPROVAL'
                document_status = 'SUBMITTED' if has_pending_docs else 'PENDING REVIEW'
                evaluation_status = 'Document Review Pending'
            elif has_submitted_docs and not all_approved_docs and not has_rejected_docs:
                display_status = 'PENDING APPROVAL'
                document_status = 'SUBMITTED'
                evaluation_status = 'Document Review Pending'
            else:
                # Review is unlocked and ready for student document submission
                display_status = 'OPEN'
                document_status = 'PENDING SUBMISSION'
                evaluation_status = 'OPEN'

            is_open = (display_status in ['OPEN', 'PENDING APPROVAL', 'MARKS ALLOCATION PENDING', 'SUBMITTED', 'REJECTED'])
            is_locked = (display_status == 'LOCKED')
            can_eval = (display_status in ['PENDING APPROVAL', 'MARKS ALLOCATION PENDING', 'SUBMITTED', 'REJECTED', 'EVALUATION COMPLETED'])

            first_doc = latest_docs[0] if latest_docs else (submitted_stage_docs[0] if submitted_stage_docs else None)

            evals_data.append({
                'id': r_obj.id,
                'review_id': r_obj.id,
                'team_id': t.id,
                'teamId': t.team_id,
                'teamTitle': t.title or 'Untitled Project Team',
                'phase_number': p,
                'review_number': num,
                'stage_key': f"P{p}R{num}",
                'phase_title': spec['phase_title'],
                'review_title': spec['review_label'],
                'title': f"Phase {p} – {spec['review_label']}",
                'doc_requirements_label': spec['doc_requirements_label'],
                'doc_requirements': spec['required_docs'],
                'submitted_documents': latest_docs if latest_docs else submitted_stage_docs,
                'documents_count': len(latest_docs),
                'document_approved': all_approved_docs,
                'document_status': document_status,
                'evaluation_status': evaluation_status,
                'marks_completed': marks_completed,
                'doc_id': first_doc['id'] if first_doc else None,
                'fileName': first_doc['file_name'] if first_doc else None,
                'filePath': first_doc['file_path'] if first_doc else None,
                'submittedDate': first_doc['submitted_date'] if first_doc else None,
                'status': r_obj.status,
                'display_status': display_status,
                'is_open': is_open,
                'is_locked': is_locked,
                'can_evaluate': can_eval,
                'marks': marks_state['awarded_marks'] if marks_completed else None,
                'maxMarks': marks_state['max_marks'],
                'criteria': marks_state['criteria'],
                'student_marks': marks_state['student_marks'] if marks_completed else [],
                'feedback': r_obj.guide_feedback,
                'completed_at': r_obj.completed_at.strftime('%d %b %Y') if (marks_completed and r_obj.completed_at) else None,
                'date': r_obj.created_at.strftime('%d %b %Y') if r_obj.created_at else 'Scheduled',
                'is_project_completed': project_completed
            })

    pending_reviews_count = len([
        e for e in evals_data
        if e['display_status'] in ['PENDING APPROVAL', 'MARKS ALLOCATION PENDING', 'REJECTED']
    ])
    upcoming_evaluations_count = len([e for e in evals_data if e['is_open']])
    completed_evaluations_count = len([e for e in evals_data if e['marks_completed']])

    return jsonify({
        'success': True,
        'user': {
            'id': user.id,
            'full_name': user.full_name,
            'email': user.email,
            'phone': user.phone,
            'profile_photo': user.profile_photo,
            'role': user.role,
            'roles': user.get_roles(),
            'status': user.status or 'Active',
            'designation': user.designation or 'Assistant Professor',
            'department': user.department or 'Computer Science & Engineering',
            'guide_id': user.student_id or f"PRMES-GDE-{user.id:03d}",
            'specialization': user.specialization or (pref_1 if pref_1 else 'Computer Science & Engineering'),
            'preference_1': pref_1,
            'preference_2': pref_2,
            'preference_3': pref_3,
            'specialization_preferences': prefs
        },
        'specializations': {
            'preference_1': pref_1,
            'preference_2': pref_2,
            'preference_3': pref_3
        },
        'stats': {
            'assigned_teams': len(assigned_teams),
            'max_team_capacity': user.max_team_capacity or 6,
            'pending_reviews': pending_reviews_count,
            'documents_to_review': docs_to_review_count,
            'upcoming_evaluations': upcoming_evaluations_count,
            'completed_evaluations': completed_evaluations_count
        },
        'project_health': health,
        'teams': teams_data,
        'documents': docs_data,
        'evaluations': evals_data,
        'notifications': notif_buckets['notifications'],
        'unread_notifications': notif_buckets['unread_notifications'],
        'notification_history': notif_buckets['notification_history'],
        'unread_notification_count': unread_notif_count,
        'calendarEvents': calendar_events,
    }), 200

@guide_bp.route('/guide/review-marks', methods=['GET'])
def get_review_student_marks():
    """
    GET /api/guide/review-marks?team_id=...&phase_number=...&review_number=...&doc_id=...&review_id=...
    Retrieves real MySQL team members and any previously saved individual student marks for a review stage.
    """
    from routes.student_routes import ALLOWED_DOC_TYPES
    try:
        from constants.review_config import get_review_config
    except ImportError:
        from review_config import get_review_config

    user = get_current_user_from_req()

    team_id_raw = request.args.get('team_id') or request.args.get('teamId')
    doc_id_raw = request.args.get('doc_id') or request.args.get('docId')
    review_id_raw = request.args.get('review_id') or request.args.get('eval_id')
    p_num = int(request.args.get('phase_number') or 1)
    r_num = int(request.args.get('review_number') or 1)

    team = None
    if doc_id_raw and str(doc_id_raw).isdigit():
        doc_sub = DocumentSubmission.query.get(int(doc_id_raw))
        if doc_sub:
            team = Team.query.get(doc_sub.team_id)
            p_num, r_num = ALLOWED_DOC_TYPES.get(doc_sub.doc_type, (1, doc_sub.review_number))

    if not team and review_id_raw and str(review_id_raw).isdigit():
        rev = ReviewStatus.query.get(int(review_id_raw))
        if rev:
            team = Team.query.get(rev.team_id)
            p_num = getattr(rev, 'phase_number', 1) or 1
            r_num = rev.review_number

    if not team and team_id_raw:
        if str(team_id_raw).isdigit():
            team = Team.query.get(int(team_id_raw))
        else:
            team = Team.query.filter_by(team_id=str(team_id_raw)).first()

    if not team:
        return jsonify({'success': False, 'message': 'Project team record not found.'}), 404

    if user and user.has_role('GUIDE') and not (user.has_role('ADMIN') or user.has_role('COORDINATOR')):
        if team.guide_id != user.id:
            return jsonify({'success': False, 'message': 'Unauthorized: You are not the assigned guide for this team.'}), 403

    # Direct access check: if review stage is LOCKED, return 403 Forbidden
    from routes.student_routes import get_team_review_statuses
    r_map = get_team_review_statuses(team.id)
    target_review = r_map.get((p_num, r_num))
    if target_review and target_review.status == 'LOCKED':
        return jsonify({
            'success': False,
            'message': f"Phase {p_num} Review {r_num} is LOCKED. Direct access to evaluate a locked review is forbidden."
        }), 403

    max_marks = STAGE_MAX_MARKS.get((p_num, r_num), 100.0)
    rev_cfg = get_review_config(p_num, r_num)
    criteria_list = rev_cfg.get('criteria', []) if rev_cfg else []

    # Retrieve real MySQL team members for this exact team
    member_user_ids = []
    if team.members:
        for tm in team.members:
            if tm.user_id and tm.user_id not in member_user_ids:
                member_user_ids.append(tm.user_id)

    if team.leader_id and team.leader_id not in member_user_ids:
        member_user_ids.insert(0, team.leader_id)

    members_data = []
    for u_id in member_user_ids:
        st_user = User.query.get(u_id)
        if not st_user:
            continue

        is_leader = (st_user.id == team.leader_id) or (st_user.role == 'TEAM_LEADER')
        role_label = 'TEAM LEADER' if is_leader else 'TEAM MEMBER'

        # Fetch previously saved individual mark for this student, team, phase, review
        mark_rec = StudentReviewMark.query.filter_by(
            student_id=st_user.id,
            team_id=team.id,
            phase_number=p_num,
            review_number=r_num
        ).first()

        saved_mark = mark_rec.marks_obtained if (mark_rec and mark_rec.marks_obtained and float(mark_rec.marks_obtained) > 0) else None
        saved_max = mark_rec.max_marks if (mark_rec and mark_rec.max_marks) else max_marks
        has_nonzero_rec = saved_mark is not None

        members_data.append({
            'student_id': st_user.id,
            'full_name': st_user.full_name or 'Student',
            'usn': st_user.usn or st_user.student_id or 'USN Not Set',
            'email': st_user.email or '',
            'role': role_label,
            'is_leader': is_leader,
            'marks_obtained': saved_mark,
            'max_marks': max_marks,
            'saved_max_marks': saved_max,
            'criteria1': mark_rec.criteria1 if has_nonzero_rec else None,
            'criteria2': mark_rec.criteria2 if has_nonzero_rec else None,
            'criteria3': mark_rec.criteria3 if has_nonzero_rec else None,
            'criteria4': mark_rec.criteria4 if has_nonzero_rec else None,
            'feedback': mark_rec.feedback if mark_rec else ''
        })

    # Sort leader first, then members
    members_data.sort(key=lambda m: 0 if m['is_leader'] else 1)

    stage_docs_approved, _ = get_stage_document_approval_state(team.id, p_num, r_num)
    target_doc_approved = True
    target_doc_status = None
    if doc_id_raw and str(doc_id_raw).isdigit():
        doc_check = DocumentSubmission.query.get(int(doc_id_raw))
        if doc_check:
            target_doc_status = doc_check.status
            target_doc_approved = doc_check.status in ('APPROVED', 'COMPLETED')

    review_status_val = target_review.status if target_review else 'OPEN'
    marks_allowed = bool(
        stage_docs_approved
        and target_doc_approved
        and review_status_val not in ('LOCKED', 'CHANGES_REQUESTED', 'REJECTED')
    )
    marks_state = get_stage_marks_completion_state(
        team, p_num, r_num, review_obj=target_review, stage_docs_approved=stage_docs_approved
    )

    return jsonify({
        'success': True,
        'team_id': team.team_id,
        'team_num_id': team.id,
        'phase_number': p_num,
        'review_number': r_num,
        'review_status': review_status_val,
        'doc_status': target_doc_status,
        'document_approved': bool(stage_docs_approved and target_doc_approved),
        'stage_docs_approved': stage_docs_approved,
        'marks_allowed': marks_allowed,
        'evaluation_completed': marks_state['marks_completed'],
        'feedback': (target_review.guide_feedback if target_review else '') or '',
        'max_marks': max_marks,
        'criteria': criteria_list,
        'members': members_data if marks_allowed else []
    }), 200

def process_student_marks(team_id, p_num, r_num, student_marks_input, review_status_id=None, feedback=None, evaluator_id=None, common_doc_marks=None):
    from services.evaluation_utils import reverse_engineer_components
    try:
        from constants.review_config import get_review_config
    except ImportError:
        from review_config import get_review_config

    max_marks_cfg = STAGE_MAX_MARKS.get((p_num, r_num), 100.0)
    if not student_marks_input or not isinstance(student_marks_input, list):
        return None, None

    cfg = get_review_config(p_num, r_num)
    criteria_cfg = cfg['criteria'] if cfg else [
        {'name': 'Project Report / Document Quality', 'max_marks': 50},
        {'name': 'Project Presentation', 'max_marks': 25},
        {'name': 'Question and Answer (Viva)', 'max_marks': 25},
    ]
    max_c = [c['max_marks'] for c in criteria_cfg]
    crit_names = [c['name'] for c in criteria_cfg]

    # Collect valid student IDs belonging to this team
    team_obj = Team.query.get(team_id)
    valid_student_ids = set()
    if team_obj:
        if team_obj.leader_id:
            valid_student_ids.add(team_obj.leader_id)
        for tm in (team_obj.members or []):
            if tm.user_id:
                valid_student_ids.add(tm.user_id)

    valid_marks = []
    for sm in student_marks_input:
        if not isinstance(sm, dict):
            continue
        s_id = sm.get('student_id') or sm.get('studentId')
        if s_id is None:
            continue

        try:
            s_id_int = int(s_id)
        except (ValueError, TypeError):
            return None, "Invalid student identifier in evaluation marks."

        if valid_student_ids and s_id_int not in valid_student_ids:
            return None, f"Student ID {s_id_int} does not belong to this team."

        st_user = User.query.get(s_id_int)
        st_label = st_user.full_name if st_user else f"Student #{s_id_int}"

        c1 = sm.get('criteria1')
        if (c1 is None or str(c1).strip() == '') and common_doc_marks is not None and str(common_doc_marks).strip() != '':
            c1 = common_doc_marks
        c2 = sm.get('criteria2')
        c3 = sm.get('criteria3')
        c4 = sm.get('criteria4')

        m_val = sm.get('marks_obtained') if 'marks_obtained' in sm else sm.get('marks')

        # Check if individual criteria provided
        if any(c is not None and str(c).strip() != '' for c in [c1, c2, c3, c4]):
            try:
                c1_f = float(c1 if c1 is not None and str(c1).strip() != '' else 0)
                c2_f = float(c2 if c2 is not None and str(c2).strip() != '' else 0)
                c3_f = float(c3 if c3 is not None and str(c3).strip() != '' else 0)
                c4_f = float(c4 if (len(max_c) >= 4 and c4 is not None and str(c4).strip() != '') else 0)
            except (ValueError, TypeError):
                return None, f"Invalid numeric criteria marks for {st_label}."

            vals_to_check = [c1_f, c2_f, c3_f] if len(max_c) == 3 else [c1_f, c2_f, c3_f, c4_f]
            for val, max_lim, cname in zip(vals_to_check, max_c, crit_names):
                if val < 0 or val > max_lim:
                    return None, f"{cname} marks for {st_label} must be between 0 and {max_lim}."

            m_float = round(sum(vals_to_check), 2)
            if m_float <= 0:
                return None, f"Total marks for {st_label} must be greater than 0. Zero marks cannot be saved as a completed evaluation."
            if m_float > max_marks_cfg:
                return None, f"Total marks for {st_label} ({m_float}) cannot exceed {max_marks_cfg}."
        elif m_val is not None and str(m_val).strip() != '':
            try:
                m_float = float(m_val)
            except (ValueError, TypeError):
                return None, f"Invalid total marks format for {st_label}."

            if m_float <= 0 or m_float > max_marks_cfg:
                return None, f"Marks for {st_label} must be greater than 0 and at most {max_marks_cfg}."
            comps = reverse_engineer_components(int(round(m_float)), p_num, r_num)
            c1_f = float(comps.get('criteria1', 0))
            c2_f = float(comps.get('criteria2', 0))
            c3_f = float(comps.get('criteria3', 0))
            c4_f = float(comps.get('criteria4', 0)) if len(max_c) >= 4 else 0.0
        else:
            continue

        m_rec = StudentReviewMark.query.filter_by(
            student_id=s_id_int,
            team_id=team_id,
            phase_number=p_num,
            review_number=r_num
        ).first()

        if not m_rec:
            m_rec = StudentReviewMark(
                student_id=s_id_int,
                team_id=team_id,
                review_status_id=review_status_id,
                phase_number=p_num,
                review_number=r_num,
                marks_obtained=m_float,
                max_marks=max_marks_cfg,
                criteria1=c1_f,
                criteria2=c2_f,
                criteria3=c3_f,
                criteria4=c4_f,
                guide_criteria1=c1_f,
                guide_criteria2=c2_f,
                guide_criteria3=c3_f,
                guide_criteria4=c4_f,
                evaluator_id=evaluator_id,
                feedback=feedback
            )
            db.session.add(m_rec)
        else:
            m_rec.marks_obtained = m_float
            m_rec.max_marks = max_marks_cfg
            m_rec.criteria1 = c1_f
            m_rec.criteria2 = c2_f
            m_rec.criteria3 = c3_f
            m_rec.criteria4 = c4_f
            m_rec.guide_criteria1 = c1_f
            m_rec.guide_criteria2 = c2_f
            m_rec.guide_criteria3 = c3_f
            m_rec.guide_criteria4 = c4_f
            if evaluator_id:
                m_rec.evaluator_id = evaluator_id
            if review_status_id:
                m_rec.review_status_id = review_status_id
            if feedback:
                m_rec.feedback = feedback

        valid_marks.append(m_float)

    if valid_marks:
        avg_mark = sum(valid_marks) / len(valid_marks)
        return avg_mark, None
    return None, None

def check_all_stage_docs_approved(team_id, phase_number, review_number):
    all_approved, _ = get_stage_document_approval_state(team_id, phase_number, review_number)
    return all_approved

@guide_bp.route('/guide/evaluations', methods=['POST'])
@guide_bp.route('/guide/reviews/<int:review_id>/evaluate', methods=['POST'])
@guide_bp.route('/guide/documents/<int:doc_id>/review', methods=['POST'])
@guide_bp.route('/guide/documents/<int:doc_id>/decision', methods=['POST'])
def evaluate_review(review_id=None, doc_id=None):
    """
    POST /api/guide/evaluations or /api/guide/reviews/<id>/evaluate or /api/guide/documents/<doc_id>/review
    Enforces two-step mandatory workflow:
      Step 1 (APPROVE_DOCUMENT / REJECTED): Guide must view & approve or reject submitted document(s) first.
             - Rejected: feedback mandatory, notifies team, marks stage CHANGES_REQUESTED, keeps next review locked.
             - Approved: saves document approval in MySQL, sets review to DOCUMENT_APPROVED (next review still locked).
      Step 2 (COMPLETE_EVALUATION / APPROVED with student_marks): Only permitted AFTER all required stage docs
             are approved in MySQL. Validates & saves 100-mark criteria per team member, completes review, and unlocks next stage.
    """
    from datetime import datetime, timezone
    from routes.student_routes import get_team_review_statuses, ALLOWED_DOC_TYPES

    user = get_current_user_from_req()
    if not user:
        return jsonify({'success': False, 'message': 'Authentication required. Please log in.'}), 401

    if not user.is_guide:
        return jsonify({'success': False, 'message': 'Access denied: Guide role required.'}), 403

    data = request.get_json() or {}
    req_doc_id = doc_id or data.get('doc_id') or data.get('docId')
    req_review_id = review_id or data.get('review_id') or data.get('eval_id')
    team_id_raw = data.get('team_id') or data.get('teamId')
    marks = data.get('marks') if 'marks' in data else data.get('total_score')
    feedback = (data.get('feedback') or data.get('guide_feedback') or '').strip()
    raw_action = str(data.get('action') or '').strip().upper()
    student_marks_input = data.get('student_marks') or data.get('studentMarks')

    is_reject = raw_action in ['REJECT', 'REJECTED', 'CHANGES_REQUESTED', 'REJECT_DOCUMENT']
    is_doc_approve_only = raw_action in ['APPROVE_DOCUMENT', 'APPROVE_DOC', 'DOCUMENT_APPROVED'] or (
        raw_action in ['', 'APPROVED', 'APPROVE'] and not student_marks_input and marks is None
    )
    is_complete_eval = raw_action in ['COMPLETE_EVALUATION', 'SUBMIT_MARKS', 'SAVE_MARKS'] or (
        not is_reject and not is_doc_approve_only
    )

    if is_reject and not feedback:
        return jsonify({'success': False, 'message': 'Rejection reason / feedback is required when rejecting a document.'}), 400

    if is_reject and student_marks_input:
        return jsonify({
            'success': False,
            'error_code': 'MARKS_NOT_ALLOWED_ON_REJECTION',
            'message': 'Marks cannot be submitted when rejecting a document or review.'
        }), 400

    team = None
    doc_sub = None
    if req_doc_id and str(req_doc_id).isdigit():
        doc_sub = DocumentSubmission.query.get(int(req_doc_id))
        if doc_sub:
            team = Team.query.get(doc_sub.team_id)

    rev = None
    if req_review_id and str(req_review_id).isdigit():
        rev = ReviewStatus.query.get(int(req_review_id))
        if rev and not team:
            team = Team.query.get(rev.team_id)

    if not team and team_id_raw:
        if str(team_id_raw).isdigit():
            team = Team.query.get(int(team_id_raw))
        else:
            team = Team.query.filter_by(team_id=str(team_id_raw)).first()

    if not team:
        return jsonify({'success': False, 'message': 'Project team record not found.'}), 404

    if team.guide_id != user.id:
        return jsonify({'success': False, 'message': 'Unauthorized: You are not the assigned guide for this team.'}), 403

    p_num = int(data.get('phase_number') or (getattr(rev, 'phase_number', None) if rev else None) or (ALLOWED_DOC_TYPES.get(doc_sub.doc_type, (1, 1))[0] if doc_sub else 1))
    r_num = int(data.get('review_number') or (rev.review_number if rev else None) or (ALLOWED_DOC_TYPES.get(doc_sub.doc_type, (1, doc_sub.review_number))[1] if doc_sub else 1))

    r_map = get_team_review_statuses(team.id)
    target_review = rev or r_map.get((p_num, r_num))

    # Strict locking validation: evaluate attempt on a locked review must return HTTP 403 Forbidden
    if not target_review or target_review.status == 'LOCKED':
        return jsonify({
            'success': False,
            'message': f"Phase {p_num} Review {r_num} is LOCKED. You cannot evaluate a locked review stage."
        }), 403

    # Collect stage documents directly from live database
    stage_docs = []
    for d in DocumentSubmission.query.filter_by(team_id=team.id).order_by(
        DocumentSubmission.attempt_number.desc(), DocumentSubmission.created_at.desc(), DocumentSubmission.id.desc()
    ).all():
        doc_p, doc_r = ALLOWED_DOC_TYPES.get(d.doc_type, (None, None))
        if (doc_p == p_num and doc_r == r_num) or (doc_p is None and d.review_number == r_num):
            stage_docs.append(d)

    if doc_sub and doc_sub not in stage_docs:
        stage_docs.append(doc_sub)

    if len(stage_docs) == 0:
        return jsonify({
            'success': False,
            'message': f"Cannot evaluate Phase {p_num} Review {r_num}: No documents have been submitted by the student team yet."
        }), 400

    # ------------------------------------------------------------------
    # STEP 1A: REJECT DOCUMENT / REVIEW
    # ------------------------------------------------------------------
    if is_reject:
        target_review.status = 'CHANGES_REQUESTED'
        target_review.guide_feedback = feedback

        if doc_sub:
            doc_sub.status = 'REJECTED'
            doc_sub.feedback = feedback
        else:
            for d in stage_docs:
                if d.status in ['SUBMITTED', 'UNDER_REVIEW', 'OPEN']:
                    d.status = 'REJECTED'
                    d.feedback = feedback

        for member in team.members:
            notif = Notification(
                user_id=member.user_id,
                team_id=team.id,
                title=f"Document Rejected - Phase {p_num} Review {r_num}",
                message=f"Prof. {user.full_name} rejected your submission for Phase {p_num} Review {r_num}. Required corrections: {feedback}"
            )
            db.session.add(notif)

        from models.activity_log import log_activity
        log_activity(
            'REVIEW_REJECTED',
            f"Phase {p_num} Review {r_num} document rejected by Prof. {user.full_name}",
            team_id=team.id,
            actor_id=user.id,
        )

        db.session.commit()
        return jsonify({
            'success': True,
            'document_approved': False,
            'marks_allowed': False,
            'evaluation_completed': False,
            'message': f"Phase {p_num} Review {r_num} rejected with feedback. Team has been notified and next review remains locked.",
            'review': target_review.to_dict(),
            'status': 'CHANGES_REQUESTED'
        }), 200

    # ------------------------------------------------------------------
    # STEP 1B: APPROVE DOCUMENT FIRST (BEFORE MARKS PANEL OPENS)
    # ------------------------------------------------------------------
    if is_doc_approve_only:
        if doc_sub:
            doc_sub.status = 'APPROVED'
            if feedback:
                doc_sub.feedback = feedback
        else:
            _, latest_docs = get_stage_document_approval_state(team.id, p_num, r_num)
            for d in latest_docs:
                if d.status not in ('REJECTED', 'CHANGES_REQUESTED') or d.status in ('SUBMITTED', 'UNDER_REVIEW', 'REJECTED', 'CHANGES_REQUESTED'):
                    d.status = 'APPROVED'
                    if feedback:
                        d.feedback = feedback

        db.session.flush()
        stage_docs_approved, _ = get_stage_document_approval_state(team.id, p_num, r_num)

        if target_review.status not in ('COMPLETED', 'APPROVED'):
            target_review.status = 'DOCUMENT_APPROVED' if stage_docs_approved else 'SUBMITTED'
        if feedback:
            target_review.guide_feedback = feedback

        for member in team.members:
            notif = Notification(
                user_id=member.user_id,
                team_id=team.id,
                title=f"Document Approved - Phase {p_num} Review {r_num}",
                message=f"Prof. {user.full_name} approved your submitted document for Phase {p_num} Review {r_num}."
            )
            db.session.add(notif)

        from models.activity_log import log_activity
        log_activity(
            'DOCUMENT_APPROVED',
            f"Phase {p_num} Review {r_num} document approved by Prof. {user.full_name}",
            team_id=team.id,
            actor_id=user.id,
        )

        db.session.commit()
        msg = (
            f"Document approved! Individual student marks panel is now unlocked for Phase {p_num} Review {r_num}."
            if stage_docs_approved
            else f"Document approved! Please approve all remaining required documents for Phase {p_num} Review {r_num} to unlock student marks."
        )
        return jsonify({
            'success': True,
            'document_approved': True,
            'stage_docs_approved': stage_docs_approved,
            'marks_allowed': stage_docs_approved,
            'evaluation_completed': False,
            'document_status': 'APPROVED',
            'evaluation_status': 'Marks Allocation Pending' if stage_docs_approved else 'Document Review Pending',
            'marks': None,
            'student_marks': [],
            'status': target_review.status,
            'review': target_review.to_dict(),
            'message': msg
        }), 200

    # ------------------------------------------------------------------
    # STEP 2: SAVE INDIVIDUAL STUDENT MARKS & COMPLETE REVIEW STAGE
    # ------------------------------------------------------------------
    # Enforce mandatory document approval in MySQL before accepting any marks!
    stage_docs_approved, latest_docs = get_stage_document_approval_state(team.id, p_num, r_num)
    if (
        not stage_docs_approved
        or (doc_sub and doc_sub.status not in ('APPROVED', 'COMPLETED'))
        or target_review.status in ('LOCKED', 'CHANGES_REQUESTED', 'REJECTED')
    ):
        return jsonify({
            'success': False,
            'error_code': 'DOCUMENT_APPROVAL_REQUIRED',
            'message': 'Document approval is mandatory before entering or saving student marks. Please approve the submitted document(s) first.'
        }), 400

    if not student_marks_input or not isinstance(student_marks_input, list):
        return jsonify({
            'success': False,
            'message': 'Individual marks for every team member are required to complete this review.'
        }), 400

    # Ensure every active team member has marks submitted
    expected_student_ids = set()
    if team.leader_id:
        expected_student_ids.add(team.leader_id)
    for tm in (team.members or []):
        if tm.user_id:
            expected_student_ids.add(tm.user_id)
    submitted_student_ids = {
        int(sm.get('student_id') or sm.get('studentId'))
        for sm in student_marks_input
        if isinstance(sm, dict) and (sm.get('student_id') or sm.get('studentId')) is not None
    }
    if expected_student_ids and not expected_student_ids.issubset(submitted_student_ids):
        return jsonify({
            'success': False,
            'message': 'Please enter marks for every member of the team before saving evaluation.'
        }), 400

    common_doc_marks = data.get('document_quality_marks') if 'document_quality_marks' in data else data.get('common_criteria1')
    avg_m, err_msg = process_student_marks(
        team.id,
        p_num,
        r_num,
        student_marks_input,
        review_status_id=target_review.id if target_review else None,
        feedback=feedback,
        evaluator_id=user.id,
        common_doc_marks=common_doc_marks
    )
    if err_msg:
        return jsonify({'success': False, 'message': err_msg}), 400

    if avg_m is None or avg_m <= 0:
        return jsonify({'success': False, 'message': 'Valid non-zero individual student marks are required.'}), 400

    final_marks = round(avg_m, 2)
    target_review.status = 'COMPLETED'
    target_review.marks = final_marks
    if feedback:
        target_review.guide_feedback = feedback
    target_review.completed_at = datetime.now(timezone.utc)

    for d in latest_docs:
        d.status = 'APPROVED'
        if feedback:
            d.feedback = feedback

    # Synchronize dynamic sequential review unlocking ONLY after approval + marks evaluation
    get_team_review_statuses(team.id)

    if p_num == 2 and r_num == 2:
        team.status = 'Completed'
        team.current_stage = 'Completed'
    elif p_num == 1 and r_num == 1:
        team.current_stage = 'Phase 1 Review 2'
    elif p_num == 1 and r_num == 2:
        team.current_stage = 'Phase 2 Review 1'
    elif p_num == 2 and r_num == 1:
        team.current_stage = 'Phase 2 Review 2'

    for member in team.members:
        notif = Notification(
            user_id=member.user_id,
            team_id=team.id,
            title=f"Phase {p_num} Review {r_num} Evaluated",
            message=f"Prof. {user.full_name} completed Phase {p_num} Review {r_num} evaluation (Score: {final_marks}/100)."
        )
        db.session.add(notif)

    from models.activity_log import log_activity
    log_activity(
        'REVIEW_APPROVED',
        f"Phase {p_num} Review {r_num} approved & evaluated by Prof. {user.full_name} (Score: {final_marks}/100)",
        team_id=team.id,
        actor_id=user.id,
        reference_key=f"rev_done:{team.id}:{p_num}:{r_num}",
    )

    db.session.commit()
    final_marks_state = get_stage_marks_completion_state(
        team, p_num, r_num, review_obj=target_review, stage_docs_approved=True
    )
    return jsonify({
        'success': True,
        'document_approved': True,
        'marks_allowed': True,
        'evaluation_completed': True,
        'document_status': 'APPROVED',
        'evaluation_status': 'COMPLETED',
        'marks': final_marks_state['awarded_marks'],
        'student_marks': final_marks_state['student_marks'],
        'criteria': final_marks_state['criteria'],
        'status': target_review.status,
        'message': f"Phase {p_num} Review {r_num} marks saved & review completed! Next review stage unlocked.",
        'review': target_review.to_dict(),
        'team': team.to_dict(),
        'stage_completed': True
    }), 200

@guide_bp.route('/guide/documents/<int:doc_id>/file', methods=['GET', 'HEAD'])
@guide_bp.route('/documents/<int:doc_id>/file', methods=['GET', 'HEAD'])
def get_guide_document_file(doc_id):
    """
    GET/HEAD /api/guide/documents/<int:doc_id>/file
    Serves a submitted document to its assigned Faculty Guide after authorization and integrity checks.
    """
    import os
    from flask import current_app
    from services.document_service import serve_document_submission

    uploads_dir = os.path.join(current_app.root_path, 'uploads')
    return serve_document_submission(doc_id, uploads_dir)

