import { useState } from 'react';
import { motion } from 'framer-motion';
import {
  PiArrowLeft,
  PiGridFour,
  PiKanban,
  PiStudent,
  PiChalkboardTeacher,
  PiCheckCircle,
  PiClock,
  PiWarningCircle,
  PiMagnifyingGlass,
  PiEyeBold,
} from 'react-icons/pi';

function getStatusPillClass(statusText) {
  const s = String(statusText || '').toLowerCase();
  if (s === 'completed' || s === 'active' || s === 'evaluated' || s === 'approved' || s === 'allocated') {
    return 'sd-doc-status-pill--approved';
  }
  if (
    s === 'needs attention' ||
    s === 'at risk' ||
    s === 'pending' ||
    s === 'pending allocation' ||
    s === 'in progress' ||
    s === 'marks pending'
  ) {
    return 'sd-urgency-pill--approaching';
  }
  if (s === 'inactive' || s === 'dissolved' || s === 'rejected') return 'sd-urgency-pill--overdue';
  return 'sd-doc-status-pill--pending';
}

export default function DomainDetailsPanel({
  decodedDomain,
  loading,
  errorMsg,
  onRetry,
  domainInfo,
  departmentScope,
  teams = [],
  students = [],
  assignedGuides = [],
  reviewProgress = [],
  backButtonLabel = 'Back to Project Domains',
  onBack,
  headerExtra = null,
  onSelectTeam,
}) {
  const [studentQuery, setStudentQuery] = useState('');

  const filteredStudents = students.filter((s) => {
    const q = studentQuery.trim().toLowerCase();
    if (!q) return true;
    return (
      (s.full_name || '').toLowerCase().includes(q) ||
      (s.usn || '').toLowerCase().includes(q) ||
      (s.email || '').toLowerCase().includes(q) ||
      (s.team_id || '').toLowerCase().includes(q) ||
      (s.department || '').toLowerCase().includes(q)
    );
  });

  return (
    <>
      {/* Top Navigation Bar */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '12px', marginBottom: '4px' }}>
        <button
          type="button"
          className="gd-btn gd-btn-outline"
          style={{ padding: '7px 14px', fontSize: '13px', display: 'inline-flex', alignItems: 'center', gap: '8px' }}
          onClick={onBack}
        >
          <PiArrowLeft /> {backButtonLabel}
        </button>

        {headerExtra}
      </div>

      {loading ? (
        <div className="ad-card" style={{ textAlign: 'center', padding: '48px 20px', color: 'var(--text-muted)' }}>
          <PiClock style={{ fontSize: 32, color: 'var(--accent-cyan)', marginBottom: 10 }} />
          <div style={{ fontSize: '14px', fontFamily: 'var(--font-mono)' }}>
            Loading project teams, students &amp; allocated guides for {decodedDomain}...
          </div>
        </div>
      ) : errorMsg || !domainInfo ? (
        <div className="ad-card" style={{ textAlign: 'center', padding: '40px 20px' }}>
          <PiWarningCircle style={{ fontSize: 34, color: '#ff6259', marginBottom: 10 }} />
          <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '18px', margin: '0 0 8px' }}>
            Domain Details Unavailable
          </h3>
          <p style={{ color: 'var(--text-secondary)', fontSize: '13.5px', marginBottom: '16px' }}>
            {errorMsg || 'Selected domain could not be found.'}
          </p>
          <div style={{ display: 'flex', justifyContent: 'center', gap: '10px', flexWrap: 'wrap' }}>
            <button type="button" className="gd-btn gd-btn-outline" onClick={onRetry}>
              Retry
            </button>
            <button type="button" className="gd-btn gd-btn-primary" onClick={onBack}>
              <PiArrowLeft /> {backButtonLabel}
            </button>
          </div>
        </div>
      ) : (
        <>
          {/* 1. Domain Overview Header & Metrics */}
          <motion.div
            className="ad-welcome-card"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
          >
            <div className="ad-welcome-card__glow" />
            <div className="ad-welcome-card__text">
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap', marginBottom: '4px' }}>
                <PiGridFour style={{ fontSize: 22, color: 'var(--accent-cyan)' }} />
                <span style={{ fontFamily: 'var(--font-mono)', fontSize: '12px', color: 'var(--accent-cyan)', fontWeight: 700 }}>
                  ACADEMIC PROJECT DOMAIN
                </span>
              </div>
              <h2 className="ad-welcome-card__title" style={{ marginBottom: '4px' }}>
                {domainInfo.name}
              </h2>
              <p className="ad-welcome-card__sub">
                {departmentScope
                  ? `Showing registered teams in ${departmentScope.name} (${departmentScope.code})`
                  : 'Showing registered project teams across all departments'}
              </p>
            </div>

            <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
              <span className="sd-welcome-card__status-pill">
                Allocated: {domainInfo.allocated_teams_count ?? 0} · Pending: {domainInfo.pending_allocation_teams_count ?? 0}
              </span>
              <span className="sd-welcome-card__status-pill">
                Eligible Guides: {domainInfo.eligible_guides_count ?? 0}
              </span>
            </div>
          </motion.div>

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))',
              gap: '14px',
            }}
          >
            {[
              { label: 'Total Registered Teams', value: domainInfo.total_registered_teams ?? 0, color: 'var(--accent-cyan)', icon: '👥' },
              { label: 'Total Students', value: domainInfo.total_students ?? 0, color: '#38bdf8', icon: '🎓' },
              { label: 'Assigned Faculty Guides', value: domainInfo.total_assigned_guides ?? 0, color: 'var(--accent-amber)', icon: '👨‍🏫' },
              { label: 'Total Active Projects', value: domainInfo.total_active_projects ?? 0, color: '#2dd478', icon: '🚀' },
            ].map((m) => (
              <div
                key={m.label}
                className="ad-card"
                style={{ padding: '16px 18px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', margin: 0 }}
              >
                <div>
                  <div style={{ fontSize: '11.5px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>
                    {m.label}
                  </div>
                  <div style={{ fontSize: '26px', fontWeight: 800, color: m.color, fontFamily: 'var(--font-mono)', marginTop: '4px' }}>
                    {m.value}
                  </div>
                </div>
                <span style={{ fontSize: '26px' }}>{m.icon}</span>
              </div>
            ))}
          </div>

          {/* 2. Registered Project Teams */}
          <motion.div
            className="ad-card"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.08 }}
          >
            <div className="ad-card__head">
              <h2 className="ad-card__title">
                <PiKanban className="ad-card__title-icon" /> Registered Project Teams ({teams.length})
              </h2>
            </div>

            {teams.length === 0 ? (
              <div style={{ padding: '32px 16px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13.5px', fontFamily: 'var(--font-mono)' }}>
                No project teams are currently registered under this domain.
              </div>
            ) : (
              <div className="cd-table-container">
                <table className="cd-table">
                  <thead>
                    <tr>
                      <th>Team ID</th>
                      <th>Project Title &amp; Details</th>
                      <th>Team Leader</th>
                      <th>Guide Allocation</th>
                      <th>Review Stages</th>
                      <th>Status</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {teams.map((t) => (
                      <tr key={t.id}>
                        <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: 'var(--accent-cyan)', whiteSpace: 'nowrap' }}>
                          {t.team_id}
                        </td>
                        <td style={{ minWidth: 200, maxWidth: 280, whiteSpace: 'normal' }}>
                          <div style={{ fontWeight: 600, color: 'var(--text-primary)' }}>{t.title}</div>
                          <div style={{ fontSize: '12px', color: t.description ? 'var(--text-secondary)' : 'var(--text-muted)', marginTop: '2px' }}>
                            {t.description || 'No description recorded'}
                          </div>
                        </td>
                        <td style={{ color: 'var(--text-secondary)' }}>
                          <div>{t.leader_name}</div>
                          <div style={{ fontSize: '11px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>
                            {t.leader_usn}
                          </div>
                        </td>
                        <td>
                          <div style={{ color: t.guide_id ? 'var(--text-primary)' : 'var(--accent-amber)', fontWeight: t.guide_id ? 600 : 500 }}>
                            {t.guide_name}
                          </div>
                          <div style={{ fontSize: '11px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)', marginTop: '2px' }}>
                            {t.allocation_status || (t.guide_id ? 'ALLOCATED' : 'PENDING')}
                            {t.matched_preference ? ` · Pref P${t.matched_preference}` : ''}
                            {t.allocated_at ? ` · ${t.allocated_at}` : ''}
                          </div>
                        </td>
                        <td>
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', minWidth: 190 }}>
                            {(t.reviews || []).map((rv) => (
                              <span
                                key={rv.stage_key}
                                style={{
                                  fontSize: '10.5px',
                                  fontFamily: 'var(--font-mono)',
                                  padding: '2px 6px',
                                  borderRadius: '4px',
                                  background: 'var(--bg-canvas)',
                                  border: '1px solid var(--border-hairline)',
                                  color:
                                    rv.evaluation_status === 'Evaluated'
                                      ? '#2dd478'
                                      : rv.approval_status === 'Approved'
                                      ? '#38bdf8'
                                      : rv.approval_status === 'Rejected'
                                      ? '#ff6259'
                                      : 'var(--text-muted)',
                                }}
                              >
                                {rv.stage_key}: {rv.evaluation_status}
                              </span>
                            ))}
                          </div>
                        </td>
                        <td>
                          <span className={`sd-doc-status-pill ${getStatusPillClass(t.status)}`}>
                            {t.status}
                          </span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="gd-btn gd-btn-outline"
                            style={{ padding: '3px 8px', fontSize: '11.5px' }}
                            onClick={() => onSelectTeam && onSelectTeam(t)}
                          >
                            <PiEyeBold /> View
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </motion.div>

          {/* 3. Students Under the Domain */}
          <motion.div
            className="ad-card"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.14 }}
          >
            <div className="ad-card__head" style={{ flexWrap: 'wrap', gap: '10px' }}>
              <h2 className="ad-card__title">
                <PiStudent className="ad-card__title-icon" /> Students Under {domainInfo.name} ({students.length})
              </h2>
              {students.length > 0 && (
                <div className="gd-search-input" style={{ maxWidth: 280 }}>
                  <PiMagnifyingGlass style={{ color: 'var(--text-muted)' }} />
                  <input
                    type="text"
                    placeholder="Search student, USN, or Team ID..."
                    value={studentQuery}
                    onChange={(e) => setStudentQuery(e.target.value)}
                  />
                </div>
              )}
            </div>

            {filteredStudents.length === 0 ? (
              <div style={{ padding: '28px 16px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13.5px', fontFamily: 'var(--font-mono)' }}>
                {students.length === 0
                  ? 'No students are registered under teams in this domain yet.'
                  : 'No students match your search filter.'}
              </div>
            ) : (
              <div className="cd-table-container">
                <table className="cd-table">
                  <thead>
                    <tr>
                      <th>Student Name</th>
                      <th>USN</th>
                      <th>Email</th>
                      <th>Department</th>
                      <th>Semester</th>
                      <th>Team ID</th>
                      <th>Role</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredStudents.map((st) => (
                      <tr key={st.row_key}>
                        <td style={{ fontWeight: 600, color: 'var(--text-primary)' }}>{st.full_name}</td>
                        <td style={{ fontFamily: 'var(--font-mono)', color: 'var(--accent-cyan)', fontWeight: 600 }}>
                          {st.usn}
                        </td>
                        <td style={{ color: 'var(--text-secondary)' }}>{st.email}</td>
                        <td>{st.department}</td>
                        <td>{st.semester}</td>
                        <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700 }}>{st.team_id}</td>
                        <td>
                          <span className={`sd-role-badge ${st.role === 'TEAM LEADER' ? 'sd-role-badge--leader' : 'sd-role-badge--member'}`}>
                            {st.role}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </motion.div>

          {/* 4. Assigned Faculty Guides */}
          <motion.div
            className="ad-card"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.2 }}
          >
            <div className="ad-card__head" style={{ flexWrap: 'wrap', gap: '10px' }}>
              <h2 className="ad-card__title">
                <PiChalkboardTeacher className="ad-card__title-icon" /> Assigned Faculty Guides ({assignedGuides.length})
              </h2>
              <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                Showing guides actively allocated to teams in this domain
              </span>
            </div>

            {assignedGuides.length === 0 ? (
              <div style={{ padding: '28px 16px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13.5px', fontFamily: 'var(--font-mono)' }}>
                No faculty guides have been assigned to teams under this domain yet.
              </div>
            ) : (
              <div className="cd-table-container">
                <table className="cd-table">
                  <thead>
                    <tr>
                      <th>Faculty Name</th>
                      <th>Official Email</th>
                      <th>Designation</th>
                      <th>Specialization</th>
                      <th>Assigned Team IDs</th>
                      <th>Teams Assigned</th>
                    </tr>
                  </thead>
                  <tbody>
                    {assignedGuides.map((fg) => (
                      <tr key={fg.id}>
                        <td style={{ fontWeight: 600, color: 'var(--text-primary)' }}>{fg.full_name}</td>
                        <td style={{ color: 'var(--text-secondary)' }}>{fg.email}</td>
                        <td>{fg.designation}</td>
                        <td style={{ color: 'var(--accent-cyan)' }}>{fg.specialization}</td>
                        <td>
                          <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap' }}>
                            {(fg.assigned_team_ids || []).map((tCode) => (
                              <span
                                key={tCode}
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
                                {tCode}
                              </span>
                            ))}
                          </div>
                        </td>
                        <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: '#2dd478' }}>
                          {fg.assigned_teams_count}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </motion.div>

          {/* 5. Domain Review & Evaluation Progress (All 4 Stages) */}
          <motion.div
            className="ad-card"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.24 }}
          >
            <div className="ad-card__head">
              <h2 className="ad-card__title">
                <PiCheckCircle className="ad-card__title-icon" /> Review &amp; Evaluation Progress (All 4 Stages)
              </h2>
              <span style={{ fontSize: '12px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>
                {teams.length} Team{teams.length === 1 ? '' : 's'}
              </span>
            </div>

            {teams.length === 0 ? (
              <div style={{ padding: '24px 16px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13.5px', fontFamily: 'var(--font-mono)' }}>
                No review or evaluation progress to display because no teams are registered under this domain yet.
              </div>
            ) : (
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))',
                  gap: '14px',
                }}
              >
                {reviewProgress.map((st) => (
                  <div
                    key={st.stage_key}
                    style={{
                      padding: '14px 16px',
                      borderRadius: 'var(--radius-sm)',
                      background: 'var(--bg-surface)',
                      border: '1px solid var(--border-hairline)',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '8px',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
                      <span style={{ fontWeight: 700, fontSize: '14px', color: 'var(--text-primary)' }}>
                        {st.title}
                      </span>
                      <span className={`sd-doc-status-pill ${getStatusPillClass(st.overall_status)}`}>
                        {st.overall_status}
                      </span>
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>
                      Required: <strong style={{ color: 'var(--text-secondary)' }}>{st.required_docs}</strong>
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '6px', marginTop: '4px', textAlign: 'center' }}>
                      <div style={{ padding: '6px 4px', borderRadius: '6px', background: 'var(--bg-canvas)' }}>
                        <div style={{ fontSize: '10px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>SUBMITTED</div>
                        <div style={{ fontSize: '14px', fontWeight: 700, color: 'var(--accent-cyan)', fontFamily: 'var(--font-mono)' }}>
                          {st.submitted_count}/{st.total_teams}
                        </div>
                      </div>
                      <div style={{ padding: '6px 4px', borderRadius: '6px', background: 'var(--bg-canvas)' }}>
                        <div style={{ fontSize: '10px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>APPROVED</div>
                        <div style={{ fontSize: '14px', fontWeight: 700, color: '#38bdf8', fontFamily: 'var(--font-mono)' }}>
                          {st.approved_count}/{st.total_teams}
                        </div>
                      </div>
                      <div style={{ padding: '6px 4px', borderRadius: '6px', background: 'var(--bg-canvas)' }}>
                        <div style={{ fontSize: '10px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>EVALUATED</div>
                        <div style={{ fontSize: '14px', fontWeight: 700, color: '#2dd478', fontFamily: 'var(--font-mono)' }}>
                          {st.evaluated_count}/{st.total_teams}
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </motion.div>
        </>
      )}
    </>
  );
}
