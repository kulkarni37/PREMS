from flask import Blueprint, jsonify
from routes.coordinator_routes import (
    _build_unified_calendar_events,
    manage_calendar_events,
    manage_single_calendar_event,
)

calendar_bp = Blueprint('calendar', __name__, url_prefix='/api')


@calendar_bp.route('/calendar-events', methods=['GET', 'POST'])
def shared_calendar_events():
    """
    Shared centralized Academic Calendar & Timeline endpoint across all PRMES portals.
    GET: Returns all chronological AcademicCalendarEvent + ReviewSchedule records from MySQL.
    POST: Delegated to strict Admin/Coordinator handler (401/403 for Student/Team Leader/Guide).
    """
    return manage_calendar_events()


@calendar_bp.route('/calendar-events/<int:event_id>', methods=['PUT', 'DELETE'])
def shared_single_calendar_event(event_id):
    """
    PUT/DELETE centralized calendar event; restricted strictly to Admin/Coordinator roles.
    """
    return manage_single_calendar_event(event_id)
