import { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  PiChalkboardTeacher,
  PiMagnifyingGlass,
  PiPlusBold,
  PiPencilSimple,
  PiTrash,
  PiX,
  PiCheckCircle,
  PiWarningCircle,
  PiUploadSimple,
  PiPower,
} from 'react-icons/pi';
import {
  fetchAdminGuides,
  createAdminGuide,
  updateAdminGuide,
  updateAdminGuideStatus,
  deleteAdminGuide,
  fetchHodGuides,
  updateHodGuideStatus,
} from '../../services/api';
import { FIXED_PROJECT_DOMAINS } from '../../constants/domains';
import FacultyImport from './FacultyImport';

export default function GuideFacultyManagement({ portalRole = 'ADMIN', fixedDepartment = null, onAccountUpdated = null }) {
  const isHod = portalRole === 'HOD';

  const [guides, setGuides] = useState([]);
  const [loading, setLoading] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [deptFilter, setDeptFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [notice, setNotice] = useState('');
  const [errorNotice, setErrorNotice] = useState('');
  const [showImportModal, setShowImportModal] = useState(false);

  // Add / Edit Modal (Admin)
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingGuide, setEditingGuide] = useState(null);
  const [formData, setFormData] = useState({
    full_name: '',
    email: '',
    department: fixedDepartment || 'Computer Science & Engineering',
    designation: 'Assistant Professor',
    preference_1: FIXED_PROJECT_DOMAINS[0] || 'Artificial Intelligence & Machine Learning',
    preference_2: FIXED_PROJECT_DOMAINS[1] || 'Data Science & Analytics',
    preference_3: FIXED_PROJECT_DOMAINS[2] || 'Cyber Security',
    password: '',
    status: 'Active',
  });
  const [submitting, setSubmitting] = useState(false);

  // Confirmation + Reassignment Modal for Deactivate / Reactivate / Safe Delete
  const [confirmState, setConfirmState] = useState(null);
  const [actionBusy, setActionBusy] = useState(false);

  const loadGuides = useCallback(async () => {
    try {
      setLoading(true);
      setErrorNotice('');
      const res = isHod ? await fetchHodGuides() : await fetchAdminGuides();
      if (res && res.success) {
        setGuides(res.guides || []);
      } else if (res && !res.success) {
        setErrorNotice(res.message || 'Failed to load faculty guides.');
      }
    } catch (err) {
      setErrorNotice(err?.message || 'Failed to load faculty guides.');
    } finally {
      setLoading(false);
    }
  }, [isHod]);

  useEffect(() => {
    loadGuides();
  }, [loadGuides]);

  const departments = ['All', ...new Set(guides.map((g) => g.department).filter(Boolean))];

  const filteredGuides = guides.filter((g) => {
    const term = searchTerm.toLowerCase();
    const matchesSearch =
      (g.full_name || '').toLowerCase().includes(term) ||
      (g.email || '').toLowerCase().includes(term) ||
      (g.specialization || '').toLowerCase().includes(term) ||
      (g.department || '').toLowerCase().includes(term);

    const accStatus = g.account_status || 'Active';
    const matchesDept = isHod || deptFilter === 'All' || g.department === deptFilter;
    const matchesStatus = statusFilter === 'ALL' || accStatus.toLowerCase() === statusFilter.toLowerCase();
    return matchesSearch && matchesDept && matchesStatus;
  });

  const handleOpenAdd = () => {
    setEditingGuide(null);
    setFormData({
      full_name: '',
      email: '',
      department: fixedDepartment || 'Computer Science & Engineering',
      designation: 'Assistant Professor',
      preference_1: FIXED_PROJECT_DOMAINS[0],
      preference_2: FIXED_PROJECT_DOMAINS[1],
      preference_3: FIXED_PROJECT_DOMAINS[2],
      password: '',
      status: 'Active',
    });
    setIsModalOpen(true);
  };

  const handleOpenEdit = (guide) => {
    setEditingGuide(guide);
    const prefs = guide.specialization_preferences || [];
    setFormData({
      full_name: guide.full_name || '',
      email: guide.email || '',
      department: guide.department || 'Computer Science & Engineering',
      designation: guide.designation || 'Assistant Professor',
      preference_1: guide.preference_1 || prefs[0] || guide.specialization || FIXED_PROJECT_DOMAINS[0],
      preference_2: guide.preference_2 || prefs[1] || FIXED_PROJECT_DOMAINS[1],
      preference_3: guide.preference_3 || prefs[2] || FIXED_PROJECT_DOMAINS[2],
      password: '',
      status: guide.account_status || 'Active',
    });
    setIsModalOpen(true);
  };

  const openStatusConfirm = (guide) => {
    const curStatus = guide.account_status || 'Active';
    const nextStatus = curStatus === 'Active' ? 'Inactive' : 'Active';
    const activeTeams = guide.history?.active_teams || [];
    const eligibleGuides = guide.eligible_replacements || [];
    const initMap = {};
    const defaultTarget = eligibleGuides[0]?.id ? String(eligibleGuides[0].id) : '';
    activeTeams.forEach((t) => {
      initMap[t.id] = defaultTarget;
    });
    setConfirmState({
      mode: 'status',
      guide,
      nextStatus,
      activeTeams,
      eligibleGuides,
      reassignments: initMap,
      modalError: '',
      confirmChecked: true,
    });
  };

  const openDeleteConfirm = (guide) => {
    setConfirmState({
      mode: 'delete',
      guide,
      nextStatus: null,
      activeTeams: guide.history?.active_teams || [],
      eligibleGuides: [],
      reassignments: {},
      modalError: '',
      confirmChecked: false,
    });
  };

  const handleConfirmAction = async () => {
    if (!confirmState?.guide) return;
    const { mode, guide, nextStatus, activeTeams, reassignments, confirmChecked } = confirmState;

    setActionBusy(true);
    setErrorNotice('');
    setNotice('');
    try {
      if (mode === 'status') {
        const payload = { status: nextStatus };
        if (nextStatus === 'Inactive' && activeTeams.length > 0) {
          const cleanMap = {};
          for (const t of activeTeams) {
            if (!reassignments[t.id]) {
              setConfirmState((prev) => ({
                ...prev,
                modalError: `Please select a replacement active guide for team ${t.team_id}.`,
              }));
              setActionBusy(false);
              return;
            }
            cleanMap[String(t.id)] = Number(reassignments[t.id]);
          }
          payload.reassignments = cleanMap;
        }
        const res = isHod
          ? await updateHodGuideStatus(guide.id, payload)
          : await updateAdminGuideStatus(guide.id, payload);
        if (res && res.success) {
          setNotice(res.message || `Project Guide ${guide.full_name} updated to ${nextStatus}.`);
          setConfirmState(null);
          await loadGuides();
          if (onAccountUpdated) onAccountUpdated();
        } else {
          setConfirmState((prev) => ({ ...prev, modalError: res?.message || 'Failed to update guide status.' }));
        }
      } else if (mode === 'delete') {
        if (!confirmChecked) return;
        const res = await deleteAdminGuide(guide.id, true);
        if (res && res.success) {
          setNotice(res.message || `Project Guide ${guide.full_name} permanently deleted.`);
          setConfirmState(null);
          await loadGuides();
          if (onAccountUpdated) onAccountUpdated();
        } else {
          setConfirmState((prev) => ({ ...prev, modalError: res?.message || 'Unable to permanently delete guide.' }));
        }
      }
    } catch (err) {
      if (err?.requires_reassignment) {
        const nextActive = err.active_teams || [];
        const nextEligible = err.eligible_guides || [];
        const initMap = {};
        const defTarget = nextEligible[0]?.id ? String(nextEligible[0].id) : '';
        nextActive.forEach((t) => {
          initMap[t.id] = defTarget;
        });
        setConfirmState((prev) => ({
          ...prev,
          activeTeams: nextActive,
          eligibleGuides: nextEligible,
          reassignments: initMap,
          modalError: err.message || 'Please reassign active teams before deactivation.',
        }));
      } else {
        setConfirmState((prev) => ({
          ...prev,
          modalError: err?.message || 'Account management action failed.',
        }));
      }
    } finally {
      setActionBusy(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrorNotice('');

    if (new Set([formData.preference_1, formData.preference_2, formData.preference_3]).size < 3) {
      setErrorNotice('Please select three distinct domain preferences (Preferences 1, 2, and 3 must be different).');
      return;
    }

    setSubmitting(true);
    try {
      if (editingGuide) {
        const res = await updateAdminGuide(editingGuide.id, formData);
        if (res && res.success) {
          setNotice(`Faculty Guide ${formData.full_name} updated successfully.`);
          setIsModalOpen(false);
          loadGuides();
        } else {
          setErrorNotice(res?.message || 'Failed to update guide.');
        }
      } else {
        const res = await createAdminGuide(formData);
        if (res && res.success) {
          setNotice(`Faculty Guide ${formData.full_name} added successfully.`);
          setIsModalOpen(false);
          loadGuides();
        } else {
          setErrorNotice(res?.message || 'Failed to add guide.');
        }
      }
    } catch (err) {
      setErrorNotice(err?.message || 'Operation failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="ad-card" id="faculty">
      {/* Head */}
      <div className="ad-card__head" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
        <div>
          <h2 className="ad-card__title" style={{ margin: 0 }}>
            <PiChalkboardTeacher className="ad-card__title-icon" /> Project Guide Management{fixedDepartment ? ` — ${fixedDepartment}` : ''}
          </h2>
          <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
            {isHod
              ? 'Department-scoped guide oversight · Active teams must be reassigned before deactivating a guide'
              : 'Strict Capacity Limit: Maximum 3 teams per guide.'}
          </span>
        </div>

        {!isHod && (
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <button
              className="gd-btn gd-btn-outline"
              style={{ padding: '6px 14px', fontSize: '12.5px', display: 'flex', alignItems: 'center', gap: '6px' }}
              onClick={() => setShowImportModal(!showImportModal)}
            >
              <PiUploadSimple /> {showImportModal ? 'Hide Import' : 'Batch Import Faculty'}
            </button>
            <button
              className="gd-btn gd-btn-primary"
              style={{ padding: '6px 14px', fontSize: '12.5px', display: 'flex', alignItems: 'center', gap: '6px' }}
              onClick={handleOpenAdd}
            >
              <PiPlusBold /> Add Guide
            </button>
          </div>
        )}
      </div>

      {notice && (
        <div style={{ padding: '10px 14px', borderRadius: 'var(--radius-sm)', background: 'var(--accent-cyan-soft)', border: '1px solid var(--accent-cyan)', color: 'var(--accent-cyan)', fontSize: '13px', marginBottom: '16px' }}>
          <PiCheckCircle style={{ verticalAlign: 'middle', marginRight: '6px' }} /> {notice}
        </div>
      )}

      {errorNotice && (
        <div style={{ padding: '10px 14px', borderRadius: 'var(--radius-sm)', background: 'rgba(255, 98, 89, 0.12)', border: '1px solid rgba(255, 98, 89, 0.3)', color: '#ff6259', fontSize: '13px', marginBottom: '16px' }}>
          <PiWarningCircle style={{ verticalAlign: 'middle', marginRight: '6px' }} /> {errorNotice}
        </div>
      )}

      {/* Batch Import Section collapsible */}
      {showImportModal && (
        <div style={{ marginBottom: '20px' }}>
          <FacultyImport onImportSuccess={loadGuides} />
        </div>
      )}

      {/* Search & Filter Bar */}
      <div className="gd-filter-bar" style={{ marginBottom: '18px', gap: '12px', flexWrap: 'wrap' }}>
        <div className="gd-search-input" style={{ maxWidth: '360px' }}>
          <PiMagnifyingGlass style={{ color: 'var(--text-muted)' }} />
          <input
            type="text"
            placeholder="Search by Guide Name, Specialization, Email..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
          {!isHod && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <label style={{ fontSize: '12px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>Dept:</label>
              <select
                value={deptFilter}
                onChange={(e) => setDeptFilter(e.target.value)}
                style={{ padding: '6px 12px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-canvas)', border: '1px solid var(--border-hairline)', color: 'var(--text-primary)', fontSize: '12.5px' }}
              >
                {departments.map((d) => (
                  <option key={d} value={d}>{d}</option>
                ))}
              </select>
            </div>
          )}
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <label style={{ fontSize: '12px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>Status:</label>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              style={{ padding: '6px 12px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-canvas)', border: '1px solid var(--border-hairline)', color: 'var(--text-primary)', fontSize: '12.5px' }}
            >
              <option value="ALL">All Statuses</option>
              <option value="Active">Active</option>
              <option value="Inactive">Inactive</option>
            </select>
          </div>
          <span className="sd-welcome-card__status-pill">
            {filteredGuides.length} Registered Guide{filteredGuides.length === 1 ? '' : 's'}
          </span>
        </div>
      </div>

      {/* Guides Table */}
      {loading ? (
        <div style={{ padding: '32px', textAlign: 'center', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>
          Loading faculty guides from database...
        </div>
      ) : guides.length === 0 ? (
        <div className="gd-empty-state" style={{ padding: '36px 20px', textAlign: 'center' }}>
          <div className="gd-empty-state__icon" style={{ fontSize: '32px', marginBottom: '8px' }}>👨‍🏫</div>
          <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '16px', fontWeight: 600, color: 'var(--text-primary)', margin: 0 }}>
            No faculty guides registered yet.
          </h3>
          <p style={{ fontSize: '13px', color: 'var(--text-secondary)', margin: '4px 0 0' }}>
            Add new guides or import faculty via Excel file.
          </p>
        </div>
      ) : (
        <div className="cd-table-container">
          <table className="cd-table">
            <thead>
              <tr>
                <th>Faculty Name</th>
                <th>Email</th>
                <th>Department</th>
                <th>Domain Preferences</th>
                <th>Assigned Teams</th>
                <th>Available Capacity</th>
                <th>Assigned Teams List</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredGuides.map((g) => {
                const assigned = g.assigned_count ?? (g.assigned_teams ? g.assigned_teams.length : 0);
                const capacity = 3;
                const available = Math.max(0, capacity - assigned);
                const isFull = available === 0;
                const prefs = g.specialization_preferences || [];

                return (
                  <tr key={g.id}>
                    <td style={{ fontWeight: 600 }}>{g.full_name}</td>
                    <td style={{ color: 'var(--text-secondary)' }}>{g.email}</td>
                    <td>{g.department || '-'}</td>
                    <td>
                      {prefs.length > 0 ? (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '2px', fontSize: '11px' }}>
                          <div><span style={{ color: 'var(--accent-cyan)', fontWeight: 700 }}>1:</span> {prefs[0]}</div>
                          {prefs[1] && <div><span style={{ color: 'var(--accent-purple)', fontWeight: 700 }}>2:</span> {prefs[1]}</div>}
                          {prefs[2] && <div><span style={{ color: 'var(--text-muted)', fontWeight: 700 }}>3:</span> {prefs[2]}</div>}
                        </div>
                      ) : (
                        <span style={{ color: 'var(--text-primary)', fontSize: '12px' }}>{g.specialization || 'General'}</span>
                      )}
                    </td>
                    <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: assigned > 0 ? 'var(--accent-cyan)' : 'var(--text-muted)' }}>
                      Assigned: {assigned} / {capacity}
                    </td>
                    <td>
                      <span className={`sd-urgency-pill ${isFull ? 'sd-urgency-pill--approaching' : 'sd-doc-status-pill--approved'}`}>
                        {isFull ? 'FULL (0 Slots)' : `${available} Available`}
                      </span>
                    </td>
                    <td>
                      {g.assigned_teams && g.assigned_teams.length > 0 ? (
                        <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap' }}>
                          {g.assigned_teams.map((t, idx) => (
                            <span
                              key={idx}
                              style={{
                                fontFamily: 'var(--font-mono)',
                                fontSize: '11px',
                                background: 'rgba(56, 189, 248, 0.12)',
                                color: 'var(--accent-cyan)',
                                padding: '2px 6px',
                                borderRadius: '4px',
                                border: '1px solid rgba(56, 189, 248, 0.3)',
                              }}
                            >
                              {t}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>None</span>
                      )}
                    </td>
                    <td>
                      <span className={`sd-doc-status-pill ${(g.account_status || 'Active') === 'Active' ? 'sd-doc-status-pill--approved' : 'sd-urgency-pill--overdue'}`}>
                        {g.account_status || 'Active'}
                      </span>
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                        {!isHod && (
                          <button
                            className="gd-btn gd-btn-outline"
                            style={{ padding: '3px 8px', fontSize: '11.5px' }}
                            onClick={() => handleOpenEdit(g)}
                            title="Edit Guide"
                          >
                            <PiPencilSimple /> Edit
                          </button>
                        )}
                        <button
                          type="button"
                          className="gd-btn gd-btn-outline"
                          style={{
                            padding: '3px 8px',
                            fontSize: '11.5px',
                            color: (g.account_status || 'Active') === 'Active' ? 'var(--accent-amber)' : '#2dd478',
                          }}
                          onClick={() => openStatusConfirm(g)}
                          title={(g.account_status || 'Active') === 'Active' ? 'Deactivate Guide Account (Recommended)' : 'Reactivate Guide Account'}
                        >
                          <PiPower /> {(g.account_status || 'Active') === 'Active' ? 'Deactivate' : 'Reactivate'}
                        </button>
                        {!isHod && (
                          <button
                            type="button"
                            className="gd-btn gd-btn-outline"
                            style={{
                              padding: '3px 8px',
                              fontSize: '11.5px',
                              color: g.safe_to_delete ? '#ff6259' : 'var(--text-muted)',
                              opacity: g.safe_to_delete ? 1 : 0.65,
                            }}
                            onClick={() => openDeleteConfirm(g)}
                            title={g.safe_to_delete ? 'Permanently delete unused guide account' : (g.delete_block_reason || 'Cannot delete: guide has project history')}
                          >
                            <PiTrash />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Add / Edit Modal */}
      <AnimatePresence>
        {isModalOpen && (
          <div className="sd-modal-backdrop" onClick={() => setIsModalOpen(false)}>
            <motion.div
              className="sd-modal"
              style={{ maxWidth: 500 }}
              initial={{ opacity: 0, scale: 0.95, y: 16 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.95, y: 16 }}
              onClick={(e) => e.stopPropagation()}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '18px' }}>
                <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '18px', fontWeight: 700, margin: 0, color: 'var(--text-primary)' }}>
                  {editingGuide ? 'Edit Faculty Guide' : 'Add New Faculty Guide'}
                </h3>
                <button
                  type="button"
                  style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', fontSize: 20, cursor: 'pointer' }}
                  onClick={() => setIsModalOpen(false)}
                >
                  <PiX />
                </button>
              </div>

              <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
                <div>
                  <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px', color: 'var(--text-muted)' }}>
                    Full Name *
                  </label>
                  <input
                    type="text"
                    className="register-input"
                    value={formData.full_name}
                    onChange={(e) => setFormData({ ...formData, full_name: e.target.value })}
                    placeholder="Prof. / Dr. Full Name"
                    required
                  />
                </div>

                <div>
                  <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px', color: 'var(--text-muted)' }}>
                    Email Address *
                  </label>
                  <input
                    type="email"
                    className="register-input"
                    value={formData.email}
                    onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                    placeholder="faculty@gndec.edu.in"
                    required
                  />
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                  <div>
                    <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px', color: 'var(--text-muted)' }}>
                      Department *
                    </label>
                    <input
                      type="text"
                      className="register-input"
                      value={formData.department}
                      onChange={(e) => setFormData({ ...formData, department: e.target.value })}
                      required
                    />
                  </div>
                  <div>
                    <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px', color: 'var(--text-muted)' }}>
                      Designation
                    </label>
                    <input
                      type="text"
                      className="register-input"
                      value={formData.designation}
                      onChange={(e) => setFormData({ ...formData, designation: e.target.value })}
                      placeholder="e.g. Associate Professor"
                    />
                  </div>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 'bold', color: 'var(--text-main)' }}>
                    Domain Preferences (Auto-Allocation Priorities) *
                  </label>
                  <div>
                    <label style={{ display: 'block', marginBottom: '4px', fontSize: '11px', color: 'var(--text-muted)' }}>
                      Preference 1 (Highest Priority) *
                    </label>
                    <select
                      className="register-input"
                      value={formData.preference_1}
                      onChange={(e) => setFormData({ ...formData, preference_1: e.target.value })}
                      required
                    >
                      {FIXED_PROJECT_DOMAINS.map((dom) => (
                        <option key={dom} value={dom}>{dom}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label style={{ display: 'block', marginBottom: '4px', fontSize: '11px', color: 'var(--text-muted)' }}>
                      Preference 2 (Second Priority) *
                    </label>
                    <select
                      className="register-input"
                      value={formData.preference_2}
                      onChange={(e) => setFormData({ ...formData, preference_2: e.target.value })}
                      required
                    >
                      {FIXED_PROJECT_DOMAINS.map((dom) => (
                        <option key={dom} value={dom}>{dom}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label style={{ display: 'block', marginBottom: '4px', fontSize: '11px', color: 'var(--text-muted)' }}>
                      Preference 3 (Third Priority) *
                    </label>
                    <select
                      className="register-input"
                      value={formData.preference_3}
                      onChange={(e) => setFormData({ ...formData, preference_3: e.target.value })}
                      required
                    >
                      {FIXED_PROJECT_DOMAINS.map((dom) => (
                        <option key={dom} value={dom}>{dom}</option>
                      ))}
                    </select>
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                  <div>
                    <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px', color: 'var(--text-muted)' }}>
                      Max Team Capacity
                    </label>
                    <input
                      type="number"
                      className="register-input"
                      value={3}
                      disabled
                      style={{ background: 'var(--bg-canvas)', opacity: 0.8 }}
                    />
                    <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>Strict PRMES Limit: 3 Teams</span>
                  </div>
                  <div>
                    <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px', color: 'var(--text-muted)' }}>
                      Status
                    </label>
                    <select
                      className="register-input"
                      value={formData.status}
                      onChange={(e) => setFormData({ ...formData, status: e.target.value })}
                      style={{ background: 'var(--bg-surface)' }}
                    >
                      <option value="Active">Active</option>
                      <option value="Inactive">Inactive</option>
                    </select>
                  </div>
                </div>

                {!editingGuide && (
                  <div>
                    <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px', color: 'var(--text-muted)' }}>
                      Password (Optional — Defaults to GuidePass123!)
                    </label>
                    <input
                      type="password"
                      className="register-input"
                      value={formData.password}
                      onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                      placeholder="Leave blank for default password"
                    />
                  </div>
                )}

                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '14px' }}>
                  <button
                    type="button"
                    className="gd-btn gd-btn-outline"
                    onClick={() => setIsModalOpen(false)}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="gd-btn gd-btn-primary"
                    disabled={submitting}
                  >
                    {submitting ? 'Saving...' : editingGuide ? 'Update Guide' : 'Add Guide'}
                  </button>
                </div>
              </form>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* Safe Deactivate / Reassign Teams / Permanent Delete Modal */}
      {confirmState && (
        <div className="sd-modal-backdrop" onClick={() => !actionBusy && setConfirmState(null)}>
          <div className="sd-modal" style={{ maxWidth: 560 }} onClick={(e) => e.stopPropagation()}>
            <div className="ad-card__head" style={{ marginBottom: '12px' }}>
              <h3 style={{ margin: 0, fontFamily: 'var(--font-display)', fontSize: '18px' }}>
                {confirmState.mode === 'delete'
                  ? 'Confirm Permanent Guide Deletion'
                  : `${confirmState.nextStatus === 'Inactive' ? 'Deactivate' : 'Reactivate'} Project Guide`}
              </h3>
              <button
                type="button"
                style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', fontSize: 18, cursor: 'pointer' }}
                onClick={() => !actionBusy && setConfirmState(null)}
              >
                <PiX />
              </button>
            </div>

            <div style={{ fontSize: '13.5px', color: 'var(--text-secondary)', lineHeight: 1.55, marginBottom: '12px' }}>
              <div><strong>Guide:</strong> {confirmState.guide.full_name} ({confirmState.guide.guide_id || confirmState.guide.email})</div>
              <div><strong>Email:</strong> {confirmState.guide.email}</div>
              <div><strong>Department:</strong> {confirmState.guide.department}</div>
            </div>

            {confirmState.modalError && (
              <div style={{ padding: '10px 12px', borderRadius: '8px', background: 'rgba(255, 98, 89, 0.12)', border: '1px solid rgba(255, 98, 89, 0.35)', color: '#ff6259', fontSize: '13px', marginBottom: '12px' }}>
                {confirmState.modalError}
              </div>
            )}

            {confirmState.mode === 'status' ? (
              <>
                <div style={{ padding: '10px 12px', borderRadius: '8px', background: 'rgba(56, 189, 248, 0.08)', border: '1px solid rgba(56, 189, 248, 0.25)', fontSize: '12.5px', color: 'var(--text-secondary)', marginBottom: '14px' }}>
                  {confirmState.nextStatus === 'Inactive'
                    ? 'Deactivating blocks login while preserving completed projects, review marks, feedback, and audit logs.'
                    : 'Reactivating restores login and guide allocation eligibility for this faculty account.'}
                </div>

                {confirmState.nextStatus === 'Inactive' && confirmState.activeTeams.length > 0 && (
                  <div style={{ marginBottom: '14px', padding: '12px', borderRadius: '8px', background: 'var(--bg-surface)', border: '1px solid rgba(242, 169, 59, 0.35)' }}>
                    <div style={{ fontSize: '13px', fontWeight: 700, color: 'var(--accent-amber)', marginBottom: '8px' }}>
                      Required: Reassign {confirmState.activeTeams.length} Active Team(s) Before Deactivation
                    </div>
                    {confirmState.eligibleGuides.length === 0 ? (
                      <div style={{ fontSize: '12.5px', color: '#ff6259' }}>
                        No eligible active faculty guides with available team capacity (&lt; 3 teams) exist in {confirmState.guide.department}. Activate or register another guide first.
                      </div>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                        {confirmState.activeTeams.map((team) => (
                          <div key={team.id} style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                            <div style={{ fontSize: '12.5px', fontWeight: 600 }}>
                              {team.team_id} — {team.title} ({team.current_stage})
                            </div>
                            <select
                              className="register-input"
                              value={confirmState.reassignments[team.id] || ''}
                              onChange={(e) =>
                                setConfirmState((prev) => ({
                                  ...prev,
                                  modalError: '',
                                  reassignments: { ...prev.reassignments, [team.id]: e.target.value },
                                }))
                              }
                            >
                              <option value="">-- Select Replacement Guide --</option>
                              {confirmState.eligibleGuides.map((eg) => (
                                <option key={eg.id} value={eg.id}>
                                  {eg.full_name} ({eg.active_count}/3 active · {eg.available_slots} slots free)
                                </option>
                              ))}
                            </select>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
                  <button type="button" className="gd-btn gd-btn-outline" disabled={actionBusy} onClick={() => setConfirmState(null)}>
                    Cancel
                  </button>
                  <button
                    type="button"
                    className="gd-btn gd-btn-primary"
                    disabled={
                      actionBusy ||
                      (confirmState.nextStatus === 'Inactive' &&
                        confirmState.activeTeams.length > 0 &&
                        confirmState.eligibleGuides.length === 0)
                    }
                    onClick={handleConfirmAction}
                  >
                    {actionBusy
                      ? 'Processing...'
                      : confirmState.nextStatus === 'Inactive' && confirmState.activeTeams.length > 0
                      ? 'Reassign Teams & Deactivate'
                      : `Confirm ${confirmState.nextStatus === 'Inactive' ? 'Deactivation' : 'Reactivation'}`}
                  </button>
                </div>
              </>
            ) : confirmState.guide.safe_to_delete === false ? (
              <>
                <div style={{ padding: '12px 14px', borderRadius: '8px', background: 'rgba(255, 98, 89, 0.12)', border: '1px solid rgba(255, 98, 89, 0.35)', color: '#ff6259', fontSize: '13px', marginBottom: '14px' }}>
                  {confirmState.guide.delete_block_reason || 'This faculty guide has historical allocations or evaluations and cannot be permanently deleted. Reassign active teams and deactivate instead.'}
                </div>
                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
                  <button type="button" className="gd-btn gd-btn-outline" onClick={() => setConfirmState(null)}>
                    Close
                  </button>
                  <button
                    type="button"
                    className="gd-btn gd-btn-primary"
                    onClick={() => openStatusConfirm(confirmState.guide)}
                  >
                    Switch to Safe Deactivation
                  </button>
                </div>
              </>
            ) : (
              <>
                <div style={{ padding: '12px 14px', borderRadius: '8px', background: 'rgba(255, 98, 89, 0.12)', border: '1px solid rgba(255, 98, 89, 0.35)', color: '#ff6259', fontSize: '13px', marginBottom: '12px' }}>
                  This faculty guide has zero supervised teams, allocations, or evaluation records. Permanent deletion cannot be undone and will be logged in the audit trail.
                </div>
                <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', marginBottom: '14px', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={confirmState.confirmChecked}
                    onChange={(e) => setConfirmState((prev) => ({ ...prev, confirmChecked: e.target.checked }))}
                  />
                  <span>I explicitly confirm permanent deletion of this unused faculty guide account.</span>
                </label>
                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
                  <button type="button" className="gd-btn gd-btn-outline" disabled={actionBusy} onClick={() => setConfirmState(null)}>
                    Cancel
                  </button>
                  <button
                    type="button"
                    className="gd-btn gd-btn-primary"
                    style={{ background: '#ff6259', borderColor: '#ff6259' }}
                    disabled={actionBusy || !confirmState.confirmChecked}
                    onClick={handleConfirmAction}
                  >
                    {actionBusy ? 'Deleting...' : 'Permanently Delete Account'}
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
