"""
Faculty Roster CSV / Excel Import & Credential Dispatch Service.
Handles Google Forms & institutional spreadsheet column mapping, strict per-row validation,
MySQL Guide provisioning (users, user_roles, guide_specializations), SMTP email delivery,
and structured validation / email failure reporting.
"""
import csv
import io
import re
import secrets
from openpyxl import load_workbook

from constants.domains import FIXED_PROJECT_DOMAINS
from database.db import db
from models import Department, GuideSpecialization, Institution, User, UserRole
from services.email_service import EmailService

EMAIL_REGEX = re.compile(r'^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$')

VALID_DESIGNATION_KEYWORDS = (
    'professor',
    'lecturer',
    'faculty',
    'guide',
    'hod',
    'head of department',
    'dean',
    'principal',
    'director',
    'instructor',
    'teaching fellow',
    'associate',
    'assistant',
)

INVALID_DESIGNATION_KEYWORDS = (
    'student',
    'team leader',
    'team member',
    'intern',
    'admin',
    'administrator',
    'coordinator',
    'clerk',
)

DEPT_ALIASES = {
    'cs': 'CSE',
    'cse': 'CSE',
    'computer science': 'CSE',
    'computer science engineering': 'CSE',
    'computer science and engineering': 'CSE',
    'ec': 'ECE',
    'ece': 'ECE',
    'electronics': 'ECE',
    'electronics and communication': 'ECE',
    'electronics and communication engineering': 'ECE',
    'ee': 'EEE',
    'eee': 'EEE',
    'electrical': 'EEE',
    'electrical and electronics engineering': 'EEE',
    'is': 'ISE',
    'ise': 'ISE',
    'information science': 'ISE',
    'information science and engineering': 'ISE',
    'me': 'ME',
    'mech': 'ME',
    'mechanical': 'ME',
    'mechanical engineering': 'ME',
    'ce': 'CE',
    'civil': 'CE',
    'civil engineering': 'CE',
    'ai ml': 'AIML',
    'ai & ml': 'AIML',
    'aiml': 'AIML',
    'artificial intelligence and ml': 'AIML',
    'artificial intelligence & ml': 'AIML',
    'artificial intelligence and machine learning': 'AIML',
    'cse aiml': 'CSE-AIML',
    'cse ai & ml': 'CSE-AIML',
    'cse ds': 'CSE-DS',
    'data science': 'CSE-DS',
    'cse data science': 'CSE-DS',
    'cse iot': 'CSE-IOT-CS',
    'cse iot & cybersecurity': 'CSE-IOT-CS',
    'ash': 'ASH',
    'applied sciences and humanities': 'ASH',
    'mba': 'MBA',
    'mca': 'MCA',
}

DOMAIN_ALIASES = {
    'ai': 'Artificial Intelligence & Machine Learning',
    'ai & ml': 'Artificial Intelligence & Machine Learning',
    'ai ml': 'Artificial Intelligence & Machine Learning',
    'aiml': 'Artificial Intelligence & Machine Learning',
    'machine learning': 'Artificial Intelligence & Machine Learning',
    'artificial intelligence': 'Artificial Intelligence & Machine Learning',
    'data science': 'Data Science & Analytics',
    'data analytics': 'Data Science & Analytics',
    'cybersecurity': 'Cyber Security',
    'cyber security': 'Cyber Security',
    'web dev': 'Web Development',
    'web development': 'Web Development',
    'mobile app': 'Mobile Application Development',
    'mobile app development': 'Mobile Application Development',
    'android': 'Mobile Application Development',
    'cloud': 'Cloud Computing',
    'cloud computing': 'Cloud Computing',
    'iot': 'Internet of Things (IoT)',
    'internet of things': 'Internet of Things (IoT)',
    'blockchain': 'Blockchain Technology',
    'software engineering': 'Software Engineering',
    'networks': 'Computer Networks',
    'computer networks': 'Computer Networks',
    'dbms': 'Database Management Systems',
    'database': 'Database Management Systems',
    'devops': 'DevOps & Automation',
    'big data': 'Big Data',
    'computer vision': 'Computer Vision',
    'nlp': 'Natural Language Processing',
    'natural language processing': 'Natural Language Processing',
}


def normalize_header(raw_header):
    """Normalize CSV/Excel/Google Forms header to snake_case tokens without punctuation."""
    s = re.sub(r'[^a-z0-9]+', '_', str(raw_header or '').strip().lower())
    return s.strip('_')


def generate_temp_password():
    """Generate unambiguous, secure 12-char temporary password for new Faculty Guide accounts."""
    alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'
    return 'FAC@' + ''.join(secrets.choice(alphabet) for _ in range(8))


def parse_faculty_upload(filename, raw_bytes):
    """
    Parse uploaded .csv or .xlsx/.xlsm faculty roster into (headers, row_tuples).
    Each entry in row_tuples is (row_number, row_dict_with_raw_headers).
    """
    fname = (filename or '').lower().strip()
    if not raw_bytes:
        raise ValueError('Uploaded file is empty.')

    if fname.endswith('.csv'):
        text_data = None
        for encoding in ('utf-8-sig', 'utf-8', 'cp1252', 'latin-1'):
            try:
                text_data = raw_bytes.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text_data is None:
            text_data = raw_bytes.decode('utf-8-sig', errors='replace')

        lines = text_data.splitlines()
        if not lines:
            raise ValueError('CSV file contains no header or data rows.')

        sample = '\n'.join(lines[:10])
        delimiter = ','
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=',;\t|')
            delimiter = dialect.delimiter
        except csv.Error:
            if ';' in lines[0] and ',' not in lines[0]:
                delimiter = ';'
            elif '\t' in lines[0] and ',' not in lines[0]:
                delimiter = '\t'

        reader = csv.reader(io.StringIO(text_data), delimiter=delimiter)
        raw_headers = next(reader, None)
        if not raw_headers:
            raise ValueError('CSV file is missing a header row.')
        headers = [str(h or '').strip() for h in raw_headers]

        rows = []
        for idx, vals in enumerate(reader, start=2):
            if not vals or not any(str(v or '').strip() for v in vals):
                continue
            row_dict = {headers[i]: (vals[i] if i < len(vals) else '') for i in range(len(headers)) if headers[i]}
            rows.append((idx, row_dict))
        return [h for h in headers if h], rows

    if fname.endswith(('.xlsx', '.xlsm')):
        wb = load_workbook(io.BytesIO(raw_bytes), data_only=True)
        ws = wb.active
        header_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), tuple())
        headers = [str(v).strip() if v is not None else '' for v in header_row]
        if not any(headers):
            raise ValueError('Excel sheet is missing a header row in Row 1.')

        rows = []
        for idx, vals in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            row_dict = {
                headers[i]: (vals[i] if i < len(vals) else None)
                for i in range(len(headers))
                if headers[i]
            }
            if any(v is not None and str(v).strip() for v in row_dict.values()):
                rows.append((idx, row_dict))
        return [h for h in headers if h], rows

    if fname.endswith('.xls'):
        raise ValueError('Legacy .xls format is not supported. Please export as .csv or .xlsx from Google Sheets/Excel.')

    raise ValueError('Unsupported file format. Please upload a .csv or .xlsx file.')


def map_faculty_headers(headers):
    """
    Map arbitrary Google Forms or spreadsheet headers to canonical faculty fields.
    Returns dict {canonical_field: original_header_name}.
    """
    norm_to_raw = []
    for raw in headers:
        n = normalize_header(raw)
        if n:
            norm_to_raw.append((n, raw))

    def _find(exact_candidates, contains_rules=()):
        for cand in exact_candidates:
            for n, raw in norm_to_raw:
                if n == cand:
                    return raw
        for rule in contains_rules:
            for n, raw in norm_to_raw:
                if rule(n):
                    return raw
        return None

    return {
        'email': _find(
            (
                'email',
                'email_address',
                'official_email',
                'official_email_address',
                'faculty_email',
                'faculty_official_email',
                'guide_email',
                'email_id',
                'official_email_id',
                'mail_id',
                'mail',
                'e_mail',
                'username',
            ),
            (
                lambda n: 'email' in n,
                lambda n: 'mail_id' in n,
            ),
        ),
        'full_name': _find(
            (
                'full_name',
                'faculty_name',
                'faculty_full_name',
                'name',
                'name_of_faculty',
                'name_of_the_faculty',
                'guide_name',
                'staff_name',
                'teacher_name',
                'your_name',
                'enter_full_name',
                'enter_your_name',
            ),
            (
                lambda n: 'faculty' in n and 'name' in n and 'file' not in n,
                lambda n: 'full' in n and 'name' in n,
                lambda n: 'guide' in n and 'name' in n,
                lambda n: n.startswith('name_'),
            ),
        ),
        'faculty_id': _find(
            (
                'faculty_id',
                'employee_id',
                'emp_id',
                'staff_id',
                'id',
                'faculty_code',
                'employee_code',
                'fid',
            ),
            (
                lambda n: 'employee_id' in n or 'faculty_id' in n or 'staff_id' in n or 'emp_id' in n,
            ),
        ),
        'department': _find(
            (
                'department',
                'dept',
                'department_name',
                'department_code',
                'academic_department',
                'branch',
                'select_department',
            ),
            (
                lambda n: 'department' in n or n == 'dept' or n.startswith('dept_'),
            ),
        ),
        'designation': _find(
            (
                'designation',
                'title',
                'academic_designation',
                'current_designation',
                'position',
                'job_title',
                'role_designation',
            ),
            (
                lambda n: 'designation' in n,
            ),
        ),
        'specialization': _find(
            (
                'specialization',
                'primary_specialization',
                'area_of_specialization',
                'domain',
                'project_domain',
                'research_domain',
                'research_area',
                'preference_1',
                'pref_1',
                'domain_preference_1',
                'preferred_domain_1',
                'primary_domain',
                'expertise',
            ),
            (
                lambda n: 'specialization' in n and '2' not in n and '3' not in n,
                lambda n: 'preference_1' in n or 'pref_1' in n,
                lambda n: 'domain' in n and '2' not in n and '3' not in n,
            ),
        ),
        'preference_2': _find(
            ('preference_2', 'pref_2', 'domain_preference_2', 'preferred_domain_2', 'secondary_specialization', 'second_preference'),
            (lambda n: 'preference_2' in n or 'pref_2' in n or ('domain' in n and '2' in n),),
        ),
        'preference_3': _find(
            ('preference_3', 'pref_3', 'domain_preference_3', 'preferred_domain_3', 'third_preference'),
            (lambda n: 'preference_3' in n or 'pref_3' in n or ('domain' in n and '3' in n),),
        ),
        'max_team_capacity': _find(
            ('team_capacity', 'max_team_capacity', 'capacity', 'max_teams', 'teams_capacity'),
            (lambda n: 'capacity' in n,),
        ),
        'phone': _find(
            ('phone', 'phone_number', 'mobile', 'mobile_number', 'contact', 'contact_number'),
            (lambda n: 'phone' in n or 'mobile' in n,),
        ),
    }


def resolve_department(dept_raw, departments):
    """Resolve user-supplied department string against existing Department rows in MySQL."""
    if not dept_raw or not str(dept_raw).strip():
        return None
    raw = str(dept_raw).strip()
    low = raw.lower()
    norm = re.sub(r'[^a-z0-9]+', ' ', low.replace('&', ' and ')).strip()

    code_map = {d.department_code.strip().lower(): d for d in departments if d.department_code}
    name_map = {d.department_name.strip().lower(): d for d in departments if d.department_name}
    norm_map = {
        re.sub(r'[^a-z0-9]+', ' ', d.department_name.strip().lower().replace('&', ' and ')).strip(): d
        for d in departments
        if d.department_name
    }

    if low in code_map:
        return code_map[low]
    if low in name_map:
        return name_map[low]
    if norm in norm_map:
        return norm_map[norm]

    alias_code = DEPT_ALIASES.get(norm) or DEPT_ALIASES.get(low)
    if alias_code and alias_code.lower() in code_map:
        return code_map[alias_code.lower()]

    # Support formats like "CSE - Computer Science & Engineering" or "Computer Science & Engineering (CSE)"
    for token in re.split(r'[\s\-–—():,/]+', low):
        if token in code_map:
            return code_map[token]
    for d in departments:
        d_code = (d.department_code or '').strip().lower()
        d_name = (d.department_name or '').strip().lower()
        if d_name and d_name in low:
            return d
        if d_code and len(d_code) >= 3 and d_code == norm:
            return d
    return None


def resolve_domain(raw_domain):
    """Resolve a domain/specialization string to a canonical FIXED_PROJECT_DOMAINS entry when possible."""
    val = str(raw_domain or '').strip()
    if not val:
        return None
    low = val.lower()
    for d in FIXED_PROJECT_DOMAINS:
        if d.lower() == low:
            return d
    norm = re.sub(r'[^a-z0-9& ]+', ' ', low).strip()
    if norm in DOMAIN_ALIASES:
        return DOMAIN_ALIASES[norm]
    norm_amp = re.sub(r'[^a-z0-9]+', ' ', low.replace('&', ' ')).strip()
    if norm_amp in DOMAIN_ALIASES:
        return DOMAIN_ALIASES[norm_amp]
    for d in FIXED_PROJECT_DOMAINS:
        if low in d.lower() or d.lower() in low:
            return d
    return None


def validate_designation(raw_designation):
    """Validate optional faculty designation; returns (is_valid, normalized_value, error_reason)."""
    val = str(raw_designation or '').strip()
    if not val:
        return True, 'Faculty Guide', None
    low = val.lower()
    if any(bad in low for bad in INVALID_DESIGNATION_KEYWORDS) and not any(good in low for good in ('professor', 'lecturer', 'faculty', 'guide')):
        return False, None, f"Designation mismatch: '{val}' is not a valid faculty guide designation."
    if any(good in low for good in VALID_DESIGNATION_KEYWORDS):
        return True, val, None
    return False, None, f"Designation mismatch: '{val}' does not match an academic faculty title (e.g., Assistant Professor, Associate Professor, Professor)."


def _next_faculty_code(existing_codes):
    """Generate unique sequential PRMES-GDE-2026-XXX ID without colliding with existing records."""
    seq = User.query.filter_by(role='GUIDE').count() + 1
    while True:
        cand = f"PRMES-GDE-2026-{seq:03d}"
        if cand.upper() not in existing_codes:
            existing_codes.add(cand.upper())
            return cand
        seq += 1


def _sync_guide_specializations(guide_id, prefs):
    """Ensure 3 distinct FIXED_PROJECT_DOMAINS preferences exist in guide_specializations."""
    clean = []
    for p in prefs:
        if p and p in FIXED_PROJECT_DOMAINS and p not in clean:
            clean.append(p)
    for d in FIXED_PROJECT_DOMAINS:
        if len(clean) >= 3:
            break
        if d not in clean:
            clean.append(d)

    GuideSpecialization.query.filter_by(guide_id=guide_id).delete(synchronize_session=False)
    for idx, domain_name in enumerate(clean[:3], start=1):
        db.session.add(GuideSpecialization(guide_id=guide_id, domain_name=domain_name, preference_order=idx))
    return clean[0]


def process_faculty_import(filename, raw_bytes):
    """
    Validate, import/update faculty guide records into MySQL, dispatch invitation emails,
    and return a structured JSON-ready report dictionary + HTTP status code.
    """
    try:
        headers, parsed_rows = parse_faculty_upload(filename, raw_bytes)
    except ValueError as exc:
        return {'success': False, 'message': str(exc)}, 400
    except Exception as exc:
        return {'success': False, 'message': f'Unable to parse uploaded file: {str(exc)}'}, 400

    col_map = map_faculty_headers(headers)
    missing_cols = []
    if not col_map['full_name']:
        missing_cols.append('Faculty Name / Full Name')
    if not col_map['email']:
        missing_cols.append('Email / Official Email')

    if missing_cols and not parsed_rows:
        return {
            'success': False,
            'message': f"Required column header(s) not found: {', '.join(missing_cols)}. Detected headers: {', '.join(headers) or 'None'}.",
            'detectedColumns': col_map,
            'missingColumns': missing_cols,
        }, 400

    departments = Department.query.all()
    default_dept = next((d for d in departments if (d.department_code or '').upper() == 'CSE'), None) or (departments[0] if departments else None)
    inst = Institution.query.first()
    college_name = inst.institution_name if inst else 'Guru Nanak Dev Engineering College, Bidar'

    existing_codes = {
        u.student_id.strip().upper(): u.email.strip().lower()
        for u in User.query.filter(User.student_id.isnot(None)).all()
        if u.student_id and u.email
    }

    records_found = len(parsed_rows)
    if records_found == 0:
        return {
            'success': False,
            'message': 'The uploaded file has column headers but contains 0 faculty data rows.',
            'detectedColumns': col_map,
        }, 400

    seen_emails = {}
    invalid_rows = []
    email_failures = []
    created_accounts = []
    updated_accounts = []
    new_faculty = 0
    updated_faculty = 0
    emails_sent = 0
    emails_failed = 0

    def _cell(row_dict, field):
        hdr = col_map.get(field)
        if not hdr:
            return ''
        val = row_dict.get(hdr)
        return str(val).strip() if val is not None else ''

    for row_num, row_dict in parsed_rows:
        raw_name = _cell(row_dict, 'full_name')
        raw_email = _cell(row_dict, 'email').lower()
        raw_dept = _cell(row_dict, 'department')
        raw_desig = _cell(row_dict, 'designation')
        raw_id = _cell(row_dict, 'faculty_id').upper()
        raw_spec = _cell(row_dict, 'specialization')
        raw_pref2 = _cell(row_dict, 'preference_2')
        raw_pref3 = _cell(row_dict, 'preference_3')
        raw_cap = _cell(row_dict, 'max_team_capacity')
        raw_phone = _cell(row_dict, 'phone')

        row_errors = []
        if missing_cols:
            row_errors.append(f"Missing column header(s): {', '.join(missing_cols)}.")
        if not raw_name and not col_map['full_name'] is None:
            row_errors.append('Missing required field: Faculty Full Name.')
        if not raw_email and not col_map['email'] is None:
            row_errors.append('Missing required field: Email Address.')
        elif raw_email and not EMAIL_REGEX.match(raw_email):
            row_errors.append(f"Invalid email format '{raw_email}'.")

        if raw_email:
            if raw_email in seen_emails:
                row_errors.append(f"Duplicate email '{raw_email}' in file (already appears on row {seen_emails[raw_email]}).")
            else:
                seen_emails[raw_email] = row_num

        dept_obj = None
        if raw_dept:
            dept_obj = resolve_department(raw_dept, departments)
            if not dept_obj:
                row_errors.append(f"Invalid department '{raw_dept}' (does not match any department in PRMES).")
        else:
            dept_obj = default_dept

        desig_ok, normalized_desig, desig_err = validate_designation(raw_desig)
        if not desig_ok:
            row_errors.append(desig_err)

        cap_val = 3
        if raw_cap:
            try:
                parsed_cap = int(float(raw_cap))
                if parsed_cap < 1 or parsed_cap > 3:
                    row_errors.append(f"Invalid team capacity '{raw_cap}' (allowed range: 1 to 3).")
                else:
                    cap_val = parsed_cap
            except ValueError:
                row_errors.append(f"Invalid numeric team capacity '{raw_cap}'.")

        existing_user = User.query.filter_by(email=raw_email).first() if raw_email else None
        if existing_user and not (existing_user.role == 'GUIDE' or existing_user.has_role('GUIDE')):
            row_errors.append(
                f"Email '{raw_email}' is already registered as '{existing_user.role}' and cannot be overwritten."
            )

        if raw_id:
            owner_email = existing_codes.get(raw_id)
            if owner_email and owner_email != raw_email:
                row_errors.append(
                    f"Duplicate Employee/Faculty ID '{raw_id}' is already assigned to '{owner_email}'."
                )

        if row_errors:
            invalid_rows.append({
                'rowNumber': row_num,
                'fullName': raw_name or '—',
                'email': raw_email or '—',
                'department': raw_dept or '—',
                'reason': ' '.join(row_errors),
            })
            continue

        # Build specialization preferences (supports comma-separated lists in specialization cell)
        spec_parts = [p.strip() for p in re.split(r'[,;|]+', raw_spec) if p.strip()] if raw_spec else []
        p1 = resolve_domain(spec_parts[0]) if len(spec_parts) > 0 else None
        p2 = resolve_domain(raw_pref2) or (resolve_domain(spec_parts[1]) if len(spec_parts) > 1 else None)
        p3 = resolve_domain(raw_pref3) or (resolve_domain(spec_parts[2]) if len(spec_parts) > 2 else None)

        dept_name = dept_obj.department_name if dept_obj else 'Computer Science & Engineering'
        dept_id = dept_obj.id if dept_obj else None

        if existing_user:
            existing_user.full_name = raw_name
            existing_user.designation = normalized_desig
            existing_user.department_id = dept_id
            existing_user.department = dept_name
            if raw_phone:
                existing_user.phone = raw_phone
            if raw_cap:
                existing_user.max_team_capacity = cap_val
            if raw_id:
                existing_user.student_id = raw_id
                existing_codes[raw_id] = raw_email
            if p1 or p2 or p3 or not existing_user.specialization:
                chosen_p1 = _sync_guide_specializations(existing_user.id, [p1, p2, p3])
                existing_user.specialization = chosen_p1
            elif raw_spec and not existing_user.specialization:
                existing_user.specialization = raw_spec

            db.session.commit()
            updated_faculty += 1
            updated_accounts.append({
                'rowNumber': row_num,
                'userId': existing_user.id,
                'fullName': existing_user.full_name,
                'email': existing_user.email,
                'employeeId': existing_user.student_id,
                'department': existing_user.department,
                'designation': existing_user.designation,
                'emailStatus': existing_user.invite_email_status or 'Existing Account',
            })
            continue

        assigned_code = raw_id if raw_id else _next_faculty_code(set(existing_codes.keys()))
        existing_codes[assigned_code.upper()] = raw_email
        temp_password = generate_temp_password()

        guide_user = User(
            role='GUIDE',
            student_id=assigned_code,
            full_name=raw_name,
            email=raw_email,
            phone=raw_phone or None,
            institution_id=inst.id if inst else (dept_obj.institution_id if dept_obj else None),
            department_id=dept_id,
            college=college_name,
            department=dept_name,
            designation=normalized_desig,
            specialization=p1 or (raw_spec or FIXED_PROJECT_DOMAINS[0]),
            max_team_capacity=cap_val,
            status='Active',
            invite_email_status='Pending',
        )
        guide_user.set_password(temp_password)
        db.session.add(guide_user)
        db.session.flush()
        db.session.add(UserRole(user_id=guide_user.id, role='GUIDE'))
        chosen_p1 = _sync_guide_specializations(guide_user.id, [p1, p2, p3])
        guide_user.specialization = chosen_p1
        db.session.commit()

        new_faculty += 1

        email_sent, smtp_err = EmailService.send_faculty_credentials_email(
            to_email=guide_user.email,
            full_name=guide_user.full_name,
            faculty_id=guide_user.student_id,
            temp_password=temp_password,
            department_name=guide_user.department,
            designation=guide_user.designation,
            college=college_name,
        )

        if email_sent:
            guide_user.invite_email_status = 'Sent'
            db.session.commit()
            emails_sent += 1
            created_accounts.append({
                'rowNumber': row_num,
                'userId': guide_user.id,
                'fullName': guide_user.full_name,
                'email': guide_user.email,
                'employeeId': guide_user.student_id,
                'department': guide_user.department,
                'designation': guide_user.designation,
                'emailStatus': 'Sent',
            })
        else:
            guide_user.invite_email_status = 'Delivery Failed'
            db.session.commit()
            emails_failed += 1
            email_failures.append({
                'rowNumber': row_num,
                'userId': guide_user.id,
                'fullName': guide_user.full_name,
                'email': guide_user.email,
                'employeeId': guide_user.student_id,
                'department': guide_user.department,
                'reason': smtp_err or 'SMTP delivery failed.',
            })
            created_accounts.append({
                'rowNumber': row_num,
                'userId': guide_user.id,
                'fullName': guide_user.full_name,
                'email': guide_user.email,
                'employeeId': guide_user.student_id,
                'department': guide_user.department,
                'designation': guide_user.designation,
                'emailStatus': 'Delivery Failed',
            })

    summary_msg = (
        f"Processed {records_found} row(s): {new_faculty} created, "
        f"{updated_faculty} updated, {len(invalid_rows)} invalid"
    )
    if new_faculty > 0:
        summary_msg += f" | Credentials emailed: {emails_sent} sent, {emails_failed} failed"
    summary_msg += "."

    return {
        'success': True,
        'message': summary_msg,
        'stats': {
            'recordsFound': records_found,
            'newFaculty': new_faculty,
            'updatedFaculty': updated_faculty,
            'invalidRecords': len(invalid_rows),
            'emailsSent': emails_sent,
            'emailsFailed': emails_failed,
        },
        'detectedColumns': col_map,
        'missingColumns': missing_cols,
        'invalidRows': invalid_rows,
        'emailFailures': email_failures,
        'createdAccounts': created_accounts,
        'updatedAccounts': updated_accounts,
    }, 200


def resend_faculty_invite(user_id):
    """
    Generate a fresh temporary password, re-hash and save on the Faculty Guide record,
    and attempt SMTP email delivery. Never reports Sent unless SMTP delivery succeeds.
    """
    guide = User.query.get(user_id)
    if not guide or not (guide.role == 'GUIDE' or guide.has_role('GUIDE')):
        return {'success': False, 'message': 'Faculty Guide account not found.'}, 404

    temp_password = generate_temp_password()
    guide.set_password(temp_password)
    guide.invite_email_status = 'Pending'
    db.session.commit()

    email_sent, smtp_err = EmailService.send_faculty_credentials_email(
        to_email=guide.email,
        full_name=guide.full_name,
        faculty_id=guide.student_id,
        temp_password=temp_password,
        department_name=guide.department,
        designation=guide.designation or 'Faculty Guide',
        college=guide.college,
    )

    if email_sent:
        guide.invite_email_status = 'Sent'
        db.session.commit()
        return {
            'success': True,
            'email_sent': True,
            'email_delivery_status': 'Sent',
            'user_id': guide.id,
            'message': f"Temporary login credentials resent successfully to {guide.email}.",
        }, 200

    guide.invite_email_status = 'Delivery Failed'
    db.session.commit()
    return {
        'success': False,
        'email_sent': False,
        'email_delivery_status': 'Delivery Failed',
        'user_id': guide.id,
        'message': f"Failed to send email to {guide.email}: {smtp_err}",
    }, 502
