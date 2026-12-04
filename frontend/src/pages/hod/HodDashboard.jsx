import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  PiBuildings,
  PiCheckCircle,
  PiFileText,
  PiDownloadSimple,
  PiSignOut,
  PiWarningCircle,
  PiClock,
  PiCalendarBlank,
  PiLockKey,
} from 'react-icons/pi';

import logo from '../../assets/logo.png';
import DomainManagement from '../../components/admin/DomainManagement';
import StudentManagement from '../../components/admin/StudentManagement';
import GuideFacultyManagement from '../../components/admin/GuideFacultyManagement';
import { fetchHodDashboard, downloadHodReportFile, changeHodPassword, fetchHodDomains } from '../../services/api';
import '../../styles/admin-dashboard.css';

function getPillClass(statusText) {
  const s = String(statusText || '').toLowerCase();
  if (s === 'evaluated' || s === 'approved' || s === 'completed' || s === 'active' || s === 'allocated') return 'sd-doc-status-pill--approved';
  if (s === 'marks pending' || s === 'submitted' || s === 'in progress' || s === 'pending') return 'sd-urgency-pill--approaching';
  return 'sd-doc-status-pill--pending';
}

export default function HodDashboard() {
  const navigate = useNavigate();

  const [user, setUser] = useState(() => {
    const saved = localStorage.getItem('prmes_user');
    if (saved) {
      try {
        const parsed = JSON.parse(saved);
        if ((parsed.role || '').toUpperCase() === 'HOD' || (parsed.roles && parsed.roles.includes('HOD'))) {
          return parsed;
        }
      } catch (e) {}
    }
    return null;
  });

  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [passwordChangeRequired, setPasswordChangeRequired] = useState(() => Boolean(user?.must_change_password));
  const [currentPwd, setCurrentPwd] = useState('');
  const [newPwd, setNewPwd] = useState('');
  const [confirmPwd, setConfirmPwd] = useState('');
  const [pwdError, setPwdError] = useState('');
  const [pwdSubmitting, setPwdSubmitting] = useState(false);

  const [department, setDepartment] = useState(null);
  const [reviewProgress, setReviewProgress] = useState([]);
  const [calendarEvents, setCalendarEvents] = useState([]);
  const [reportNotice, setReportNotice] = useState('');
  const [downloadingReport, setDownloadingReport] = useState('');

  useEffect(() => {
    if (!user) {
      navigate('/login');
    }
  }, [user, navigate]);

  const loadHodData = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    setErrorMsg('');
    try {
      const res = await fetchHodDashboard(user.email, user.student_id || user.id);
      if (res && res.success) {
        if (res.hod) {
          setUser((prev) => ({ ...prev, ...res.hod }));
        }
        setDepartment(res.department || null);
        if (res.password_change_required || res.hod?.must_change_password) {
          setPasswordChangeRequired(true);
          setReviewProgress([]);
          setCalendarEvents([]);
          return;
        }
        setPasswordChangeRequired(false);
        setReviewProgress(Array.isArray(res.review_progress) ? res.review_progress : []);
        setCalendarEvents(Array.isArray(res.calendar_events) ? res.calendar_events : []);
      } else {
        setErrorMsg(res?.message || 'Unable to load HOD department workspace.');
      }
    } catch (err) {
      if (err?.password_change_required) {
        setPasswordChangeRequired(true);
      } else {
        setErrorMsg(err?.message || 'Unable to load HOD department workspace.');
      }
    } finally {
      setLoading(false);
    }
  }, [user?.email, user?.student_id, user?.id]);

  const handleFirstLoginPasswordSubmit = async (e) => {
    e.preventDefault();
    setPwdError('');
    if (!currentPwd || !newPwd || !confirmPwd) {
      setPwdError('All password fields are required.');
      return;
    }
    if (newPwd.length < 8) {
      setPwdError('New password must be at least 8 characters long.');
      return;
    }
    if (newPwd !== confirmPwd) {
      setPwdError('New password and confirm password do not match.');
      return;
    }
    try {
      setPwdSubmitting(true);
      const res = await changeHodPassword({
        current_password: currentPwd,
        new_password: newPwd,
        confirm_password: confirmPwd,
      });
      if (res && res.success) {
        const updatedUser = res.user ? { ...user, ...res.user, must_change_password: false } : { ...user, must_change_password: false };
        localStorage.setItem('prmes_user', JSON.stringify(updatedUser));
        setUser(updatedUser);
        setPasswordChangeRequired(false);
        setCurrentPwd('');
        setNewPwd('');
        setConfirmPwd('');
        await loadHodData();
      } else {
        setPwdError(res?.message || 'Failed to update password.');
      }
    } catch (err) {
      setPwdError(err?.message || 'Failed to update password.');
    } finally {
      setPwdSubmitting(false);
    }
  };

  useEffect(() => {
    loadHodData();
  }, [loadHodData]);

  const handleLogout = () => {
    localStorage.removeItem('prmes_user');
    navigate('/login');
  };

  const handleDownload = async (endpoint, filename, key) => {
    setReportNotice('');
    setDownloadingReport(key);
    try {
      const res = await downloadHodReportFile(endpoint, filename);
      if (res && res.success) {
        setReportNotice(`Downloaded ${res.filename}`);
      }
    } catch (err) {
      setReportNotice(err?.message || 'Failed to download report.');
    } finally {
      setDownloadingReport('');
    }
  };

  if (!user) return null;

  return (
    <div className="ad-layout">
      <div className="blueprint-grid" style={{ opacity: 0.7 }} />

      <aside className="ad-sidebar">
        <div className="ad-sidebar__head">
          <div className="ad-sidebar__logo-mark">
            <img src={logo} alt="PRMES Logo" style={{ width: '100%', height: '100%', objectFit: 'contain' }} />
          </div>
          <div className="ad-sidebar__brand-text">
            <span className="ad-sidebar__brand-title">PRMES</span>
            <span className="ad-sidebar__brand-sub">HOD Portal</span>
          </div>
        </div>

        <nav className="ad-sidebar__nav">
          {[
            { id: 'hod-overview', label: 'Department Overview' },
            { id: 'domains', label: 'Project Domains' },
            { id: 'hod-reviews', label: 'Review Progress' },
            { id: 'students', label: 'Student Management' },
            { id: 'faculty', label: 'Guide Management' },
            { id: 'hod-reports', label: 'Department Reports' },
            { id: 'hod-calendar', label: 'Academic Calendar' },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              className="ad-nav-item"
              disabled={passwordChangeRequired}
              onClick={() => document.getElementById(item.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
            >
              <span>{item.label}</span>
            </button>
          ))}
        </nav>

        <div className="ad-sidebar__footer">
          <div className="ad-user-mini">
            <div className="ad-avatar">{user?.full_name ? user.full_name.charAt(0).toUpperCase() : 'H'}</div>
            <div className="ad-user-mini__info">
              <span className="ad-user-mini__name">{user?.full_name}</span>
              <span className="ad-user-mini__role">HOD · {department?.code || 'DEPT'}</span>
            </div>
          </div>
          <button className="gd-logout-btn" onClick={handleLogout} title="Logout" aria-label="Logout">
            <PiSignOut />
          </button>
        </div>
      </aside>

      <div className="ad-main">
        <header className="ad-header">
          <div className="ad-header__title-area">
            <span className="ad-header__breadcrumb">Department Administration Workspace</span>
            <h1 className="ad-header__title">PRMES HOD Portal — {department?.name || user.department || 'Assigned Department'}</h1>
          </div>
          <div className="ad-header__actions">
            {department && (
              <div className="ad-header__pill">
                <span className="ad-header__pill-item">
                  Dept: <strong>{department.code}</strong>
                </span>
                <span style={{ opacity: 0.3 }}>|</span>
                <span className="ad-header__pill-item">
                  ID: <strong>{user.student_id || 'HOD'}</strong>
                </span>
              </div>
            )}
            <button type="button" className="gd-btn gd-btn-outline" style={{ padding: '6px 12px', fontSize: '12px' }} onClick={handleLogout}>
              <PiSignOut /> Logout
            </button>
          </div>
        </header>

        <div className="ad-content">
          {loading ? (
            <div className="ad-card" style={{ textAlign: 'center', padding: '48px 20px', color: 'var(--text-muted)' }}>
              <PiClock style={{ fontSize: 32, color: 'var(--accent-cyan)', marginBottom: 10 }} />
              <div style={{ fontSize: '14px', fontFamily: 'var(--font-mono)' }}>
                Loading your assigned department dashboard...
              </div>
            </div>
          ) : passwordChangeRequired ? (
            <div className="ad-card" style={{ maxWidth: 540, margin: '28px auto', padding: '28px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '10px' }}>
                <PiLockKey style={{ fontSize: 26, color: 'var(--accent-amber)' }} />
                <div>
                  <h2 style={{ margin: 0, fontSize: '19px', fontFamily: 'var(--font-display)' }}>
                    Change Temporary Password Required
                  </h2>
                  <div style={{ fontSize: '12px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>
                    First-Login Security Enforcement · {department?.name || user.department || 'HOD Portal'}
                  </div>
                </div>
              </div>
              <p style={{ fontSize: '13.5px', color: 'var(--text-secondary)', lineHeight: 1.5, marginBottom: '18px' }}>
                Your HOD account was provisioned with a temporary password. For security, please set a new personal password before accessing department students, project domains, guides, or evaluation reports.
              </p>

              {pwdError && (
                <div style={{ padding: '10px 12px', borderRadius: '8px', background: 'rgba(255, 98, 89, 0.12)', border: '1px solid rgba(255, 98, 89, 0.35)', color: '#ff6259', fontSize: '13px', marginBottom: '14px' }}>
                  {pwdError}
                </div>
              )}

              <form onSubmit={handleFirstLoginPasswordSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '4px' }}>
                    Temporary (Current) Password *
                  </label>
                  <input
                    type="password"
                    className="register-input"
                    placeholder="Enter temporary password from email"
                    value={currentPwd}
                    onChange={(e) => setCurrentPwd(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '4px' }}>
                    New Password (minimum 8 characters) *
                  </label>
                  <input
                    type="password"
                    className="register-input"
                    placeholder="Enter a strong personal password"
                    value={newPwd}
                    onChange={(e) => setNewPwd(e.target.value)}
                    minLength={8}
                    required
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '4px' }}>
                    Confirm New Password *
                  </label>
                  <input
                    type="password"
                    className="register-input"
                    placeholder="Re-enter new password"
                    value={confirmPwd}
                    onChange={(e) => setConfirmPwd(e.target.value)}
                    minLength={8}
                    required
                  />
                </div>
                <button
                  type="submit"
                  className="gd-btn gd-btn-primary"
                  style={{ marginTop: '6px', justifyContent: 'center' }}
                  disabled={pwdSubmitting}
                >
                  {pwdSubmitting ? 'Updating Password...' : 'Update Password & Open HOD Dashboard'}
                </button>
              </form>
            </div>
          ) : errorMsg || !department ? (
            <div className="ad-card" style={{ textAlign: 'center', padding: '40px 20px' }}>
              <PiWarningCircle style={{ fontSize: 34, color: '#ff6259', marginBottom: 10 }} />
              <h3 style={{ margin: '0 0 8px' }}>Unable to Load HOD Workspace</h3>
              <p style={{ color: 'var(--text-secondary)', fontSize: '13.5px', marginBottom: '16px' }}>
                {errorMsg || 'Assigned department details unavailable.'}
              </p>
              <button type="button" className="gd-btn gd-btn-primary" onClick={loadHodData}>
                Retry
              </button>
            </div>
          ) : (
            <>
              {/* Department Overview Banner */}
              <motion.div
                id="hod-overview"
                className="ad-welcome-card"
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45 }}
              >
                <div className="ad-welcome-card__glow" />
                <div className="ad-welcome-card__text">
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px' }}>
                    <PiBuildings style={{ fontSize: 20, color: 'var(--accent-cyan)' }} />
                    <span style={{ fontFamily: 'var(--font-mono)', fontSize: '12px', color: 'var(--accent-cyan)', fontWeight: 700 }}>
                      {department.code} · HEAD OF DEPARTMENT
                    </span>
                  </div>
                  <h2 className="ad-welcome-card__title">Welcome, {user.full_name}</h2>
                  <p className="ad-welcome-card__sub">
                    Department: <strong>{department.name}</strong> (Scoped strictly to your assigned department)
                  </p>
                </div>
                <span className="sd-welcome-card__status-pill">
                  Status: {department.status}
                </span>
              </motion.div>

              {/* Metrics Strip */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '14px' }}>
                {[
                  { label: 'Enrolled Students', value: department.total_students ?? 0, color: 'var(--accent-cyan)' },
                  { label: 'Faculty Guides', value: department.total_faculty ?? 0, color: 'var(--accent-amber)' },
                  { label: 'Active Projects', value: department.total_active_projects ?? 0, color: '#38bdf8' },
                  { label: 'Completed Projects', value: department.total_completed_projects ?? 0, color: '#2dd478' },
                  { label: 'Pending Guide Alloc', value: department.pending_allocations ?? 0, color: '#ff6259' },
                ].map((m) => (
                  <div key={m.label} className="ad-card" style={{ padding: '16px', margin: 0 }}>
                    <div style={{ fontSize: '11px', fontFamily: 'var(--font-mono)', color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                      {m.label}
                    </div>
                    <div style={{ fontSize: '24px', fontWeight: 800, color: m.color, fontFamily: 'var(--font-mono)', marginTop: '4px' }}>
                      {m.value}
                    </div>
                  </div>
                ))}
              </div>

              {/* Department Project Domains (Clickable -> HOD Domain Details) */}
              <DomainManagement
                adminUser={user}
                departmentId={department.id}
                departmentName={department.code}
                fetchDomainsFn={fetchHodDomains}
                onSelectDomain={(domainName) => navigate(`/hod/domains/${encodeURIComponent(domainName)}`)}
              />

              {/* 4-Stage Review Progress */}
              <div className="ad-card" id="hod-reviews">
                <div className="ad-card__head">
                  <h2 className="ad-card__title">
                    <PiCheckCircle className="ad-card__title-icon" /> Department Review Progress ({department.code})
                  </h2>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '12px' }}>
                  {reviewProgress.map((st) => (
                    <div key={st.stage_key} style={{ padding: '14px', borderRadius: '8px', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                        <strong style={{ fontSize: '14px' }}>{st.title}</strong>
                        <span className={`sd-doc-status-pill ${getPillClass(st.overall_status)}`}>{st.overall_status}</span>
                      </div>
                      <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginBottom: '8px' }}>{st.required_docs}</div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px', fontFamily: 'var(--font-mono)' }}>
                        <span>Sub: {st.submitted_count}/{st.total_teams}</span>
                        <span>App: {st.approved_count}/{st.total_teams}</span>
                        <span style={{ color: '#2dd478' }}>Eval: {st.evaluated_count}/{st.total_teams}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Department Student Management (Scoped to HOD Department) */}
              <StudentManagement portalRole="HOD" fixedDepartment={department.name} onAccountUpdated={loadHodData} />

              {/* Department Project Guide Management (Scoped to HOD Department) */}
              <GuideFacultyManagement portalRole="HOD" fixedDepartment={department.name} onAccountUpdated={loadHodData} />

              {/* Department Reports & Academic Calendar */}
              <div className="sd-grid-2">
                <div className="ad-card" id="hod-reports">
                  <div className="ad-card__head">
                    <h2 className="ad-card__title">
                      <PiFileText className="ad-card__title-icon" /> Department Reports ({department.code})
                    </h2>
                  </div>
                  {reportNotice && (
                    <div style={{ padding: '10px 12px', borderRadius: '6px', background: 'var(--accent-cyan-soft)', color: 'var(--accent-cyan)', fontSize: '12.5px', marginBottom: '12px' }}>
                      {reportNotice}
                    </div>
                  )}
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                    <div className="gd-doc-row">
                      <div>
                        <div style={{ fontWeight: 700, fontSize: '14px' }}>Comprehensive CIE Evaluation Report (PDF)</div>
                        <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Scoped strictly to {department.name}</div>
                      </div>
                      <button
                        type="button"
                        className="gd-btn gd-btn-primary"
                        style={{ padding: '5px 12px', fontSize: '12px' }}
                        disabled={downloadingReport === 'pdf'}
                        onClick={() => handleDownload('/hod/reports/comprehensive-pdf', `PRMES_${department.code}_Report.pdf`, 'pdf')}
                      >
                        <PiDownloadSimple /> {downloadingReport === 'pdf' ? 'Exporting...' : 'Export PDF'}
                      </button>
                    </div>
                    <div className="gd-doc-row">
                      <div>
                        <div style={{ fontWeight: 700, fontSize: '14px' }}>Department Marks Export (CSV)</div>
                        <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Student marks breakdown for {department.code}</div>
                      </div>
                      <button
                        type="button"
                        className="gd-btn gd-btn-outline"
                        style={{ padding: '5px 12px', fontSize: '12px' }}
                        disabled={downloadingReport === 'csv'}
                        onClick={() => handleDownload('/hod/reports/export-csv', `PRMES_${department.code}_Marks.csv`, 'csv')}
                      >
                        <PiDownloadSimple /> {downloadingReport === 'csv' ? 'Exporting...' : 'Export CSV'}
                      </button>
                    </div>
                  </div>
                </div>

                <div className="ad-card" id="hod-calendar">
                  <div className="ad-card__head">
                    <h2 className="ad-card__title">
                      <PiCalendarBlank className="ad-card__title-icon" /> Academic Calendar &amp; Timeline
                    </h2>
                  </div>
                  {calendarEvents.length === 0 ? (
                    <div style={{ padding: '20px', textAlign: 'center', color: 'var(--text-muted)' }}>
                      No academic calendar events published yet.
                    </div>
                  ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      {calendarEvents.slice(0, 6).map((ev) => (
                        <div key={ev.id} className="gd-doc-row">
                          <div>
                            <div style={{ fontWeight: 600, fontSize: '13.5px' }}>{ev.title}</div>
                            <div style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>
                              {ev.phase} · {ev.event_type || ev.category} · {ev.date || ev.event_date}
                            </div>
                          </div>
                          <span className="sd-doc-status-pill sd-doc-status-pill--pending">{ev.status}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
