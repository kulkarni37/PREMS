import { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  PiGraduationCap,
  PiMagnifyingGlass,
  PiPlusBold,
  PiPencilSimple,
  PiTrash,
  PiFileCsv,
  PiX,
  PiCheckCircle,
  PiWarningCircle,
  PiPower,
} from 'react-icons/pi';
import {
  fetchAdminStudents,
  createAdminStudent,
  updateAdminStudent,
  updateAdminStudentStatus,
  deleteAdminStudent,
  fetchHodStudents,
  updateHodStudentStatus,
  getAdminExportCsvUrl,
} from '../../services/api';

export default function StudentManagement({ portalRole = 'ADMIN', fixedDepartment = null, onAccountUpdated = null }) {
  const isHod = portalRole === 'HOD';

  const [students, setStudents] = useState([]);
  const [loading, setLoading] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [deptFilter, setDeptFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [notice, setNotice] = useState('');
  const [errorNotice, setErrorNotice] = useState('');

  // Add/Edit Modal (Admin)
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingStudent, setEditingStudent] = useState(null);
  const [formData, setFormData] = useState({
    full_name: '',
    usn: '',
    email: '',
    department: fixedDepartment || 'Computer Science & Engineering',
    semester: '7',
    section: 'A',
    password: '',
    status: 'Active',
  });
  const [submitting, setSubmitting] = useState(false);

  // Confirmation Modal for Deactivate / Reactivate / Safe Delete
  const [confirmState, setConfirmState] = useState(null); // { mode: 'status'|'delete', student, nextStatus, newLeaderId, confirmChecked }
  const [actionBusy, setActionBusy] = useState(false);

  const loadStudents = useCallback(async () => {
    try {
      setLoading(true);
      setErrorNotice('');
      const res = isHod ? await fetchHodStudents() : await fetchAdminStudents();
      if (res && res.success) {
        setStudents(res.students || []);
      } else if (res && !res.success) {
        setErrorNotice(res.message || 'Failed to load students.');
      }
    } catch (err) {
      setErrorNotice(err?.message || 'Failed to load students.');
    } finally {
      setLoading(false);
    }
  }, [isHod]);

  useEffect(() => {
    loadStudents();
  }, [loadStudents]);

  const departments = ['All', ...new Set(students.map((s) => s.department).filter(Boolean))];

  const filteredStudents = students.filter((s) => {
    const term = searchTerm.toLowerCase();
    const matchesSearch =
      (s.full_name || '').toLowerCase().includes(term) ||
      (s.usn || '').toLowerCase().includes(term) ||
      (s.email || '').toLowerCase().includes(term) ||
      (s.team_id || '').toLowerCase().includes(term);

    const matchesDept = isHod || deptFilter === 'All' || s.department === deptFilter;
    const matchesStatus = statusFilter === 'ALL' || (s.status || 'Active').toLowerCase() === statusFilter.toLowerCase();
    return matchesSearch && matchesDept && matchesStatus;
  });

  const handleOpenAdd = () => {
    setEditingStudent(null);
    setFormData({
      full_name: '',
      usn: '',
      email: '',
      department: fixedDepartment || 'Computer Science & Engineering',
      semester: '7',
      section: 'A',
      password: '',
      status: 'Active',
    });
    setIsModalOpen(true);
  };

  const handleOpenEdit = (student) => {
    setEditingStudent(student);
    setFormData({
      full_name: student.full_name || '',
      usn: student.usn || '',
      email: student.email || '',
      department: student.department || 'Computer Science & Engineering',
      semester: student.semester || '7',
      section: student.section || 'A',
      password: '',
      status: student.status || 'Active',
    });
    setIsModalOpen(true);
  };

  const openStatusConfirm = (student) => {
    const curStatus = student.status || 'Active';
    const nextStatus = curStatus === 'Active' ? 'Inactive' : 'Active';
    setConfirmState({
      mode: 'status',
      student,
      nextStatus,
      newLeaderId: '',
      confirmChecked: true,
    });
  };

  const openDeleteConfirm = (student) => {
    setConfirmState({
      mode: 'delete',
      student,
      nextStatus: null,
      newLeaderId: '',
      confirmChecked: false,
    });
  };

  const handleConfirmAction = async () => {
    if (!confirmState?.student) return;
    const { mode, student, nextStatus, newLeaderId, confirmChecked } = confirmState;

    setActionBusy(true);
    setErrorNotice('');
    setNotice('');
    try {
      if (mode === 'status') {
        const payload = { status: nextStatus };
        if (nextStatus === 'Inactive' && newLeaderId) {
          payload.new_leader_id = Number(newLeaderId);
        }
        const res = isHod
          ? await updateHodStudentStatus(student.id, payload)
          : await updateAdminStudentStatus(student.id, payload);
        if (res && res.success) {
          setNotice(res.message || `Student ${student.full_name} status updated to ${nextStatus}.`);
          setConfirmState(null);
          await loadStudents();
          if (onAccountUpdated) onAccountUpdated();
        } else {
          setErrorNotice(res?.message || 'Failed to update student account status.');
          setConfirmState(null);
        }
      } else if (mode === 'delete') {
        if (!confirmChecked) return;
        const res = await deleteAdminStudent(student.id, true);
        if (res && res.success) {
          setNotice(res.message || `Student ${student.full_name} permanently deleted.`);
          setConfirmState(null);
          await loadStudents();
          if (onAccountUpdated) onAccountUpdated();
        } else {
          setErrorNotice(res?.message || 'Unable to permanently delete student.');
          setConfirmState(null);
        }
      }
    } catch (err) {
      setErrorNotice(err?.message || 'Account management action failed.');
      setConfirmState(null);
    } finally {
      setActionBusy(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setErrorNotice('');
    try {
      if (editingStudent) {
        const res = await updateAdminStudent(editingStudent.id, formData);
        if (res && res.success) {
          setNotice(`Student ${formData.full_name} updated successfully.`);
          setIsModalOpen(false);
          loadStudents();
        } else {
          setErrorNotice(res?.message || 'Failed to update student.');
        }
      } else {
        const res = await createAdminStudent(formData);
        if (res && res.success) {
          setNotice(`Student ${formData.full_name} added successfully.`);
          setIsModalOpen(false);
          loadStudents();
        } else {
          setErrorNotice(res?.message || 'Failed to add student.');
        }
      }
    } catch (err) {
      setErrorNotice(err?.message || 'Operation failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="ad-card" id="students">
      {/* Head */}
      <div className="ad-card__head" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
        <div>
          <h2 className="ad-card__title" style={{ margin: 0 }}>
            <PiGraduationCap className="ad-card__title-icon" /> Student Management{fixedDepartment ? ` — ${fixedDepartment}` : ''}
          </h2>
          {isHod && (
            <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
              Department-scoped account control · Deactivation preserves teams, marks, and diaries
            </span>
          )}
        </div>
        {!isHod && (
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <a
              href={getAdminExportCsvUrl('students')}
              target="_blank"
              rel="noopener noreferrer"
              className="gd-btn gd-btn-outline"
              style={{ padding: '6px 14px', fontSize: '12.5px', display: 'flex', alignItems: 'center', gap: '6px', textDecoration: 'none' }}
            >
              <PiFileCsv /> Export CSV
            </a>
            <button
              className="gd-btn gd-btn-primary"
              style={{ padding: '6px 14px', fontSize: '12.5px', display: 'flex', alignItems: 'center', gap: '6px' }}
              onClick={handleOpenAdd}
            >
              <PiPlusBold /> Add Student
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

      {/* Filter and Search Bar */}
      <div className="gd-filter-bar" style={{ marginBottom: '18px', gap: '12px', flexWrap: 'wrap' }}>
        <div className="gd-search-input" style={{ maxWidth: '340px' }}>
          <PiMagnifyingGlass style={{ color: 'var(--text-muted)' }} />
          <input
            type="text"
            placeholder="Search by Name, USN, Email, or Team..."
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
            {filteredStudents.length} Student{filteredStudents.length === 1 ? '' : 's'}
          </span>
        </div>
      </div>

      {/* Students Table */}
      {loading ? (
        <div style={{ padding: '32px', textAlign: 'center', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>
          Loading students from database...
        </div>
      ) : students.length === 0 ? (
        <div className="gd-empty-state" style={{ padding: '36px 20px', textAlign: 'center' }}>
          <div className="gd-empty-state__icon" style={{ fontSize: '32px', marginBottom: '8px' }}>🎓</div>
          <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '16px', fontWeight: 600, color: 'var(--text-primary)', margin: 0 }}>
            No registered students found.
          </h3>
          <p style={{ fontSize: '13px', color: 'var(--text-secondary)', margin: '4px 0 0' }}>
            Add new students manually or through batch registration.
          </p>
        </div>
      ) : filteredStudents.length === 0 ? (
        <div style={{ padding: '32px 20px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13.5px' }}>
          No students matching "{searchTerm}" found.
        </div>
      ) : (
        <div className="cd-table-container">
          <table className="cd-table">
            <thead>
              <tr>
                <th>Student ID</th>
                <th>Full Name</th>
                <th>USN</th>
                <th>Email</th>
                <th>Department</th>
                <th>Team ID</th>
                <th>Role</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredStudents.map((s) => (
                <tr key={s.id}>
                  <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: 'var(--accent-cyan)' }}>
                    {s.student_id || `STU-${s.id}`}
                  </td>
                  <td style={{ fontWeight: 600 }}>{s.full_name}</td>
                  <td style={{ fontFamily: 'var(--font-mono)' }}>{s.usn || '-'}</td>
                  <td style={{ color: 'var(--text-secondary)' }}>{s.email}</td>
                  <td>{s.department || '-'}</td>
                  <td style={{ fontFamily: 'var(--font-mono)', color: s.team_id ? 'var(--accent-cyan)' : 'var(--accent-amber)' }}>
                    {s.team_id || 'Not Assigned'}
                  </td>
                  <td>
                    <span className="sd-welcome-card__status-pill" style={{ fontSize: '11px', padding: '2px 8px' }}>
                      {s.role || 'STUDENT'}
                    </span>
                  </td>
                  <td>
                    <span className={`sd-doc-status-pill ${(s.status || 'Active') === 'Active' ? 'sd-doc-status-pill--approved' : 'sd-urgency-pill--overdue'}`}>
                      {s.status || 'Active'}
                    </span>
                  </td>
                  <td>
                    <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                      {!isHod && (
                        <button
                          className="gd-btn gd-btn-outline"
                          style={{ padding: '3px 8px', fontSize: '11.5px' }}
                          onClick={() => handleOpenEdit(s)}
                          title="Edit Student"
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
                          color: (s.status || 'Active') === 'Active' ? 'var(--accent-amber)' : '#2dd478',
                        }}
                        onClick={() => openStatusConfirm(s)}
                        title={(s.status || 'Active') === 'Active' ? 'Deactivate Account (Recommended)' : 'Reactivate Account'}
                      >
                        <PiPower /> {(s.status || 'Active') === 'Active' ? 'Deactivate' : 'Reactivate'}
                      </button>
                      {!isHod && (
                        <button
                          type="button"
                          className="gd-btn gd-btn-outline"
                          style={{
                            padding: '3px 8px',
                            fontSize: '11.5px',
                            color: s.safe_to_delete ? '#ff6259' : 'var(--text-muted)',
                            opacity: s.safe_to_delete ? 1 : 0.65,
                          }}
                          onClick={() => openDeleteConfirm(s)}
                          title={s.safe_to_delete ? 'Permanently delete unused account' : (s.delete_block_reason || 'Cannot delete: historical records exist')}
                        >
                          <PiTrash />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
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
                  {editingStudent ? 'Edit Student Details' : 'Add New Student'}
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
                    required
                  />
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                  <div>
                    <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px', color: 'var(--text-muted)' }}>
                      USN *
                    </label>
                    <input
                      type="text"
                      className="register-input"
                      value={formData.usn}
                      onChange={(e) => setFormData({ ...formData, usn: e.target.value })}
                      placeholder="e.g. 3GN23CS083"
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
                      placeholder="student@gndec.edu.in"
                      required
                    />
                  </div>
                </div>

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

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '12px' }}>
                  <div>
                    <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px', color: 'var(--text-muted)' }}>
                      Semester
                    </label>
                    <input
                      type="text"
                      className="register-input"
                      value={formData.semester}
                      onChange={(e) => setFormData({ ...formData, semester: e.target.value })}
                    />
                  </div>
                  <div>
                    <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px', color: 'var(--text-muted)' }}>
                      Section
                    </label>
                    <input
                      type="text"
                      className="register-input"
                      value={formData.section}
                      onChange={(e) => setFormData({ ...formData, section: e.target.value })}
                    />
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

                {!editingStudent && (
                  <div>
                    <label style={{ display: 'block', marginBottom: '4px', fontSize: '12px', color: 'var(--text-muted)' }}>
                      Initial Password (Optional — Defaults to USN)
                    </label>
                    <input
                      type="password"
                      className="register-input"
                      value={formData.password}
                      onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                      placeholder="Leave blank to use USN"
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
                    {submitting ? 'Saving...' : editingStudent ? 'Update Student' : 'Add Student'}
                  </button>
                </div>
              </form>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* Safe Status / Permanent Deletion Confirmation Modal */}
      {confirmState && (
        <div className="sd-modal-backdrop" onClick={() => !actionBusy && setConfirmState(null)}>
          <div className="sd-modal" style={{ maxWidth: 520 }} onClick={(e) => e.stopPropagation()}>
            <div className="ad-card__head" style={{ marginBottom: '12px' }}>
              <h3 style={{ margin: 0, fontFamily: 'var(--font-display)', fontSize: '18px' }}>
                {confirmState.mode === 'delete'
                  ? 'Confirm Permanent Account Deletion'
                  : `${confirmState.nextStatus === 'Inactive' ? 'Deactivate' : 'Reactivate'} Student Account`}
              </h3>
              <button
                type="button"
                style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', fontSize: 18, cursor: 'pointer' }}
                onClick={() => !actionBusy && setConfirmState(null)}
              >
                <PiX />
              </button>
            </div>

            <div style={{ fontSize: '13.5px', color: 'var(--text-secondary)', lineHeight: 1.55, marginBottom: '14px' }}>
              <div><strong>Student:</strong> {confirmState.student.full_name} ({confirmState.student.usn || confirmState.student.student_id})</div>
              <div><strong>Email:</strong> {confirmState.student.email}</div>
              <div><strong>Team:</strong> {confirmState.student.team_id || 'Not Assigned'}</div>
            </div>

            {confirmState.mode === 'status' ? (
              <>
                <div style={{ padding: '10px 12px', borderRadius: '8px', background: 'rgba(56, 189, 248, 0.08)', border: '1px solid rgba(56, 189, 248, 0.25)', fontSize: '12.5px', color: 'var(--text-secondary)', marginBottom: '14px' }}>
                  {confirmState.nextStatus === 'Inactive'
                    ? 'Deactivating blocks login immediately while preserving all team memberships, submissions, review marks, diaries, and audit history.'
                    : 'Reactivating restores login access for this student account.'}
                </div>

                {confirmState.nextStatus === 'Inactive' &&
                  confirmState.student.history?.is_active_leader &&
                  Array.isArray(confirmState.student.active_teammates) &&
                  confirmState.student.active_teammates.length > 0 && (
                    <div style={{ marginBottom: '14px' }}>
                      <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '4px' }}>
                        Optional: Transfer Active Team Leadership to Another Member
                      </label>
                      <select
                        className="register-input"
                        value={confirmState.newLeaderId}
                        onChange={(e) => setConfirmState((prev) => ({ ...prev, newLeaderId: e.target.value }))}
                      >
                        <option value="">Keep historical Team Leader record intact (No change)</option>
                        {confirmState.student.active_teammates.map((tm) => (
                          <option key={tm.id} value={tm.id}>
                            {tm.full_name} ({tm.usn})
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
                  <button type="button" className="gd-btn gd-btn-outline" disabled={actionBusy} onClick={() => setConfirmState(null)}>
                    Cancel
                  </button>
                  <button type="button" className="gd-btn gd-btn-primary" disabled={actionBusy} onClick={handleConfirmAction}>
                    {actionBusy ? 'Processing...' : `Confirm ${confirmState.nextStatus === 'Inactive' ? 'Deactivation' : 'Reactivation'}`}
                  </button>
                </div>
              </>
            ) : confirmState.student.safe_to_delete === false ? (
              <>
                <div style={{ padding: '12px 14px', borderRadius: '8px', background: 'rgba(255, 98, 89, 0.12)', border: '1px solid rgba(255, 98, 89, 0.35)', color: '#ff6259', fontSize: '13px', marginBottom: '14px' }}>
                  {confirmState.student.delete_block_reason || 'This student has historical academic records and cannot be permanently deleted. Use Deactivate instead.'}
                </div>
                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
                  <button type="button" className="gd-btn gd-btn-outline" onClick={() => setConfirmState(null)}>
                    Close
                  </button>
                  <button
                    type="button"
                    className="gd-btn gd-btn-primary"
                    onClick={() => openStatusConfirm(confirmState.student)}
                  >
                    Switch to Safe Deactivation
                  </button>
                </div>
              </>
            ) : (
              <>
                <div style={{ padding: '12px 14px', borderRadius: '8px', background: 'rgba(255, 98, 89, 0.12)', border: '1px solid rgba(255, 98, 89, 0.35)', color: '#ff6259', fontSize: '13px', marginBottom: '12px' }}>
                  This account has zero linked projects, submissions, review marks, or diaries. Permanent deletion cannot be undone and will be logged in the audit trail.
                </div>
                <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', marginBottom: '14px', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={confirmState.confirmChecked}
                    onChange={(e) => setConfirmState((prev) => ({ ...prev, confirmChecked: e.target.checked }))}
                  />
                  <span>I explicitly confirm permanent deletion of this unused student account.</span>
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
