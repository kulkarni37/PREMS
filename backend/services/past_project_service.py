import os
import re
import io
import json
import difflib
import openpyxl
import PyPDF2
from datetime import datetime, timezone
from database.db import db
from models.past_project import PastProject
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

STOPWORDS = {
    'a', 'an', 'the', 'of', 'in', 'on', 'for', 'with', 'by', 'at', 'to', 'from',
    'and', 'or', 'is', 'are', 'was', 'were', 'using', 'based', 'via', 'system',
    'application', 'project', 'study', 'approach', 'model', 'technique', 'techniques'
}

def preprocess_title(text):
    if not text:
        return ''
    cleaned = re.sub(r'[^a-zA-Z0-9\s]', ' ', str(text).lower())
    words = cleaned.split()
    filtered = [w for w in words if w not in STOPWORDS or len(words) <= 3]
    return ' '.join(filtered) if filtered else cleaned

def seed_past_projects_from_excel(excel_path=None):
    """
    Parses 'projectlist 5 year.xlsx' and seeds the 'past_projects' MySQL table
    if the table is currently empty.
    """
    try:
        if PastProject.query.count() > 0:
            print("[PAST_PROJECTS] Table already seeded with project records.")
            return True

        possible_paths = [
            excel_path,
            'D:/projectlist 5 year.xlsx',
            os.path.join(os.path.dirname(__file__), '..', 'data', 'projectlist 5 year.xlsx'),
            'projectlist 5 year.xlsx'
        ]

        target_path = None
        for p in possible_paths:
            if p and os.path.exists(p):
                target_path = p
                break

        if not target_path:
            print("[PAST_PROJECTS WARNING] Could not find 'projectlist 5 year.xlsx'. Skipping auto-seed.")
            return False

        wb = openpyxl.load_workbook(target_path)
        inserted_count = 0

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            for r in range(2, ws.max_row + 1):
                c1 = ws.cell(row=r, column=1).value
                c2 = ws.cell(row=r, column=2).value
                c3 = ws.cell(row=r, column=3).value if ws.max_column >= 3 else None

                title = None
                group_no = None
                guide_name = None

                if sheet_name == '2018-22':
                    if c2 and str(c2).strip():
                        title = str(c2).strip()
                    elif c1 and str(c1).strip() and not str(c1).strip().isdigit():
                        title = str(c1).strip()
                    
                    if c1 and str(c1).strip():
                        c1_str = str(c1).strip()
                        if c1_str.isdigit():
                            group_no = f"G{c1_str}"
                        elif c1_str.startswith('G'):
                            group_no = c1_str

                elif sheet_name == '2019-23':
                    if c1 and str(c1).strip():
                        group_no = str(c1).strip()
                    if c2 and str(c2).strip():
                        title = str(c2).strip()
                    if c3 and str(c3).strip():
                        guide_name = ' '.join(str(c3).strip().split())

                else: # 2020-24, 2021-25, 2022-25
                    if c1 and str(c1).strip():
                        group_no = str(c1).strip()
                    if c2 and str(c2).strip():
                        title = str(c2).strip()

                if title:
                    clean_title = ' '.join(str(title).split()).strip('\"\'')
                    if clean_title and clean_title.lower() not in ['title of project', 'project title', 'slno', 'group no.', 'guide']:
                        past_record = PastProject(
                            project_title=clean_title,
                            source_period=sheet_name,
                            group_no=group_no,
                            guide_name=guide_name
                        )
                        db.session.add(past_record)
                        inserted_count += 1

        db.session.commit()
        print(f"[PAST_PROJECTS SUCCESS] Imported {inserted_count} past projects from Excel into MySQL database.")
        return True
    except Exception as e:
        db.session.rollback()
        print(f"[PAST_PROJECTS ERROR] Error seeding past projects: {e}")
        return False

def check_project_similarity(proposed_title, threshold=40.0):
    """
    Performs semantic similarity check between proposed_title and all valid titled records in past_projects repository.
    Excludes records with missing titles / awaiting manual review.
    """
    if not proposed_title or not str(proposed_title).strip():
        return {'is_similar': False, 'threshold': threshold, 'matches': []}

    query_raw = str(proposed_title).strip()
    clean_query = preprocess_title(query_raw)
    if not clean_query:
        clean_query = query_raw.lower()

    all_past_records = PastProject.query.filter(
        PastProject.project_title.isnot(None),
        PastProject.project_title != '',
        PastProject.needs_manual_review == False
    ).all()
    if not all_past_records:
        return {'is_similar': False, 'threshold': threshold, 'matches': []}

    past_titles_raw = [r.project_title for r in all_past_records]
    clean_past = [preprocess_title(t) or t.lower() for t in past_titles_raw]

    # TF-IDF Cosine Similarity
    vectorizer = TfidfVectorizer(ngram_range=(1, 2)).fit([clean_query] + clean_past)
    query_vec = vectorizer.transform([clean_query])
    past_vecs = vectorizer.transform(clean_past)
    cos_sims = cosine_similarity(query_vec, past_vecs)[0]

    matches = []
    query_words = set(clean_query.split())

    for i, record in enumerate(all_past_records):
        c_title = clean_past[i]
        c_words = set(c_title.split())

        tfidf_score = float(cos_sims[i])
        intersection = query_words.intersection(c_words)
        union = query_words.union(c_words)
        jaccard_score = len(intersection) / len(union) if union else 0.0
        seq_score = difflib.SequenceMatcher(None, clean_query, c_title).ratio()

        combined_score = max(
            tfidf_score * 0.7 + jaccard_score * 0.3,
            jaccard_score * 0.8 + seq_score * 0.2,
            seq_score * 0.85
        )

        score_pct = round(combined_score * 100, 1)

        if score_pct >= threshold:
            matches.append({
                'id': record.id,
                'project_title': record.project_title,
                'source_period': record.source_period,
                'group_no': record.group_no,
                'guide_name': record.guide_name,
                'broad_area': record.broad_area,
                'similarity_score': score_pct
            })

    # Sort descending by similarity score
    matches.sort(key=lambda x: x['similarity_score'], reverse=True)

    return {
        'is_similar': len(matches) > 0,
        'threshold': threshold,
        'matches': matches
    }

def add_completed_project_to_repository(team):
    """
    Adds a completed project to the PastProject repository upon completion.
    """
    if not team or not team.title:
        return None

    existing = PastProject.query.filter_by(project_title=team.title.strip()).first()
    if existing:
        return existing

    current_yr = datetime.now().year
    source_period = f"{current_yr}-{str(current_yr + 4)[-2:]}"

    guide_name = None
    if team.guide_id:
        from models.user import User
        g_user = User.query.get(team.guide_id)
        if g_user:
            guide_name = g_user.full_name

    new_past = PastProject(
        project_title=team.title.strip(),
        source_period=source_period,
        group_no=team.team_id,
        guide_name=guide_name
    )
    db.session.add(new_past)
    db.session.commit()
    print(f"[PAST_PROJECTS] Added completed project '{team.title}' to repository.")
    return new_past


def normalize_source_period(value):
    """Normalize unicode dashes in period strings (e.g. '2025–26' -> '2025-26')."""
    if not value:
        return ''
    return str(value).strip().replace('–', '-').replace('—', '-')


def extract_past_projects_from_pdf(pdf_source):
    """
    Parses multi-page PRMES project list PDFs (using PyPDF2 text coordinates)
    and extracts grouped project records with exact titles, broad areas, guide names,
    student names/USNs, academic year, semester, and department.
    """
    if isinstance(pdf_source, (bytes, bytearray)):
        reader = PyPDF2.PdfReader(io.BytesIO(pdf_source))
    else:
        reader = PyPDF2.PdfReader(pdf_source)

    metadata = {
        'institution': 'Guru Nanak Dev Engineering College, Bidar',
        'department': 'Computer Science & Engineering',
        'academic_year': '2025-26',
        'semester': '6',
    }

    extracted_groups = []

    for p_idx, page in enumerate(reader.pages):
        pt = []
        page.extract_text(
            visitor_text=lambda text, cm, tm, fd, fs: pt.append(
                (round(tm[4], 1), round(tm[5], 1), text.strip())
            )
            if text and text.strip()
            else None
        )

        if p_idx == 0:
            header_text = ' '.join(t for _, _, t in sorted(pt, key=lambda v: (-v[1], v[0]))[:15])
            dept_match = re.search(r'Department of\s+([A-Za-z &]+?)(?:\s+List|\s+Academic|$)', header_text)
            if dept_match:
                metadata['department'] = ' '.join(dept_match.group(1).split())
            ay_match = re.search(r'Academic Year\s*:\s*([0-9]{4}\s*[-–]\s*[0-9]{2,4})', header_text)
            if ay_match:
                metadata['academic_year'] = normalize_source_period(ay_match.group(1).replace(' ', ''))
            sem_match = re.search(r'Semester\s*:\s*([0-9]+)', header_text)
            if sem_match:
                metadata['semester'] = sem_match.group(1).strip()

        header_tokens = [y for _, y, t in pt if p_idx == 0 and t in ('Title', 'USN', 'Guide')]
        header_y = min(header_tokens) - 4 if header_tokens else 760
        footer_tokens = [y for _, y, t in pt if 'Project Coordinator' in t or 'HOD CSE' in t]
        footer_y = max(footer_tokens) + 8 if footer_tokens else 20

        tokens = [(x, y, t) for x, y, t in pt if footer_y < y < header_y]
        g_marks = sorted([(y, t) for x, y, t in tokens if x < 85 and re.fullmatch(r'G\d+', t)], reverse=True)

        buckets = {g: [] for _, g in g_marks}
        for x, y, t in tokens:
            if x < 85 and re.fullmatch(r'G\d+', t):
                continue
            if not g_marks:
                continue
            _, nearest_g = min(g_marks, key=lambda gm: abs(y - gm[0]))
            buckets[nearest_g].append((x, y, t))

        for _, g in g_marks:
            b = buckets[g]
            sl_rows = sorted([(it[1], it[2]) for it in b if 80 <= it[0] < 105], reverse=True)
            usn_rows = sorted([(it[1], it[2]) for it in b if 105 <= it[0] < 158], reverse=True)
            name_rows = sorted([(it[1], it[2]) for it in b if 158 <= it[0] < 245], reverse=True)

            students = []
            used_names = set()
            used_sls = set()
            for u_y, u_val in usn_rows:
                # Pair each USN with closest name token by y coordinate
                name_val = ''
                avail_names = [(idx, ny, nv) for idx, (ny, nv) in enumerate(name_rows) if idx not in used_names]
                if avail_names:
                    best_idx, _, best_name = min(avail_names, key=lambda item: abs(item[1] - u_y))
                    used_names.add(best_idx)
                    name_val = best_name

                sl_val = None
                avail_sls = [(idx, sy, sv) for idx, (sy, sv) in enumerate(sl_rows) if idx not in used_sls]
                if avail_sls:
                    best_sl_idx, _, best_sl = min(avail_sls, key=lambda item: abs(item[1] - u_y))
                    used_sls.add(best_sl_idx)
                    sl_val = best_sl

                students.append({
                    'sl_no': sl_val,
                    'usn': u_val.strip(),
                    'name': name_val.strip(),
                })

            broad_area = ' '.join(
                it[2] for it in sorted([it for it in b if 245 <= it[0] < 325], key=lambda v: (-v[1], v[0]))
            ).strip()
            guide_name = ' '.join(
                it[2] for it in sorted([it for it in b if 325 <= it[0] < 400], key=lambda v: (-v[1], v[0]))
            ).strip()
            project_title = ' '.join(
                it[2] for it in sorted([it for it in b if it[0] >= 400], key=lambda v: (-v[1], v[0]))
            ).strip()

            extracted_groups.append({
                'group_no': g.strip(),
                'project_title': project_title if project_title else None,
                'broad_area': broad_area or None,
                'guide_name': guide_name or None,
                'students': students,
                'department': metadata['department'],
                'academic_year': metadata['academic_year'],
                'semester': metadata['semester'],
            })

    return {
        'metadata': metadata,
        'groups': extracted_groups,
    }


def import_past_projects_from_pdf(pdf_source, source_period=None):
    """
    Idempotently imports grouped project records from the uploaded PDF into past_projects.
    - Preserves all existing records (does not delete/overwrite).
    - Flags groups missing a project title with needs_manual_review=True (never invents titles).
    - Prevents duplicate inserts across source_period + group_no or normalized title.
    """
    parsed = extract_past_projects_from_pdf(pdf_source)
    metadata = parsed['metadata']
    groups = parsed['groups']

    resolved_period = normalize_source_period(source_period or metadata.get('academic_year') or '2025-26')

    existing_rows = PastProject.query.all()
    existing_before_count = len(existing_rows)

    existing_group_keys = {
        (normalize_source_period(r.source_period), (r.group_no or '').strip().upper())
        for r in existing_rows
        if r.group_no and r.group_no.strip()
    }
    existing_title_keys = {
        (normalize_source_period(r.source_period), ' '.join((r.project_title or '').lower().split()))
        for r in existing_rows
        if r.project_title and r.project_title.strip()
    }

    imported_records = []
    manual_review_records = []
    duplicate_records = []
    skipped_records = []

    for grp in groups:
        group_no = (grp.get('group_no') or '').strip()
        group_key = group_no.upper()
        title = grp.get('project_title')
        clean_title = ' '.join(str(title).split()) if title else None
        broad_area = grp.get('broad_area')
        guide_name = grp.get('guide_name')
        students = grp.get('students') or []

        if not group_no:
            skipped_records.append({'group_no': None, 'reason': 'Missing group number in source row.'})
            continue

        norm_title_key = ' '.join(clean_title.lower().split()) if clean_title else ''
        is_dup_group = (resolved_period, group_key) in existing_group_keys
        is_dup_title = bool(norm_title_key) and ((resolved_period, norm_title_key) in existing_title_keys)

        if is_dup_group or is_dup_title:
            duplicate_records.append({
                'group_no': group_no,
                'project_title': clean_title,
                'broad_area': broad_area,
                'guide_name': guide_name,
                'reason': f"Already present in repository for period {resolved_period}.",
            })
            continue

        if not clean_title:
            flagged = PastProject(
                project_title=None,
                source_period=resolved_period,
                group_no=group_no,
                guide_name=guide_name,
                broad_area=broad_area,
                department=grp.get('department') or metadata.get('department'),
                academic_year=grp.get('academic_year') or resolved_period,
                semester=grp.get('semester') or metadata.get('semester'),
                students_json=json.dumps(students),
                needs_manual_review=True,
                review_note='No project title visible in source PDF; flagged for manual review.',
            )
            db.session.add(flagged)
            db.session.flush()
            existing_group_keys.add((resolved_period, group_key))
            manual_review_records.append(flagged.to_dict())
            continue

        record = PastProject(
            project_title=clean_title,
            source_period=resolved_period,
            group_no=group_no,
            guide_name=guide_name,
            broad_area=broad_area,
            department=grp.get('department') or metadata.get('department'),
            academic_year=grp.get('academic_year') or resolved_period,
            semester=grp.get('semester') or metadata.get('semester'),
            students_json=json.dumps(students),
            needs_manual_review=False,
            review_note=None,
        )
        db.session.add(record)
        db.session.flush()
        existing_group_keys.add((resolved_period, group_key))
        existing_title_keys.add((resolved_period, norm_title_key))
        imported_records.append(record.to_dict())

    db.session.commit()
    total_after = PastProject.query.count()

    return {
        'success': True,
        'source_period': resolved_period,
        'metadata': metadata,
        'total_groups_extracted': len(groups),
        'imported_count': len(imported_records),
        'manual_review_count': len(manual_review_records),
        'duplicate_count': len(duplicate_records),
        'skipped_count': len(skipped_records),
        'existing_preserved_count': existing_before_count,
        'total_repository_count': total_after,
        'imported_records': imported_records,
        'manual_review_records': manual_review_records,
        'duplicate_records': duplicate_records,
        'skipped_records': skipped_records,
    }
