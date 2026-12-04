from datetime import datetime, timezone
from flask import Blueprint, request, jsonify
from database.db import db
from models import User, Notification

notification_bp = Blueprint('notifications', __name__, url_prefix='/api')


def _get_authenticated_user():
    email = (request.headers.get('X-User-Email') or request.args.get('email') or '').strip().lower()
    if not email and request.is_json:
        data = request.get_json(silent=True) or {}
        email = (data.get('email') or '').strip().lower()
    if not email:
        return None
    return User.query.filter_by(email=email).first()


def fetch_user_notification_buckets(user_id):
    """
    Fetches all persistent MySQL notifications for a single user ordered newest-first,
    split cleanly into unread notifications and read notification history.
    """
    if not user_id:
        return {
            'notifications': [],
            'unread_notifications': [],
            'notification_history': [],
            'unread_count': 0,
            'history_count': 0,
        }

    all_rows = Notification.query.filter_by(user_id=user_id).order_by(
        Notification.created_at.desc(),
        Notification.id.desc()
    ).all()

    all_dicts = []
    unread_list = []
    history_list = []

    for row in all_rows:
        item = row.to_dict()
        all_dicts.append(item)
        if item['is_read']:
            history_list.append(item)
        else:
            unread_list.append(item)

    return {
        'notifications': all_dicts,
        'unread_notifications': unread_list,
        'notification_history': history_list,
        'unread_count': len(unread_list),
        'history_count': len(history_list),
    }


def _check_portal_role(user, required_roles):
    if not required_roles:
        return True
    return any(user.has_role(role_name) for role_name in required_roles)


def _handle_fetch_notifications(filter_mode='all', required_roles=None):
    user = _get_authenticated_user()
    if not user:
        return jsonify({'success': False, 'message': 'Authentication required.'}), 401

    if required_roles and not _check_portal_role(user, required_roles):
        return jsonify({'success': False, 'message': 'Forbidden: Insufficient portal role access.'}), 403

    buckets = fetch_user_notification_buckets(user.id)

    if filter_mode == 'unread':
        return jsonify({
            'success': True,
            'notifications': buckets['unread_notifications'],
            'unread_notifications': buckets['unread_notifications'],
            'unread_count': buckets['unread_count'],
            'history_count': buckets['history_count'],
        }), 200

    if filter_mode == 'history':
        return jsonify({
            'success': True,
            'notifications': buckets['notification_history'],
            'notification_history': buckets['notification_history'],
            'unread_count': buckets['unread_count'],
            'history_count': buckets['history_count'],
        }), 200

    return jsonify({
        'success': True,
        'notifications': buckets['notifications'],
        'unread_notifications': buckets['unread_notifications'],
        'notification_history': buckets['notification_history'],
        'unread_count': buckets['unread_count'],
        'history_count': buckets['history_count'],
    }), 200


@notification_bp.route('/notifications', methods=['GET'])
def get_all_my_notifications():
    return _handle_fetch_notifications(filter_mode='all')


@notification_bp.route('/notifications/unread', methods=['GET'])
def get_unread_notifications():
    return _handle_fetch_notifications(filter_mode='unread')


@notification_bp.route('/notifications/history', methods=['GET'])
def get_notification_history():
    return _handle_fetch_notifications(filter_mode='history')


# Portal-scoped endpoints enforcing role-based access + per-user isolation
@notification_bp.route('/guide/notifications', methods=['GET'])
def get_guide_notifications():
    return _handle_fetch_notifications('all', ['GUIDE', 'ADMIN'])


@notification_bp.route('/guide/notifications/unread', methods=['GET'])
def get_guide_unread_notifications():
    return _handle_fetch_notifications('unread', ['GUIDE', 'ADMIN'])


@notification_bp.route('/guide/notifications/history', methods=['GET'])
def get_guide_notification_history():
    return _handle_fetch_notifications('history', ['GUIDE', 'ADMIN'])


@notification_bp.route('/student/notifications', methods=['GET'])
def get_student_notifications():
    return _handle_fetch_notifications('all', ['STUDENT', 'TEAM_LEADER', 'ADMIN'])


@notification_bp.route('/student/notifications/unread', methods=['GET'])
def get_student_unread_notifications():
    return _handle_fetch_notifications('unread', ['STUDENT', 'TEAM_LEADER', 'ADMIN'])


@notification_bp.route('/student/notifications/history', methods=['GET'])
def get_student_notification_history():
    return _handle_fetch_notifications('history', ['STUDENT', 'TEAM_LEADER', 'ADMIN'])


@notification_bp.route('/coordinator/notifications', methods=['GET'])
def get_coordinator_notifications():
    return _handle_fetch_notifications('all', ['COORDINATOR', 'ADMIN'])


@notification_bp.route('/coordinator/notifications/unread', methods=['GET'])
def get_coordinator_unread_notifications():
    return _handle_fetch_notifications('unread', ['COORDINATOR', 'ADMIN'])


@notification_bp.route('/coordinator/notifications/history', methods=['GET'])
def get_coordinator_notification_history():
    return _handle_fetch_notifications('history', ['COORDINATOR', 'ADMIN'])


@notification_bp.route('/notifications/<int:notif_id>/read', methods=['PATCH', 'POST'])
def mark_notification_read(notif_id):
    """
    PATCH/POST /api/notifications/<id>/read
    Marks a single notification belonging to the authenticated user as read in MySQL
    with persistent read=True, is_read=True, and read_at timestamp (never deletes).
    """
    user = _get_authenticated_user()
    if not user:
        return jsonify({'success': False, 'message': 'Authentication required.'}), 401

    notif = Notification.query.get(notif_id)
    if not notif:
        return jsonify({'success': False, 'message': 'Notification not found.'}), 404

    if notif.user_id != user.id:
        return jsonify({'success': False, 'message': 'Unauthorized: Cannot access another user notification.'}), 403

    notif.mark_as_read()
    db.session.commit()

    buckets = fetch_user_notification_buckets(user.id)
    return jsonify({
        'success': True,
        'message': 'Notification marked as read.',
        'notif_id': notif.id,
        'read': True,
        'is_read': True,
        'read_at': notif.read_at.isoformat() if notif.read_at else None,
        'notification': notif.to_dict(),
        'unread_count': buckets['unread_count'],
        'history_count': buckets['history_count'],
        'unread_notifications': buckets['unread_notifications'],
        'notification_history': buckets['notification_history'],
    }), 200


@notification_bp.route('/notifications/mark-all-read', methods=['POST'])
def mark_all_notifications_read():
    """
    POST /api/notifications/mark-all-read
    Marks all unread notifications belonging to the authenticated user as read in MySQL.
    Never deletes notification records.
    """
    user = _get_authenticated_user()
    if not user:
        return jsonify({'success': False, 'message': 'Authentication required.'}), 401

    now_dt = datetime.now(timezone.utc)
    unread_rows = Notification.query.filter(
        Notification.user_id == user.id,
        db.or_(Notification.read == False, Notification.is_read == False)
    ).all()

    for row in unread_rows:
        row.mark_as_read(now_dt)

    db.session.commit()

    buckets = fetch_user_notification_buckets(user.id)
    return jsonify({
        'success': True,
        'message': 'All notifications marked as read in database.',
        'read_at': now_dt.isoformat(),
        'unread_count': buckets['unread_count'],
        'history_count': buckets['history_count'],
        'unread_notifications': buckets['unread_notifications'],
        'notification_history': buckets['notification_history'],
    }), 200
