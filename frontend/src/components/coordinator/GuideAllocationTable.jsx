import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  PiChalkboardTeacher,
  PiClockCounterClockwise,
  PiCheckCircle,
  PiWarningCircle,
  PiUsersThree,
  PiArrowsClockwise,
  PiInfo,
} from 'react-icons/pi';
import { retryCoordinatorPendingAllocations } from '../../services/api';

export default function GuideAllocationTable({ guides, metrics, onReviewAllocation, onRetrySuccess }) {
  const [retrying, setRetrying] = useState(false);
  const [retryingTeamId, setRetryingTeamId] = useState(null);
  const [feedback, setFeedback] = useState(null);
  const [errorNotice, setErrorNotice] = useState('');

  const list = Array.isArray(guides) ? guides : [];
  const pendingTeams = metrics?.pendingTeams || [];

  const totalGuides = metrics?.totalGuides ?? list.length;
  const assignedTeams = metrics?.assignedTeams ?? list.reduce((acc, g) => acc + (g.assignedCount || 0), 0);
  const pendingAllocations = metrics?.pendingAllocations ?? pendingTeams.length;

  const handleRetryAll = async () => {
    try {
      setRetrying(true);
      setErrorNotice('');
      setFeedback(null);
      const res = await retryCoordinatorPendingAllocations();
      if (res && res.success) {
        setFeedback(res);
        if (onRetrySuccess) {
          onRetrySuccess();
        }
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
      const res = await retryCoordinatorPendingAllocations(teamId);
      if (res && res.success) {
        setFeedback(res);
        if (onRetrySuccess) {
          onRetrySuccess();
        }
      } else {
        setErrorNotice(res?.message || 'Failed to retry allocation for this team.');
      }
    } catch (err) {
      setErrorNotice(err?.message || 'Error occurred while retrying allocation.');
    } finally {
      setRetryingTeamId(null);
    }
  };

  return (
    <div className="cd-card" id="guides">
      <div className="cd-card__head" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
        <div>
          <h2 className="cd-card__title" style={{ margin: 0 }}>
            <PiChalkboardTeacher className="cd-card__title-icon" /> Faculty Guide Workload &amp; Allocation
          </h2>
          <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
            Automatic allocation matching 3-level domain preferences (Strict Limit: 3 teams / guide)
          </span>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <button
            className="gd-btn gd-btn-primary"
            style={{ padding: '6px 14px', fontSize: '12.5px', display: 'flex', alignItems: 'center', gap: '6px' }}
            onClick={handleRetryAll}
            disabled={retrying || pendingAllocations === 0}
            title={pendingAllocations === 0 ? 'No pending teams to allocate' : 'Retry automatic guide allocation for all pending teams'}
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

      {/* Allocation Summary Metrics */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '14px', marginBottom: '20px' }}>
        <div style={{ padding: '14px 18px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)' }}>
          <div style={{ fontSize: '11px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>Total Guides</div>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '20px', fontWeight: 700, marginTop: '2px' }}>{totalGuides} Faculty</div>
        </div>
        <div style={{ padding: '14px 18px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)' }}>
          <div style={{ fontSize: '11px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>Assigned Teams</div>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '20px', fontWeight: 700, marginTop: '2px' }}>{assignedTeams} Teams</div>
        </div>
        <div style={{ padding: '14px 18px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--accent-amber)' }}>
          <div style={{ fontSize: '11px', color: 'var(--accent-amber)', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>Pending Allocations</div>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '20px', fontWeight: 700, color: 'var(--accent-amber)', marginTop: '2px' }}>{pendingAllocations} Teams</div>
        </div>
      </div>

      {/* PENDING TEAMS SECTION (If any teams need guide allocation) */}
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
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {pendingTeams.map((pt) => (
                  <tr key={pt.team_id || pt.id}>
                    <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: 'var(--accent-cyan)' }}>
                      {pt.team_id}
                    </td>
                    <td style={{ fontWeight: 600 }}>{pt.title}</td>
                    <td>
                      <span style={{ background: 'rgba(56, 189, 248, 0.1)', color: 'var(--accent-cyan)', padding: '2px 8px', borderRadius: '4px', fontSize: '12px', fontWeight: 600 }}>
                        {pt.domain}
                      </span>
                    </td>
                    <td>{pt.leader}</td>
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
                      <button
                        className="gd-btn gd-btn-outline"
                        style={{ padding: '4px 10px', fontSize: '12px', display: 'flex', alignItems: 'center', gap: '4px' }}
                        onClick={() => handleRetrySingle(pt.id || pt.team_id)}
                        disabled={retryingTeamId === (pt.id || pt.team_id)}
                      >
                        <PiArrowsClockwise className={retryingTeamId === (pt.id || pt.team_id) ? 'spin-icon' : ''} />
                        {retryingTeamId === (pt.id || pt.team_id) ? 'Retrying...' : 'Retry Allocation'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Guide Workload Table */}
      {list.length === 0 ? (
        <div className="gd-empty-state" style={{ padding: '36px 20px', textAlign: 'center' }}>
          <div className="gd-empty-state__icon" style={{ fontSize: '32px', marginBottom: '8px' }}>👨‍🏫</div>
          <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '16px', fontWeight: 600, color: 'var(--text-primary)', margin: 0 }}>
            No faculty guides registered yet.
          </h3>
          <p style={{ fontSize: '13px', color: 'var(--text-secondary)', margin: '4px 0 0' }}>
            Registered faculty members will appear here with their allocation capacity and domain preferences.
          </p>
        </div>
      ) : (
        <div className="cd-table-container">
          <table className="cd-table">
            <thead>
              <tr>
                <th>Guide Name</th>
                <th>Domain Preferences (P1 / P2 / P3)</th>
                <th>Workload (Teams / Max 3)</th>
                <th>Available Capacity</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {list.map((g, idx) => {
                const assigned = g.assignedCount || 0;
                const capacity = 3;
                const available = Math.max(0, capacity - assigned);
                const p1 = g.preference_1 || (g.preferences && g.preferences[0]) || g.specialization;
                const p2 = g.preference_2 || (g.preferences && g.preferences[1]);
                const p3 = g.preference_3 || (g.preferences && g.preferences[2]);

                return (
                  <tr key={g.id || idx}>
                    <td style={{ fontWeight: 600 }}>
                      <div>{g.name}</div>
                      <div style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>{g.email}</div>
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
                        {available === 0 ? 'FULL (3/3)' : 'AVAILABLE'}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
