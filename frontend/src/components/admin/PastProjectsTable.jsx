import { useState, useEffect, useRef } from 'react';
import {
  PiFolderSimple,
  PiMagnifyingGlass,
  PiTrash,
  PiPlusBold,
  PiUploadSimple,
  PiPencilSimple,
  PiWarningCircle,
} from 'react-icons/pi';
import {
  fetchPastProjects,
  addPastProject,
  updatePastProject,
  deletePastProject,
  importPastProjectsPdf,
} from '../../services/api';

const KNOWN_PERIODS = ['2025-26', '2022-25', '2021-25', '2020-24', '2019-23', '2018-22'];

export default function PastProjectsTable() {
  const [projects, setProjects] = useState([]);
  const [totalCount, setTotalCount] = useState(0);
  const [manualReviewCount, setManualReviewCount] = useState(0);
  const [availablePeriods, setAvailablePeriods] = useState(KNOWN_PERIODS);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [selectedPeriod, setSelectedPeriod] = useState('');
  const [reviewFilter, setReviewFilter] = useState(''); // '' or 'true'

  // Modal for manual addition
  const [showAddModal, setShowAddModal] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newPeriod, setNewPeriod] = useState('2025-26');
  const [newGroupNo, setNewGroupNo] = useState('');
  const [newGuide, setNewGuide] = useState('');
  const [newBroadArea, setNewBroadArea] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Resolve Missing Title Modal (Manual Review)
  const [editingRecord, setEditingRecord] = useState(null);
  const [editTitleValue, setEditTitleValue] = useState('');
  const [savingEdit, setSavingEdit] = useState(false);

  // PDF Import state
  const pdfInputRef = useRef(null);
  const [importingPdf, setImportingPdf] = useState(false);
  const [importSummary, setImportSummary] = useState(null);

  const [notice, setNotice] = useState('');
  const [errorNotice, setErrorNotice] = useState('');

  const loadPastProjects = async () => {
    setLoading(true);
    const res = await fetchPastProjects(search, selectedPeriod, reviewFilter);
    if (res && res.success) {
      setProjects(res.projects || []);
      setTotalCount(typeof res.total_count === 'number' ? res.total_count : (res.projects || []).length);
      setManualReviewCount(res.manual_review_count || 0);
      if (Array.isArray(res.periods) && res.periods.length > 0) {
        const merged = Array.from(new Set([...res.periods, ...KNOWN_PERIODS]));
        merged.sort((a, b) => b.localeCompare(a));
        setAvailablePeriods(merged);
      }
    }
    setLoading(false);
  };

  useEffect(() => {
    const timer = setTimeout(loadPastProjects, 300);
    return () => clearTimeout(timer);
  }, [search, selectedPeriod, reviewFilter]);

  const handleDelete = async (id, title) => {
    if (!window.confirm(`Are you sure you want to delete past project '${title || 'Flagged Record'}'?`)) return;
    try {
      const res = await deletePastProject(id);
      if (res && res.success) {
        setNotice(`Deleted past project '${title || 'Record'}' successfully.`);
        loadPastProjects();
      }
    } catch (err) {
      setErrorNotice(err.message || 'Failed to delete past project record.');
    }
  };

  const handleAddSubmit = async (e) => {
    e.preventDefault();
    if (!newTitle.trim()) return;

    try {
      setSubmitting(true);
      setErrorNotice('');
      const res = await addPastProject({
        project_title: newTitle.trim(),
        source_period: newPeriod,
        group_no: newGroupNo.trim() || undefined,
        guide_name: newGuide.trim() || undefined,
        broad_area: newBroadArea.trim() || undefined,
      });
      if (res && res.success) {
        setNotice('Added past project to repository successfully!');
        setShowAddModal(false);
        setNewTitle('');
        setNewGroupNo('');
        setNewGuide('');
        setNewBroadArea('');
        loadPastProjects();
      }
    } catch (err) {
      setErrorNotice(err.message || 'Failed to add project to repository.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleResolveSubmit = async (e) => {
    e.preventDefault();
    if (!editingRecord || !editTitleValue.trim()) return;
    try {
      setSavingEdit(true);
      setErrorNotice('');
      const res = await updatePastProject(editingRecord.id, { project_title: editTitleValue.trim() });
      if (res && res.success) {
        setNotice(`Resolved title for ${editingRecord.group_no || 'record'} successfully.`);
        setEditingRecord(null);
        setEditTitleValue('');
        loadPastProjects();
      }
    } catch (err) {
      setErrorNotice(err.message || 'Failed to update project title.');
    } finally {
      setSavingEdit(false);
    }
  };

  const handlePdfUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    e.target.value = '';
    setNotice('');
    setErrorNotice('');
    setImportSummary(null);

    const formData = new FormData();
    formData.append('file', file);

    try {
      setImportingPdf(true);
      const res = await importPastProjectsPdf(formData);
      if (res && res.success) {
        setImportSummary(res);
        setNotice(
          `PDF Import Complete (${res.source_period}): ${res.imported_count} imported, ${res.manual_review_count} flagged for manual review, ${res.duplicate_count} duplicates skipped.`
        );
        loadPastProjects();
      } else {
        setErrorNotice(res?.message || 'PDF import failed.');
      }
    } catch (err) {
      setErrorNotice(err?.message || 'Failed to import PDF project list.');
    } finally {
      setImportingPdf(false);
    }
  };

  return (
    <div className="ad-card" id="past-repository" style={{ marginTop: 24 }}>
      <div className="ad-card__head" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
        <h2 className="ad-card__title">
          <PiFolderSimple className="ad-card__title-icon" /> 5-Year Past Project Repository ({totalCount || projects.length} Records)
        </h2>
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          <input
            ref={pdfInputRef}
            type="file"
            accept=".pdf"
            style={{ display: 'none' }}
            onChange={handlePdfUpload}
          />
          <button
            type="button"
            className="sd-btn sd-btn-outline"
            style={{ padding: '6px 12px', fontSize: '12.5px' }}
            disabled={importingPdf}
            onClick={() => pdfInputRef.current?.click()}
          >
            <PiUploadSimple /> {importingPdf ? 'Importing PDF...' : 'Import PDF'}
          </button>
          <button
            className="sd-btn sd-btn-primary"
            style={{ padding: '6px 14px', fontSize: '12.5px' }}
            onClick={() => setShowAddModal(true)}
          >
            <PiPlusBold /> Add Past Project
          </button>
        </div>
      </div>

      <div style={{ fontSize: '13px', color: 'var(--text-secondary)', marginBottom: '16px' }}>
        Official PRMES historical repository indexed across academic batches (including 2018–25 Excel records and 2025–26 PDF group lists). Used for project title similarity checking.
      </div>

      {importSummary && (
        <div style={{ padding: '12px 14px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--accent-cyan)', marginBottom: '16px', fontSize: '12.5px' }}>
          <div style={{ fontWeight: 700, color: 'var(--accent-cyan)', marginBottom: '6px' }}>
            PDF Import Summary ({importSummary.source_period})
          </div>
          <div style={{ display: 'flex', gap: '14px', flexWrap: 'wrap', color: 'var(--text-primary)' }}>
            <span>Extracted Groups: <strong>{importSummary.total_groups_extracted}</strong></span>
            <span style={{ color: '#2dd478' }}>Imported: <strong>{importSummary.imported_count}</strong></span>
            <span style={{ color: 'var(--accent-amber)' }}>Manual Review: <strong>{importSummary.manual_review_count}</strong></span>
            <span>Duplicates: <strong>{importSummary.duplicate_count}</strong></span>
            <span>Skipped: <strong>{importSummary.skipped_count}</strong></span>
            <span>Repository Total: <strong>{importSummary.total_repository_count}</strong></span>
          </div>
        </div>
      )}

      {notice && (
        <div style={{ padding: '10px 14px', borderRadius: 'var(--radius-sm)', background: 'var(--accent-cyan-soft)', border: '1px solid var(--accent-cyan)', color: 'var(--accent-cyan)', fontSize: '13px', marginBottom: '16px' }}>
          ℹ️ {notice}
        </div>
      )}

      {errorNotice && (
        <div style={{ padding: '10px 14px', borderRadius: 'var(--radius-sm)', background: 'rgba(255, 98, 89, 0.12)', border: '1px solid rgba(255, 98, 89, 0.3)', color: '#ff6259', fontSize: '13px', marginBottom: '16px' }}>
          ⚠️ {errorNotice}
        </div>
      )}

      {/* FILTER BAR */}
      <div style={{ display: 'flex', gap: '12px', marginBottom: '16px', flexWrap: 'wrap', alignItems: 'center' }}>
        <div style={{ flex: 1, minWidth: '240px', position: 'relative' }}>
          <PiMagnifyingGlass style={{ position: 'absolute', left: '12px', top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)' }} />
          <input
            type="text"
            className="register-input"
            style={{ width: '100%', paddingLeft: '36px', paddingRight: '12px', height: '38px', fontSize: '13px' }}
            placeholder="Search by project title, group, broad area/domain, guide, or student..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <select
          className="register-input"
          style={{ width: '190px', height: '38px', fontSize: '13px', background: 'var(--bg-surface)' }}
          value={selectedPeriod}
          onChange={(e) => setSelectedPeriod(e.target.value)}
        >
          <option value="">All Source Periods ({totalCount})</option>
          {availablePeriods.map((period) => (
            <option key={period} value={period}>
              {period === '2025-26' ? '2025–26' : period}
            </option>
          ))}
        </select>

        {manualReviewCount > 0 && (
          <button
            type="button"
            className={`gd-filter-pill ${reviewFilter === 'true' ? 'gd-filter-pill--active' : ''}`}
            style={{ height: '38px' }}
            onClick={() => setReviewFilter(reviewFilter === 'true' ? '' : 'true')}
          >
            <PiWarningCircle style={{ marginRight: 6, verticalAlign: 'middle' }} />
            Manual Review ({manualReviewCount})
          </button>
        )}
      </div>

      {/* REPOSITORY TABLE */}
      <div style={{ overflowX: 'auto', maxHeight: '460px', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-hairline)' }}>
        <table className="ad-table" style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '13px' }}>
          <thead>
            <tr style={{ background: 'var(--bg-canvas)', borderBottom: '1px solid var(--border-hairline)' }}>
              <th style={{ padding: '10px 14px' }}>Project Title</th>
              <th style={{ padding: '10px 14px' }}>Broad Area / Domain</th>
              <th style={{ padding: '10px 14px' }}>Source Period</th>
              <th style={{ padding: '10px 14px' }}>Group</th>
              <th style={{ padding: '10px 14px' }}>Faculty Guide</th>
              <th style={{ padding: '10px 14px' }}>Students</th>
              <th style={{ padding: '10px 14px', textAlign: 'right' }}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={7} style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>
                  Loading past projects repository...
                </td>
              </tr>
            ) : projects.length === 0 ? (
              <tr>
                <td colSpan={7} style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>
                  No repository records matching search.
                </td>
              </tr>
            ) : (
              projects.map((p) => (
                <tr key={p.id} style={{ borderBottom: '1px solid var(--border-hairline)' }}>
                  <td style={{ padding: '10px 14px', fontWeight: 600, color: 'var(--text-primary)', minWidth: '220px' }}>
                    {p.needs_manual_review || !p.project_title ? (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                        <span className="sd-urgency-pill sd-urgency-pill--approaching" style={{ alignSelf: 'flex-start', fontSize: '11px' }}>
                          Manual Review Required (No Title in PDF)
                        </span>
                        {p.department && (
                          <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                            {p.department}{p.semester ? ` · Sem ${p.semester}` : ''}
                          </span>
                        )}
                      </div>
                    ) : (
                      <div>
                        <div>{p.project_title}</div>
                        {p.department && (
                          <div style={{ fontSize: '11px', color: 'var(--text-muted)', fontWeight: 400 }}>
                            {p.department}{p.semester ? ` · Sem ${p.semester}` : ''}
                          </div>
                        )}
                      </div>
                    )}
                  </td>
                  <td style={{ padding: '10px 14px', color: p.broad_area ? 'var(--accent-cyan)' : 'var(--text-muted)' }}>
                    {p.broad_area || '-'}
                  </td>
                  <td style={{ padding: '10px 14px', whiteSpace: 'nowrap' }}>
                    <span className="sd-welcome-card__status-pill" style={{ fontSize: '11px', padding: '2px 8px' }}>
                      {p.source_period === '2025-26' ? '2025–26' : p.source_period}
                    </span>
                  </td>
                  <td style={{ padding: '10px 14px', fontFamily: 'var(--font-mono)', fontWeight: 700, color: 'var(--text-secondary)' }}>
                    {p.group_no || '-'}
                  </td>
                  <td style={{ padding: '10px 14px', color: 'var(--text-secondary)' }}>
                    {p.guide_name || '-'}
                  </td>
                  <td style={{ padding: '10px 14px', color: 'var(--text-secondary)', fontSize: '12px', minWidth: '180px' }}>
                    {Array.isArray(p.students) && p.students.length > 0 ? (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                        {p.students.map((s, idx) => (
                          <div key={idx}>
                            <strong style={{ color: 'var(--text-primary)' }}>{s.name}</strong>{' '}
                            <span style={{ fontFamily: 'var(--font-mono)', fontSize: '11px', color: 'var(--text-muted)' }}>
                              ({s.usn})
                            </span>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <span style={{ color: 'var(--text-muted)' }}>-</span>
                    )}
                  </td>
                  <td style={{ padding: '10px 14px', textAlign: 'right', whiteSpace: 'nowrap' }}>
                    <div style={{ display: 'inline-flex', gap: '6px' }}>
                      {(p.needs_manual_review || !p.project_title) && (
                        <button
                          type="button"
                          className="sd-btn sd-btn-outline"
                          style={{ padding: '4px 8px', fontSize: '11px', color: 'var(--accent-cyan)', border: '1px solid rgba(56, 189, 248, 0.35)' }}
                          onClick={() => {
                            setEditingRecord(p);
                            setEditTitleValue('');
                          }}
                        >
                          <PiPencilSimple /> Add Title
                        </button>
                      )}
                      <button
                        className="sd-btn sd-btn-outline"
                        style={{ padding: '4px 8px', fontSize: '11px', color: '#ff6259', border: '1px solid rgba(255, 98, 89, 0.3)' }}
                        onClick={() => handleDelete(p.id, p.project_title || p.group_no)}
                      >
                        <PiTrash /> Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* ADD MODAL */}
      {showAddModal && (
        <div className="sd-modal-backdrop" onClick={() => setShowAddModal(false)}>
          <div className="sd-modal" style={{ maxWidth: 480 }} onClick={(e) => e.stopPropagation()}>
            <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '18px', fontWeight: 700, marginBottom: '16px' }}>
              Add Record to Past Project Repository
            </h3>

            <form onSubmit={handleAddSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px' }}>Project Title *</label>
                <input
                  type="text"
                  className="register-input"
                  style={{ width: '100%', padding: '8px 12px' }}
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  required
                />
              </div>

              <div>
                <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px' }}>Source Period *</label>
                <input
                  type="text"
                  className="register-input"
                  style={{ width: '100%', padding: '8px 12px' }}
                  placeholder="e.g. 2025-26"
                  value={newPeriod}
                  onChange={(e) => setNewPeriod(e.target.value)}
                  required
                />
              </div>

              <div>
                <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px' }}>Broad Area / Domain (Optional)</label>
                <input
                  type="text"
                  className="register-input"
                  style={{ width: '100%', padding: '8px 12px' }}
                  placeholder="e.g. Machine Learning"
                  value={newBroadArea}
                  onChange={(e) => setNewBroadArea(e.target.value)}
                />
              </div>

              <div>
                <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px' }}>Group No. (Optional)</label>
                <input
                  type="text"
                  className="register-input"
                  style={{ width: '100%', padding: '8px 12px' }}
                  placeholder="e.g. G1"
                  value={newGroupNo}
                  onChange={(e) => setNewGroupNo(e.target.value)}
                />
              </div>

              <div>
                <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px' }}>Faculty Guide (Optional)</label>
                <input
                  type="text"
                  className="register-input"
                  style={{ width: '100%', padding: '8px 12px' }}
                  placeholder="e.g. Prof. Suresh C"
                  value={newGuide}
                  onChange={(e) => setNewGuide(e.target.value)}
                />
              </div>

              <div style={{ display: 'flex', gap: '10px', marginTop: '10px' }}>
                <button type="button" className="sd-btn sd-btn-outline" style={{ flex: 1 }} onClick={() => setShowAddModal(false)}>
                  Cancel
                </button>
                <button type="submit" className="sd-btn sd-btn-primary" style={{ flex: 1 }} disabled={submitting}>
                  {submitting ? 'Saving...' : 'Add Record'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MANUAL REVIEW RESOLVE TITLE MODAL */}
      {editingRecord && (
        <div className="sd-modal-backdrop" onClick={() => setEditingRecord(null)}>
          <div className="sd-modal" style={{ maxWidth: 460 }} onClick={(e) => e.stopPropagation()}>
            <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '18px', fontWeight: 700, marginBottom: '10px' }}>
              Resolve Missing Project Title ({editingRecord.group_no})
            </h3>
            <p style={{ fontSize: '12.5px', color: 'var(--text-secondary)', marginBottom: '14px' }}>
              Guide: <strong>{editingRecord.guide_name || 'N/A'}</strong> · Domain: <strong>{editingRecord.broad_area || 'N/A'}</strong>
            </p>
            <form onSubmit={handleResolveSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div>
                <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px' }}>Verified Project Title *</label>
                <input
                  type="text"
                  className="register-input"
                  style={{ width: '100%', padding: '8px 12px' }}
                  placeholder="Enter verified project title..."
                  value={editTitleValue}
                  onChange={(e) => setEditTitleValue(e.target.value)}
                  required
                />
              </div>
              <div style={{ display: 'flex', gap: '10px' }}>
                <button type="button" className="sd-btn sd-btn-outline" style={{ flex: 1 }} onClick={() => setEditingRecord(null)}>
                  Cancel
                </button>
                <button type="submit" className="sd-btn sd-btn-primary" style={{ flex: 1 }} disabled={savingEdit}>
                  {savingEdit ? 'Saving...' : 'Save Verified Title'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
