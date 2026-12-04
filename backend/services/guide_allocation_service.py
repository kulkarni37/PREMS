from datetime import datetime, timezone
from database.db import db
from models.user import User
from models.team import Team
from models.guide_specialization import GuideSpecialization
from models.guide_allocation import GuideAllocation
from models.project import Notification
from constants.domains import FIXED_PROJECT_DOMAINS

HARD_MAX_GUIDE_CAPACITY = 3

def get_guide_preferences(guide_user):
    """
    Returns ordered list of domain preferences (index 0 is pref 1, etc.) for a guide.
    Sources from GuideSpecialization records, with fallback to specialization_preferences relationship.
    """
    if not guide_user:
        return []

    specs = GuideSpecialization.query.filter_by(guide_id=guide_user.id).order_by(GuideSpecialization.preference_order).all()
    if specs:
        return [(s.preference_order, s.domain_name.strip()) for s in specs]

    prefs = guide_user.get_specialization_preferences()
    if prefs:
        return [(idx + 1, p.strip()) for idx, p in enumerate(prefs)]

    if guide_user.specialization:
        return [(1, guide_user.specialization.strip())]

    return []

def get_guide_active_team_count(guide_id, exclude_team_id=None):
    """
    Calculates current active assigned teams for a guide.
    Excludes inactive or dissolved teams, and optionally excludes a specific team_id.
    """
    query = Team.query.filter(
        Team.guide_id == guide_id,
        Team.status.notin_(['Inactive', 'Dissolved'])
    )
    if exclude_team_id:
        query = query.filter(Team.id != exclude_team_id)
    return query.count()

def allocate_guide_for_team(team, domain_name, commit=True):
    """
    Automated, Preference-Matched, Workload-Balanced Guide Allocation Algorithm.

    BUSINESS & SECURITY RULES:
    1. Automatic allocation using the guide's 3 saved domain preferences.
    2. Preference priority: Prefer Preference 1, then Preference 2, then Preference 3.
       Among guides with the same preference priority, select the guide with the fewest active teams.
    3. Eligibility: Only active GUIDE accounts with a matching saved preference and fewer than 3 active assigned teams.
    4. Stability: Never re-allocate or change an already assigned guide automatically.
    5. Database Consistency: Keep teams.guide_id and guide_allocations consistent.
    6. Accurate Reasons: If no eligible guide matches, provide the exact real reason
       (e.g., no matching preference, inactive guides, or all matching guides at capacity).
    7. Concurrency & Strict Cap: Maximum 3 active assigned teams per guide.
    """
    if not team:
        return {'success': False, 'allocated': False, 'message': 'Invalid team record.'}

    if not domain_name or not str(domain_name).strip():
        return {'success': False, 'allocated': False, 'message': 'Domain name is required for guide allocation.'}

    clean_domain = str(domain_name).strip()

    # Verify domain against system predefined domains
    if clean_domain not in FIXED_PROJECT_DOMAINS:
        return {
            'success': False,
            'allocated': False,
            'reason': f"Domain '{clean_domain}' is not recognized in predefined system project domains.",
            'message': f"Invalid domain '{clean_domain}'. Please select one of the 15 predefined project domains."
        }

    # 1. Stability Check: If team already has an assigned guide, do NOT change it
    if team.guide_id:
        alloc = GuideAllocation.query.filter_by(team_id=team.id).first()
        guide_user = User.query.get(team.guide_id)
        matched_pref = alloc.matched_preference if alloc else 1
        return {
            'success': True,
            'allocated': True,
            'guide': guide_user.to_dict() if guide_user else None,
            'guide_id': team.guide_id,
            'matched_preference': matched_pref,
            'message': f"Team already has an assigned guide: Prof. {guide_user.full_name if guide_user else team.guide_id}."
        }

    # 2. Retrieve all registered guide accounts in the system
    all_users = User.query.all()
    all_guides = [u for u in all_users if u.has_role('GUIDE')]

    if not all_guides:
        reason = "No faculty guides are currently registered in the system."
        _record_pending_allocation(team, clean_domain, reason, commit=commit)
        return {
            'success': False,
            'allocated': False,
            'guide': None,
            'guide_id': None,
            'matched_preference': None,
            'reason': reason,
            'message': f"Guide allocation pending: {reason}"
        }

    # Department filter if available: prefer department guides if department is matched
    dept_guides = all_guides
    if team.leader_id:
        leader = User.query.get(team.leader_id)
        if leader and leader.department:
            matching_dept = [g for g in all_guides if g.department == leader.department or (leader.department_id and g.department_id == leader.department_id)]
            if matching_dept:
                dept_guides = matching_dept

    # 3. Analyze preference matches among all guides
    # Track candidate info:
    # matching_guides: all guides who have clean_domain in prefs
    # active_matching_guides: matching guides whose status is 'Active'
    # eligible_candidates: active matching guides with < 3 active teams
    matching_guides = []
    active_matching_guides = []
    candidate_pool = []

    for g in dept_guides:
        prefs = get_guide_preferences(g)
        matched_tier = None
        for order, p_domain in prefs:
            if p_domain.lower() == clean_domain.lower():
                matched_tier = order
                break

        if matched_tier in [1, 2, 3]:
            matching_guides.append((g, matched_tier))
            if g.status == 'Active':
                active_matching_guides.append((g, matched_tier))
                workload = get_guide_active_team_count(g.id, exclude_team_id=team.id)
                if workload < HARD_MAX_GUIDE_CAPACITY:
                    # tuple: (matched_tier, workload, g.id, g)
                    candidate_pool.append((matched_tier, workload, g.id, g))

    # 4. If no candidate pool, determine the precise failure reason
    if not candidate_pool:
        if not matching_guides:
            reason = f"No faculty guide has chosen '{clean_domain}' as a domain preference (Preferences 1, 2, or 3)."
        elif not active_matching_guides:
            reason = f"All faculty guides specializing in '{clean_domain}' are currently inactive."
        else:
            reason = f"All faculty guides specializing in '{clean_domain}' have reached their maximum capacity of {HARD_MAX_GUIDE_CAPACITY} teams."

        _record_pending_allocation(team, clean_domain, reason, commit=commit)
        return {
            'success': False,
            'allocated': False,
            'guide': None,
            'guide_id': None,
            'matched_preference': None,
            'reason': reason,
            'message': f"Guide allocation pending: {reason}"
        }

    # 5. Sort candidate pool by strict business rules:
    # - Preference priority: matched_tier (1 < 2 < 3)
    # - Workload balancing: workload ASC (fewest active teams first)
    # - Deterministic Guide ID (g.id ASC)
    candidate_pool.sort(key=lambda item: (item[0], item[1], item[2]))

    # Final live concurrency verification right before saving
    allocated_guide = None
    allocated_tier = None

    for matched_tier, _, g_id, guide_obj in candidate_pool:
        # Check actual live database count immediately before allocation
        live_active_teams = get_guide_active_team_count(guide_obj.id, exclude_team_id=team.id)
        if live_active_teams < HARD_MAX_GUIDE_CAPACITY:
            allocated_guide = guide_obj
            allocated_tier = matched_tier
            break

    if not allocated_guide:
        reason = f"All faculty guides specializing in '{clean_domain}' have reached their maximum capacity of {HARD_MAX_GUIDE_CAPACITY} teams."
        _record_pending_allocation(team, clean_domain, reason, commit=commit)
        return {
            'success': False,
            'allocated': False,
            'guide': None,
            'guide_id': None,
            'matched_preference': None,
            'reason': reason,
            'message': f"Guide allocation pending: {reason}"
        }

    # 6. Perform the allocation
    team.guide_id = allocated_guide.id
    team.current_stage = 'Proposal Submission'
    team.domain = clean_domain

    alloc = GuideAllocation.query.filter_by(team_id=team.id).first()
    if not alloc:
        alloc = GuideAllocation(team_id=team.id, domain=clean_domain)
        db.session.add(alloc)

    alloc.guide_id = allocated_guide.id
    alloc.domain = clean_domain
    alloc.matched_preference = allocated_tier
    alloc.status = 'ALLOCATED'
    alloc.allocated_at = datetime.now(timezone.utc)

    # In-App Notifications
    if team.leader_id:
        notif_leader = Notification(
            user_id=team.leader_id,
            team_id=team.id,
            title="Guide Assigned",
            message=f"Prof. {allocated_guide.full_name} has been automatically assigned to your team '{team.title or team.team_id}' for domain '{clean_domain}' (Preference {allocated_tier})."
        )
        db.session.add(notif_leader)

    notif_guide = Notification(
        user_id=allocated_guide.id,
        team_id=team.id,
        title="New Team Assigned",
        message=f"Team '{team.title or team.team_id}' ({team.team_id}) has been automatically assigned to you for domain '{clean_domain}' (Preference {allocated_tier})."
    )
    db.session.add(notif_guide)

    for member in team.members:
        if member.user_id != team.leader_id:
            notif_member = Notification(
                user_id=member.user_id,
                team_id=team.id,
                title="Guide Allocated",
                message=f"Prof. {allocated_guide.full_name} has been assigned as your project guide for domain '{clean_domain}'."
            )
            db.session.add(notif_member)

    from models.activity_log import log_activity
    log_activity(
        'GUIDE_ALLOCATED',
        f"Guide allocated: Prof. {allocated_guide.full_name} (Preference {allocated_tier})",
        team_id=team.id,
        actor_id=allocated_guide.id,
        reference_key=f"guide_alloc:{team.id}:{allocated_guide.id}",
    )

    if commit:
        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            return {
                'success': False,
                'allocated': False,
                'message': f"Database error during guide allocation: {str(e)}"
            }

    return {
        'success': True,
        'allocated': True,
        'guide': allocated_guide.to_dict(),
        'guide_id': allocated_guide.id,
        'matched_preference': allocated_tier,
        'message': f"Prof. {allocated_guide.full_name} automatically assigned (Matched via Preference {allocated_tier})."
    }

def _record_pending_allocation(team, domain_name, reason, commit=True):
    """
    Saves or updates GuideAllocation record as PENDING.
    """
    team.guide_id = None
    team.current_stage = 'Guide Allocation'
    team.domain = domain_name

    alloc = GuideAllocation.query.filter_by(team_id=team.id).first()
    if not alloc:
        alloc = GuideAllocation(team_id=team.id, domain=domain_name)
        db.session.add(alloc)

    alloc.guide_id = None
    alloc.domain = domain_name
    alloc.matched_preference = None
    alloc.status = 'PENDING'
    alloc.allocated_at = datetime.now(timezone.utc)

    if team.leader_id:
        notif_leader = Notification(
            user_id=team.leader_id,
            team_id=team.id,
            title="Guide Allocation Pending",
            message=f"Guide allocation for domain '{domain_name}' is currently pending: {reason}"
        )
        db.session.add(notif_leader)

    if commit:
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()

def retry_pending_allocations(department_id=None, team_id=None):
    """
    Retries automatic guide allocation for existing teams that have a domain but no guide
    (or GuideAllocation.status == 'PENDING').

    BUSINESS & SECURITY RULES:
    - Only processes teams with guide_id IS NULL.
    - NEVER changes an already assigned guide.
    - Strictly enforces max 3 active teams per guide.
    - Preference priority (Pref 1 > Pref 2 > Pref 3) and workload balancing.
    """
    query = Team.query.filter(
        Team.domain.isnot(None),
        Team.domain != '',
        Team.guide_id.is_(None)
    )

    if team_id:
        query = query.filter(Team.id == team_id)

    pending_teams = query.all()
    if not team_id and department_id is not None:
        dept_user_ids = {u.id for u in User.query.filter_by(department_id=department_id).all()}
        pending_teams = [
            t for t in pending_teams
            if (t.leader_id in dept_user_ids)
            or any(tm.user_id in dept_user_ids for tm in (t.members or []))
        ]

    if not pending_teams:
        return {
            'success': True,
            'total_checked': 0,
            'allocated_count': 0,
            'still_pending_count': 0,
            'results': [],
            'message': 'No pending teams requiring guide allocation found.'
        }

    allocated_count = 0
    results = []

    for t in pending_teams:
        res = allocate_guide_for_team(t, t.domain, commit=False)
        if res.get('allocated'):
            allocated_count += 1
            guide_name = res.get('guide', {}).get('full_name') if res.get('guide') else 'Guide'
            results.append({
                'team_id': t.id,
                'team_code': t.team_id,
                'domain': t.domain,
                'status': 'ALLOCATED',
                'guide_id': res.get('guide_id'),
                'guide_name': guide_name,
                'matched_preference': res.get('matched_preference'),
                'message': res.get('message')
            })
        else:
            results.append({
                'team_id': t.id,
                'team_code': t.team_id,
                'domain': t.domain,
                'status': 'PENDING',
                'reason': res.get('reason'),
                'message': res.get('message')
            })

    try:
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        return {
            'success': False,
            'total_checked': len(pending_teams),
            'allocated_count': 0,
            'still_pending_count': len(pending_teams),
            'results': [],
            'message': f"Database transaction error while retrying allocations: {str(e)}"
        }

    still_pending = len(pending_teams) - allocated_count
    msg = f"Processed {len(pending_teams)} pending teams: {allocated_count} allocated, {still_pending} remaining pending."

    return {
        'success': True,
        'total_checked': len(pending_teams),
        'allocated_count': allocated_count,
        'still_pending_count': still_pending,
        'results': results,
        'message': msg
    }
