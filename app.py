#!/usr/bin/env python3
"""Project Analysis MT - Quotation Saver & Project Analyzer"""

import csv
import io
import os
import json
from datetime import datetime

from flask import (
    Flask, render_template, request, jsonify, redirect,
    url_for, flash, send_file
)
from werkzeug.utils import secure_filename

from database import get_db, init_db, rebuild_fts, DB_PATH

app = Flask(__name__)
app.secret_key = 'project-analysis-mt-secret-key-change-me'

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB max

ALLOWED_EXTENSIONS = {'xlsx', 'xls'}

SYSTEM_TYPES = [
    'CCTV', 'Fire Alarm', 'Access Control', 'Intercom', 'PA System',
    'Networking', 'Structured Cabling', 'BMS', 'Parking System',
    'Gate Barrier', 'IPTV', 'Nurse Call', 'Audio Visual', 'Other'
]

STATUS_OPTIONS = ['Draft', 'Submitted', 'Won', 'Lost', 'Cancelled', 'In Progress']


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# ─── Page Routes ─────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html', system_types=SYSTEM_TYPES,
                           status_options=STATUS_OPTIONS)


@app.route('/project/<int:project_id>')
def project_detail(project_id):
    db = get_db()
    project = db.execute('SELECT * FROM quotations WHERE id = ?', (project_id,)).fetchone()
    db.close()
    if not project:
        flash('Project not found', 'error')
        return redirect(url_for('index'))
    return render_template('project_detail.html', project=project)


@app.route('/project/new')
def project_new():
    return render_template('project_form.html', project=None,
                           system_types=SYSTEM_TYPES, status_options=STATUS_OPTIONS)


@app.route('/project/<int:project_id>/edit')
def project_edit(project_id):
    db = get_db()
    project = db.execute('SELECT * FROM quotations WHERE id = ?', (project_id,)).fetchone()
    db.close()
    if not project:
        flash('Project not found', 'error')
        return redirect(url_for('index'))
    return render_template('project_form.html', project=project,
                           system_types=SYSTEM_TYPES, status_options=STATUS_OPTIONS)


@app.route('/import')
def import_page():
    return render_template('import.html')


# ─── API Routes ──────────────────────────────────────────────────────────────

@app.route('/api/quotations', methods=['GET'])
def api_list_quotations():
    db = get_db()
    q = request.args.get('q', '').strip()
    status = request.args.get('status', '').strip()
    systems = request.args.get('systems', '').strip()
    client = request.args.get('client_name', '').strip()
    date_from = request.args.get('date_from', '').strip()
    date_to = request.args.get('date_to', '').strip()
    page = max(1, int(request.args.get('page', 1)))
    per_page = min(100, max(1, int(request.args.get('per_page', 50))))
    sort = request.args.get('sort', 'updated_at')
    order = request.args.get('order', 'desc')

    if order not in ('asc', 'desc'):
        order = 'desc'
    allowed_sorts = ['id', 'quotation_number', 'client_name', 'amount',
                     'date_created', 'status', 'updated_at', 'created_at']
    if sort not in allowed_sorts:
        sort = 'updated_at'

    params = []
    conditions = []

    if q:
        # Use FTS5 for full-text search
        fts_query = q.replace('"', '""')
        # Tokenize and add * for prefix matching
        tokens = fts_query.split()
        fts_expr = ' '.join(f'"{t}"*' for t in tokens if t)
        conditions.append(
            "q.id IN (SELECT rowid FROM quotations_fts WHERE quotations_fts MATCH ?)"
        )
        params.append(fts_expr)

    if status:
        conditions.append("q.status = ?")
        params.append(status)

    if systems:
        conditions.append("q.systems LIKE ?")
        params.append(f'%{systems}%')

    if client:
        conditions.append("q.client_name LIKE ?")
        params.append(f'%{client}%')

    if date_from:
        conditions.append("q.date_created >= ?")
        params.append(date_from)

    if date_to:
        conditions.append("q.date_created <= ?")
        params.append(date_to)

    where = ''
    if conditions:
        where = 'WHERE ' + ' AND '.join(conditions)

    # Count total
    count_sql = f"SELECT COUNT(*) FROM quotations q {where}"
    total = db.execute(count_sql, params).fetchone()[0]

    # Fetch page
    offset = (page - 1) * per_page
    data_sql = f"""
        SELECT q.* FROM quotations q {where}
        ORDER BY q.{sort} {order}
        LIMIT ? OFFSET ?
    """
    rows = db.execute(data_sql, params + [per_page, offset]).fetchall()
    db.close()

    results = [dict(r) for r in rows]
    return jsonify({
        'results': results,
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': max(1, (total + per_page - 1) // per_page)
    })


@app.route('/api/quotations', methods=['POST'])
def api_create_quotation():
    data = request.get_json()
    if not data or not data.get('client_name'):
        return jsonify({'error': 'client_name is required'}), 400

    systems = data.get('systems', '')
    if isinstance(systems, list):
        systems = ', '.join(systems)

    db = get_db()
    try:
        cursor = db.execute("""
            INSERT INTO quotations (quotation_number, client_name, project_name,
                project_description, systems, amount, currency, date_created,
                date_submitted, status, location, contact_person, contact_phone,
                contact_email, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data.get('quotation_number', ''),
            data['client_name'],
            data.get('project_name', ''),
            data.get('project_description', ''),
            systems,
            float(data.get('amount', 0) or 0),
            data.get('currency', 'SAR'),
            data.get('date_created', ''),
            data.get('date_submitted', ''),
            data.get('status', 'Draft'),
            data.get('location', ''),
            data.get('contact_person', ''),
            data.get('contact_phone', ''),
            data.get('contact_email', ''),
            data.get('notes', '')
        ))
        db.commit()
        new_id = cursor.lastrowid
        project = db.execute('SELECT * FROM quotations WHERE id = ?', (new_id,)).fetchone()
        db.close()
        return jsonify(dict(project)), 201
    except sqlite3.IntegrityError as e:
        db.close()
        return jsonify({'error': f'Duplicate quotation number: {e}'}), 409


@app.route('/api/quotations/<int:project_id>', methods=['GET'])
def api_get_quotation(project_id):
    db = get_db()
    project = db.execute('SELECT * FROM quotations WHERE id = ?', (project_id,)).fetchone()
    db.close()
    if not project:
        return jsonify({'error': 'Not found'}), 404
    return jsonify(dict(project))


@app.route('/api/quotations/<int:project_id>', methods=['PUT'])
def api_update_quotation(project_id):
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400

    systems = data.get('systems', '')
    if isinstance(systems, list):
        systems = ', '.join(systems)

    db = get_db()
    try:
        db.execute("""
            UPDATE quotations SET
                quotation_number = ?, client_name = ?, project_name = ?,
                project_description = ?, systems = ?, amount = ?, currency = ?,
                date_created = ?, date_submitted = ?, status = ?, location = ?,
                contact_person = ?, contact_phone = ?, contact_email = ?, notes = ?,
                updated_at = datetime('now')
            WHERE id = ?
        """, (
            data.get('quotation_number', ''),
            data.get('client_name', ''),
            data.get('project_name', ''),
            data.get('project_description', ''),
            systems,
            float(data.get('amount', 0) or 0),
            data.get('currency', 'SAR'),
            data.get('date_created', ''),
            data.get('date_submitted', ''),
            data.get('status', 'Draft'),
            data.get('location', ''),
            data.get('contact_person', ''),
            data.get('contact_phone', ''),
            data.get('contact_email', ''),
            data.get('notes', ''),
            project_id
        ))
        db.commit()
        project = db.execute('SELECT * FROM quotations WHERE id = ?', (project_id,)).fetchone()
        db.close()
        if not project:
            return jsonify({'error': 'Not found'}), 404
        return jsonify(dict(project))
    except sqlite3.IntegrityError as e:
        db.close()
        return jsonify({'error': f'Duplicate quotation number: {e}'}), 409


@app.route('/api/quotations/<int:project_id>', methods=['DELETE'])
def api_delete_quotation(project_id):
    db = get_db()
    db.execute('DELETE FROM quotations WHERE id = ?', (project_id,))
    db.commit()
    db.close()
    return jsonify({'success': True})


@app.route('/api/stats', methods=['GET'])
def api_stats():
    db = get_db()
    total = db.execute('SELECT COUNT(*) FROM quotations').fetchone()[0]
    total_amount = db.execute('SELECT COALESCE(SUM(amount), 0) FROM quotations').fetchone()[0]

    status_counts = {}
    for row in db.execute('SELECT status, COUNT(*) as cnt FROM quotations GROUP BY status'):
        status_counts[row['status']] = row['cnt']

    system_counts = {}
    for row in db.execute('SELECT systems FROM quotations WHERE systems != ""'):
        for s in row['systems'].split(','):
            s = s.strip()
            if s:
                system_counts[s] = system_counts.get(s, 0) + 1

    recent = [dict(r) for r in db.execute(
        'SELECT * FROM quotations ORDER BY updated_at DESC LIMIT 5'
    ).fetchall()]

    db.close()
    return jsonify({
        'total_projects': total,
        'total_amount': total_amount,
        'status_counts': status_counts,
        'system_counts': system_counts,
        'recent': recent
    })


@app.route('/api/import', methods=['POST'])
def api_import():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400

    file = request.files['file']
    if file.filename == '' or not allowed_file(file.filename):
        return jsonify({'error': 'Invalid file. Please upload .xlsx or .xls'}), 400

    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)

    try:
        if filename.endswith('.xlsx'):
            import openpyxl
            wb = openpyxl.load_workbook(filepath, read_only=True, data_only=True)
            ws = wb.active
            rows = list(ws.iter_rows(values_only=True))
            wb.close()
        else:
            import xlrd
            wb = xlrd.open_workbook(filepath)
            ws = wb.sheet_by_index(0)
            rows = [ws.row_values(i) for i in range(ws.nrows)]

        if len(rows) < 2:
            return jsonify({'error': 'File has no data rows'}), 400

        # Auto-detect column mapping from headers
        headers = [str(h).strip().lower() if h else '' for h in rows[0]]
        col_map = _detect_columns(headers)

        imported = 0
        skipped = 0
        errors = []

        db = get_db()
        for i, row in enumerate(rows[1:], start=2):
            try:
                row_data = _extract_row(row, col_map)
                if not row_data.get('client_name'):
                    skipped += 1
                    continue

                systems = row_data.get('systems', '')
                if isinstance(systems, list):
                    systems = ', '.join(systems)

                db.execute("""
                    INSERT OR REPLACE INTO quotations (quotation_number, client_name,
                        project_name, project_description, systems, amount, currency,
                        date_created, date_submitted, status, location,
                        contact_person, contact_phone, contact_email, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    row_data.get('quotation_number', f'IMP-{i}'),
                    row_data['client_name'],
                    row_data.get('project_name', ''),
                    row_data.get('project_description', ''),
                    systems,
                    float(row_data.get('amount', 0) or 0),
                    row_data.get('currency', 'SAR'),
                    str(row_data.get('date_created', '')),
                    str(row_data.get('date_submitted', '')),
                    row_data.get('status', 'Draft'),
                    row_data.get('location', ''),
                    row_data.get('contact_person', ''),
                    row_data.get('contact_phone', ''),
                    row_data.get('contact_email', ''),
                    row_data.get('notes', '')
                ))
                imported += 1
            except Exception as e:
                errors.append(f'Row {i}: {str(e)}')
                skipped += 1

        db.commit()
        db.close()
        rebuild_fts()

    except Exception as e:
        return jsonify({'error': f'Failed to parse file: {str(e)}'}), 500
    finally:
        if os.path.exists(filepath):
            os.remove(filepath)

    return jsonify({
        'imported': imported,
        'skipped': skipped,
        'errors': errors[:20],
        'detected_columns': col_map
    })


@app.route('/api/export', methods=['GET'])
def api_export():
    db = get_db()
    q = request.args.get('q', '').strip()
    status = request.args.get('status', '').strip()
    systems = request.args.get('systems', '').strip()

    params = []
    conditions = []

    if q:
        tokens = q.replace('"', '""').split()
        fts_expr = ' '.join(f'"{t}"*' for t in tokens if t)
        conditions.append(
            "id IN (SELECT rowid FROM quotations_fts WHERE quotations_fts MATCH ?)"
        )
        params.append(fts_expr)

    if status:
        conditions.append("status = ?")
        params.append(status)

    if systems:
        conditions.append("systems LIKE ?")
        params.append(f'%{systems}%')

    where = ''
    if conditions:
        where = 'WHERE ' + ' AND '.join(conditions)

    rows = db.execute(f'SELECT * FROM quotations {where} ORDER BY updated_at DESC', params).fetchall()
    db.close()

    output = io.StringIO()
    writer = csv.writer(output)
    cols = ['id', 'quotation_number', 'client_name', 'project_name',
            'project_description', 'systems', 'amount', 'currency',
            'date_created', 'date_submitted', 'status', 'location',
            'contact_person', 'contact_phone', 'contact_email', 'notes']
    writer.writerow(cols)
    for row in rows:
        writer.writerow([row[c] for c in cols])

    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8-sig')),
        mimetype='text/csv',
        as_attachment=True,
        download_name=f'quotations_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
    )


# ─── Column Detection Helpers ────────────────────────────────────────────────

COLUMN_ALIASES = {
    'quotation_number': ['quotation', 'quote', 'qt', 'quote no', 'quote #', 'quotation no',
                         'quotation number', 'ref', 'reference', 'ref no', 'project no',
                         'project #', 'q.no', 'qt no', 'qt#'],
    'client_name': ['client', 'customer', 'client name', 'customer name', 'company',
                    'company name', 'owner', 'end user'],
    'project_name': ['project', 'project name', 'title', 'project title', 'subject'],
    'project_description': ['description', 'project description', 'details', 'scope',
                            'scope of work', 'work description'],
    'systems': ['system', 'systems', 'system type', 'type', 'category', 'discipline',
                'solution', 'products'],
    'amount': ['amount', 'total', 'value', 'price', 'cost', 'total amount', 'total value',
               'net amount', 'grand total', 'contract value'],
    'currency': ['currency', 'cur', 'curr'],
    'date_created': ['date', 'date created', 'creation date', 'created', 'issued',
                     'issue date', 'quotation date'],
    'date_submitted': ['submitted', 'submission date', 'date submitted', 'sent date',
                       'delivery date'],
    'status': ['status', 'state', 'result', 'outcome'],
    'location': ['location', 'city', 'site', 'area', 'region', 'address', 'project location'],
    'contact_person': ['contact', 'contact person', 'attention', 'attn', 'contact name'],
    'contact_phone': ['phone', 'mobile', 'tel', 'telephone', 'contact phone'],
    'contact_email': ['email', 'e-mail', 'mail', 'contact email'],
    'notes': ['notes', 'remarks', 'comments', 'comment', 'note', 'remark']
}


def _detect_columns(headers):
    col_map = {}
    for field, aliases in COLUMN_ALIASES.items():
        for i, h in enumerate(headers):
            if h in aliases or any(a in h for a in aliases):
                col_map[field] = i
                break
    return col_map


def _extract_row(row, col_map):
    data = {}
    for field, idx in col_map.items():
        if idx < len(row):
            val = row[idx]
            if val is None:
                val = ''
            data[field] = str(val).strip() if not isinstance(val, (int, float)) else val
    return data


# ─── Startup ─────────────────────────────────────────────────────────────────

import sqlite3

if __name__ == '__main__':
    init_db()
    print(f"\n{'='*60}")
    print(f"  Project Analysis MT - Quotation Saver")
    print(f"  Database: {DB_PATH}")
    print(f"  Open: http://localhost:5000")
    print(f"{'='*60}\n")
    app.run(host='0.0.0.0', port=5000, debug=True)
else:
    init_db()
