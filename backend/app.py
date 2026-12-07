import os
import sys
from flask import Flask, jsonify
from flask_cors import CORS
from config import Config
from database.db import db
from services.email_service import init_mail
from routes.auth_routes import auth_bp
from routes.student_routes import student_bp
from routes.admin_routes import admin_bp
from routes.guide_routes import guide_bp
from routes.coordinator_routes import coordinator_bp
from routes.notification_routes import notification_bp
from routes.calendar_routes import calendar_bp
from routes.hod_routes import hod_bp
from models import User, Institution, Department, UserRole, ReviewSchedule, AcademicCalendarEvent, ActivityLog, Announcement

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    # Enable CORS for frontend integration
    frontend_origins = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_URL",
        "http://localhost:5173"
    ).split(",")
    if origin.strip()
]

    CORS(
        app,
        resources={
            r"/api/*": {"origins": frontend_origins},
            r"/uploads/*": {"origins": frontend_origins},
        },
        allow_headers=[
            "Content-Type",
            "Authorization",
            "X-User-Email",
            "X-Admin-ID",
            "Range",
        ],
        expose_headers=[
            "Content-Type",
            "Content-Disposition",
            "Content-Length",
            "Content-Range",
            "Accept-Ranges",
            "X-Error-Code",
        ],
    )

    # Initialize extensions
    db.init_app(app)
    init_mail(app)

    # Register Blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(guide_bp)
    app.register_blueprint(coordinator_bp)
    app.register_blueprint(notification_bp)
    app.register_blueprint(calendar_bp)
    app.register_blueprint(hod_bp)

    @app.route('/api/health', methods=['GET'])
    def health_check():
        """Lightweight API + MySQL database connection health check."""
        import time
        from sqlalchemy import text
        try:
            t0 = time.perf_counter()
            db.session.execute(text('SELECT 1'))
            db_name = db.session.execute(text('SELECT DATABASE()')).scalar()
            ping_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))
            return jsonify({
                'success': True,
                'api': 'Operational',
                'database': 'Connected',
                'database_name': db_name,
                'ping_ms': ping_ms,
            }), 200
        except Exception as exc:
            return jsonify({
                'success': False,
                'api': 'Operational',
                'database': 'Disconnected',
                'message': f'MySQL database connection error: {str(exc)}',
            }), 503

    @app.route('/uploads/<path:filename>', methods=['GET', 'HEAD'])
    @app.route('/api/uploads/<path:filename>', methods=['GET', 'HEAD'])
    def serve_uploads(filename):
        from services.document_service import resolve_upload_path, build_document_response

        uploads_dir = os.path.join(app.root_path, 'uploads')
        full_path, resolved_name = resolve_upload_path(uploads_dir, filename)
        return build_document_response(full_path, download_name=resolved_name)

    # Create tables & migrate missing columns safely
    with app.app_context():
        try:
            db.create_all()
            # Ensure profile_photo column exists in users table
            from sqlalchemy import inspect, text
            inspector = inspect(db.engine)
            if 'users' in inspector.get_table_names():
                cols = [c['name'] for c in inspector.get_columns('users')]
                if 'profile_photo' not in cols:
                    db.session.execute(text("ALTER TABLE users ADD COLUMN profile_photo VARCHAR(255) NULL"))
                    db.session.commit()
                if 'must_change_password' not in cols:
                    db.session.execute(text("ALTER TABLE users ADD COLUMN must_change_password TINYINT(1) NOT NULL DEFAULT 0"))
                    db.session.commit()
                if 'invite_email_status' not in cols:
                    db.session.execute(text("ALTER TABLE users ADD COLUMN invite_email_status VARCHAR(60) NULL"))
                    db.session.commit()
            if 'review_statuses' in inspector.get_table_names():
                cols = [c['name'] for c in inspector.get_columns('review_statuses')]
                if 'phase_number' not in cols:
                    db.session.execute(text("ALTER TABLE review_statuses ADD COLUMN phase_number INT NOT NULL DEFAULT 1"))
                    db.session.commit()
            if 'notifications' in inspector.get_table_names():
                notif_cols = [c['name'] for c in inspector.get_columns('notifications')]
                migrated_notifs = False
                if 'is_read' not in notif_cols:
                    db.session.execute(text("ALTER TABLE notifications ADD COLUMN is_read TINYINT(1) NOT NULL DEFAULT 0"))
                    db.session.execute(text("UPDATE notifications SET is_read = COALESCE(`read`, 0)"))
                    migrated_notifs = True
                if 'read_at' not in notif_cols:
                    db.session.execute(text("ALTER TABLE notifications ADD COLUMN read_at DATETIME NULL"))
                    db.session.execute(text("UPDATE notifications SET read_at = created_at WHERE COALESCE(`read`, 0) = 1 AND read_at IS NULL"))
                    migrated_notifs = True
                if 'notif_type' not in notif_cols:
                    db.session.execute(text("ALTER TABLE notifications ADD COLUMN notif_type VARCHAR(50) NULL"))
                    migrated_notifs = True
                if 'sender_name' not in notif_cols:
                    db.session.execute(text("ALTER TABLE notifications ADD COLUMN sender_name VARCHAR(120) NULL"))
                    migrated_notifs = True
                if migrated_notifs:
                    db.session.commit()
            if 'past_projects' in inspector.get_table_names():
                pp_cols = inspector.get_columns('past_projects')
                pp_col_names = {c['name'] for c in pp_cols}
                title_col = next((c for c in pp_cols if c['name'] == 'project_title'), None)
                migrated_pp = False
                if title_col and not title_col.get('nullable', True):
                    db.session.execute(text("ALTER TABLE past_projects MODIFY COLUMN project_title TEXT NULL"))
                    migrated_pp = True
                for col_name, col_ddl in [
                    ('broad_area', 'VARCHAR(150) NULL'),
                    ('department', 'VARCHAR(150) NULL'),
                    ('academic_year', 'VARCHAR(50) NULL'),
                    ('semester', 'VARCHAR(30) NULL'),
                    ('students_json', 'TEXT NULL'),
                    ('needs_manual_review', 'TINYINT(1) NOT NULL DEFAULT 0'),
                    ('review_note', 'VARCHAR(255) NULL'),
                ]:
                    if col_name not in pp_col_names:
                        db.session.execute(text(f"ALTER TABLE past_projects ADD COLUMN {col_name} {col_ddl}"))
                        migrated_pp = True
                if migrated_pp:
                    db.session.commit()
            if os.getenv('SEED_DEMO_DATA', 'false').lower() == 'true':
                seed_default_hierarchy()
            # Seed 5-Year Past Project Repository from Excel
            from services.past_project_service import seed_past_projects_from_excel
            if os.getenv('SEED_PAST_PROJECTS', 'false').lower() == 'true':
                seed_past_projects_from_excel()
        except Exception as e:
            err_str = str(e)
            print("\n" + "=" * 70)
            print("[DATABASE WARNING / NOTICE]")
            if "1049" in err_str or "Unknown database" in err_str:
                print("The MySQL database 'prmes' does not exist yet.")
                print("Please execute the following command in MySQL to create it:")
                print("\n    CREATE DATABASE prmes;\n")
            else:
                print(f"MySQL Database connection error: {e}")
                print("Please check your DATABASE_URL credentials in backend/.env file.")
            print("=" * 70 + "\n")

    @app.errorhandler(413)
    def handle_request_entity_too_large(e):
        max_mb = app.config.get('MAX_DOCUMENT_UPLOAD_MB', 20)
        return jsonify({
            'success': False,
            'message': f"File size exceeds the maximum upload limit of {max_mb}MB."
        }), 413

    return app

def seed_default_hierarchy():
    """
    Seeds default Institution (GNDEC), Department (CSE), Admin, Coordinator, Guide, & Student accounts if explicitly enabled.
    """
    inst = Institution.query.filter_by(institution_code='GNDEC').first()
    if not inst:
        inst = Institution(
            institution_name='Guru Nanak Dev Engineering College, Bidar',
            institution_code='GNDEC',
            official_email='info@gndec.edu.in',
            phone='08482226148',
            address='Mailoor Road, Bidar, Karnataka',
            city='Bidar',
            state='Karnataka',
            country='India',
            status='Active'
        )
        db.session.add(inst)
        db.session.flush()

    dept = Department.query.filter_by(department_code='CSE').first()
    if not dept:
        dept = Department(
            institution_id=inst.id,
            department_name='Computer Science & Engineering',
            department_code='CSE'
        )
        db.session.add(dept)
        db.session.flush()

    default_admin_id = "PRMES-ADM-2026-0001"
    admin_email = "admin@gndec.edu.in"
    existing_admin = User.query.filter_by(email=admin_email).first()
    if not existing_admin:
        admin_user = User(
            role='ADMIN',
            student_id=default_admin_id,
            full_name="System Administrator",
            email=admin_email,
            phone="9876543211",
            institution_id=inst.id,
            department_id=dept.id,
            college="Guru Nanak Dev Engineering College, Bidar",
            department="Computer Science & Engineering"
        )
        admin_user.set_password("AdminPass123!")
        db.session.add(admin_user)
        db.session.flush()

    # Sync UserRole for all existing users in MySQL
    all_users = User.query.all()
    for u in all_users:
        if u.role and not UserRole.query.filter_by(user_id=u.id, role=u.role).first():
            db.session.add(UserRole(user_id=u.id, role=u.role))

    db.session.commit()
    print(f"[DB SEED] PRMES MySQL Hierarchy initialized for {inst.institution_name}")



if __name__ == '__main__':
    app = create_app()
    port = int(os.getenv('PORT', 5000))
    debug_mode = os.getenv('FLASK_DEBUG', 'False').lower() == 'true'

    print(
        f"\n[SERVER] PRMES Flask Backend starting "
        f"on port {port} | Debug: {debug_mode}\n"
    )

    app.run(
        host='0.0.0.0',
        port=port,
        debug=debug_mode
    )
