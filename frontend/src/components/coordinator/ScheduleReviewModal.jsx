import { useState, useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  PiX,
  PiCalendarBlank,
  PiWarningCircle,
  PiCheckCircle,
  PiPlusCircle
} from 'react-icons/pi';
import {
  createCoordinatorReview,
  updateCoordinatorReview,
  fetchCoordinatorPanelCandidates
} from '../../services/api';

const REVIEW_STAGES_BY_PHASE = {
  1: [
    {
      review_number: 1,
      title: 'Review 1 – Synopsis',
      docs: 'Synopsis (.pdf / .doc / .docx)'
    },
    {
      review_number: 2,
      title: 'Review 2 – Project Report and Project PPT',
      docs: 'Project Report + Project PPT'
    }
  ],
  2: [
    {
      review_number: 1,
      title: 'Review 1 – Project PPT',
      docs: 'Project PPT (.ppt / .pptx)'
    },
    {
      review_number: 2,
      title: 'Review 2 – Final Project Report and Final Project PPT',
      docs: 'Final Project Report + Final Project PPT'
    }
  ]
};

const FIELD_INPUT_STYLE = {
  width: '100%',
  padding: '9px 12px',
  borderRadius: 'var(--radius-sm)',
  background: 'var(--bg-surface)',
  border: '1px solid var(--border-hairline)',
  color: 'var(--text-primary)',
  fontSize: '13.5px',
  outline: 'none',
  boxSizing: 'border-box'
};

const FIELD_LABEL_STYLE = {
  display: 'block',
  fontSize: '12px',
  fontFamily: 'var(--font-mono)',
  textTransform: 'uppercase',
  color: 'var(--text-secondary)',
  marginBottom: '6px',
  letterSpacing: '0.04em'
};

export default function ScheduleReviewModal({
  isOpen,
  onClose,
  onSaveSuccess,
  initialData = null
}) {
  const isEditing = Boolean(initialData && initialData.id);
  const bodyRef = useRef(null);

  // Form State
  const [phaseNumber, setPhaseNumber] = useState(1);
  const [reviewNumber, setReviewNumber] = useState(1);
  const [reviewDate, setReviewDate] = useState('');
  const [startTime, setStartTime] = useState('09:30');
  const [endTime, setEndTime] = useState('13:00');
  const [panelName, setPanelName] = useState('Department Evaluation Board');
  const [panelMembers, setPanelMembers] = useState('');
  const [instructions, setInstructions] = useState('');
  const [status, setStatus] = useState('Scheduled');

  // Candidate guides for quick-add chips
  const [candidates, setCandidates] = useState([]);

  // UI status
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Populate initial data when editing or opening
  useEffect(() => {
    if (!isOpen) {
      setErrorMsg('');
      setSuccessMsg('');
      setSaving(false);
      return;
    }

    if (initialData) {
      setPhaseNumber(initialData.phase_number || 1);
      setReviewNumber(initialData.review_number || 1);
      setReviewDate(initialData.review_date || initialData.date || '');
      setStartTime(initialData.start_time || '09:30');
      setEndTime(initialData.end_time || '13:00');
      setPanelName(initialData.panel_name || initialData.panel || 'Department Evaluation Board');
      setPanelMembers(initialData.panel_members || '');
      setInstructions(initialData.instructions || '');
      setStatus(initialData.status || 'Scheduled');
    } else {
      setPhaseNumber(1);
      setReviewNumber(1);
      setReviewDate('');
      setStartTime('09:30');
      setEndTime('13:00');
      setPanelName('Department Evaluation Board');
      setPanelMembers('');
      setInstructions('');
      setStatus('Scheduled');
    }
    setErrorMsg('');
    setSuccessMsg('');
    setSaving(false);

    if (bodyRef.current) {
      bodyRef.current.scrollTop = 0;
    }

    loadPanelCandidates();
  }, [isOpen, initialData]);

  // Lock background scrolling when modal is open and restore cleanly on close
  useEffect(() => {
    if (!isOpen || typeof document === 'undefined') return;
    const prevBodyOverflow = document.body.style.overflow;
    const prevHtmlOverflow = document.documentElement.style.overflow;
    document.body.style.overflow = 'hidden';
    document.documentElement.style.overflow = 'hidden';

    const handleKeyDown = (e) => {
      if (e.key === 'Escape' && !saving) {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);

    return () => {
      document.body.style.overflow = prevBodyOverflow;
      document.documentElement.style.overflow = prevHtmlOverflow;
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [isOpen, saving, onClose]);

  // Scroll body to top when an alert banner appears so user sees feedback immediately
  useEffect(() => {
    if ((errorMsg || successMsg) && bodyRef.current) {
      bodyRef.current.scrollTo({ top: 0, behavior: 'smooth' });
    }
  }, [errorMsg, successMsg]);

  const loadPanelCandidates = async () => {
    try {
      const res = await fetchCoordinatorPanelCandidates();
      if (res && res.success && Array.isArray(res.faculty)) {
        setCandidates(res.faculty);
      }
    } catch (e) {
      console.warn('Could not load panel candidates:', e);
    }
  };

  const handleAddCandidate = (facultyName) => {
    if (!facultyName || saving) return;
    const currentList = panelMembers
      ? panelMembers.split(',').map((s) => s.trim()).filter(Boolean)
      : [];
    if (!currentList.includes(facultyName)) {
      currentList.push(facultyName);
      setPanelMembers(currentList.join(', '));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (saving) return;

    setErrorMsg('');
    setSuccessMsg('');

    // Client-side validations
    if (!reviewDate) {
      setErrorMsg('Please select a valid review date.');
      return;
    }
    if (!startTime || !endTime) {
      setErrorMsg('Please enter both start time and end time.');
      return;
    }
    if (startTime >= endTime) {
      setErrorMsg('Start time must be earlier than end time.');
      return;
    }
    if (!panelMembers.trim()) {
      setErrorMsg('Please enter or assign at least one evaluation panel member.');
      return;
    }

    const payload = {
      phase_number: parseInt(phaseNumber, 10),
      review_number: parseInt(reviewNumber, 10),
      review_date: reviewDate,
      start_time: startTime,
      end_time: endTime,
      panel_name: panelName.trim() || 'Department Evaluation Board',
      panel_members: panelMembers.trim(),
      instructions: instructions.trim(),
      status
    };

    setSaving(true);
    try {
      const res = isEditing
        ? await updateCoordinatorReview(initialData.id, payload)
        : await createCoordinatorReview(payload);

      if (res && res.success) {
        setSuccessMsg(res.message || 'Review schedule saved successfully.');
        if (onSaveSuccess) onSaveSuccess();
        setTimeout(() => {
          setSaving(false);
          onClose();
        }, 700);
      } else {
        setErrorMsg(res?.message || 'Failed to save review schedule.');
        setSaving(false);
      }
    } catch (err) {
      console.error('Schedule review error:', err);
      setErrorMsg(err?.message || 'An error occurred while saving the review schedule.');
      setSaving(false);
    }
  };

  if (!isOpen || typeof document === 'undefined') return null;

  const currentPhaseOptions = REVIEW_STAGES_BY_PHASE[phaseNumber] || [];

  return createPortal(
    <AnimatePresence>
      <div className="cd-schedule-backdrop" onClick={() => !saving && onClose()}>
        <motion.div
          className="sd-modal cd-schedule-modal"
          role="dialog"
          aria-modal="true"
          aria-labelledby="schedule-modal-title"
          initial={{ opacity: 0, scale: 0.94, y: 16 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.94, y: 16 }}
          onClick={(e) => e.stopPropagation()}
        >
          {/* Fixed Modal Header */}
          <div className="cd-schedule-modal__header">
            <button
              type="button"
              className="sd-modal__close"
              onClick={onClose}
              disabled={saving}
              aria-label="Close modal"
            >
              <PiX />
            </button>

            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '8px' }}>
              <span
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '4px 10px',
                  borderRadius: 'var(--radius-sm)',
                  background: 'var(--accent-cyan-soft)',
                  color: 'var(--accent-cyan)',
                  fontSize: '11.5px',
                  fontFamily: 'var(--font-mono)',
                  fontWeight: 600,
                  letterSpacing: '0.04em',
                  textTransform: 'uppercase'
                }}
              >
                <PiCalendarBlank /> {isEditing ? 'Modify Schedule' : 'Department Coordinator'}
              </span>
            </div>

            <h2
              id="schedule-modal-title"
              style={{
                fontFamily: 'var(--font-display)',
                fontSize: '21px',
                fontWeight: 700,
                color: 'var(--text-primary)',
                margin: '0 0 4px 0',
                paddingRight: '32px'
              }}
            >
              {isEditing ? 'Edit Department Review Stage' : 'Schedule New Review Stage'}
            </h2>
            <p
              style={{
                fontSize: '13px',
                color: 'var(--text-secondary)',
                margin: 0,
                lineHeight: 1.45
              }}
            >
              Define dates, time slots, and evaluation panels for upcoming project review stages.
              Schedules are recorded in the MySQL database and announced across the department.
            </p>
          </div>

          {/* Form wrapping scrollable body + fixed footer */}
          <form className="cd-schedule-modal__form" onSubmit={handleSubmit} noValidate>
            <div ref={bodyRef} className="cd-schedule-modal__body">
              {/* Error & Success Alerts */}
              {errorMsg && (
                <div
                  role="alert"
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '10px',
                    padding: '12px 14px',
                    borderRadius: 'var(--radius-sm)',
                    background: 'rgba(239, 68, 68, 0.1)',
                    border: '1px solid rgba(239, 68, 68, 0.3)',
                    color: '#f87171',
                    fontSize: '13px',
                    marginBottom: '16px'
                  }}
                >
                  <PiWarningCircle style={{ fontSize: '18px', flexShrink: 0 }} />
                  <div>{errorMsg}</div>
                </div>
              )}

              {successMsg && (
                <div
                  role="status"
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '10px',
                    padding: '12px 14px',
                    borderRadius: 'var(--radius-sm)',
                    background: 'rgba(34, 197, 94, 0.1)',
                    border: '1px solid rgba(34, 197, 94, 0.3)',
                    color: '#4ade80',
                    fontSize: '13px',
                    marginBottom: '16px'
                  }}
                >
                  <PiCheckCircle style={{ fontSize: '18px', flexShrink: 0 }} />
                  <div>{successMsg}</div>
                </div>
              )}

              {/* Step 1: Phase Selection */}
              <div style={{ marginBottom: '16px' }}>
                <label style={{ ...FIELD_LABEL_STYLE, marginBottom: '8px' }}>
                  1. Select Academic Project Phase *
                </label>
                <div className="cd-schedule-grid-2">
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => {
                      setPhaseNumber(1);
                      setReviewNumber(1);
                    }}
                    style={{
                      padding: '12px 14px',
                      borderRadius: 'var(--radius-sm)',
                      border: phaseNumber === 1 ? '1px solid var(--accent-cyan)' : '1px solid var(--border-hairline)',
                      background: phaseNumber === 1 ? 'rgba(56, 189, 248, 0.08)' : 'var(--bg-surface)',
                      color: phaseNumber === 1 ? 'var(--accent-cyan)' : 'var(--text-secondary)',
                      textAlign: 'left',
                      cursor: saving ? 'not-allowed' : 'pointer',
                      transition: 'all 0.2s ease'
                    }}
                  >
                    <div style={{ fontWeight: 700, fontSize: '14px', color: phaseNumber === 1 ? 'var(--text-primary)' : 'inherit' }}>
                      PHASE 1
                    </div>
                    <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>
                      Synopsis &amp; Initial Report / PPT
                    </div>
                  </button>

                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => {
                      setPhaseNumber(2);
                      setReviewNumber(1);
                    }}
                    style={{
                      padding: '12px 14px',
                      borderRadius: 'var(--radius-sm)',
                      border: phaseNumber === 2 ? '1px solid var(--accent-cyan)' : '1px solid var(--border-hairline)',
                      background: phaseNumber === 2 ? 'rgba(56, 189, 248, 0.08)' : 'var(--bg-surface)',
                      color: phaseNumber === 2 ? 'var(--accent-cyan)' : 'var(--text-secondary)',
                      textAlign: 'left',
                      cursor: saving ? 'not-allowed' : 'pointer',
                      transition: 'all 0.2s ease'
                    }}
                  >
                    <div style={{ fontWeight: 700, fontSize: '14px', color: phaseNumber === 2 ? 'var(--text-primary)' : 'inherit' }}>
                      PHASE 2
                    </div>
                    <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>
                      Implementation &amp; Final Project Defense
                    </div>
                  </button>
                </div>
              </div>

              {/* Step 2: Review Stage Selection */}
              <div style={{ marginBottom: '18px' }}>
                <label style={{ ...FIELD_LABEL_STYLE, marginBottom: '8px' }}>
                  2. Select Review Stage *
                </label>
                <div className="cd-schedule-grid-2">
                  {currentPhaseOptions.map((opt) => {
                    const isSelected = reviewNumber === opt.review_number;
                    return (
                      <button
                        key={opt.review_number}
                        type="button"
                        disabled={saving}
                        onClick={() => setReviewNumber(opt.review_number)}
                        style={{
                          padding: '12px 14px',
                          borderRadius: 'var(--radius-sm)',
                          border: isSelected ? '1px solid var(--accent-cyan)' : '1px solid var(--border-hairline)',
                          background: isSelected ? 'rgba(56, 189, 248, 0.08)' : 'var(--bg-surface)',
                          textAlign: 'left',
                          cursor: saving ? 'not-allowed' : 'pointer',
                          transition: 'all 0.2s ease'
                        }}
                      >
                        <div style={{ fontWeight: 600, fontSize: '13.5px', color: isSelected ? 'var(--accent-cyan)' : 'var(--text-primary)' }}>
                          {opt.title}
                        </div>
                        <div style={{ fontSize: '11.5px', color: 'var(--text-muted)', marginTop: '4px' }}>
                          Required: <span style={{ color: 'var(--text-secondary)' }}>{opt.docs}</span>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Step 3: Date, Start Time & End Time */}
              <div className="cd-schedule-grid-3" style={{ marginBottom: '18px' }}>
                <div>
                  <label htmlFor="review-date-input" style={FIELD_LABEL_STYLE}>
                    Review Date *
                  </label>
                  <input
                    id="review-date-input"
                    type="date"
                    value={reviewDate}
                    onChange={(e) => setReviewDate(e.target.value)}
                    disabled={saving}
                    required
                    style={FIELD_INPUT_STYLE}
                  />
                </div>

                <div>
                  <label htmlFor="review-start-time" style={FIELD_LABEL_STYLE}>
                    Start Time *
                  </label>
                  <input
                    id="review-start-time"
                    type="time"
                    value={startTime}
                    onChange={(e) => setStartTime(e.target.value)}
                    disabled={saving}
                    required
                    style={FIELD_INPUT_STYLE}
                  />
                </div>

                <div>
                  <label htmlFor="review-end-time" style={FIELD_LABEL_STYLE}>
                    End Time *
                  </label>
                  <input
                    id="review-end-time"
                    type="time"
                    value={endTime}
                    onChange={(e) => setEndTime(e.target.value)}
                    disabled={saving}
                    required
                    style={FIELD_INPUT_STYLE}
                  />
                </div>
              </div>

              {/* Step 4: Evaluation Panel Name & Members */}
              <div style={{ marginBottom: '18px' }}>
                <div className="cd-schedule-grid-2" style={{ marginBottom: '10px', gridTemplateColumns: isEditing ? undefined : '1fr' }}>
                  <div>
                    <label htmlFor="review-panel-name" style={FIELD_LABEL_STYLE}>
                      Panel Board Name
                    </label>
                    <input
                      id="review-panel-name"
                      type="text"
                      value={panelName}
                      onChange={(e) => setPanelName(e.target.value)}
                      disabled={saving}
                      placeholder="e.g. Panel 1 — CSE Review Board"
                      style={FIELD_INPUT_STYLE}
                    />
                  </div>

                  {isEditing && (
                    <div>
                      <label htmlFor="review-status-select" style={FIELD_LABEL_STYLE}>
                        Schedule Status
                      </label>
                      <select
                        id="review-status-select"
                        value={status}
                        onChange={(e) => setStatus(e.target.value)}
                        disabled={saving}
                        style={FIELD_INPUT_STYLE}
                      >
                        <option value="Scheduled">Scheduled</option>
                        <option value="Active">Active / In Progress</option>
                        <option value="Completed">Completed</option>
                        <option value="Cancelled">Cancelled</option>
                      </select>
                    </div>
                  )}
                </div>

                <div>
                  <label htmlFor="review-panel-members" style={FIELD_LABEL_STYLE}>
                    Assigned Evaluation Panel Members *
                  </label>
                  <input
                    id="review-panel-members"
                    type="text"
                    value={panelMembers}
                    onChange={(e) => setPanelMembers(e.target.value)}
                    disabled={saving}
                    placeholder="e.g. Dr. Ramesh Kumar, Prof. Priya Sharma, Dr. Anand Patel"
                    required
                    style={FIELD_INPUT_STYLE}
                  />
                </div>

                {/* Quick-add chips from Department Faculty Guides */}
                {candidates.length > 0 && (
                  <div style={{ marginTop: '8px' }}>
                    <div style={{ fontSize: '11px', color: 'var(--text-muted)', marginBottom: '4px' }}>
                      Quick add department faculty guides:
                    </div>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                      {candidates.slice(0, 8).map((cand) => (
                        <button
                          key={cand.id}
                          type="button"
                          disabled={saving}
                          onClick={() => handleAddCandidate(cand.name)}
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '4px',
                            padding: '3px 8px',
                            borderRadius: '12px',
                            background: 'rgba(255, 255, 255, 0.05)',
                            border: '1px solid var(--border-hairline)',
                            color: 'var(--text-secondary)',
                            fontSize: '11.5px',
                            cursor: saving ? 'not-allowed' : 'pointer',
                            transition: 'all 0.15s ease'
                          }}
                          onMouseEnter={(e) => {
                            if (!saving) {
                              e.currentTarget.style.borderColor = 'var(--accent-cyan)';
                              e.currentTarget.style.color = 'var(--accent-cyan)';
                            }
                          }}
                          onMouseLeave={(e) => {
                            e.currentTarget.style.borderColor = 'var(--border-hairline)';
                            e.currentTarget.style.color = 'var(--text-secondary)';
                          }}
                        >
                          <PiPlusCircle style={{ fontSize: '13px' }} />
                          {cand.name}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* Step 5: Optional Instructions */}
              <div style={{ marginBottom: '4px' }}>
                <label htmlFor="review-instructions" style={FIELD_LABEL_STYLE}>
                  Optional Instructions &amp; Guidelines for Teams
                </label>
                <textarea
                  id="review-instructions"
                  value={instructions}
                  onChange={(e) => setInstructions(e.target.value)}
                  disabled={saving}
                  placeholder="e.g. Each team has 15 minutes for presentation and 5 minutes for Q&A. Both project report hard copy and presentation slides must be submitted before review starts."
                  rows={3}
                  style={{
                    ...FIELD_INPUT_STYLE,
                    fontSize: '13px',
                    lineHeight: '1.4',
                    resize: 'vertical'
                  }}
                />
              </div>
            </div>

            {/* Fixed Modal Footer (Always Visible) */}
            <div className="cd-schedule-modal__footer">
              <button
                type="button"
                className="gd-btn gd-btn-outline"
                onClick={onClose}
                disabled={saving}
                style={{ padding: '8px 18px', fontSize: '13px' }}
              >
                Cancel
              </button>
              <button
                type="submit"
                className="gd-btn gd-btn-primary"
                disabled={saving}
                style={{
                  padding: '8px 22px',
                  fontSize: '13px',
                  opacity: saving ? 0.7 : 1,
                  cursor: saving ? 'not-allowed' : 'pointer'
                }}
              >
                {saving
                  ? isEditing
                    ? 'Updating Schedule...'
                    : 'Scheduling...'
                  : isEditing
                  ? 'Update Schedule'
                  : 'Schedule Review'}
              </button>
            </div>
          </form>
        </motion.div>
      </div>
    </AnimatePresence>,
    document.body
  );
}
