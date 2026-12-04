from datetime import datetime, timezone
from database.db import db

class Team(db.Model):
    __tablename__ = 'teams'

    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.String(50), unique=True, nullable=False, index=True)
    title = db.Column(db.String(255), nullable=True)
    domain = db.Column(db.String(150), nullable=True)
    leader_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    guide_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    status = db.Column(db.String(50), nullable=False, default='Active')
    current_stage = db.Column(db.String(50), nullable=False, default='Team Registration')
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    members = db.relationship('TeamMember', backref='team_obj', lazy=True, cascade="all, delete-orphan")
    documents = db.relationship('DocumentSubmission', backref='team_obj', lazy=True, cascade="all, delete-orphan")
    reviews = db.relationship('ReviewStatus', backref='team_obj', lazy=True, cascade="all, delete-orphan")

    def to_dict(self):
        from models.user import User
        from models.guide_allocation import GuideAllocation

        alloc_obj = GuideAllocation.query.filter_by(team_id=self.id).order_by(
            GuideAllocation.allocated_at.desc(), GuideAllocation.id.desc()
        ).first()

        eff_guide_id = None
        if alloc_obj and alloc_obj.status == 'ALLOCATED' and alloc_obj.guide_id:
            eff_guide_id = alloc_obj.guide_id
        elif (not alloc_obj or alloc_obj.status != 'PENDING') and self.guide_id:
            eff_guide_id = self.guide_id

        guide_user = User.query.get(eff_guide_id) if eff_guide_id else None
        guide_summary = None
        if guide_user:
            guide_summary = guide_user.to_dict()
            guide_summary['name'] = guide_user.full_name
            guide_summary['matched_preference'] = alloc_obj.matched_preference if alloc_obj else None
            guide_summary['allocation_status'] = alloc_obj.status if alloc_obj else 'ALLOCATED'

        eff_status = (
            'ALLOCATED'
            if guide_summary
            else (
                alloc_obj.status
                if alloc_obj
                else ('PENDING' if (self.domain and self.domain.strip()) else 'UNALLOCATED')
            )
        )

        return {
            'id': self.id,
            'team_id': self.team_id,
            'title': self.title or 'Untitled Project Team',
            'domain': self.domain,
            'leader_id': self.leader_id,
            'guide_id': guide_user.id if guide_user else None,
            'guide': guide_summary,
            'guide_name': guide_user.full_name if guide_user else None,
            'allocation_status': eff_status,
            'status': self.status,
            'current_stage': self.current_stage,
            'members': [m.to_dict() for m in self.members],
            'documents': [d.to_dict() for d in self.documents],
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class TeamMember(db.Model):
    __tablename__ = 'team_members'

    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey('teams.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    role_in_team = db.Column(db.String(20), nullable=False, default='MEMBER') # LEADER or MEMBER
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationship to user
    user = db.relationship('User', backref='team_membership', lazy=True)

    def to_dict(self):
        return {
            'id': self.id,
            'team_id': self.team_id,
            'user_id': self.user_id,
            'role_in_team': self.role_in_team,
            'student': self.user.to_dict() if self.user else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
