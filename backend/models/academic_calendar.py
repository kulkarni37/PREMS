from datetime import datetime, timezone
from database.db import db


class AcademicCalendarEvent(db.Model):
    __tablename__ = 'academic_calendar_events'

    id = db.Column(db.Integer, primary_key=True)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=True, index=True)
    coordinator_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)

    title = db.Column(db.String(180), nullable=False)
    event_type = db.Column(db.String(80), nullable=False)  # Project Registration, Team Formation, Domain Selection, Guide Allocation, Document Submission, Final Project Evaluation, etc.
    event_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.String(30), nullable=True)
    end_time = db.Column(db.String(30), nullable=True)

    phase_label = db.Column(db.String(60), nullable=True)   # Phase 1, Phase 2, General
    review_stage = db.Column(db.String(120), nullable=True) # Optional review stage link/label
    instructions = db.Column(db.Text, nullable=True)

    status = db.Column(db.String(50), nullable=False, default='Scheduled')  # Scheduled, Completed, Cancelled
    academic_year = db.Column(db.String(50), nullable=True, default='2026–27')

    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    coordinator = db.relationship('User', foreign_keys=[coordinator_id], lazy=True)
    department = db.relationship('Department', foreign_keys=[department_id], lazy=True)

    def to_calendar_dict(self):
        today = datetime.now().date()
        date_str = self.event_date.strftime('%Y-%m-%d') if self.event_date else ''
        formatted_date = self.event_date.strftime('%d %b %Y') if self.event_date else ''

        if self.start_time and self.end_time:
            time_label = f"{self.start_time} - {self.end_time}"
        elif self.start_time:
            time_label = self.start_time
        else:
            time_label = 'All Day'

        if self.status == 'Completed':
            computed_status = 'Completed'
        elif self.status == 'Cancelled':
            computed_status = 'Cancelled'
        elif self.event_date and self.event_date < today:
            computed_status = 'Completed'
        elif self.event_date and (self.event_date - today).days <= 7:
            computed_status = 'Approaching'
        else:
            computed_status = 'Upcoming'

        resolved_phase = (self.phase_label or '').strip() or 'General'

        return {
            'id': f"evt-{self.id}",
            'source': 'calendar_event',
            'event_id': self.id,
            'title': self.title,
            'type': self.event_type,
            'event_type': self.event_type,
            'event_date': date_str,
            'formatted_date': formatted_date,
            'start_time': self.start_time or '',
            'end_time': self.end_time or '',
            'time': time_label,
            'date': f"{formatted_date} • {time_label}" if formatted_date else time_label,
            'phase': resolved_phase,
            'phase_label': resolved_phase,
            'review_stage': self.review_stage or '',
            'description': self.instructions or '',
            'instructions': self.instructions or '',
            'status': computed_status,
            'raw_status': self.status,
            'academic_year': self.academic_year or '2026–27',
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }
