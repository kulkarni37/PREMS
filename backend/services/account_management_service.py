"""
Shared Account Management Service for Admin (institution-wide) and HOD (department-scoped).
Enforces:
- Strict RBAC & department isolation (HOD cannot view or alter other departments).
- Protection of System Administrator accounts from deactivation or deletion.
- Active guide allocation checks & team reassignment before guide deactivation.
- Team membership & historical academic record preservation on student deactivation.
- Safe permanent deletion (Admin-only, explicit confirm, zero historical academic links).
- Persistent audit trail entries in activity_logs with acting user, target user, and timestamp.
"""
from datetime import datetime, timezone

from database.db import db
from models import (
    ActivityLog,
    DailyDiary,
    Department,
    DocumentSubmission,
    GuideAllocation,
    GuideSpecialization,
    Notification,
    OTP,
    StudentReviewMark,
    Team,
    TeamMember,
    User,
    UserRole,
)
from models.activity_log import log_activity


def _actor_label(actor_user):
    if not actor_user:
        return 'ADMIN (System Administrator)'
    return f"{actor_user.role} ({actor_user.full_name} / {actor_user.email})"


def _resolve_scope(actor_user, requested_dept=None):
    """
    Returns (is_admin: bool, scoped_dept_id: int | None, error_tuple_or_none).
    - ADMIN: is_admin=True, scoped_dept_id=None (unless valid dept filter passed).
    - HOD: is_admin=False, scoped_dept_id=actor_user.department_id (rejects cross-dept filters with 403).
    """
    if not actor_user or actor_user.has_role('ADMIN') or actor_user.role == 'ADMIN':
        return True, None, None

    if actor_user.has_role('HOD') or actor_user.role == 'HOD':
        if not actor_user.department_id:
            return False, None, ({'success': False, 'message': 'Forbidden: HOD has no assigned department.'}, 403)
        if requested_dept and str(requested_dept).strip().upper() not in ('', 'ALL'):
            dept_obj = Department.query.get(actor_user.department_id)
            req_s = str(requested_dept).strip().lower()
            allowed_tokens = {str(actor_user.department_id)}
            if dept_obj:
                allowed_tokens.add((dept_obj.department_name or '').strip().lower())
                allowed_tokens.add((dept_obj.department_code or '').strip().lower())
            if req_s not in allowed_tokens:
                return False, None, ({'success': False, 'message': 'Forbidden: HODs may only manage accounts in their assigned department.'}, 403)
        return False, actor_user.department_id, None

    return False, None, ({'success': False, 'message': 'Forbidden: Administrative or HOD privileges required.'}, 403)


def _is_system_admin(target_user):
    return bool(target_user) and (target_user.role == 'ADMIN' or target_user.has_role('ADMIN'))


def _ensure_not_system_admin(target_user):
    if _is_system_admin(target_user):
        return {'success': False, 'message': 'Security Restriction: System Administrator accounts cannot be deactivated or deleted.'}, 403
    return None


def _ensure_department_access(actor_user, target_user):
    is_admin, scoped_dept_id, err = _resolve_scope(actor_user)
    if err:
        return err
    if not is_admin and str(target_user.department_id or '') != str(scoped_dept_id):
        return {
            'success': False,
            'message': 'Forbidden: You may only manage student and guide accounts belonging to your assigned department.'
        }, 403
    return None


def _student_history_summary(student):
    marks_cnt = StudentReviewMark.query.filter_by(student_id=student.id).count()
    diaries_cnt = DailyDiary.query.filter_by(student_id=student.id).count()
    docs_cnt = DocumentSubmission.query.filter_by(submitted_by=student.id).count()
    memberships = TeamMember.query.filter_by(user_id=student.id).all()
    led_teams = Team.query.filter_by(leader_id=student.id).all()

    team_ids = {m.team_id for m in memberships} | {t.id for t in led_teams}
    teams = Team.query.filter(Team.id.in_(team_ids)).all() if team_ids else []
    active_teams = [t for t in teams if (t.status or 'Active') not in ('Completed', 'Inactive', 'Dissolved')]

    safe_to_delete = (
        marks_cnt == 0
        and diaries_cnt == 0
        and docs_cnt == 0
        and len(memberships) == 0
        and len(led_teams) == 0
    )

    reasons = []
    if len(teams) > 0:
        reasons.append(f"{len(teams)} project team record(s)")
    if docs_cnt > 0:
        reasons.append(f"{docs_cnt} submitted document(s)")
    if marks_cnt > 0:
        reasons.append(f"{marks_cnt} evaluation mark record(s)")
    if diaries_cnt > 0:
        reasons.append(f"{diaries_cnt} daily diary log(s)")

    return {
        'marks_count': marks_cnt,
        'diaries_count': diaries_cnt,
        'submissions_count': docs_cnt,
        'teams_count': len(teams),
        'active_teams_count': len(active_teams),
        'is_active_leader': any(t.leader_id == student.id for t in active_teams),
        'safe_to_delete': safe_to_delete,
        'delete_block_reason': (
            f"Historical academic data exists ({', '.join(reasons)}). Deactivate this account instead to preserve academic history."
            if not safe_to_delete
            else None
        ),
    }


def _guide_history_summary(guide):
    all_teams = Team.query.filter_by(guide_id=guide.id).all()
    active_teams = [t for t in all_teams if (t.status or 'Active') not in ('Completed', 'Inactive', 'Dissolved')]
    alloc_count = GuideAllocation.query.filter_by(guide_id=guide.id).count()
    eval_marks_count = StudentReviewMark.query.filter_by(evaluator_id=guide.id).count()

    safe_to_delete = (
        len(all_teams) == 0
        and alloc_count == 0
        and eval_marks_count == 0
    )

    reasons = []
    if len(all_teams) > 0:
        reasons.append(f"{len(all_teams)} supervised team(s)")
    if alloc_count > 0:
        reasons.append(f"{alloc_count} allocation record(s)")
    if eval_marks_count > 0:
        reasons.append(f"{eval_marks_count} evaluation mark record(s)")

    return {
        'total_teams_count': len(all_teams),
        'active_teams_count': len(active_teams),
        'active_teams': [
            {
                'id': t.id,
                'team_id': t.team_id,
                'title': t.title or 'Untitled Project Team',
                'domain': t.domain or 'Unassigned Domain',
                'current_stage': t.current_stage,
                'status': t.status,
            }
            for t in active_teams
        ],
        'allocations_count': alloc_count,
        'evaluator_marks_count': eval_marks_count,
        'safe_to_delete': safe_to_delete,
        'delete_block_reason': (
            f"Historical academic data exists ({', '.join(reasons)}). Deactivate instead (after reassigning active teams) so historical evaluations remain intact."
            if not safe_to_delete
            else None
        ),
    }


def list_managed_students(actor_user, search='', dept_filter='', sem_filter='', status_filter=''):
    """List students with team & academic history summary, scoped by actor permissions."""
    is_admin, scoped_dept_id, err = _resolve_scope(actor_user, dept_filter)
    if err:
        return err

    query = User.query.filter(User.role.in_(['STUDENT', 'TEAM_LEADER']))
    if not is_admin:
        query = query.filter(User.department_id == scoped_dept_id)
    elif dept_filter and dept_filter != 'ALL':
        d_raw = str(dept_filter).strip()
        if d_raw.isdigit():
            query = query.filter(User.department_id == int(d_raw))
        else:
            query = query.filter((User.department == d_raw) | (User.department.ilike(f"%{d_raw}%")))

    if sem_filter and sem_filter != 'ALL':
        query = query.filter(User.semester == str(sem_filter).strip())

    if status_filter and status_filter.upper() != 'ALL':
        query = query.filter(User.status.ilike(status_filter.strip()))

    if search and search.strip():
        s = f"%{search.strip()}%"
        query = query.filter(
            (User.full_name.ilike(s))
            | (User.usn.ilike(s))
            | (User.student_id.ilike(s))
            | (User.email.ilike(s))
        )

    students = query.order_by(User.full_name.asc()).all()
    results = []
    for s in students:
        tm = TeamMember.query.filter_by(user_id=s.id).first()
        team_obj = tm.team_obj if tm else Team.query.filter_by(leader_id=s.id).first()
        team_code = team_obj.team_id if team_obj else 'Not Assigned'
        team_title = team_obj.title if team_obj else ''
        hist = _student_history_summary(s)

        active_teammates = []
        if team_obj:
            for member_rel in (team_obj.members or []):
                if member_rel.user_id != s.id and member_rel.user and (member_rel.user.status or 'Active') == 'Active':
                    active_teammates.append({
                        'id': member_rel.user.id,
                        'full_name': member_rel.user.full_name,
                        'usn': member_rel.user.usn or member_rel.user.student_id,
                    })

        results.append({
            'id': s.id,
            'student_id': s.student_id or f"PRMES-STU-{s.id:04d}",
            'name': s.full_name,
            'full_name': s.full_name,
            'usn': s.usn or 'N/A',
            'email': s.email,
            'phone': s.phone or 'N/A',
            'department_id': s.department_id,
            'department': s.department or 'Computer Science & Engineering',
            'semester': s.semester or '7th Semester',
            'section': s.section or 'A',
            'role': s.role,
            'team': team_code,
            'team_id': team_code,
            'team_db_id': team_obj.id if team_obj else None,
            'team_title': team_title,
            'active_teammates': active_teammates,
            'status': s.status or 'Active',
            'history': hist,
            'safe_to_delete': hist['safe_to_delete'],
            'delete_block_reason': hist['delete_block_reason'],
            'created_at': s.created_at.strftime('%Y-%m-%d') if s.created_at else '',
        })

    return {'success': True, 'count': len(results), 'students': results}, 200


def list_managed_guides(actor_user, search='', dept_filter='', status_filter=''):
    """List project guides with team workload, history summary & replacement options."""
    is_admin, scoped_dept_id, err = _resolve_scope(actor_user, dept_filter)
    if err:
        return err

    query = User.query.filter_by(role='GUIDE')
    if not is_admin:
        query = query.filter(User.department_id == scoped_dept_id)
    elif dept_filter and dept_filter != 'ALL':
        d_raw = str(dept_filter).strip()
        if d_raw.isdigit():
            query = query.filter(User.department_id == int(d_raw))
        else:
            query = query.filter((User.department == d_raw) | (User.department.ilike(f"%{d_raw}%")))

    if status_filter and status_filter.upper() != 'ALL':
        query = query.filter(User.status.ilike(status_filter.strip()))

    if search and search.strip():
        s = f"%{search.strip()}%"
        query = query.filter(
            (User.full_name.ilike(s))
            | (User.email.ilike(s))
            | (User.student_id.ilike(s))
            | (User.specialization.ilike(s))
        )

    guides = query.order_by(User.full_name.asc()).all()

    # Precompute eligible active replacement guides grouped by department
    all_active_guides = User.query.filter_by(role='GUIDE', status='Active').order_by(User.full_name.asc()).all()
    guide_active_counts = {}
    for g_act in all_active_guides:
        guide_active_counts[g_act.id] = Team.query.filter(
            Team.guide_id == g_act.id,
            Team.status.notin_(['Completed', 'Inactive', 'Dissolved']),
        ).count()

    results = []
    for g in guides:
        assigned_teams = Team.query.filter_by(guide_id=g.id).all()
        assigned_count = len(assigned_teams)
        capacity = 3
        avail = max(0, capacity - assigned_count)
        account_status = g.status or 'Active'
        status_label = 'Inactive' if account_status == 'Inactive' else ('Full' if avail == 0 else 'Available')
        prefs = g.get_specialization_preferences()
        hist = _guide_history_summary(g)

        eligible_replacements = [
            {
                'id': alt.id,
                'full_name': alt.full_name,
                'email': alt.email,
                'department_id': alt.department_id,
                'department': alt.department,
                'active_count': guide_active_counts.get(alt.id, 0),
                'available_slots': max(0, 3 - guide_active_counts.get(alt.id, 0)),
            }
            for alt in all_active_guides
            if alt.id != g.id
            and guide_active_counts.get(alt.id, 0) < 3
            and (g.department_id is None or alt.department_id == g.department_id)
        ]

        results.append({
            'id': g.id,
            'guide_id': g.student_id or f"PRMES-GDE-{g.id:03d}",
            'name': g.full_name,
            'full_name': g.full_name,
            'email': g.email,
            'phone': g.phone or 'N/A',
            'department_id': g.department_id,
            'department': g.department or 'Computer Science & Engineering',
            'designation': g.designation or 'Assistant Professor',
            'specialization': g.specialization or (prefs[0] if prefs else 'Computer Science'),
            'specialization_preferences': prefs,
            'preference_1': prefs[0] if len(prefs) > 0 else g.specialization,
            'preference_2': prefs[1] if len(prefs) > 1 else None,
            'preference_3': prefs[2] if len(prefs) > 2 else None,
            'assignedCount': assigned_count,
            'assigned_count': assigned_count,
            'capacity': capacity,
            'availableSlots': avail,
            'status': status_label,
            'account_status': account_status,
            'assignedTeams': [
                {
                    'id': t.id,
                    'team_id': t.team_id,
                    'title': t.title,
                    'stage': t.current_stage,
                    'status': t.status,
                }
                for t in assigned_teams
            ],
            'assigned_teams': [t.team_id for t in assigned_teams],
            'history': hist,
            'active_teams_count': hist['active_teams_count'],
            'eligible_replacements': eligible_replacements,
            'safe_to_delete': hist['safe_to_delete'],
            'delete_block_reason': hist['delete_block_reason'],
        })

    return {'success': True, 'count': len(results), 'guides': results, 'faculty': results}, 200


def update_student_account_status(actor_user, student_id, new_status=None, new_leader_id=None):
    """
    Safely deactivate or reactivate a Student account while preserving team memberships,
    project submissions, review marks, diaries, and audit history.
    """
    student = User.query.get(student_id)
    if not student:
        return {'success': False, 'message': 'Student account not found.'}, 404

    admin_block = _ensure_not_system_admin(student)
    if admin_block:
        return admin_block

    if not (student.role in ('STUDENT', 'TEAM_LEADER') or student.has_role('STUDENT') or student.has_role('TEAM_LEADER')):
        return {'success': False, 'message': 'Target user is not a Student account.'}, 400

    dept_err = _ensure_department_access(actor_user, student)
    if dept_err:
        return dept_err

    desired = (new_status or ('Inactive' if (student.status or 'Active') == 'Active' else 'Active')).strip()
    if desired not in ('Active', 'Inactive'):
        return {'success': False, 'message': "Status must be 'Active' or 'Inactive'."}, 400

    if desired == (student.status or 'Active'):
        return {
            'success': True,
            'message': f"Student {student.full_name} is already {desired}.",
            'student': student.to_dict(),
        }, 200

    hist = _student_history_summary(student)
    handover_note = None
    first_team = None

    if desired == 'Inactive':
        # Handle active team leadership handover ONLY if explicitly requested, preserving all memberships & history
        led_active_teams = Team.query.filter(
            Team.leader_id == student.id,
            Team.status.notin_(['Completed', 'Inactive', 'Dissolved']),
        ).all()
        if led_active_teams:
            first_team = led_active_teams[0]
            if new_leader_id:
                new_ldr = User.query.get(int(new_leader_id)) if str(new_leader_id).isdigit() else None
                if not new_ldr or (new_ldr.status or 'Active') != 'Active':
                    return {'success': False, 'message': 'Selected replacement team leader must be an Active member.'}, 400
                for lt in led_active_teams:
                    is_member = TeamMember.query.filter_by(team_id=lt.id, user_id=new_ldr.id).first()
                    if not is_member:
                        return {'success': False, 'message': f'{new_ldr.full_name} is not a member of team {lt.team_id}.'}, 400
                    old_rel = TeamMember.query.filter_by(team_id=lt.id, user_id=student.id).first()
                    if old_rel:
                        old_rel.role_in_team = 'MEMBER'
                    is_member.role_in_team = 'LEADER'
                    lt.leader_id = new_ldr.id
                    if new_ldr.role == 'STUDENT':
                        new_ldr.role = 'TEAM_LEADER'
                        if not UserRole.query.filter_by(user_id=new_ldr.id, role='TEAM_LEADER').first():
                            db.session.add(UserRole(user_id=new_ldr.id, role='TEAM_LEADER'))
                handover_note = f"Team leadership transferred to {new_ldr.full_name} while preserving {student.full_name}'s membership & academic history."
            else:
                handover_note = (
                    f"{student.full_name} remains recorded as historical Team Leader on {len(led_active_teams)} active team(s); "
                    "team records, submissions, review marks, and diaries were preserved."
                )

    student.status = desired
    action_type = 'ACCOUNT_DEACTIVATED' if desired == 'Inactive' else 'ACCOUNT_REACTIVATED'
    desc = (
        f"{_actor_label(actor_user)} {'deactivated' if desired == 'Inactive' else 'reactivated'} "
        f"Student account {student.full_name} ({student.email}, USN: {student.usn or student.student_id or 'N/A'}, Dept: {student.department}). "
        f"Preserved: {hist['teams_count']} team(s), {hist['submissions_count']} submission(s), {hist['marks_count']} evaluation mark(s), {hist['diaries_count']} diary log(s)."
    )
    log_activity(
        action_type=action_type,
        description=desc,
        user_id=student.id,
        team_id=first_team.id if first_team else None,
        actor_id=actor_user.id if actor_user else None,
        reference_key=f"user:{student.id}",
    )
    db.session.commit()

    msg = f"Student account {student.full_name} {'deactivated' if desired == 'Inactive' else 'reactivated'} successfully."
    if handover_note:
        msg += f" {handover_note}"

    return {
        'success': True,
        'message': msg,
        'student': student.to_dict(),
        'history': hist,
    }, 200


def update_guide_account_status(
    actor_user,
    guide_id,
    new_status=None,
    replacement_guide_id=None,
    reassignments=None,
):
    """
    Safely deactivate or reactivate a Project Guide account.
    Before deactivating a guide, checks active team allocations and requires reassignment
    to active guide(s) within capacity (max 3 teams), preserving completed/historical projects & marks.
    """
    guide = User.query.get(guide_id)
    if not guide:
        return {'success': False, 'message': 'Project Guide account not found.'}, 404

    admin_block = _ensure_not_system_admin(guide)
    if admin_block:
        return admin_block

    if not (guide.role == 'GUIDE' or guide.has_role('GUIDE')):
        return {'success': False, 'message': 'Target user is not a Project Guide account.'}, 400

    dept_err = _ensure_department_access(actor_user, guide)
    if dept_err:
        return dept_err

    desired = (new_status or ('Inactive' if (guide.status or 'Active') == 'Active' else 'Active')).strip()
    if desired not in ('Active', 'Inactive'):
        return {'success': False, 'message': "Status must be 'Active' or 'Inactive'."}, 400

    if desired == (guide.status or 'Active'):
        return {
            'success': True,
            'message': f"Guide {guide.full_name} is already {desired}.",
            'guide': guide.to_dict(),
        }, 200

    hist = _guide_history_summary(guide)
    reassigned_summary = []

    if desired == 'Inactive':
        active_teams = Team.query.filter(
            Team.guide_id == guide.id,
            Team.status.notin_(['Completed', 'Inactive', 'Dissolved']),
        ).all()

        if active_teams:
            reassignments_map = reassignments if isinstance(reassignments, dict) else {}
            if not replacement_guide_id and not reassignments_map:
                # Build eligible replacement guides strictly within scope
                alt_query = User.query.filter_by(role='GUIDE', status='Active')
                if guide.department_id:
                    alt_query = alt_query.filter(User.department_id == guide.department_id)
                elif actor_user and not (actor_user.role == 'ADMIN' or actor_user.has_role('ADMIN')):
                    alt_query = alt_query.filter(User.department_id == actor_user.department_id)

                eligible = []
                for alt in alt_query.order_by(User.full_name.asc()).all():
                    if alt.id == guide.id:
                        continue
                    cur_cnt = Team.query.filter(
                        Team.guide_id == alt.id,
                        Team.status.notin_(['Completed', 'Inactive', 'Dissolved']),
                    ).count()
                    if cur_cnt < 3:
                        eligible.append({
                            'id': alt.id,
                            'full_name': alt.full_name,
                            'email': alt.email,
                            'active_count': cur_cnt,
                            'available_slots': 3 - cur_cnt,
                        })

                return {
                    'success': False,
                    'requires_reassignment': True,
                    'message': (
                        f"Project Guide {guide.full_name} is currently assigned to {len(active_teams)} active team(s). "
                        "Reassign all active teams to another active guide before deactivating."
                    ),
                    'active_teams': hist['active_teams'],
                    'eligible_guides': eligible,
                }, 409

            # Validate target guide assignments and capacity before committing
            target_additions = {}
            planned_transfers = []
            for t in active_teams:
                raw_target = reassignments_map.get(str(t.id)) or reassignments_map.get(t.id) or replacement_guide_id
                if not raw_target or not str(raw_target).isdigit():
                    return {'success': False, 'message': f"Please select a replacement guide for active team {t.team_id}."}, 400
                tgt_id = int(raw_target)
                if tgt_id == guide.id:
                    return {'success': False, 'message': 'Cannot reassign active teams back to the guide being deactivated.'}, 400
                tgt_guide = User.query.get(tgt_id)
                if not tgt_guide or not (tgt_guide.role == 'GUIDE' or tgt_guide.has_role('GUIDE')) or (tgt_guide.status or 'Active') != 'Active':
                    return {'success': False, 'message': 'Replacement guide must be an Active Project Guide account.'}, 400

                dept_check = _ensure_department_access(actor_user, tgt_guide)
                if dept_check:
                    return dept_check

                if guide.department_id and tgt_guide.department_id and str(guide.department_id) != str(tgt_guide.department_id):
                    return {'success': False, 'message': 'Replacement guide must belong to the same department.'}, 400

                target_additions[tgt_guide.id] = target_additions.get(tgt_guide.id, 0) + 1
                planned_transfers.append((t, tgt_guide))

            for tgt_id, add_cnt in target_additions.items():
                cur_cnt = Team.query.filter(
                    Team.guide_id == tgt_id,
                    Team.status.notin_(['Completed', 'Inactive', 'Dissolved']),
                ).count()
                if cur_cnt + add_cnt > 3:
                    tgt_obj = User.query.get(tgt_id)
                    return {
                        'success': False,
                        'message': (
                            f"Guide {tgt_obj.full_name if tgt_obj else tgt_id} only has {max(0, 3 - cur_cnt)} available slot(s) "
                            f"(currently {cur_cnt}/3 active teams) and cannot accept {add_cnt} more team(s)."
                        ),
                    }, 400

            for t, tgt_guide in planned_transfers:
                t.guide_id = tgt_guide.id
                alloc_obj = GuideAllocation.query.filter_by(team_id=t.id).first()
                if alloc_obj:
                    alloc_obj.guide_id = tgt_guide.id
                    alloc_obj.status = 'ALLOCATED'
                    alloc_obj.allocated_at = datetime.now(timezone.utc)
                else:
                    db.session.add(GuideAllocation(
                        team_id=t.id,
                        guide_id=tgt_guide.id,
                        domain=t.domain or (tgt_guide.specialization or 'General'),
                        status='ALLOCATED',
                    ))
                db.session.add(Notification(
                    user_id=tgt_guide.id,
                    team_id=t.id,
                    title='Team Reassigned to Your Guidance',
                    message=f"Team {t.team_id} ({t.title}) has been reassigned to you after {guide.full_name}'s deactivation.",
                    notif_type='Allocation',
                    sender_name=actor_user.full_name if actor_user else 'System Administrator',
                ))
                log_activity(
                    action_type='GUIDE_REASSIGNED',
                    description=(
                        f"{_actor_label(actor_user)} reassigned active team {t.team_id} ({t.title}) "
                        f"from Guide {guide.full_name} to {tgt_guide.full_name}."
                    ),
                    user_id=tgt_guide.id,
                    team_id=t.id,
                    actor_id=actor_user.id if actor_user else None,
                    reference_key=f"team:{t.id}",
                )
                reassigned_summary.append({'team_id': t.team_id, 'new_guide': tgt_guide.full_name})

    guide.status = desired
    action_type = 'ACCOUNT_DEACTIVATED' if desired == 'Inactive' else 'ACCOUNT_REACTIVATED'
    desc = (
        f"{_actor_label(actor_user)} {'deactivated' if desired == 'Inactive' else 'reactivated'} "
        f"Project Guide {guide.full_name} ({guide.email}, Dept: {guide.department}). "
        f"Active teams reassigned: {len(reassigned_summary)}. Historical marks/records preserved: {hist['evaluator_marks_count']} evaluation(s)."
    )
    log_activity(
        action_type=action_type,
        description=desc,
        user_id=guide.id,
        actor_id=actor_user.id if actor_user else None,
        reference_key=f"user:{guide.id}",
    )
    db.session.commit()

    msg = f"Project Guide {guide.full_name} {'deactivated' if desired == 'Inactive' else 'reactivated'} successfully."
    if reassigned_summary:
        msg += f" Reassigned {len(reassigned_summary)} active team(s) cleanly."

    return {
        'success': True,
        'message': msg,
        'guide': guide.to_dict(),
        'reassigned_teams': reassigned_summary,
        'history': hist,
    }, 200


def permanently_delete_account(actor_user, target_id, expected_group, confirmed=False):
    """
    Admin-only safe permanent deletion.
    Refuses deletion of System Admins, HOD cross-role callers, unconfirmed requests,
    and ANY account with linked historical academic records (teams, memberships,
    submissions, review marks, diaries, or guide allocations).
    """
    is_admin, _, err = _resolve_scope(actor_user)
    if err:
        return err
    if not is_admin:
        return {
            'success': False,
            'message': 'Forbidden: Only the System Administrator can permanently delete accounts. HODs can deactivate accounts within their department.'
        }, 403

    if not confirmed:
        return {
            'success': False,
            'message': 'Explicit confirmation is required before permanently deleting an account.'
        }, 400

    target = User.query.get(target_id)
    if not target:
        return {'success': False, 'message': f"{expected_group.title()} record not found."}, 404

    admin_block = _ensure_not_system_admin(target)
    if admin_block:
        return admin_block

    if expected_group == 'student':
        if not (target.role in ('STUDENT', 'TEAM_LEADER') or target.has_role('STUDENT') or target.has_role('TEAM_LEADER')):
            return {'success': False, 'message': 'Student record not found.'}, 404
        hist = _student_history_summary(target)
    elif expected_group == 'guide':
        if not (target.role == 'GUIDE' or target.has_role('GUIDE')):
            return {'success': False, 'message': 'Project Guide record not found.'}, 404
        hist = _guide_history_summary(target)
    else:
        return {'success': False, 'message': 'Invalid account group specified.'}, 400

    if not hist['safe_to_delete']:
        return {
            'success': False,
            'safe_to_delete': False,
            'message': hist['delete_block_reason'],
            'history': hist,
        }, 409

    # Record persistent audit entry BEFORE removing target user (set user_id=None so cascade doesn't erase audit trail)
    log_activity(
        action_type='ACCOUNT_DELETED',
        description=(
            f"{_actor_label(actor_user)} permanently deleted unused {expected_group} account "
            f"{target.full_name} ({target.email}, ID: {target.student_id or target.usn or target.id}, Dept: {target.department})."
        ),
        user_id=None,
        actor_id=actor_user.id if actor_user else None,
        reference_key=f"deleted_user:{target.id}:{target.email}",
    )

    Notification.query.filter_by(user_id=target.id).delete(synchronize_session=False)
    if target.email:
        OTP.query.filter_by(email=target.email).delete(synchronize_session=False)
    # Disassociate any remaining non-academic logs so audit history stays intact
    ActivityLog.query.filter_by(user_id=target.id).update({'user_id': None}, synchronize_session=False)

    deleted_name = target.full_name
    db.session.delete(target)
    db.session.commit()

    return {
        'success': True,
        'message': f"Unused {expected_group} account {deleted_name} permanently deleted and audited.",
    }, 200
