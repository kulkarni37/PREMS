from datetime import datetime, timezone
from database.db import db


class ActivityLog(db.Model):
    __tablename__ = 'activity_logs'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=True, index=True)
    team_id = db.Column(db.Integer, db.ForeignKey('teams.id', ondelete='CASCADE'), nullable=True, index=True)
    actor_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)

    action_type = db.Column(db.String(60), nullable=False)
    description = db.Column(db.Text, nullable=False)
    reference_key = db.Column(db.String(120), nullable=True, index=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    user = db.relationship('User', foreign_keys=[user_id], lazy=True)
    actor = db.relationship('User', foreign_keys=[actor_id], lazy=True)
    team = db.relationship('Team', foreign_keys=[team_id], lazy=True)

    def to_dict(self):
        return {
            'id': f"act-{self.id}",
            'activity_id': self.id,
            'user_id': self.user_id,
            'team_id': self.team_id,
            'actor_id': self.actor_id,
            'action_type': self.action_type,
            'text': self.description,
            'description': self.description,
            'reference_key': self.reference_key,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


def log_activity(action_type, description, user_id=None, team_id=None, actor_id=None, reference_key=None, created_at=None):
    """Appends a persistent activity audit log record to the current SQLAlchemy session."""
    entry = ActivityLog(
        user_id=user_id,
        team_id=team_id,
        actor_id=actor_id,
        action_type=action_type,
        description=description,
        reference_key=reference_key,
        created_at=created_at or datetime.now(timezone.utc),
    )
    db.session.add(entry)
    return entry
