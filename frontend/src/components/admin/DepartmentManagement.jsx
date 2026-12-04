import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { PiBuildings, PiPlusBold, PiPencilSimple, PiEyeBold, PiCheckCircle, PiXCircle, PiUserPlus, PiX } from 'react-icons/pi';
import { createAdminDepartment, updateAdminDepartment, registerAdminHod, fetchAdminHods, updateAdminUserStatus } from '../../services/api';

export default function DepartmentManagement({ user, departments: initialDepartments, onDepartmentAdded }) {
  const navigate = useNavigate();
  const [departments, setDepartments] = useState([]);
  const [hodsList, setHodsList] = useState([]);
  const [hodStatusUpdatingId, setHodStatusUpdatingId] = useState(null);
  const [showAddModal, setShowAddModal] = useState(false);
  const [newDeptName, setNewDeptName] = useState('');
  const [newDeptCode, setNewDeptCode] = useState('');
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  // Register HOD Modal States
  const [showHodModal, setShowHodModal] = useState(false);
  const [hodLockedDept, setHodLockedDept] = useState(false);
  const [hodDeptId, setHodDeptId] = useState('');
  const [hodName, setHodName] = useState('');
  const [hodEmail, setHodEmail] = useState('');
  const [hodEmployeeId, setHodEmployeeId] = useState('');
  const [hodPhone, setHodPhone] = useState('');
  const [hodDesignation, setHodDesignation] = useState('Head of Department (HOD)');
  const [hodPassword, setHodPassword] = useState('');
  const [hodSubmitting, setHodSubmitting] = useState(false);
  const [hodError, setHodError] = useState('');
  const [hodResult, setHodResult] = useState(null);

  const loadHodsList = async () => {
    try {
      const res = await fetchAdminHods();
      if (res && res.success && Array.isArray(res.hods)) {
        setHodsList(res.hods);
      }
    } catch (err) {
      console.error('Failed to fetch registered HOD accounts:', err);
    }
  };

  useEffect(() => {
    if (initialDepartments) {
      setDepartments(initialDepartments);
    }
    loadHodsList();
  }, [initialDepartments]);

  const handleAddDept = async (e) => {
    e.preventDefault();
    setErrorMsg('');
    if (!newDeptName.trim() || !newDeptCode.trim()) return;

    try {
      setLoading(true);
      const res = await createAdminDepartment({
        department_name: newDeptName.trim(),
        department_code: newDeptCode.trim().toUpperCase(),
        email: user?.email
      });

      if (res && res.success) {
        if (res.department) {
          setDepartments((prev) => [...prev, res.department]);
        }
        setNewDeptName('');
        setNewDeptCode('');
        setShowAddModal(false);
        if (onDepartmentAdded) onDepartmentAdded();
      } else {
        setErrorMsg(res?.message || 'Failed to create department.');
      }
    } catch (err) {
      setErrorMsg(err.message || 'Failed to create department on backend server.');
    } finally {
      setLoading(false);
    }
  };

  const toggleStatus = async (dept) => {
    const nextStatus = dept.status === 'Active' ? 'Inactive' : 'Active';
    try {
      const res = await updateAdminDepartment(dept.id, { status: nextStatus });
      if (res && res.success) {
        setDepartments((prev) => prev.map((d) => (d.id === dept.id ? { ...d, status: nextStatus } : d)));
        if (onDepartmentAdded) onDepartmentAdded();
      }
    } catch (err) {
      setErrorMsg(err?.message || 'Failed to update department status.');
    }
  };

  const handleEditDept = async (dept) => {
    const name = prompt('Edit Department Name:', dept.name);
    if (!name || !name.trim() || name.trim() === dept.name) return;
    try {
      const res = await updateAdminDepartment(dept.id, { department_name: name.trim() });
      if (res && res.success) {
        setDepartments((prev) => prev.map((item) => (item.id === dept.id ? { ...item, name: name.trim() } : item)));
        if (onDepartmentAdded) onDepartmentAdded();
      }
    } catch (err) {
      setErrorMsg(err?.message || 'Failed to update department name.');
    }
  };

  const handleOpenDepartment = (deptId) => {
    if (!deptId) return;
    navigate(`/admin/departments/${deptId}`);
  };

  const openHodModal = (dept = null) => {
    setHodError('');
    setHodResult(null);
    setHodName('');
    setHodEmail('');
    setHodEmployeeId('');
    setHodPhone('');
    setHodDesignation('Head of Department (HOD)');
    setHodPassword('');
    if (dept && dept.id) {
      setHodDeptId(String(dept.id));
      setHodLockedDept(true);
    } else {
      const firstEligible = departments.find((d) => !d.has_hod);
      setHodDeptId(firstEligible ? String(firstEligible.id) : (departments[0] ? String(departments[0].id) : ''));
      setHodLockedDept(false);
    }
    setShowHodModal(true);
  };

  const handleRegisterHodSubmit = async (e) => {
    e.preventDefault();
    setHodError('');
    setHodResult(null);
    if (!hodDeptId || !hodName.trim() || !hodEmail.trim() || !hodEmployeeId.trim()) {
      setHodError('Please select a department and enter HOD Name, Email, and Employee ID.');
      return;
    }

    try {
      setHodSubmitting(true);
      const res = await registerAdminHod({
        department_id: Number(hodDeptId),
        full_name: hodName.trim(),
        email: hodEmail.trim().toLowerCase(),
        employee_id: hodEmployeeId.trim().toUpperCase(),
        phone: hodPhone.trim() || undefined,
        designation: hodDesignation.trim() || 'Head of Department (HOD)',
        password: hodPassword.trim() || undefined,
      });

      if (res && res.success) {
        setHodResult(res);
        setDepartments((prev) =>
          prev.map((d) =>
            String(d.id) === String(hodDeptId)
              ? { ...d, has_hod: true, head: res.hod?.full_name || hodName.trim(), hod: res.hod }
              : d
          )
        );
        await loadHodsList();
        if (onDepartmentAdded) onDepartmentAdded();
      } else {
        setHodError(res?.message || 'Failed to register HOD account.');
      }
    } catch (err) {
      setHodError(err?.message || 'Failed to register HOD account.');
    } finally {
      setHodSubmitting(false);
    }
  };

  return (
    <div className="ad-card" id="departments">
      <div className="ad-card__head" style={{ flexWrap: 'wrap', gap: '10px' }}>
        <h2 className="ad-card__title">
          <PiBuildings className="ad-card__title-icon" /> Institutional Department Management
        </h2>
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          <button
            type="button"
            className="gd-btn gd-btn-outline"
            style={{ padding: '6px 14px', fontSize: '12.5px' }}
            disabled={departments.length === 0}
            onClick={() => openHodModal(null)}
          >
            <PiUserPlus /> Register HOD
          </button>
          <button
            className="gd-btn gd-btn-primary"
            style={{ padding: '6px 14px', fontSize: '12.5px' }}
            onClick={() => {
              setErrorMsg('');
              setShowAddModal(true);
            }}
          >
            <PiPlusBold /> Add Department
          </button>
        </div>
      </div>

      {departments.length === 0 ? (
        <div style={{ padding: '32px 16px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '14px', fontFamily: 'var(--font-mono)' }}>
          🏢 No departments have been created yet.
        </div>
      ) : (
        <div className="cd-table-container">
          <table className="cd-table">
            <thead>
              <tr>
                <th>Dept Code</th>
                <th>Department Name</th>
                <th>Department Head</th>
                <th>Enrolled Students</th>
                <th>Faculty Guides</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {departments.map((d) => (
                <tr key={d.id || d.code}>
                  <td
                    role="button"
                    tabIndex={0}
                    onClick={() => handleOpenDepartment(d.id)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        handleOpenDepartment(d.id);
                      }
                    }}
                    style={{
                      fontFamily: 'var(--font-mono)',
                      fontWeight: 700,
                      color: 'var(--accent-cyan)',
                      cursor: 'pointer',
                      textDecoration: 'underline',
                      textUnderlineOffset: '3px',
                    }}
                    title={`View ${d.name} details`}
                  >
                    {d.code}
                  </td>
                  <td
                    role="button"
                    tabIndex={0}
                    onClick={() => handleOpenDepartment(d.id)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        handleOpenDepartment(d.id);
                      }
                    }}
                    style={{
                      fontWeight: 600,
                      color: 'var(--text-primary)',
                      cursor: 'pointer',
                    }}
                    title={`Open ${d.name} details page`}
                  >
                    {d.name}
                  </td>
                  <td style={{ color: 'var(--text-secondary)' }}>{d.head || 'Department Admin'}</td>
                  <td style={{ fontFamily: 'var(--font-mono)' }}>{d.studentsCount ?? 0} Students</td>
                  <td style={{ fontFamily: 'var(--font-mono)' }}>{d.facultyCount ?? 0} Faculty</td>
                  <td>
                    <span className={`sd-doc-status-pill ${d.status === 'Active' ? 'sd-doc-status-pill--approved' : 'sd-urgency-pill--approaching'}`}>
                      {d.status || 'Active'}
                    </span>
                  </td>
                  <td>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button
                        type="button"
                        className="gd-btn gd-btn-outline"
                        style={{ padding: '3px 8px', fontSize: '11.5px' }}
                        onClick={(e) => {
                          e.stopPropagation();
                          handleOpenDepartment(d.id);
                        }}
                      >
                        <PiEyeBold /> View
                      </button>
                      <button
                        className="gd-btn gd-btn-outline"
                        style={{ padding: '3px 8px', fontSize: '11.5px' }}
                        onClick={() => handleEditDept(d)}
                      >
                        <PiPencilSimple /> Edit
                      </button>
                      <button
                        type="button"
                        className="gd-btn gd-btn-outline"
                        style={{
                          padding: '3px 8px',
                          fontSize: '11.5px',
                          color: d.has_hod ? 'var(--text-muted)' : 'var(--accent-cyan)',
                          opacity: d.has_hod ? 0.65 : 1,
                        }}
                        disabled={Boolean(d.has_hod)}
                        title={d.has_hod ? `HOD already registered (${d.head})` : `Register HOD for ${d.name}`}
                        onClick={() => openHodModal(d)}
                      >
                        <PiUserPlus /> {d.has_hod ? 'HOD Assigned' : 'Register HOD'}
                      </button>
                      <button
                        className="gd-btn gd-btn-outline"
                        style={{ padding: '3px 8px', fontSize: '11.5px', color: d.status === 'Active' ? '#ff6259' : '#2dd478' }}
                        onClick={() => toggleStatus(d)}
                      >
                        {d.status === 'Active' ? <PiXCircle /> : <PiCheckCircle />}
                        {d.status === 'Active' ? ' Deactivate' : ' Activate'}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Registered HOD Accounts Section */}
      <div style={{ marginTop: '24px', borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '18px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px', flexWrap: 'wrap', gap: '8px' }}>
          <h3 style={{ margin: 0, fontSize: '15px', fontWeight: 700, color: 'var(--text-primary)' }}>
            Registered Department HOD Accounts ({hodsList.length})
          </h3>
          <span style={{ fontSize: '12px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>
            Admin-provisioned · Email delivery &amp; account status
          </span>
        </div>

        {hodsList.length === 0 ? (
          <div style={{ padding: '18px 14px', borderRadius: '8px', background: 'rgba(255,255,255,0.02)', color: 'var(--text-muted)', fontSize: '13px', fontFamily: 'var(--font-mono)' }}>
            No HOD accounts registered yet. Use "Register HOD" above to provision a department head.
          </div>
        ) : (
          <div className="cd-table-container">
            <table className="cd-table">
              <thead>
                <tr>
                  <th>HOD Name</th>
                  <th>Department</th>
                  <th>Official Email</th>
                  <th>Employee ID</th>
                  <th>Email Delivery</th>
                  <th>Password Setup</th>
                  <th>Account Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {hodsList.map((h) => {
                  const isSent = h.email_delivery_status === 'Sent';
                  const isActive = h.status === 'Active';
                  return (
                    <tr key={h.id}>
                      <td>
                        <div style={{ fontWeight: 600, color: 'var(--text-primary)' }}>{h.full_name}</div>
                        <div style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>{h.designation || 'Head of Department (HOD)'}</div>
                      </td>
                      <td>
                        <span style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: 'var(--accent-cyan)' }}>
                          {h.department_code || '—'}
                        </span>{' '}
                        <span style={{ color: 'var(--text-secondary)', fontSize: '12.5px' }}>{h.department_name || ''}</span>
                      </td>
                      <td style={{ color: 'var(--text-secondary)', fontSize: '12.5px' }}>{h.email}</td>
                      <td style={{ fontFamily: 'var(--font-mono)', fontSize: '12.5px' }}>{h.employee_id || '—'}</td>
                      <td>
                        <span className={`sd-doc-status-pill ${isSent ? 'sd-doc-status-pill--approved' : 'sd-urgency-pill--approaching'}`}>
                          {h.email_delivery_status || 'Not Recorded'}
                        </span>
                      </td>
                      <td>
                        <span className={`sd-doc-status-pill ${h.must_change_password ? 'sd-urgency-pill--approaching' : 'sd-doc-status-pill--approved'}`}>
                          {h.must_change_password ? 'Temp Password Active' : 'Verified'}
                        </span>
                      </td>
                      <td>
                        <span className={`sd-doc-status-pill ${isActive ? 'sd-doc-status-pill--approved' : 'sd-urgency-pill--overdue'}`}>
                          {h.status || 'Active'}
                        </span>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="gd-btn gd-btn-outline"
                          disabled={hodStatusUpdatingId === h.id}
                          style={{ padding: '3px 9px', fontSize: '11.5px', color: isActive ? '#ff6259' : '#2dd478' }}
                          onClick={async () => {
                            const nextStatus = isActive ? 'Inactive' : 'Active';
                            try {
                              setHodStatusUpdatingId(h.id);
                              await updateAdminUserStatus(h.id, nextStatus, user?.email);
                              await loadHodsList();
                              if (onDepartmentAdded) onDepartmentAdded();
                            } catch (err) {
                              setErrorMsg(err?.message || 'Failed to update HOD account status.');
                            } finally {
                              setHodStatusUpdatingId(null);
                            }
                          }}
                        >
                          {isActive ? <PiXCircle /> : <PiCheckCircle />}
                          {isActive ? ' Deactivate' : ' Activate'}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add Department Modal */}
      {showAddModal && (
        <div className="sd-modal-backdrop" onClick={() => setShowAddModal(false)}>
          <div className="sd-modal" style={{ maxWidth: 500 }} onClick={(e) => e.stopPropagation()}>
            <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '18px', fontWeight: 700, marginBottom: '16px' }}>
              Add New Academic Department
            </h3>

            {errorMsg && (
              <div style={{ padding: '10px 14px', borderRadius: '8px', background: 'rgba(255, 98, 89, 0.12)', border: '1px solid rgba(255, 98, 89, 0.3)', color: '#ff6259', fontSize: '13px', marginBottom: '14px' }}>
                ⚠️ {errorMsg}
              </div>
            )}

            <form onSubmit={handleAddDept} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '4px' }}>
                  Department Name *
                </label>
                <input
                  type="text"
                  className="register-input"
                  placeholder="e.g. Computer Science & Engineering"
                  value={newDeptName}
                  onChange={(e) => setNewDeptName(e.target.value)}
                  required
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '4px' }}>
                  Department Code *
                </label>
                <input
                  type="text"
                  className="register-input"
                  placeholder="e.g. CSE"
                  value={newDeptCode}
                  onChange={(e) => setNewDeptCode(e.target.value)}
                  required
                />
              </div>
              <div style={{ display: 'flex', gap: '10px', justifyContent: 'flex-end', marginTop: '10px' }}>
                <button type="button" className="gd-btn gd-btn-outline" onClick={() => setShowAddModal(false)}>
                  Cancel
                </button>
                <button type="submit" className="gd-btn gd-btn-primary" disabled={loading}>
                  {loading ? 'Creating...' : 'Create Department'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Register Department HOD Modal */}
      {showHodModal && (
        <div className="sd-modal-backdrop" onClick={() => setShowHodModal(false)}>
          <div className="sd-modal" style={{ maxWidth: 540 }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' }}>
              <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '18px', fontWeight: 700, margin: 0 }}>
                Register Department HOD Account
              </h3>
              <button
                type="button"
                style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', fontSize: 20, cursor: 'pointer' }}
                onClick={() => setShowHodModal(false)}
              >
                <PiX />
              </button>
            </div>

            {hodError && (
              <div style={{ padding: '10px 14px', borderRadius: '8px', background: 'rgba(255, 98, 89, 0.12)', border: '1px solid rgba(255, 98, 89, 0.3)', color: '#ff6259', fontSize: '13px', marginBottom: '14px' }}>
                ⚠️ {hodError}
              </div>
            )}

            {hodResult ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
                <div style={{ padding: '14px', borderRadius: '8px', background: 'rgba(45, 212, 120, 0.12)', border: '1px solid rgba(45, 212, 120, 0.35)', color: '#2dd478', fontSize: '13.5px' }}>
                  ✓ {hodResult.message}
                </div>
                <div style={{ padding: '14px', borderRadius: '8px', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', fontSize: '13px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                  <div><strong>HOD Name:</strong> {hodResult.hod?.full_name}</div>
                  <div><strong>Department:</strong> {hodResult.hod?.department}</div>
                  <div><strong>Login Email:</strong> <span style={{ color: 'var(--accent-cyan)' }}>{hodResult.hod?.email}</span></div>
                  <div><strong>Employee ID:</strong> <code>{hodResult.hod?.student_id}</code></div>
                  <div><strong>Temporary Password:</strong> <code style={{ color: 'var(--accent-cyan)' }}>{hodResult.temporary_password}</code></div>
                  <div><strong>Email Invitation:</strong> {hodResult.email_sent ? 'Sent via SMTP' : 'SMTP not configured (share credentials above)'}</div>
                </div>
                <button type="button" className="gd-btn gd-btn-primary" onClick={() => setShowHodModal(false)}>
                  Done
                </button>
              </div>
            ) : (
              <form onSubmit={handleRegisterHodSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '4px' }}>
                    Assigned Department *
                  </label>
                  <select
                    className="register-input"
                    value={hodDeptId}
                    onChange={(e) => setHodDeptId(e.target.value)}
                    disabled={hodLockedDept}
                    required
                    style={{ width: '100%', padding: '10px 12px', borderRadius: '8px', background: 'var(--bg-surface)', color: 'var(--text-primary)', border: '1px solid var(--border-hairline)' }}
                  >
                    <option value="">-- Select Department --</option>
                    {departments.map((d) => (
                      <option key={d.id} value={d.id} disabled={Boolean(d.has_hod) && String(d.id) !== String(hodDeptId)}>
                        {d.name} ({d.code}) {d.has_hod ? '— HOD Already Assigned' : ''}
                      </option>
                    ))}
                  </select>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                  <div>
                    <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '4px' }}>
                      HOD Full Name *
                    </label>
                    <input
                      type="text"
                      className="register-input"
                      placeholder="e.g. Dr. Ramesh Kulkarni"
                      value={hodName}
                      onChange={(e) => setHodName(e.target.value)}
                      required
                    />
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '4px' }}>
                      Employee ID *
                    </label>
                    <input
                      type="text"
                      className="register-input"
                      placeholder="e.g. EMP-HOD-001"
                      value={hodEmployeeId}
                      onChange={(e) => setHodEmployeeId(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                  <div>
                    <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '4px' }}>
                      Official Email *
                    </label>
                    <input
                      type="email"
                      className="register-input"
                      placeholder="hod.cse@gndec.edu.in"
                      value={hodEmail}
                      onChange={(e) => setHodEmail(e.target.value)}
                      required
                    />
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '4px' }}>
                      Phone Number
                    </label>
                    <input
                      type="tel"
                      className="register-input"
                      placeholder="Optional contact number"
                      value={hodPhone}
                      onChange={(e) => setHodPhone(e.target.value)}
                    />
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                  <div>
                    <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '4px' }}>
                      Designation
                    </label>
                    <input
                      type="text"
                      className="register-input"
                      value={hodDesignation}
                      onChange={(e) => setHodDesignation(e.target.value)}
                    />
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '4px' }}>
                      Temporary Password
                    </label>
                    <input
                      type="text"
                      className="register-input"
                      placeholder="Leave blank to auto-generate"
                      value={hodPassword}
                      onChange={(e) => setHodPassword(e.target.value)}
                    />
                  </div>
                </div>

                <div style={{ display: 'flex', gap: '10px', justifyContent: 'flex-end', marginTop: '10px' }}>
                  <button type="button" className="gd-btn gd-btn-outline" onClick={() => setShowHodModal(false)}>
                    Cancel
                  </button>
                  <button type="submit" className="gd-btn gd-btn-primary" disabled={hodSubmitting}>
                    {hodSubmitting ? 'Registering HOD...' : 'Register & Send Credentials'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
