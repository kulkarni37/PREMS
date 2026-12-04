import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { PiChartLineUp, PiCheckCircle, PiCalendarBlank, PiStarBold, PiX, PiLockKey, PiDownloadSimple } from 'react-icons/pi';
import { downloadOwnMarksCardPdf } from '../../services/api';

const STAGE_DEFS = [
  {
    id: 'p1r1',
    phase: 1,
    review: 1,
    title: 'Phase 1 — Review 1',
    sub: 'Requires Synopsis Document (.PDF / .DOCX)',
    defaultFeedback: 'Synopsis evaluation by assigned faculty guide.',
  },
  {
    id: 'p1r2',
    phase: 1,
    review: 2,
    title: 'Phase 1 — Review 2',
    sub: 'Requires Project Report & Project PPT',
    defaultFeedback: 'Review 2 opens after Phase 1 Review 1 is evaluated.',
  },
  {
    id: 'p2r1',
    phase: 2,
    review: 1,
    title: 'Phase 2 — Review 1',
    sub: 'Requires Project PPT (.PPT / .PPTX)',
    defaultFeedback: 'Phase 2 opens after Phase 1 Review 2 is completed.',
  },
  {
    id: 'p2r2',
    phase: 2,
    review: 2,
    title: 'Phase 2 — Review 2 (Final Defense)',
    sub: 'Requires Final Project Report & Final Project PPT',
    defaultFeedback: 'Final comprehensive project evaluation and viva defense.',
  },
];

export default function ReviewsCard({ reviews, user }) {
  const [selectedEvaluation, setSelectedEvaluation] = useState(null);
  const [downloadingId, setDownloadingId] = useState(null);

  const currentUser = user || (typeof window !== 'undefined' ? JSON.parse(localStorage.getItem('prmes_user') || '{}') : {});
  const userEmail = currentUser?.email || '';

  const formatRevStatus = (rv, isLockedStage = false) => {
    if (isLockedStage || rv.status === 'LOCKED') return 'Locked';
    if (rv.marks_finalized && rv.marks !== null && rv.marks !== undefined && Number(rv.marks) > 0) {
      return 'Evaluated';
    }
    if (rv.status === 'DOCUMENT_APPROVED' || rv.document_approved || rv.status === 'APPROVED' || rv.status === 'COMPLETED') {
      return 'Approved';
    }
    if (rv.status === 'CHANGES_REQUESTED' || rv.status === 'REJECTED') {
      return 'Changes Requested';
    }
    if (rv.status === 'SUBMITTED' || rv.status === 'UNDER_REVIEW') {
      return 'Submitted / Under Review';
    }
    return 'Open';
  };

  const getStatusHelper = (statusLabel) => {
    if (statusLabel === 'Evaluated') return 'Marks finalized and available';
    if (statusLabel === 'Approved') return 'Document approved, marks pending';
    if (statusLabel === 'Locked') return 'Previous review requirements not completed';
    if (statusLabel === 'Open') return 'Submission permitted';
    return statusLabel;
  };

  const handleDownloadMarksCard = async (rev) => {
    if (!rev || !rev.marksFinalized || downloadingId === rev.id) return;
    setDownloadingId(rev.id);
    try {
      const res = await downloadOwnMarksCardPdf(userEmail, rev.phase, rev.review, rev.reviewId);
      if (!res.ok) {
        alert(res.message || 'Unable to download Marks Card PDF.');
      }
    } finally {
      setDownloadingId(null);
    }
  };

  const p2r2 = reviews?.p2r2 || {};
  const isAllProjectCompleted = Boolean(
    p2r2.marks_finalized && p2r2.marks !== null && Number(p2r2.marks) > 0
  );

  const REVIEWS_DATA = STAGE_DEFS.map((cfg) => {
    const rv = reviews?.[cfg.id] || {};
    const isLocked = rv.status === 'LOCKED' || (cfg.id !== 'p1r1' && !rv.status);
    const marksFinalized = Boolean(
      rv.marks_finalized &&
      rv.marks !== null &&
      rv.marks !== undefined &&
      Number(rv.marks) > 0
    );
    const statusLabel = formatRevStatus(rv, isLocked);

    return {
      ...cfg,
      reviewId: rv.review_id || rv.id || null,
      status: statusLabel,
      statusDetail: getStatusHelper(statusLabel),
      attempt: `Attempt ${rv.current_attempt || 1} of 2`,
      marksFinalized,
      marks: marksFinalized ? rv.marks : null,
      maxMarks: rv.max_marks ?? 100,
      feedback: rv.guide_feedback || cfg.defaultFeedback,
      guideName: rv.guide_name || 'Assigned Faculty Guide',
      evaluationDate: rv.evaluation_date || null,
      resultStatus: rv.result_status || statusLabel,
      isLocked,
      criteria: Array.isArray(rv.criteria) && rv.criteria.length >= 3 ? rv.criteria : null,
      criteria1: marksFinalized ? rv.criteria1 : null,
      criteria2: marksFinalized ? rv.criteria2 : null,
      criteria3: marksFinalized ? rv.criteria3 : null,
    };
  });

  return (
    <div className="sd-card" id="reviews">
      <div className="sd-card__head">
        <h2 className="sd-card__title">
          <PiChartLineUp className="sd-card__title-icon" /> Academic Reviews &amp; Evaluations
        </h2>
        <span className="sd-welcome-card__status-pill">
          {isAllProjectCompleted ? 'Project Completed ✓' : 'In Progress'}
        </span>
      </div>

      <div className="sd-reviews-list">
        {REVIEWS_DATA.map((rev) => {
          const isPositive = rev.status === 'Evaluated' || rev.status === 'Approved';
          return (
            <div key={rev.id} className="sd-review-card" style={{ opacity: rev.isLocked ? 0.7 : 1 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '14px' }}>
                <div style={{
                  width: 40,
                  height: 40,
                  borderRadius: '50%',
                  background: rev.isLocked ? 'rgba(255, 98, 89, 0.1)' : isPositive ? 'var(--accent-cyan-soft)' : 'rgba(148, 178, 209, 0.08)',
                  color: rev.isLocked ? '#ff6259' : isPositive ? 'var(--accent-cyan)' : 'var(--text-muted)',
                  display: 'grid',
                  placeItems: 'center',
                  fontSize: 20
                }}>
                  {rev.isLocked ? <PiLockKey /> : isPositive ? <PiCheckCircle /> : <PiCalendarBlank />}
                </div>

                <div>
                  <div className="sd-review-name" style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <span>{rev.title}</span>
                    {rev.isLocked && <span style={{ fontSize: '11px', fontFamily: 'var(--font-mono)', color: '#ff6259' }}>🔒 LOCKED</span>}
                  </div>
                  <div style={{ fontSize: '12.5px', color: 'var(--text-muted)', marginTop: '2px' }}>
                    {rev.sub}
                  </div>
                  <div style={{ fontSize: '11.5px', fontFamily: 'var(--font-mono)', color: rev.isLocked ? '#ff6259' : rev.status === 'Evaluated' ? '#34d399' : 'var(--accent-cyan)', marginTop: '4px' }}>
                    Status: <strong>{rev.status}</strong> — {rev.statusDetail} &bull; {rev.attempt}
                  </div>
                </div>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                {rev.marksFinalized && rev.marks !== null ? (
                  <div style={{ textAlign: 'right', display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: '4px' }}>
                    <div className="sd-review-marks">
                      {rev.marks} / {rev.maxMarks}
                    </div>
                    <div style={{ display: 'flex', gap: '6px' }}>
                      <button
                        type="button"
                        className="sd-btn sd-btn-outline"
                        style={{ padding: '4px 8px', fontSize: '11px' }}
                        onClick={() => setSelectedEvaluation(rev)}
                      >
                        Feedback
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDownloadMarksCard(rev)}
                        disabled={downloadingId === rev.id}
                        className="sd-btn sd-btn-outline"
                        style={{ padding: '4px 8px', fontSize: '11px', display: 'inline-flex', alignItems: 'center', gap: '4px', color: 'var(--accent-cyan)' }}
                        title="Download Official CIE Marks Card PDF"
                      >
                        <PiDownloadSimple /> {downloadingId === rev.id ? 'Generating...' : 'Marks Card'}
                      </button>
                    </div>
                  </div>
                ) : (
                  <span className={`sd-doc-status-pill ${rev.isLocked ? 'sd-urgency-pill--approaching' : 'sd-doc-status-pill--pending'}`}>
                    {rev.isLocked ? '🔒 Locked' : 'Marks Pending'}
                  </span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Evaluation Modal */}
      <AnimatePresence>
        {selectedEvaluation && (
          <div className="sd-modal-backdrop" onClick={() => setSelectedEvaluation(null)}>
            <motion.div
              className="sd-modal"
              initial={{ opacity: 0, scale: 0.92, y: 16 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.92, y: 16 }}
              onClick={(e) => e.stopPropagation()}
            >
              <button className="sd-modal__close" onClick={() => setSelectedEvaluation(null)}>
                <PiX />
              </button>

              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '14px' }}>
                <PiStarBold style={{ color: 'var(--accent-amber)', fontSize: '24px' }} />
                <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '20px', fontWeight: 700, margin: 0 }}>
                  {selectedEvaluation.title} Evaluation
                </h3>
              </div>

              <div style={{ padding: '16px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', marginBottom: '16px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '10px' }}>
                  <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>Faculty Guide</span>
                  <span style={{ fontSize: '13px', fontWeight: 600, color: 'var(--text-primary)' }}>
                    {selectedEvaluation.guideName}
                  </span>
                </div>

                {selectedEvaluation.evaluationDate && (
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '10px' }}>
                    <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>Evaluation Date</span>
                    <span style={{ fontFamily: 'var(--font-mono)', fontSize: '12.5px', color: 'var(--text-primary)' }}>
                      {selectedEvaluation.evaluationDate}
                    </span>
                  </div>
                )}

                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '10px' }}>
                  <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>Result Status</span>
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: '12.5px', fontWeight: 700, color: '#34d399' }}>
                    {selectedEvaluation.resultStatus}
                  </span>
                </div>

                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '12px' }}>
                  <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>Total Score</span>
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: '15px', fontWeight: 700, color: '#34d399' }}>
                    {selectedEvaluation.marks} / {selectedEvaluation.maxMarks} Marks
                  </span>
                </div>

                {selectedEvaluation.marksFinalized && (selectedEvaluation.criteria1 !== undefined && selectedEvaluation.criteria1 !== null) && (
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '6px', marginBottom: '12px', paddingTop: '8px', borderTop: '1px dashed var(--border-hairline)', fontSize: '12px' }}>
                    {(selectedEvaluation.criteria || [
                      { name: 'Project Report / Document Quality', db_field: 'criteria1', max_marks: 50 },
                      { name: 'Project Presentation', db_field: 'criteria2', max_marks: 25 },
                      { name: 'Question and Answer (Viva)', db_field: 'criteria3', max_marks: 25 },
                    ]).map((crit, idx) => {
                      const fKey = crit.db_field || `criteria${idx + 1}`;
                      return (
                        <div key={fKey} style={{ display: 'flex', justifyContent: 'space-between', color: 'var(--text-secondary)' }}>
                          <span>{crit.name}</span>
                          <strong style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-primary)' }}>
                            {selectedEvaluation[fKey] ?? 0} / {crit.max_marks}
                          </strong>
                        </div>
                      );
                    })}
                  </div>
                )}

                <div style={{ fontSize: '13px', color: 'var(--text-secondary)', lineHeight: 1.6, paddingTop: '10px', borderTop: '1px solid var(--border-hairline)' }}>
                  <strong>Faculty Feedback:</strong> {selectedEvaluation.feedback}
                </div>
              </div>

              <div style={{ display: 'flex', gap: '10px' }}>
                <button
                  type="button"
                  onClick={() => handleDownloadMarksCard(selectedEvaluation)}
                  disabled={downloadingId === selectedEvaluation.id}
                  className="sd-btn sd-btn-primary"
                  style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px' }}
                >
                  <PiDownloadSimple /> {downloadingId === selectedEvaluation.id ? 'Generating PDF...' : 'Download Official Marks Card (PDF)'}
                </button>
                <button
                  type="button"
                  className="sd-btn sd-btn-outline"
                  onClick={() => setSelectedEvaluation(null)}
                >
                  Close
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </div>
  );
}
