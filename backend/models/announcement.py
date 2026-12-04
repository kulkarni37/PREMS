from datetime import datetime, timezone
from database.db import db


class Announcement(db.Model):
    __tablename__ = 'announcements'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    message = db.Column(db.Text, nullable=False)
    audience = db.Column(db.String(120), nullable=False, default='All Students & Faculty')
    priority = db.Column(db.String(30), nullable=False, default='Normal')
    status = db.Column(db.String(30), nullable=False, default='Published')
    created_by = db.Column(db.String(150), nullable=True)
    creator_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        ts = self.created_at
        if ts and ts.tzinfo is None:
            iso_val = ts.replace(tzinfo=timezone.utc).isoformat()
        else:
            iso_val = ts.isoformat() if ts else None
        return {
            'id': self.id,
            'title': self.title,
            'message': self.message,
            'audience': self.audience,
            'priority': self.priority,
            'status': self.status,
            'created_by': self.created_by or 'System Administrator',
            'creator_id': self.creator_id,
            'created_at': iso_val,
            'date': ts.strftime('%d %b %Y, %I:%M %p') if ts else '',
        }
