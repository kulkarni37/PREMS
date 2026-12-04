import { useState, useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  PiX,
  PiCalendar,
  PiWarningCircle,
  PiCheckCircle,
} from 'react-icons/pi';
import {
  createCoordinatorCalendarEvent,
  updateCoordinatorCalendarEvent,
} from '../../services/api';

const EVENT_TYPE_OPTIONS = [
  { value: 'Project Registration', phase: 'Phase 1', stage: 'Registration' },
  { value: 'Team Formation', phase: 'Phase 1', stage: 'Team Formation' },
  { value: 'Domain Selection', phase: 'Phase 1', stage: 'Domain Selection' },
  { value: 'Guide Allocation', phase: 'Phase 1', stage: 'Guide Allocation' },
  { value: 'Document Submission', phase: 'General', stage: 'Document Submission' },
  { value: 'Phase 1 – Review 1', phase: 'Phase 1', stage: 'Phase 1 – Review 1 (Synopsis)' },
  { value: 'Phase 1 – Review 2', phase: 'Phase 1', stage: 'Phase 1 – Review 2 (Project Report + PPT)' },
  { value: 'Phase 2 – Review 1', phase: 'Phase 2', stage: 'Phase 2 – Review 1 (Project PPT)' },
  { value: 'Phase 2 – Review 2', phase: 'Phase 2', stage: 'Phase 2 – Review 2 (Final Report + PPT)' },
  { value: 'Final Project Evaluation', phase: 'Phase 2', stage: 'Final Project Evaluation' },
  { value: 'General Milestone', phase: 'General', stage: 'Department Milestone' },
];

const FIELD_INPUT_STYLE = {
  width: '100%',
  padding: '9px 12px',
  borderRadius: 'var(--radius-sm)',
  background: 'var(--bg-surface)',
  border: '1px solid var(--border-hairline)',
  color: 'var(--text-primary)',
  fontSize: '13.5px',
  outline: 'none',
  boxSizing: 'border-box',
};

const FIELD_LABEL_STYLE = {
  display: 'block',
  fontSize: '12px',
  fontFamily: 'var(--font-mono)',
  textTransform: 'uppercase',
  color: 'var(--text-secondary)',
  marginBottom: '6px',
  letterSpacing: '0.04em',
};

export default function CalendarEventModal({
  isOpen,
  onClose,
  onSaveSuccess,
  initialData = null,
}) {
  const isEditing = Boolean(initialData && initialData.event_id);
  const bodyRef = useRef(null);

  const [eventType, setEventType] = useState('Project Registration');
  const [title, setTitle] = useState('');
  const [eventDate, setEventDate] = useState('');
  const [startTime, setStartTime] = useState('');
  const [endTime, setEndTime] = useState('');
  const [phaseLabel, setPhaseLabel] = useState('Phase 1');
  const [reviewStage, setReviewStage] = useState('Registration');
  const [instructions, setInstructions] = useState('');
  const [status, setStatus] = useState('Scheduled');

  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  useEffect(() => {
    if (!isOpen) {
      setErrorMsg('');
      setSuccessMsg('');
      setSaving(false);
      return;
    }

    if (initialData) {
      setEventType(initialData.event_type || initialData.type || 'Project Registration');
      setTitle(initialData.title || '');
      setEventDate(initialData.event_date || '');
      setStartTime(initialData.start_time || '');
      setEndTime(initialData.end_time || '');
      setPhaseLabel(initialData.phase_label || initialData.phase || '');
      setReviewStage(initialData.review_stage || '');
      setInstructions(initialData.instructions || '');
      setStatus(initialData.raw_status || 'Scheduled');
    } else {
      setEventType('Project Registration');
      setTitle('');
      setEventDate('');
      setStartTime('');
      setEndTime('');
      setPhaseLabel('Phase 1');
      setReviewStage('Registration');
      setInstructions('');
      setStatus('Scheduled');
    }
    setErrorMsg('');
    setSuccessMsg('');
    setSaving(false);

    if (bodyRef.current) {
      bodyRef.current.scrollTop = 0;
    }
  }, [isOpen, initialData]);

  useEffect(() => {
    if (!isOpen || typeof document === 'undefined') return;
    const prevBodyOverflow = document.body.style.overflow;
    const prevHtmlOverflow = document.documentElement.style.overflow;
    document.body.style.overflow = 'hidden';
    document.documentElement.style.overflow = 'hidden';

    const handleKeyDown = (e) => {
      if (e.key === 'Escape' && !saving) onClose();
    };
    window.addEventListener('keydown', handleKeyDown);

    return () => {
      document.body.style.overflow = prevBodyOverflow;
      document.documentElement.style.overflow = prevHtmlOverflow;
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [isOpen, saving, onClose]);

  useEffect(() => {
    if ((errorMsg || successMsg) && bodyRef.current) {
      bodyRef.current.scrollTo({ top: 0, behavior: 'smooth' });
    }
  }, [errorMsg, successMsg]);

  const handleCategoryChange = (newType) => {
    setEventType(newType);
    const meta = EVENT_TYPE_OPTIONS.find((o) => o.value === newType);
    if (meta) {
      setPhaseLabel(meta.phase);
      setReviewStage(meta.stage);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (saving) return;

    setErrorMsg('');
    setSuccessMsg('');

    if (!title.trim()) {
      setErrorMsg('Please enter an event title.');
      return;
    }
    if (!eventDate) {
      setErrorMsg('Please select a valid event date.');
      return;
    }
    if (startTime && endTime && startTime >= endTime) {
      setErrorMsg('Start time must be earlier than end time.');
      return;
    }

    const payload = {
      title: title.trim(),
      event_type: eventType,
      event_date: eventDate,
      start_time: startTime.trim(),
      end_time: endTime.trim(),
      phase_label: phaseLabel.trim(),
      review_stage: reviewStage.trim(),
      instructions: instructions.trim(),
      status,
    };

    setSaving(true);
    try {
      const res = isEditing
        ? await updateCoordinatorCalendarEvent(initialData.event_id, payload)
        : await createCoordinatorCalendarEvent(payload);

      if (res && res.success) {
        setSuccessMsg(res.message || 'Academic event saved successfully.');
        if (onSaveSuccess) onSaveSuccess();
        setTimeout(() => {
          setSaving(false);
          onClose();
        }, 700);
      } else {
        setErrorMsg(res?.message || 'Failed to save academic event.');
        setSaving(false);
      }
    } catch (err) {
      setErrorMsg(err?.message || 'An error occurred while saving the academic event.');
      setSaving(false);
    }
  };

  if (!isOpen || typeof document === 'undefined') return null;

  return createPortal(
    <AnimatePresence>
      <div className="cd-schedule-backdrop" onClick={() => !saving && onClose()}>
        <motion.div
          className="sd-modal cd-schedule-modal"
          role="dialog"
          aria-modal="true"
          aria-labelledby="calendar-modal-title"
          initial={{ opacity: 0, scale: 0.94, y: 16 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.94, y: 16 }}
          onClick={(e) => e.stopPropagation()}
        >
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
                  textTransform: 'uppercase',
                }}
              >
                <PiCalendar /> Academic Timeline
              </span>
            </div>

            <h2
              id="calendar-modal-title"
              style={{
                fontFamily: 'var(--font-display)',
                fontSize: '21px',
                fontWeight: 700,
                color: 'var(--text-primary)',
                margin: '0 0 4px 0',
                paddingRight: '32px',
              }}
            >
              {isEditing ? 'Edit Academic Calendar Event' : 'Add Academic Calendar Event'}
            </h2>
            <p style={{ fontSize: '13px', color: 'var(--text-secondary)', margin: 0, lineHeight: 1.45 }}>
              Add department deadlines for registration, team formation, domain selection, guide allocation, document submission, or final evaluation.
            </p>
          </div>

          <form className="cd-schedule-modal__form" onSubmit={handleSubmit} noValidate>
            <div ref={bodyRef} className="cd-schedule-modal__body">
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
                    marginBottom: '16px',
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
                    marginBottom: '16px',
                  }}
                >
                  <PiCheckCircle style={{ fontSize: '18px', flexShrink: 0 }} />
                  <div>{successMsg}</div>
                </div>
              )}

              {/* Event Category & Status */}
              <div className="cd-schedule-grid-2" style={{ marginBottom: '16px', gridTemplateColumns: isEditing ? undefined : '1fr' }}>
                <div>
                  <label htmlFor="cal-event-type" style={FIELD_LABEL_STYLE}>
                    Event / Deadline Category *
                  </label>
                  <select
                    id="cal-event-type"
                    value={eventType}
                    onChange={(e) => handleCategoryChange(e.target.value)}
                    disabled={saving}
                    style={FIELD_INPUT_STYLE}
                  >
                    {EVENT_TYPE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value} style={{ background: '#121824', color: '#fff' }}>
                        {opt.value}
                      </option>
                    ))}
                  </select>
                </div>

                {isEditing && (
                  <div>
                    <label htmlFor="cal-event-status" style={FIELD_LABEL_STYLE}>
                      Event Status
                    </label>
                    <select
                      id="cal-event-status"
                      value={status}
                      onChange={(e) => setStatus(e.target.value)}
                      disabled={saving}
                      style={FIELD_INPUT_STYLE}
                    >
                      <option value="Scheduled" style={{ background: '#121824', color: '#fff' }}>Scheduled</option>
                      <option value="Completed" style={{ background: '#121824', color: '#fff' }}>Completed</option>
                      <option value="Cancelled" style={{ background: '#121824', color: '#fff' }}>Cancelled</option>
                    </select>
                  </div>
                )}
              </div>

              {/* Event Title */}
              <div style={{ marginBottom: '16px' }}>
                <label htmlFor="cal-event-title" style={FIELD_LABEL_STYLE}>
                  Event / Deadline Title *
                </label>
                <input
                  id="cal-event-title"
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  disabled={saving}
                  placeholder={`e.g. ${eventType} Deadline`}
                  style={FIELD_INPUT_STYLE}
                />
              </div>

              {/* Date, Start Time, End Time */}
              <div className="cd-schedule-grid-3" style={{ marginBottom: '16px' }}>
                <div>
                  <label htmlFor="cal-event-date" style={FIELD_LABEL_STYLE}>
                    Event Date *
                  </label>
                  <input
                    id="cal-event-date"
                    type="date"
                    value={eventDate}
                    onChange={(e) => setEventDate(e.target.value)}
                    disabled={saving}
                    style={FIELD_INPUT_STYLE}
                  />
                </div>

                <div>
                  <label htmlFor="cal-start-time" style={FIELD_LABEL_STYLE}>
                    Start Time (Optional)
                  </label>
                  <input
                    id="cal-start-time"
                    type="time"
                    value={startTime}
                    onChange={(e) => setStartTime(e.target.value)}
                    disabled={saving}
                    style={FIELD_INPUT_STYLE}
                  />
                </div>

                <div>
                  <label htmlFor="cal-end-time" style={FIELD_LABEL_STYLE}>
                    End Time (Optional)
                  </label>
                  <input
                    id="cal-end-time"
                    type="time"
                    value={endTime}
                    onChange={(e) => setEndTime(e.target.value)}
                    disabled={saving}
                    style={FIELD_INPUT_STYLE}
                  />
                </div>
              </div>

              {/* Phase & Review Stage */}
              <div className="cd-schedule-grid-2" style={{ marginBottom: '16px' }}>
                <div>
                  <label htmlFor="cal-phase-label" style={FIELD_LABEL_STYLE}>
                    Phase (Optional)
                  </label>
                  <select
                    id="cal-phase-label"
                    value={phaseLabel}
                    onChange={(e) => setPhaseLabel(e.target.value)}
                    disabled={saving}
                    style={FIELD_INPUT_STYLE}
                  >
                    <option value="General" style={{ background: '#121824', color: '#fff' }}>General / Department-Wide</option>
                    <option value="Phase 1" style={{ background: '#121824', color: '#fff' }}>Phase 1</option>
                    <option value="Phase 2" style={{ background: '#121824', color: '#fff' }}>Phase 2</option>
                  </select>
                </div>

                <div>
                  <label htmlFor="cal-review-stage" style={FIELD_LABEL_STYLE}>
                    Related Stage / Milestone
                  </label>
                  <input
                    id="cal-review-stage"
                    type="text"
                    value={reviewStage}
                    onChange={(e) => setReviewStage(e.target.value)}
                    disabled={saving}
                    placeholder="e.g. Phase 1 – Review 1 or Synopsis Submission"
                    style={FIELD_INPUT_STYLE}
                  />
                </div>
              </div>

              {/* Relevant Instructions */}
              <div style={{ marginBottom: '4px' }}>
                <label htmlFor="cal-instructions" style={FIELD_LABEL_STYLE}>
                  Relevant Instructions / Guidelines (Optional)
                </label>
                <textarea
                  id="cal-instructions"
                  value={instructions}
                  onChange={(e) => setInstructions(e.target.value)}
                  disabled={saving}
                  rows={3}
                  placeholder="e.g. All team leaders must submit their domain preferences before 5:00 PM."
                  style={{
                    ...FIELD_INPUT_STYLE,
                    fontSize: '13px',
                    lineHeight: '1.4',
                    resize: 'vertical',
                  }}
                />
              </div>
            </div>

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
                  cursor: saving ? 'not-allowed' : 'pointer',
                }}
              >
                {saving
                  ? isEditing
                    ? 'Updating...'
                    : 'Saving...'
                  : isEditing
                  ? 'Update Event'
                  : 'Save Event'}
              </button>
            </div>
          </form>
        </motion.div>
      </div>
    </AnimatePresence>,
    document.body
  );
}
