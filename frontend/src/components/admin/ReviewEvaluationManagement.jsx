import { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  PiCheckCircle,
  PiLockOpen,
  PiPencilSimple,
  PiStarBold,
  PiCalendarBlank,
  PiX,
} from 'react-icons/pi';
import {
  fetchAdminReviews,
  unlockAdminReview,
  fetchAdminEvaluations,
  updateAdminEvaluation,
} from '../../services/api';

function getStageStatusClass(statusText) {
  const s = String(statusText || '').toLowerCase();
  if (s === 'evaluated' || s === 'approved' || s === 'completed' || s === 'document_approved') {
    return 'sd-doc-status-pill--approved';
  }
  if (s === 'open' || s === 'submitted' || s === 'under_review' || s === 'in progress' || s === 'marks pending') {
    return 'sd-urgency-pill--approaching';
  }
  if (s === 'rejected' || s === 'changes_requested') {
    return 'sd-urgency-pill--overdue';
  }
  return 'sd-doc-status-pill--pending';
}

export default function ReviewEvaluationManagement({
  adminUser,
  departmentId = null,
  departmentName = null,
  reviewProgress = [],
  totalTeamsCount = 0,
  onDataChanged = null,
}) {
  const [activeSubTab, setActiveSubTab] = useState('stages');
  const [reviews, setReviews] = useState([]);
  const [evaluations, setEvaluations] = useState([]);
  const [loading, setLoading] = useState(false);
  const [updatingReviewId, setUpdatingReviewId] = useState(null);
  const [notice, setNotice] = useState(null);

  // Schedule / Status Edit Modal for Review Stage
  const [editingReview, setEditingReview] = useState(null);
  const [reviewStatusInput, setReviewStatusInput] = useState('OPEN');
  const [reviewDateInput, setReviewDateInput] = useState('');
  const [savingReview, setSavingReview] = useState(false);

  // Marks Edit Modal for Evaluation Record
  const [editingEval, setEditingEval] = useState(null);
  const [marksInput, setMarksInput] = useState('');
  const [feedbackInput, setFeedbackInput] = useState('');
  const [savingEval, setSavingEval] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [revRes, evalRes] = await Promise.all([
        fetchAdminReviews(departmentId),
        fetchAdminEvaluations(departmentId),
      ]);
      if (revRes && revRes.success) setReviews(revRes.reviews || []);
      if (evalRes && evalRes.success) setEvaluations(evalRes.evaluations || []);
    } catch (err) {
      console.error('Failed to load department reviews/evaluations:', err);
    } finally {
      setLoading(false);
    }
  }, [departmentId, adminUser]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleQuickUnlock = async (rev) => {
    setNotice(null);
    setUpdatingReviewId(rev.id);
    try {
      const targetStatus = rev.status === 'LOCKED' ? 'OPEN' : 'LOCKED';
      const res = await unlockAdminReview({ review_id: rev.id, status: targetStatus });
      if (res && res.success) {
        setNotice({ type: 'success', text: res.message || `Updated ${rev.team_number} ${rev.stage_label} to ${targetStatus}.` });
        await loadData();
        if (onDataChanged) onDataChanged();
      }
    } catch (err) {
      setNotice({ type: 'error', text: err?.message || 'Failed to update review stage.' });
    } finally {
      setUpdatingReviewId(null);
    }
  };

  const handleOpenReviewModal = (rev) => {
    setEditingReview(rev);
    setReviewStatusInput(rev.status || 'OPEN');
    setReviewDateInput(rev.scheduled_date && rev.scheduled_date !== 'TBD' ? rev.scheduled_date : '');
  };

  const handleSaveReviewModal = async (e) => {
    e.preventDefault();
    if (!editingReview) return;
    setSavingReview(true);
    setNotice(null);
    try {
      const res = await unlockAdminReview({
        review_id: editingReview.id,
        status: reviewStatusInput,
        scheduled_date: reviewDateInput,
      });
      if (res && res.success) {
        setNotice({ type: 'success', text: res.message || 'Review schedule & status updated.' });
        setEditingReview(null);
        await loadData();
        if (onDataChanged) onDataChanged();
      }
    } catch (err) {
      setNotice({ type: 'error', text: err?.message || 'Failed to update review schedule.' });
    } finally {
      setSavingReview(false);
    }
  };

  const handleOpenEvalModal = (ev) => {
    setEditingEval(ev);
    setMarksInput(String(ev.total_marks ?? 0));
    setFeedbackInput(ev.feedback || '');
  };

  const handleSaveEvalModal = async (e) => {
    e.preventDefault();
    if (!editingEval) return;
    const numericMarks = Number(marksInput);
    if (Number.isNaN(numericMarks) || numericMarks < 0 || numericMarks > 100) {
      setNotice({ type: 'error', text: 'Marks must be between 0 and 100.' });
      return;
    }
    setSavingEval(true);
    setNotice(null);
    try {
      const res = await updateAdminEvaluation(editingEval.id, {
        total_marks: numericMarks,
        feedback: feedbackInput,
      });
      if (res && res.success) {
        setNotice({ type: 'success', text: res.message || 'Evaluation updated successfully.' });
        setEditingEval(null);
        await loadData();
        if (onDataChanged) onDataChanged();
      }
    } catch (err) {
      setNotice({ type: 'error', text: err?.message || 'Failed to update evaluation marks.' });
    } finally {
      setSavingEval(false);
    }
  };

  return (
    <div className="ad-card" id="reviews">
      <div className="ad-card__head" style={{ flexWrap: 'wrap', gap: '10px' }}>
        <h2 className="ad-card__title">
          <PiCheckCircle className="ad-card__title-icon" />{' '}
          {departmentName ? `Review Management & Evaluation Progress — ${departmentName}` : 'Review Management & Evaluation Progress'}
        </h2>
        <span className="sd-welcome-card__status-pill">
          {totalTeamsCount} Project Team{totalTeamsCount === 1 ? '' : 's'} · {evaluations.length} Mark Record{evaluations.length === 1 ? '' : 's'}
        </span>
      </div>

      {/* 4-Stage Aggregate Progress Grid */}
      {Array.isArray(reviewProgress) && reviewProgress.length > 0 && (
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))',
            gap: '14px',
            marginBottom: '22px',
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
                <span className={`sd-doc-status-pill ${getStageStatusClass(st.overall_status)}`}>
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

      {/* Sub-Tabs for Stage Controls vs Evaluation Marks */}
      <div className="gd-filter-pills" style={{ marginBottom: '16px' }}>
        <button
          type="button"
          className={`gd-filter-pill ${activeSubTab === 'stages' ? 'gd-filter-pill--active' : ''}`}
          onClick={() => setActiveSubTab('stages')}
        >
          <PiCalendarBlank style={{ marginRight: 6, verticalAlign: 'middle' }} />
          Review Scheduling &amp; Stage Control ({reviews.length})
        </button>
        <button
          type="button"
          className={`gd-filter-pill ${activeSubTab === 'evaluations' ? 'gd-filter-pill--active' : ''}`}
          onClick={() => setActiveSubTab('evaluations')}
        >
          <PiStarBold style={{ marginRight: 6, verticalAlign: 'middle' }} />
          Evaluation Marks ({evaluations.length})
        </button>
      </div>

      {notice && (
        <div
          style={{
            padding: '10px 14px',
            borderRadius: 'var(--radius-sm)',
            background: notice.type === 'error' ? 'rgba(255, 98, 89, 0.1)' : 'var(--accent-cyan-soft)',
            border: `1px solid ${notice.type === 'error' ? '#ff6259' : 'var(--accent-cyan)'}`,
            color: notice.type === 'error' ? '#ff6259' : 'var(--accent-cyan)',
            fontSize: '13px',
            marginBottom: '16px',
          }}
        >
          {notice.text}
        </div>
      )}

      {loading ? (
        <div style={{ padding: '28px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13.5px', fontFamily: 'var(--font-mono)' }}>
          Loading department review stages and evaluation records...
        </div>
      ) : activeSubTab === 'stages' ? (
        reviews.length === 0 ? (
          <div style={{ padding: '28px 16px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13.5px' }}>
            No review stage records found for this department yet.
          </div>
        ) : (
          <div className="cd-table-container">
            <table className="cd-table">
              <thead>
                <tr>
                  <th>Team ID</th>
                  <th>Project Title</th>
                  <th>Review Stage</th>
                  <th>Status</th>
                  <th>Docs</th>
                  <th>Scheduled Date</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {reviews.map((r) => (
                  <tr key={r.id}>
                    <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: 'var(--accent-cyan)' }}>
                      {r.team_number}
                    </td>
                    <td style={{ fontWeight: 600, maxWidth: 200, whiteSpace: 'normal' }}>{r.project_title}</td>
                    <td>{r.stage_label}</td>
                    <td>
                      <span className={`sd-doc-status-pill ${getStageStatusClass(r.status)}`}>
                        {r.status}
                      </span>
                    </td>
                    <td style={{ fontFamily: 'var(--font-mono)' }}>{r.document_count ?? 0}</td>
                    <td style={{ fontFamily: 'var(--font-mono)', fontSize: '12px' }}>{r.scheduled_date}</td>
                    <td>
                      <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                        <button
                          type="button"
                          className="gd-btn gd-btn-outline"
                          style={{ padding: '3px 8px', fontSize: '11.5px' }}
                          disabled={updatingReviewId === r.id}
                          onClick={() => handleQuickUnlock(r)}
                        >
                          <PiLockOpen /> {r.status === 'LOCKED' ? 'Unlock' : 'Lock'}
                        </button>
                        <button
                          type="button"
                          className="gd-btn gd-btn-outline"
                          style={{ padding: '3px 8px', fontSize: '11.5px' }}
                          onClick={() => handleOpenReviewModal(r)}
                        >
                          <PiPencilSimple /> Schedule / Status
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      ) : evaluations.length === 0 ? (
        <div style={{ padding: '28px 16px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13.5px' }}>
          No student evaluation marks have been recorded in this department yet.
        </div>
      ) : (
        <div className="cd-table-container">
          <table className="cd-table">
            <thead>
              <tr>
                <th>Team ID</th>
                <th>Student (USN)</th>
                <th>Stage</th>
                <th>Total Marks</th>
                <th>Evaluator</th>
                <th>Date</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {evaluations.map((ev) => (
                <tr key={ev.id}>
                  <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: 'var(--accent-cyan)' }}>
                    {ev.team_number}
                  </td>
                  <td>
                    <div style={{ fontWeight: 600 }}>{ev.student_name}</div>
                    <div style={{ fontSize: '11px', fontFamily: 'var(--font-mono)', color: 'var(--text-muted)' }}>
                      {ev.student_usn}
                    </div>
                  </td>
                  <td>Phase {ev.phase_number} — R{ev.review_number}</td>
                  <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: '#2dd478' }}>
                    {ev.total_marks} / {ev.max_marks || 100}
                  </td>
                  <td style={{ color: 'var(--text-secondary)' }}>{ev.evaluator}</td>
                  <td style={{ fontFamily: 'var(--font-mono)', fontSize: '12px' }}>{ev.evaluation_date || '—'}</td>
                  <td>
                    <button
                      type="button"
                      className="gd-btn gd-btn-outline"
                      style={{ padding: '3px 8px', fontSize: '11.5px' }}
                      onClick={() => handleOpenEvalModal(ev)}
                    >
                      <PiPencilSimple /> Edit Marks
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Review Schedule & Status Modal */}
      <AnimatePresence>
        {editingReview && (
          <div className="sd-modal-backdrop" onClick={() => setEditingReview(null)}>
            <motion.div
              className="sd-modal"
              style={{ maxWidth: 440 }}
              initial={{ opacity: 0, scale: 0.94, y: 20 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.94, y: 20 }}
              onClick={(e) => e.stopPropagation()}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' }}>
                <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '18px', margin: 0 }}>
                  Update Review Stage
                </h3>
                <button
                  type="button"
                  style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', fontSize: 20, cursor: 'pointer' }}
                  onClick={() => setEditingReview(null)}
                >
                  <PiX />
                </button>
              </div>
              <div style={{ fontSize: '13px', color: 'var(--text-secondary)', marginBottom: '14px' }}>
                <strong>{editingReview.team_number}</strong> · {editingReview.stage_label}
              </div>
              <form onSubmit={handleSaveReviewModal} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '6px' }}>
                    Stage Status
                  </label>
                  <select
                    className="register-input"
                    value={reviewStatusInput}
                    onChange={(e) => setReviewStatusInput(e.target.value)}
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '8px', background: 'var(--bg-surface)', color: 'var(--text-primary)', border: '1px solid var(--border-hairline)' }}
                  >
                    <option value="OPEN">OPEN</option>
                    <option value="LOCKED">LOCKED</option>
                    <option value="SUBMITTED">SUBMITTED</option>
                    <option value="UNDER_REVIEW">UNDER_REVIEW</option>
                    <option value="DOCUMENT_APPROVED">DOCUMENT_APPROVED</option>
                    <option value="COMPLETED">COMPLETED</option>
                  </select>
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '6px' }}>
                    Scheduled Review Date
                  </label>
                  <input
                    type="date"
                    className="register-input"
                    value={reviewDateInput}
                    onChange={(e) => setReviewDateInput(e.target.value)}
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '8px', background: 'var(--bg-surface)', color: 'var(--text-primary)', border: '1px solid var(--border-hairline)' }}
                  />
                </div>
                <div style={{ display: 'flex', gap: '8px', justifyContent: 'flex-end', marginTop: '8px' }}>
                  <button type="button" className="gd-btn gd-btn-outline" onClick={() => setEditingReview(null)}>
                    Cancel
                  </button>
                  <button type="submit" className="gd-btn gd-btn-primary" disabled={savingReview}>
                    {savingReview ? 'Saving...' : 'Save Changes'}
                  </button>
                </div>
              </form>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* Edit Evaluation Marks Modal */}
      <AnimatePresence>
        {editingEval && (
          <div className="sd-modal-backdrop" onClick={() => setEditingEval(null)}>
            <motion.div
              className="sd-modal"
              style={{ maxWidth: 440 }}
              initial={{ opacity: 0, scale: 0.94, y: 20 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.94, y: 20 }}
              onClick={(e) => e.stopPropagation()}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' }}>
                <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '18px', margin: 0 }}>
                  Edit Student Evaluation
                </h3>
                <button
                  type="button"
                  style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', fontSize: 20, cursor: 'pointer' }}
                  onClick={() => setEditingEval(null)}
                >
                  <PiX />
                </button>
              </div>
              <div style={{ fontSize: '13px', color: 'var(--text-secondary)', marginBottom: '14px' }}>
                <strong>{editingEval.student_name}</strong> ({editingEval.student_usn}) · Phase {editingEval.phase_number} Review {editingEval.review_number}
              </div>
              <form onSubmit={handleSaveEvalModal} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '6px' }}>
                    Total Marks (0 – 100)
                  </label>
                  <input
                    type="number"
                    min="0"
                    max="100"
                    step="1"
                    className="register-input"
                    value={marksInput}
                    onChange={(e) => setMarksInput(e.target.value)}
                    required
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '8px', background: 'var(--bg-surface)', color: 'var(--text-primary)', border: '1px solid var(--border-hairline)' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-muted)', marginBottom: '6px' }}>
                    Feedback / Remarks
                  </label>
                  <textarea
                    rows={3}
                    className="register-input"
                    value={feedbackInput}
                    onChange={(e) => setFeedbackInput(e.target.value)}
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '8px', background: 'var(--bg-surface)', color: 'var(--text-primary)', border: '1px solid var(--border-hairline)', resize: 'vertical' }}
                  />
                </div>
                <div style={{ display: 'flex', gap: '8px', justifyContent: 'flex-end', marginTop: '8px' }}>
                  <button type="button" className="gd-btn gd-btn-outline" onClick={() => setEditingEval(null)}>
                    Cancel
                  </button>
                  <button type="submit" className="gd-btn gd-btn-primary" disabled={savingEval}>
                    {savingEval ? 'Saving...' : 'Save Evaluation'}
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
