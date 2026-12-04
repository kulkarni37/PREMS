import { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  PiChalkboardTeacher,
  PiClockCounterClockwise,
  PiArrowsClockwise,
  PiCheckCircle,
  PiWarningCircle,
  PiUserPlus,
  PiX,
  PiInfo,
} from 'react-icons/pi';
import {
  fetchAdminAllocations,
  assignAdminGuide,
  removeAdminGuide,
  retryAdminPendingAllocations,
} from '../../services/api';

export default function GuideAllocationManagement({ adminUser, departmentId = null, departmentName = null, onDataChanged = null }) {
  const [guidesList, setGuidesList] = useState([]);
  const [pendingTeams, setPendingTeams] = useState([]);
  const [stats, setStats] = useState({
    total_faculty: 0,
    available_faculty: 0,
    full_capacity: 0,
    assigned_teams: 0,
    pending_allocation: 0,
  });

  const [loading, setLoading] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [retryingTeamId, setRetryingTeamId] = useState(null);
  const [feedback, setFeedback] = useState(null);
  const [errorNotice, setErrorNotice] = useState('');

  // Manual Assign Modal
  const [assigningTeam, setAssigningTeam] = useState(null);
  const [selectedGuideId, setSelectedGuideId] = useState('');
  const [assignSubmitting, setAssignSubmitting] = useState(false);

  const loadAllocationsData = async () => {
    try {
      setLoading(true);
      setErrorNotice('');
      const res = await fetchAdminAllocations(departmentId);
      if (res && res.success) {
        setGuidesList(res.guides || []);
        setPendingTeams(res.pending_teams || []);
        if (res.stats) setStats(res.stats);
      }
    } catch (err) {
      console.error('Failed to load guide allocations:', err);
      setErrorNotice(err?.message || 'Failed to load guide allocations.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAllocationsData();
  }, [adminUser, departmentId]);

  const handleRetryAll = async () => {
    try {
      setRetrying(true);
      setErrorNotice('');
      setFeedback(null);
      const res = await retryAdminPendingAllocations(null, departmentId);
      if (res && res.success) {
        setFeedback(res);
        loadAllocationsData();
        if (onDataChanged) onDataChanged();
      } else {
        setErrorNotice(res?.message || 'Failed to retry pending allocations.');
      }
    } catch (err) {
      setErrorNotice(err?.message || 'Error occurred while retrying pending allocations.');
    } finally {
      setRetrying(false);
    }
  };

  const handleRetrySingle = async (teamId) => {
    try {
      setRetryingTeamId(teamId);
      setErrorNotice('');
      setFeedback(null);
      const res = await retryAdminPendingAllocations(teamId, departmentId);
      if (res && res.success) {
        setFeedback(res);
        loadAllocationsData();
        if (onDataChanged) onDataChanged();
      } else {
        setErrorNotice(res?.message || 'Failed to retry allocation for this team.');
      }
    } catch (err) {
      setErrorNotice(err?.message || 'Error occurred while retrying allocation.');
    } finally {
      setRetryingTeamId(null);
    }
  };

  const handleOpenAssignModal = (team) => {
    setAssigningTeam(team);
    // Pre-select first available guide
    const available = guidesList.find((g) => g.availableSlots > 0 && g.status !== 'INACTIVE');
    setSelectedGuideId(available ? String(available.id) : '');
  };

  const handleManualAssignSubmit = async (e) => {
    e.preventDefault();
    if (!assigningTeam || !selectedGuideId) return;

    const targetGuide = guidesList.find((g) => String(g.id) === String(selectedGuideId));
    if (targetGuide && targetGuide.assignedCount >= 3) {
      setErrorNotice(`Cannot assign Guide ${targetGuide.name}: Maximum 3 teams limit reached.`);
      return;
    }

    try {
      setAssignSubmitting(true);
      setErrorNotice('');
      const res = await assignAdminGuide({
        team_id: assigningTeam.team_id || assigningTeam.id,
        guide_id: selectedGuideId,
      });

      if (res && res.success) {
        setFeedback({ message: res.message || 'Guide assigned successfully.' });
        setAssigningTeam(null);
        loadAllocationsData();
        if (onDataChanged) onDataChanged();
      } else {
        setErrorNotice(res?.message || 'Failed to assign guide.');
      }
    } catch (err) {
      setErrorNotice(err?.message || 'Failed to assign guide.');
    } finally {
      setAssignSubmitting(false);
    }
  };

  return (
    <div className="ad-card" id="allocations">
      {/* Head */}
      <div className="ad-card__head" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
        <div>
          <h2 className="ad-card__title" style={{ margin: 0 }}>
            <PiChalkboardTeacher className="ad-card__title-icon" /> Faculty Guide Workload &amp; Automatic Allocation
            {departmentName ? ` — ${departmentName}` : ''}
          </h2>
          <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
            System enforces strict 3-team capacity limit per guide &amp; 3-level domain preference matching.
          </span>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <button
            className="gd-btn gd-btn-primary"
            style={{ padding: '6px 14px', fontSize: '12.5px', display: 'flex', alignItems: 'center', gap: '6px' }}
            onClick={handleRetryAll}
            disabled={retrying || pendingTeams.length === 0}
            title={pendingTeams.length === 0 ? 'No pending teams to allocate' : 'Retry automatic guide allocation for all pending teams'}
          >
            <PiArrowsClockwise className={retrying ? 'spin-icon' : ''} />
            {retrying ? 'Retrying Allocations...' : 'Retry Pending Allocations'}
          </button>
        </div>
      </div>

      {feedback && (
        <div style={{ padding: '12px 16px', borderRadius: 'var(--radius-sm)', background: 'var(--accent-cyan-soft)', border: '1px solid var(--accent-cyan)', color: 'var(--accent-cyan)', fontSize: '13px', marginBottom: '18px' }}>
          <div style={{ fontWeight: 700, marginBottom: '4px', display: 'flex', alignItems: 'center', gap: '6px' }}>
            <PiCheckCircle style={{ fontSize: 18 }} />
            {feedback.message}
          </div>
          {feedback.results && feedback.results.length > 0 && (
            <ul style={{ margin: '6px 0 0 16px', padding: 0, fontSize: '12px', lineHeight: 1.6 }}>
              {feedback.results.map((r, idx) => (
                <li key={idx}>
                  <strong>{r.team_code || `Team ${r.team_id}`}</strong> ({r.domain}):{' '}
                  {r.status === 'ALLOCATED' ? (
                    <span style={{ color: '#2dd478', fontWeight: 600 }}>
                      ✓ Assigned to Prof. {r.guide_name} (Pref {r.matched_preference})
                    </span>
                  ) : (
                    <span style={{ color: 'var(--accent-amber)' }}>
                      ⏳ Pending ({r.reason || r.message})
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {errorNotice && (
        <div style={{ padding: '10px 14px', borderRadius: 'var(--radius-sm)', background: 'rgba(255, 98, 89, 0.12)', border: '1px solid rgba(255, 98, 89, 0.3)', color: '#ff6259', fontSize: '13px', marginBottom: '18px' }}>
          <PiWarningCircle style={{ verticalAlign: 'middle', marginRight: '6px' }} /> {errorNotice}
        </div>
      )}

      {/* Metric Cards Row */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '12px', marginBottom: '20px' }}>
        <div style={{ padding: '12px 14px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', textAlign: 'center' }}>
          <div style={{ fontSize: '10.5px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>Total Faculty</div>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '18px', fontWeight: 700, marginTop: '2px' }}>
            {stats.total_faculty ?? guidesList.length} Faculty
          </div>
        </div>
        <div style={{ padding: '12px 14px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', textAlign: 'center' }}>
          <div style={{ fontSize: '10.5px', color: 'var(--accent-cyan)', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>Available Faculty</div>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '18px', fontWeight: 700, color: 'var(--accent-cyan)', marginTop: '2px' }}>
            {stats.available_faculty ?? guidesList.filter(g => g.availableSlots > 0).length} Faculty
          </div>
        </div>
        <div style={{ padding: '12px 14px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', textAlign: 'center' }}>
          <div style={{ fontSize: '10.5px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>Full Capacity</div>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '18px', fontWeight: 700, marginTop: '2px' }}>
            {stats.full_capacity ?? guidesList.filter(g => g.availableSlots === 0).length} Faculty
          </div>
        </div>
        <div style={{ padding: '12px 14px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', textAlign: 'center' }}>
          <div style={{ fontSize: '10.5px', color: '#2dd478', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>Assigned Teams</div>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '18px', fontWeight: 700, color: '#2dd478', marginTop: '2px' }}>
            {stats.assigned_teams ?? 0} Teams
          </div>
        </div>
        <div style={{ padding: '12px 14px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--accent-amber)', textAlign: 'center' }}>
          <div style={{ fontSize: '10.5px', color: 'var(--accent-amber)', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>Pending Allocation</div>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '18px', fontWeight: 700, color: 'var(--accent-amber)', marginTop: '2px' }}>
            {pendingTeams.length} Teams
          </div>
        </div>
      </div>

      {/* PENDING TEAMS SECTION */}
      {pendingTeams.length > 0 && (
        <div style={{ marginBottom: '24px', padding: '16px 20px', borderRadius: 'var(--radius-sm)', background: 'rgba(245, 158, 11, 0.05)', border: '1px solid rgba(245, 158, 11, 0.25)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <PiClockCounterClockwise style={{ color: 'var(--accent-amber)', fontSize: 20 }} />
              <h3 style={{ fontSize: '15px', fontWeight: 700, margin: 0, color: 'var(--text-primary)' }}>
                Teams Awaiting Guide Allocation ({pendingTeams.length})
              </h3>
            </div>
            <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
              Eligible guides will be automatically matched based on domain preferences and lowest workload.
            </span>
          </div>

          <div className="cd-table-container">
            <table className="cd-table">
              <thead>
                <tr>
                  <th>Team ID</th>
                  <th>Project Title</th>
                  <th>Selected Domain</th>
                  <th>Team Leader</th>
                  <th>Status &amp; Reason</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {pendingTeams.map((pt) => (
                  <tr key={pt.team_id || pt.id}>
                    <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: 'var(--accent-cyan)' }}>
                      {pt.team_code || pt.team_id}
                    </td>
                    <td style={{ fontWeight: 600 }}>{pt.title}</td>
                    <td>
                      <span style={{ background: 'rgba(56, 189, 248, 0.1)', color: 'var(--accent-cyan)', padding: '2px 8px', borderRadius: '4px', fontSize: '12px', fontWeight: 600 }}>
                        {pt.domain}
                      </span>
                    </td>
                    <td>{pt.leader_name}</td>
                    <td>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                        <span className="sd-urgency-pill sd-urgency-pill--approaching" style={{ width: 'fit-content' }}>
                          PENDING
                        </span>
                        {pt.pending_reason && (
                          <span style={{ fontSize: '11px', color: 'var(--text-muted)', lineHeight: 1.3, maxWidth: 280 }}>
                            {pt.pending_reason}
                          </span>
                        )}
                      </div>
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: '6px' }}>
                        <button
                          className="gd-btn gd-btn-outline"
                          style={{ padding: '4px 10px', fontSize: '12px', display: 'flex', alignItems: 'center', gap: '4px' }}
                          onClick={() => handleRetrySingle(pt.id || pt.team_id)}
                          disabled={retryingTeamId === (pt.id || pt.team_id)}
                        >
                          <PiArrowsClockwise className={retryingTeamId === (pt.id || pt.team_id) ? 'spin-icon' : ''} />
                          {retryingTeamId === (pt.id || pt.team_id) ? 'Retrying...' : 'Retry'}
                        </button>
                        <button
                          className="gd-btn gd-btn-primary"
                          style={{ padding: '4px 10px', fontSize: '12px', display: 'flex', alignItems: 'center', gap: '4px' }}
                          onClick={() => handleOpenAssignModal(pt)}
                        >
                          <PiUserPlus /> Assign
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Guide Workload Table */}
      {loading ? (
        <div style={{ padding: '32px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '14px', fontFamily: 'var(--font-mono)' }}>
          Loading faculty workload records...
        </div>
      ) : guidesList.length === 0 ? (
        <div style={{ padding: '36px 16px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '14px', fontFamily: 'var(--font-mono)' }}>
          👨‍🏫 No faculty guides registered yet.
        </div>
      ) : (
        <div className="cd-table-container">
          <table className="cd-table">
            <thead>
              <tr>
                <th>Faculty Name</th>
                <th>Domain Preferences (P1 / P2 / P3)</th>
                <th>Workload (Teams / Max 3)</th>
                <th>Available Capacity</th>
                <th>Status</th>
                <th>Assigned Teams</th>
              </tr>
            </thead>
            <tbody>
              {guidesList.map((g) => {
                const assigned = g.assignedCount || 0;
                const capacity = 3;
                const available = Math.max(0, capacity - assigned);
                const p1 = g.preference_1 || (g.specialization_preferences && g.specialization_preferences[0]) || g.specialization;
                const p2 = g.preference_2 || (g.specialization_preferences && g.specialization_preferences[1]);
                const p3 = g.preference_3 || (g.specialization_preferences && g.specialization_preferences[2]);

                return (
                  <tr key={g.id}>
                    <td style={{ fontWeight: 600 }}>
                      <div>{g.name}</div>
                      <div style={{ fontSize: '11.5px', color: 'var(--text-secondary)' }}>{g.email}</div>
                    </td>
                    <td>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '3px', fontSize: '11.5px' }}>
                        {p1 && (
                          <div style={{ color: 'var(--accent-cyan)' }}>
                            <strong style={{ fontFamily: 'var(--font-mono)' }}>P1:</strong> {p1}
                          </div>
                        )}
                        {p2 && (
                          <div style={{ color: 'var(--text-secondary)' }}>
                            <strong style={{ fontFamily: 'var(--font-mono)' }}>P2:</strong> {p2}
                          </div>
                        )}
                        {p3 && (
                          <div style={{ color: 'var(--text-muted)' }}>
                            <strong style={{ fontFamily: 'var(--font-mono)' }}>P3:</strong> {p3}
                          </div>
                        )}
                        {!p1 && !p2 && !p3 && (
                          <span style={{ color: 'var(--text-muted)' }}>No preferences saved</span>
                        )}
                      </div>
                    </td>
                    <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: assigned > 0 ? 'var(--accent-cyan)' : 'var(--text-muted)' }}>
                      {assigned} / {capacity} Teams
                    </td>
                    <td>
                      <span style={{ fontFamily: 'var(--font-mono)', fontWeight: 600, color: available > 0 ? '#2dd478' : 'var(--text-muted)' }}>
                        {available} {available === 1 ? 'Slot' : 'Slots'} Available
                      </span>
                    </td>
                    <td>
                      <span className={`sd-urgency-pill ${available === 0 ? 'sd-urgency-pill--approaching' : 'sd-doc-status-pill--approved'}`}>
                        {available === 0 ? 'FULL CAPACITY' : 'AVAILABLE'}
                      </span>
                    </td>
                    <td>
                      {g.assigned_teams && g.assigned_teams.length > 0 ? (
                        <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap' }}>
                          {g.assigned_teams.map((tCode, idx) => (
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
                              {tCode}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>None</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Manual Assign Modal */}
      <AnimatePresence>
        {assigningTeam && (
          <div className="sd-modal-backdrop" onClick={() => setAssigningTeam(null)}>
            <motion.div
              className="sd-modal"
              style={{ maxWidth: 480 }}
              initial={{ opacity: 0, scale: 0.94, y: 20 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.94, y: 20 }}
              onClick={(e) => e.stopPropagation()}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
                <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '18px', fontWeight: 700, margin: 0 }}>
                  Assign Faculty Guide to Team
                </h3>
                <button
                  type="button"
                  style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', fontSize: 20, cursor: 'pointer' }}
                  onClick={() => setAssigningTeam(null)}
                >
                  <PiX />
                </button>
              </div>

              <div style={{ fontSize: '13.5px', color: 'var(--text-secondary)', marginBottom: '16px' }}>
                Assign a guide to <strong>{assigningTeam.team_code || assigningTeam.team_id}</strong> ({assigningTeam.title}).
                <br />
                Selected Domain:{' '}
                <strong style={{ color: 'var(--accent-cyan)' }}>{assigningTeam.domain}</strong>
              </div>

              <form onSubmit={handleManualAssignSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '6px' }}>
                    Select Faculty Guide (Strict Limit: Max 3 Teams) *
                  </label>
                  <select
                    className="register-input"
                    value={selectedGuideId}
                    onChange={(e) => setSelectedGuideId(e.target.value)}
                    required
                    style={{ width: '100%', padding: '10px 14px', borderRadius: '8px', background: 'var(--bg-surface)', color: 'var(--text-primary)', border: '1px solid var(--border-hairline)' }}
                  >
                    <option value="">-- Select a Guide --</option>
                    {guidesList.map((g) => {
                      const isFull = g.assignedCount >= 3;
                      const hasDomain = (g.specialization_preferences || []).some(
                        (p) => p.toLowerCase() === (assigningTeam.domain || '').toLowerCase()
                      );
                      return (
                        <option key={g.id} value={g.id} disabled={isFull}>
                          {g.name} — Workload: {g.assignedCount}/3 {isFull ? '(FULL)' : `(${g.availableSlots} available)`}{' '}
                          {hasDomain ? '★ Matches Domain' : ''}
                        </option>
                      );
                    })}
                  </select>
                </div>

                <div style={{ display: 'flex', gap: '10px', justifyContent: 'flex-end', marginTop: '12px' }}>
                  <button type="button" className="gd-btn gd-btn-outline" onClick={() => setAssigningTeam(null)}>
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="gd-btn gd-btn-primary"
                    disabled={assignSubmitting || !selectedGuideId}
                  >
                    {assignSubmitting ? 'Assigning...' : 'Confirm Guide Assignment'}
                  </button>
                </div>
              </form>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </div>
  );
}
