from datetime import datetime, timezone
import json
from database.db import db

class PastProject(db.Model):
    __tablename__ = 'past_projects'

    id = db.Column(db.Integer, primary_key=True)
    project_title = db.Column(db.Text, nullable=True)
    source_period = db.Column(db.String(50), nullable=False) # e.g. '2018-22', '2019-23', '2020-24', '2021-25', '2022-25', '2025-26'
    group_no = db.Column(db.String(50), nullable=True) # e.g. 'G1', 'G2'
    guide_name = db.Column(db.String(255), nullable=True) # e.g. 'Prof. Suresh C'
    broad_area = db.Column(db.String(150), nullable=True)
    department = db.Column(db.String(150), nullable=True)
    academic_year = db.Column(db.String(50), nullable=True)
    semester = db.Column(db.String(30), nullable=True)
    students_json = db.Column(db.Text, nullable=True)
    needs_manual_review = db.Column(db.Boolean, nullable=False, default=False)
    review_note = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def get_students(self):
        if not self.students_json:
            return []
        try:
            parsed = json.loads(self.students_json)
            return parsed if isinstance(parsed, list) else []
        except Exception:
            return []

    def to_dict(self):
        students = self.get_students()
        return {
            'id': self.id,
            'project_title': self.project_title,
            'source_period': self.source_period,
            'group_no': self.group_no,
            'guide_name': self.guide_name,
            'broad_area': self.broad_area,
            'domain': self.broad_area,
            'department': self.department,
            'academic_year': self.academic_year or self.source_period,
            'semester': self.semester,
            'students': students,
            'student_names': [s.get('name', '') for s in students if isinstance(s, dict) and s.get('name')],
            'student_usns': [s.get('usn', '') for s in students if isinstance(s, dict) and s.get('usn')],
            'needs_manual_review': bool(self.needs_manual_review),
            'review_note': self.review_note,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
