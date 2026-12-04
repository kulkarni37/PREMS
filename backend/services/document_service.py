import io
import logging
import os
import re
import zipfile
from urllib.parse import unquote

import PyPDF2
from flask import Response, jsonify, request

from models import Team, TeamMember, GuideAllocation, User


DOC_UPLOAD_RULES = {
    'Synopsis': {
        'label': 'Synopsis',
        'allowed_exts': ('.pdf', '.doc', '.docx'),
        'error_msg': 'Invalid file format. Please upload Synopsis in PDF, DOC or DOCX format.',
    },
    'Phase1_Report': {
        'label': 'Project Report',
        'allowed_exts': ('.pdf', '.doc', '.docx'),
        'error_msg': 'Invalid file format. Please upload Project Report in PDF, DOC or DOCX format.',
    },
    'Review1_Report': {
        'label': 'Project Report',
        'allowed_exts': ('.pdf', '.doc', '.docx'),
        'error_msg': 'Invalid file format. Please upload Project Report in PDF, DOC or DOCX format.',
    },
    'Project_Report': {
        'label': 'Project Report',
        'allowed_exts': ('.pdf', '.doc', '.docx'),
        'error_msg': 'Invalid file format. Please upload Project Report in PDF, DOC or DOCX format.',
    },
    'Phase1_PPT': {
        'label': 'Project PPT',
        'allowed_exts': ('.ppt', '.pptx'),
        'error_msg': 'Invalid file format. Please upload your Project PPT in PPT or PPTX format.',
    },
    'Review1_PPT': {
        'label': 'Project PPT',
        'allowed_exts': ('.ppt', '.pptx'),
        'error_msg': 'Invalid file format. Please upload your Project PPT in PPT or PPTX format.',
    },
    'Project_PPT': {
        'label': 'Project PPT',
        'allowed_exts': ('.ppt', '.pptx'),
        'error_msg': 'Invalid file format. Please upload your Project PPT in PPT or PPTX format.',
    },
    'Phase2_Review1_PPT': {
        'label': 'Project PPT',
        'allowed_exts': ('.ppt', '.pptx'),
        'error_msg': 'Invalid file format. Please upload your Project PPT in PPT or PPTX format.',
    },
    'Phase2_PPT': {
        'label': 'Project PPT',
        'allowed_exts': ('.ppt', '.pptx'),
        'error_msg': 'Invalid file format. Please upload your Project PPT in PPT or PPTX format.',
    },
    'Final_Project_Report': {
        'label': 'Final Project Report',
        'allowed_exts': ('.pdf', '.doc', '.docx'),
        'error_msg': 'Invalid file format. Please upload Final Project Report in PDF, DOC or DOCX format.',
    },
    'Phase2_Final_Report': {
        'label': 'Final Project Report',
        'allowed_exts': ('.pdf', '.doc', '.docx'),
        'error_msg': 'Invalid file format. Please upload Final Project Report in PDF, DOC or DOCX format.',
    },
    'Final_Report': {
        'label': 'Final Project Report',
        'allowed_exts': ('.pdf', '.doc', '.docx'),
        'error_msg': 'Invalid file format. Please upload Final Project Report in PDF, DOC or DOCX format.',
    },
    'Final_Project_PPT': {
        'label': 'Final Project PPT',
        'allowed_exts': ('.ppt', '.pptx'),
        'error_msg': 'Invalid file format. Please upload Final Project PPT in PPT or PPTX format.',
    },
    'Phase2_Final_PPT': {
        'label': 'Final Project PPT',
        'allowed_exts': ('.ppt', '.pptx'),
        'error_msg': 'Invalid file format. Please upload Final Project PPT in PPT or PPTX format.',
    },
    'Final_PPT': {
        'label': 'Final Project PPT',
        'allowed_exts': ('.ppt', '.pptx'),
        'error_msg': 'Invalid file format. Please upload Final Project PPT in PPT or PPTX format.',
    },
}

OLE2_MAGIC = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'
ZIP_MAGIC = b'PK\x03\x04'


def validate_document_upload(doc_type, raw_filename, file_bytes, content_type='', max_bytes=20 * 1024 * 1024):
    """
    Validates document extension, file size, MIME type, and actual binary magic/container
    structure before saving a student submission.
    Returns (True, safe_filename, None) or (False, None, error_message).
    """
    rule = DOC_UPLOAD_RULES.get(doc_type)
    if not rule:
        return False, None, f"Invalid document type '{doc_type}'."

    safe_name = os.path.basename((raw_filename or '').replace('\\', '/')).strip()
    if not safe_name:
        return False, None, 'A valid document filename is required.'

    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in rule['allowed_exts']:
        return False, None, rule['error_msg']

    if not file_bytes or len(file_bytes) == 0:
        return False, None, 'Uploaded file is empty (0 bytes). Please upload a valid document.'

    if max_bytes and len(file_bytes) > max_bytes:
        max_mb = max(1, int(round(max_bytes / (1024 * 1024))))
        return False, None, f"File size exceeds the maximum upload limit of {max_mb}MB."

    ct_lower = (content_type or '').split(';')[0].strip().lower()
    disallowed_prefixes = ('image/', 'video/', 'audio/', 'text/')
    if ct_lower and any(ct_lower.startswith(p) for p in disallowed_prefixes):
        return False, None, rule['error_msg']

    if ext == '.pdf':
        is_valid_pdf, pdf_err = validate_pdf_bytes(file_bytes)
        if not is_valid_pdf:
            return False, None, f"{rule['error_msg']} ({pdf_err})"
    elif ext in ('.docx', '.pptx'):
        if not file_bytes.startswith(ZIP_MAGIC):
            return False, None, rule['error_msg']
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes), 'r') as zf:
                names = set(zf.namelist())
        except Exception:
            return False, None, rule['error_msg']

        if '[Content_Types].xml' not in names:
            return False, None, rule['error_msg']
        expected_dir = 'word/' if ext == '.docx' else 'ppt/'
        if not any(name.startswith(expected_dir) for name in names):
            return False, None, rule['error_msg']
    elif ext in ('.doc', '.ppt'):
        if not file_bytes.startswith(OLE2_MAGIC):
            return False, None, rule['error_msg']
        word_marker = 'WordDocument'.encode('utf-16-le')
        ppt_marker = 'PowerPoint Document'.encode('utf-16-le')
        if ext == '.doc' and ppt_marker in file_bytes and word_marker not in file_bytes:
            return False, None, rule['error_msg']
        if ext == '.ppt' and word_marker in file_bytes and ppt_marker not in file_bytes:
            return False, None, rule['error_msg']

    return True, safe_name, None


MIME_BY_EXT = {
    '.pdf': 'application/pdf',
    '.ppt': 'application/vnd.ms-powerpoint',
    '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    '.doc': 'application/msword',
    '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.gif': 'image/gif',
    '.webp': 'image/webp',
}


def validate_pdf_bytes(raw_bytes):
    """
    Verifies that raw_bytes represent a non-empty, structurally valid PDF document.
    Checks both the '%PDF-' header and actual PDF structure via PyPDF2 so mock/corrupted
    files (e.g., 35-byte '%PDF-1.4 Mock ...' strings) are rejected cleanly.
    Returns (True, None) if valid, or (False, error_message) otherwise.
    """
    if not raw_bytes:
        return False, 'The PDF file is empty (0 bytes) and cannot be rendered.'

    head_slice = raw_bytes[:1024].lstrip()
    if not head_slice.startswith(b'%PDF-'):
        return False, 'The file does not begin with a valid %PDF- header and appears corrupted or misnamed.'

    pypdf_logger = logging.getLogger('PyPDF2')
    prev_level = pypdf_logger.level
    pypdf_logger.setLevel(logging.ERROR)
    try:
        reader = PyPDF2.PdfReader(io.BytesIO(raw_bytes), strict=False)
        if len(reader.pages) < 1:
            return False, 'The PDF file contains zero readable pages and appears corrupted.'
    except Exception:
        return False, 'The PDF file structure is corrupted or incomplete (missing objects/%%EOF).'
    finally:
        pypdf_logger.setLevel(prev_level)

    return True, None


def validate_pdf_file(full_path):
    """
    Validates an on-disk PDF file before serving.
    Returns (None, None) when valid, or (error_code, user_message) when invalid.
    """
    if not full_path or not os.path.isfile(full_path):
        return 'FILE_NOT_FOUND', 'Physical document file is missing from server storage. Please re-upload the document.'

    try:
        size = os.path.getsize(full_path)
    except OSError:
        return 'FILE_NOT_FOUND', 'Unable to access the document file on server storage.'

    if size == 0:
        return 'EMPTY_FILE', 'The uploaded PDF file is empty (0 bytes) and cannot be opened. Please re-upload a valid PDF document.'

    try:
        with open(full_path, 'rb') as f:
            raw_bytes = f.read()
    except OSError:
        return 'FILE_NOT_FOUND', 'Unable to read the document file from server storage.'

    is_valid, err_msg = validate_pdf_bytes(raw_bytes)
    if not is_valid:
        return 'CORRUPTED_PDF', f"{err_msg} Please ask your Team Leader to re-upload a valid PDF document."

    return None, None


def _is_within_dir(base_dir, candidate_path):
    base_abs = os.path.abspath(base_dir)
    cand_abs = os.path.abspath(candidate_path)
    return cand_abs == base_abs or cand_abs.startswith(base_abs + os.sep)


def resolve_upload_path(uploads_dir, raw_rel_path, team_folder='', file_name=''):
    """
    Safely resolves an uploaded document path inside uploads_dir without creating dummy files.
    Returns (full_path, resolved_filename) if found on disk, else (None, fallback_filename).
    """
    clean_raw = (raw_rel_path or '').replace('\\', '/').lstrip('/')
    if clean_raw.startswith('uploads/'):
        clean_raw = clean_raw[len('uploads/'):]
    elif clean_raw.startswith('api/uploads/'):
        clean_raw = clean_raw[len('api/uploads/'):]

    decoded = unquote(clean_raw).replace('\\', '/').lstrip('/')
    if decoded.startswith('uploads/'):
        decoded = decoded[len('uploads/'):]

    candidates = []
    if decoded:
        candidates.append(os.path.join(uploads_dir, *decoded.split('/')))
    if clean_raw and clean_raw != decoded:
        candidates.append(os.path.join(uploads_dir, *clean_raw.split('/')))
    if team_folder and file_name:
        candidates.append(os.path.join(uploads_dir, team_folder, file_name))

    for cand in candidates:
        if _is_within_dir(uploads_dir, cand) and os.path.isfile(cand):
            return os.path.abspath(cand), os.path.basename(cand)

    fallback_name = os.path.basename(decoded or file_name or clean_raw or 'document')
    return None, fallback_name


def _error_json(status_code, error_code, message):
    resp = jsonify({
        'success': False,
        'error_code': error_code,
        'message': message,
    })
    resp.status_code = status_code
    resp.headers['X-Error-Code'] = error_code
    resp.headers['Cache-Control'] = 'no-store'
    resp.headers['Access-Control-Allow-Origin'] = '*'
    resp.headers['Access-Control-Expose-Headers'] = 'Content-Type, X-Error-Code'
    return resp


def _parse_range_header(range_header, file_size):
    """
    Parses HTTP Range header: 'bytes=start-end', 'bytes=start-', or 'bytes=-suffix'.
    Returns (start, end, is_valid).
    """
    match = re.match(r'^bytes=(\d*)-(\d*)$', range_header.strip(), re.IGNORECASE)
    if not match:
        return 0, 0, False

    start_str, end_str = match.group(1), match.group(2)
    if not start_str and not end_str:
        return 0, 0, False

    if not start_str:
        suffix_len = int(end_str)
        if suffix_len <= 0:
            return 0, 0, False
        start = max(0, file_size - suffix_len)
        end = file_size - 1
    else:
        start = int(start_str)
        end = int(end_str) if end_str else file_size - 1
        if end >= file_size:
            end = file_size - 1

    if start < 0 or start >= file_size or start > end:
        return 0, 0, False

    return start, end, True


def build_document_response(full_path, download_name=None):
    """
    Builds a compliant binary HTTP response for GET, HEAD, and Byte-Range requests.
    Returns structured JSON error responses (404 / 422) if missing, empty, or corrupted.
    Never returns JSON or HTML with Content-Type: application/pdf.
    """
    if not full_path or not os.path.isfile(full_path):
        return _error_json(
            404,
            'FILE_NOT_FOUND',
            'Physical document file is missing from server storage. Please ask your Team Leader to re-upload.',
        )

    file_size = os.path.getsize(full_path)
    if file_size == 0:
        return _error_json(
            422,
            'EMPTY_FILE',
            'The uploaded file is empty (0 bytes) and cannot be opened. Please re-upload a valid document.',
        )

    safe_name = os.path.basename(download_name or full_path).replace('"', '').strip() or 'document'
    ext = os.path.splitext(safe_name)[1].lower() or os.path.splitext(full_path)[1].lower()

    if ext == '.pdf':
        err_code, err_msg = validate_pdf_file(full_path)
        if err_code:
            status_code = 404 if err_code == 'FILE_NOT_FOUND' else 422
            return _error_json(status_code, err_code, err_msg)

    mimetype = MIME_BY_EXT.get(ext, 'application/octet-stream')
    is_head = request.method == 'HEAD'
    range_header = request.headers.get('Range')

    if range_header:
        start, end, valid = _parse_range_header(range_header, file_size)
        if not valid:
            resp = Response(b'', status=416, mimetype=mimetype, direct_passthrough=True)
            resp.headers['Content-Range'] = f'bytes */{file_size}'
            resp.headers['Accept-Ranges'] = 'bytes'
            resp.headers['Access-Control-Allow-Origin'] = '*'
            return resp

        chunk_len = end - start + 1
        if is_head:
            body = b''
        else:
            with open(full_path, 'rb') as f:
                f.seek(start)
                body = f.read(chunk_len)

        resp = Response(body, status=206, mimetype=mimetype, direct_passthrough=True)
        resp.headers['Content-Range'] = f'bytes {start}-{end}/{file_size}'
        resp.headers['Content-Length'] = str(chunk_len)
    else:
        if is_head:
            body = b''
        else:
            with open(full_path, 'rb') as f:
                body = f.read()

        resp = Response(body, status=200, mimetype=mimetype, direct_passthrough=True)
        resp.headers['Content-Length'] = str(file_size)

    resp.headers['Content-Type'] = mimetype
    resp.headers['Content-Disposition'] = f'inline; filename="{safe_name}"'
    resp.headers['Accept-Ranges'] = 'bytes'
    resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    resp.headers['Pragma'] = 'no-cache'
    resp.headers['Access-Control-Allow-Origin'] = '*'
    resp.headers['Access-Control-Expose-Headers'] = (
        'Content-Type, Content-Disposition, Content-Length, Content-Range, Accept-Ranges, X-Error-Code'
    )
    return resp


def authorize_document_access(doc):
    """
    Verifies caller authentication & authorization to access a DocumentSubmission.
    Permitted: team members/leader of doc.team_id, allocated faculty guide, Coordinator, Admin.
    """
    caller_email = (request.headers.get('X-User-Email') or request.args.get('email') or '').strip().lower()
    caller_sid = (request.args.get('student_id') or request.headers.get('X-Admin-ID') or '').strip()

    user = None
    if caller_email:
        user = User.query.filter((User.email == caller_email) | (User.student_id == caller_email.upper())).first()
    elif caller_sid:
        if caller_sid.isdigit():
            user = User.query.get(int(caller_sid))
        if not user:
            user = User.query.filter((User.student_id == caller_sid.upper()) | (User.usn == caller_sid.upper())).first()
    else:
        return None, _error_json(401, 'UNAUTHORIZED', 'Authentication is required to view project documents.')

    if not user:
        return None, _error_json(401, 'UNAUTHORIZED', 'Authenticated user account not found.')

    if user.has_role('ADMIN') or user.has_role('COORDINATOR'):
        return user, None

    team = Team.query.get(doc.team_id)
    if not team:
        return None, _error_json(404, 'TEAM_NOT_FOUND', 'Associated team record not found.')

    if user.has_role('STUDENT') or user.has_role('TEAM_LEADER'):
        is_member = (team.leader_id == user.id) or (
            TeamMember.query.filter_by(team_id=team.id, user_id=user.id).first() is not None
        )
        if is_member:
            return user, None

    if user.has_role('GUIDE'):
        is_assigned_guide = (team.guide_id == user.id) or (
            GuideAllocation.query.filter_by(team_id=team.id, guide_id=user.id, status='ALLOCATED').first() is not None
        )
        if is_assigned_guide:
            return user, None

    return None, _error_json(403, 'FORBIDDEN', 'You are not authorized to access this team document.')


def serve_document_submission(doc_id, uploads_dir):
    """
    Shared handler for GET/HEAD document submission preview routes across portals.
    Verifies DB existence, caller authorization, file existence, and PDF integrity.
    """
    from models import DocumentSubmission

    doc = DocumentSubmission.query.get(doc_id)
    if not doc:
        return _error_json(404, 'RECORD_NOT_FOUND', 'Document submission record not found.')

    _, auth_err = authorize_document_access(doc)
    if auth_err:
        return auth_err

    team = Team.query.get(doc.team_id)
    team_folder = team.team_id if team else ''
    full_path, resolved_name = resolve_upload_path(
        uploads_dir,
        doc.file_path,
        team_folder=team_folder,
        file_name=doc.file_name,
    )
    return build_document_response(full_path, download_name=doc.file_name or resolved_name)
