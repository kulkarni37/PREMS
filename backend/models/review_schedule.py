from datetime import datetime, timezone
from database.db import db

class ReviewSchedule(db.Model):
    __tablename__ = 'review_schedules'

    id = db.Column(db.Integer, primary_key=True)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=True, index=True)
    coordinator_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)

    phase_number = db.Column(db.Integer, nullable=False) # 1 or 2
    review_number = db.Column(db.Integer, nullable=False) # 1 or 2
    stage_name = db.Column(db.String(150), nullable=False)
    document_requirement = db.Column(db.String(255), nullable=True)

    review_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.String(30), nullable=False)
    end_time = db.Column(db.String(30), nullable=False)

    panel_name = db.Column(db.String(150), nullable=True)
    panel_members = db.Column(db.Text, nullable=False)
    instructions = db.Column(db.Text, nullable=True)

    status = db.Column(db.String(50), nullable=False, default='Scheduled') # Scheduled, Active, Completed, Cancelled
    academic_year = db.Column(db.String(50), nullable=True, default='2026–27')

    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    coordinator = db.relationship('User', foreign_keys=[coordinator_id], lazy=True)
    department = db.relationship('Department', foreign_keys=[department_id], lazy=True)

    def to_dict(self):
        from models.team import Team
        coordinator_name = self.coordinator.full_name if self.coordinator else 'Department Coordinator'
        
        # Calculate dynamic teams count assigned to this review
        try:
            teams_count = Team.query.filter_by(status='Active').count()
            if teams_count == 0:
                teams_count = Team.query.count()
        except Exception:
            teams_count = 0

        date_str = self.review_date.strftime('%Y-%m-%d') if self.review_date else ''
        formatted_date = self.review_date.strftime('%d %b %Y') if self.review_date else ''

        return {
            'id': self.id,
            'department_id': self.department_id,
            'coordinator_id': self.coordinator_id,
            'coordinator_name': coordinator_name,
            'phase_number': self.phase_number,
            'review_number': self.review_number,
            'stage': self.stage_name,
            'stage_name': self.stage_name,
            'document_requirement': self.document_requirement or '',
            'date': formatted_date or date_str,
            'review_date': date_str,
            'formatted_date': formatted_date,
            'start_time': self.start_time,
            'end_time': self.end_time,
            'time': f"{self.start_time} - {self.end_time}",
            'panel': self.panel_name or self.panel_members,
            'panel_name': self.panel_name or '',
            'panel_members': self.panel_members,
            'instructions': self.instructions or '',
            'status': self.status,
            'teamsCount': teams_count,
            'academic_year': self.academic_year or '2026–27',
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
