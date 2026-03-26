/* ─── State ───────────────────────────────────────────────────────────────── */
let currentPage = 1;
let currentSort = 'updated_at';
let currentOrder = 'desc';
let searchTimeout = null;

/* ─── Init ───────────────────────────────────────────────────────────────── */
document.addEventListener('DOMContentLoaded', function() {
    // Dashboard page
    if (document.getElementById('searchInput')) {
        loadStats();
        doSearch();

        document.getElementById('searchInput').addEventListener('input', function() {
            clearTimeout(searchTimeout);
            searchTimeout = setTimeout(doSearch, 300);
        });

        document.getElementById('searchInput').addEventListener('keydown', function(e) {
            if (e.key === 'Enter') {
                e.preventDefault();
                doSearch();
            }
        });

        // Filter changes trigger search
        ['filterStatus', 'filterSystem', 'filterDateFrom', 'filterDateTo'].forEach(id => {
            const el = document.getElementById(id);
            if (el) el.addEventListener('change', doSearch);
        });
    }

    // Upload zone drag and drop
    const uploadZone = document.getElementById('uploadZone');
    if (uploadZone) {
        uploadZone.addEventListener('dragover', function(e) {
            e.preventDefault();
            uploadZone.classList.add('drag-over');
        });
        uploadZone.addEventListener('dragleave', function() {
            uploadZone.classList.remove('drag-over');
        });
        uploadZone.addEventListener('drop', function(e) {
            e.preventDefault();
            uploadZone.classList.remove('drag-over');
            if (e.dataTransfer.files.length > 0) {
                handleFileSelect(e.dataTransfer.files[0]);
            }
        });
    }
});

/* ─── Search & Filter ────────────────────────────────────────────────────── */
function doSearch(page) {
    if (typeof page === 'number') {
        currentPage = page;
    } else {
        currentPage = 1;
    }

    const q = (document.getElementById('searchInput') || {}).value || '';
    const status = (document.getElementById('filterStatus') || {}).value || '';
    const systems = (document.getElementById('filterSystem') || {}).value || '';
    const dateFrom = (document.getElementById('filterDateFrom') || {}).value || '';
    const dateTo = (document.getElementById('filterDateTo') || {}).value || '';

    currentSort = (document.getElementById('sortField') || {}).value || 'updated_at';

    const params = new URLSearchParams({
        q, status, systems, date_from: dateFrom, date_to: dateTo,
        page: currentPage, per_page: 50,
        sort: currentSort, order: currentOrder
    });

    fetch('/api/quotations?' + params)
        .then(r => r.json())
        .then(data => {
            renderResults(data);
            renderPagination(data);
        })
        .catch(err => {
            console.error('Search error:', err);
            document.getElementById('resultsBody').innerHTML =
                '<tr><td colspan="8" class="loading">Error loading results</td></tr>';
        });
}

function clearFilters() {
    document.getElementById('searchInput').value = '';
    document.getElementById('filterStatus').value = '';
    document.getElementById('filterSystem').value = '';
    document.getElementById('filterDateFrom').value = '';
    document.getElementById('filterDateTo').value = '';
    doSearch();
}

function toggleSort() {
    currentOrder = currentOrder === 'desc' ? 'asc' : 'desc';
    document.getElementById('sortOrder').textContent = currentOrder === 'desc' ? '\u25BC' : '\u25B2';
    doSearch(currentPage);
}

/* ─── Render Results ─────────────────────────────────────────────────────── */
function renderResults(data) {
    const tbody = document.getElementById('resultsBody');
    const countEl = document.getElementById('resultsCount');

    countEl.textContent = `(${data.total} found)`;

    if (data.results.length === 0) {
        tbody.innerHTML = '<tr><td colspan="8" class="loading">No projects found. Try a different search or add a new quotation.</td></tr>';
        return;
    }

    tbody.innerHTML = data.results.map(p => {
        const systems = (p.systems || '').split(',').filter(s => s.trim())
            .map(s => `<span class="system-tag">${s.trim()}</span>`).join(' ');

        const amount = p.amount ? Number(p.amount).toLocaleString('en', {minimumFractionDigits: 2}) + ' ' + (p.currency || 'SAR') : '-';

        const statusClass = (p.status || 'draft').toLowerCase().replace(/\s+/g, '-');

        return `<tr class="clickable" ondblclick="window.location='/project/${p.id}'">
            <td><a href="/project/${p.id}">${escHtml(p.quotation_number || '-')}</a></td>
            <td>${escHtml(p.client_name || '-')}</td>
            <td title="${escHtml(p.project_name || '')}">${escHtml(p.project_name || p.project_description || '-')}</td>
            <td>${systems || '-'}</td>
            <td class="amount-cell">${amount}</td>
            <td>${p.date_created || '-'}</td>
            <td><span class="status-badge status-${statusClass}">${p.status || 'Draft'}</span></td>
            <td>
                <a href="/project/${p.id}/edit" class="btn btn-small btn-secondary">Edit</a>
                <button onclick="event.stopPropagation(); deleteProject(${p.id})" class="btn btn-small btn-danger">Del</button>
            </td>
        </tr>`;
    }).join('');
}

function renderPagination(data) {
    const container = document.getElementById('pagination');
    if (data.pages <= 1) { container.innerHTML = ''; return; }

    let html = '';
    html += `<button onclick="doSearch(${data.page - 1})" ${data.page <= 1 ? 'disabled' : ''}>&laquo; Prev</button>`;

    const start = Math.max(1, data.page - 3);
    const end = Math.min(data.pages, data.page + 3);
    for (let i = start; i <= end; i++) {
        html += `<button onclick="doSearch(${i})" class="${i === data.page ? 'active' : ''}">${i}</button>`;
    }

    html += `<button onclick="doSearch(${data.page + 1})" ${data.page >= data.pages ? 'disabled' : ''}>Next &raquo;</button>`;
    container.innerHTML = html;
}

/* ─── Stats ──────────────────────────────────────────────────────────────── */
function loadStats() {
    fetch('/api/stats')
        .then(r => r.json())
        .then(data => {
            document.getElementById('statTotal').textContent = data.total_projects;
            document.getElementById('statAmount').textContent =
                Number(data.total_amount).toLocaleString('en', {minimumFractionDigits: 0, maximumFractionDigits: 0});
            document.getElementById('statWon').textContent = data.status_counts['Won'] || 0;
            document.getElementById('statLost').textContent = data.status_counts['Lost'] || 0;

            // System tags
            const tagsEl = document.getElementById('systemTags');
            if (tagsEl && data.system_counts) {
                const sorted = Object.entries(data.system_counts).sort((a, b) => b[1] - a[1]);
                tagsEl.innerHTML = sorted.map(([sys, count]) =>
                    `<span class="system-tag" onclick="filterBySystem('${escHtml(sys)}')">${escHtml(sys)} (${count})</span>`
                ).join('');
            }
        })
        .catch(console.error);
}

function filterBySystem(system) {
    const el = document.getElementById('filterSystem');
    // Find matching option or set search
    let found = false;
    for (const opt of el.options) {
        if (opt.value === system) {
            el.value = system;
            found = true;
            break;
        }
    }
    if (!found) {
        document.getElementById('searchInput').value = system;
    }
    doSearch();
}

/* ─── CRUD ───────────────────────────────────────────────────────────────── */
function saveProject(event) {
    event.preventDefault();
    const form = document.getElementById('projectForm');
    const id = (document.getElementById('projectId') || {}).value;

    const systems = [];
    form.querySelectorAll('input[name="systems"]:checked').forEach(cb => {
        systems.push(cb.value);
    });

    const data = {
        quotation_number: form.quotation_number.value,
        client_name: form.client_name.value,
        project_name: form.project_name.value,
        project_description: form.project_description.value,
        systems: systems,
        amount: form.amount.value || 0,
        currency: form.currency.value,
        date_created: form.date_created.value,
        date_submitted: form.date_submitted.value,
        status: form.status.value,
        location: form.location.value,
        contact_person: form.contact_person.value,
        contact_phone: form.contact_phone.value,
        contact_email: form.contact_email.value,
        notes: form.notes.value
    };

    const url = id ? `/api/quotations/${id}` : '/api/quotations';
    const method = id ? 'PUT' : 'POST';

    fetch(url, {
        method: method,
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(data)
    })
    .then(r => r.json().then(d => ({ok: r.ok, data: d})))
    .then(({ok, data}) => {
        if (ok) {
            window.location.href = '/project/' + data.id;
        } else {
            alert('Error: ' + (data.error || 'Unknown error'));
        }
    })
    .catch(err => alert('Error saving: ' + err.message));
}

function deleteProject(id) {
    if (!confirm('Are you sure you want to delete this quotation?')) return;

    fetch(`/api/quotations/${id}`, { method: 'DELETE' })
        .then(r => r.json())
        .then(() => {
            // If on detail page, go back to dashboard
            if (window.location.pathname.startsWith('/project/')) {
                window.location.href = '/';
            } else {
                doSearch(currentPage);
                loadStats();
            }
        })
        .catch(err => alert('Error deleting: ' + err.message));
}

/* ─── Export ──────────────────────────────────────────────────────────────── */
function exportResults() {
    const q = (document.getElementById('searchInput') || {}).value || '';
    const status = (document.getElementById('filterStatus') || {}).value || '';
    const systems = (document.getElementById('filterSystem') || {}).value || '';

    const params = new URLSearchParams({ q, status, systems });
    window.location.href = '/api/export?' + params;
}

/* ─── Import ─────────────────────────────────────────────────────────────── */
function handleFileSelect(file) {
    if (!file) return;

    const ext = file.name.split('.').pop().toLowerCase();
    if (!['xlsx', 'xls'].includes(ext)) {
        alert('Please select an Excel file (.xlsx or .xls)');
        return;
    }

    const uploadZone = document.getElementById('uploadZone');
    const progress = document.getElementById('uploadProgress');
    const result = document.getElementById('importResult');

    uploadZone.style.display = 'none';
    progress.style.display = 'block';
    result.style.display = 'none';

    document.getElementById('progressText').textContent = `Uploading ${file.name}...`;

    const formData = new FormData();
    formData.append('file', file);

    fetch('/api/import', {
        method: 'POST',
        body: formData
    })
    .then(r => r.json().then(d => ({ok: r.ok, data: d})))
    .then(({ok, data}) => {
        progress.style.display = 'none';

        if (!ok) {
            alert('Import error: ' + (data.error || 'Unknown error'));
            uploadZone.style.display = 'block';
            return;
        }

        result.style.display = 'block';

        document.getElementById('resultStats').innerHTML = `
            <div class="result-stat success">
                <div class="num">${data.imported}</div>
                <div class="lbl">Imported</div>
            </div>
            <div class="result-stat warn">
                <div class="num">${data.skipped}</div>
                <div class="lbl">Skipped</div>
            </div>
        `;

        if (data.errors && data.errors.length > 0) {
            document.getElementById('resultErrors').innerHTML =
                '<p><strong>Errors:</strong></p>' +
                data.errors.map(e => `<p>${escHtml(e)}</p>`).join('');
        } else {
            document.getElementById('resultErrors').innerHTML = '';
        }
    })
    .catch(err => {
        progress.style.display = 'none';
        uploadZone.style.display = 'block';
        alert('Upload failed: ' + err.message);
    });
}

function resetUpload() {
    document.getElementById('uploadZone').style.display = 'block';
    document.getElementById('importResult').style.display = 'none';
    document.getElementById('fileInput').value = '';
}

/* ─── Helpers ────────────────────────────────────────────────────────────── */
function escHtml(str) {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}
