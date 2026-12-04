import { useEffect } from 'react';
import { createPortal } from 'react-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  PiX,
  PiCalendarBlank,
  PiClock,
  PiUsersThree,
  PiFileText,
  PiInfo,
  PiPencilSimple,
  PiChalkboardTeacher,
  PiCheckCircle
} from 'react-icons/pi';

export default function ReviewDetailsModal({
  isOpen,
  onClose,
  schedule,
  onEdit
}) {
  useEffect(() => {
    if (!isOpen || typeof document === 'undefined') return;
    const prevBodyOverflow = document.body.style.overflow;
    const prevHtmlOverflow = document.documentElement.style.overflow;
    document.body.style.overflow = 'hidden';
    document.documentElement.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = prevBodyOverflow;
      document.documentElement.style.overflow = prevHtmlOverflow;
    };
  }, [isOpen]);

  if (!isOpen || !schedule || typeof document === 'undefined') return null;

  return createPortal(
    <AnimatePresence>
      <div className="cd-schedule-backdrop" onClick={onClose}>
        <motion.div
          className="sd-modal"
          style={{ maxWidth: 600, zIndex: 9995, maxHeight: '90vh', overflowY: 'auto' }}
          initial={{ opacity: 0, scale: 0.94, y: 16 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.94, y: 16 }}
          onClick={(e) => e.stopPropagation()}
        >
          <button className="sd-modal__close" onClick={onClose}>
            <PiX />
          </button>

          {/* Header */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '8px' }}>
            <span
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '5px',
                padding: '4px 10px',
                borderRadius: 'var(--radius-sm)',
                background: 'var(--accent-cyan-soft)',
                color: 'var(--accent-cyan)',
                fontSize: '11px',
                fontFamily: 'var(--font-mono)',
                fontWeight: 600,
                letterSpacing: '0.04em',
                textTransform: 'uppercase'
              }}
            >
              PHASE {schedule.phase_number || 1} • REVIEW {schedule.review_number || 1}
            </span>
            <span className="sd-status-badge sd-status-badge--reviewed">
              {schedule.status || 'Scheduled'}
            </span>
          </div>

          <h2
            style={{
              fontFamily: 'var(--font-display)',
              fontSize: '20px',
              fontWeight: 700,
              color: 'var(--text-primary)',
              margin: '0 0 6px 0'
            }}
          >
            {schedule.stage_name || schedule.stage}
          </h2>

          {schedule.document_requirement && (
            <div
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                fontSize: '12.5px',
                color: 'var(--accent-cyan)',
                marginBottom: '18px'
              }}
            >
              <PiFileText /> Required Documents: <strong>{schedule.document_requirement}</strong>
            </div>
          )}

          {/* Timing & Teams Box */}
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: '1fr 1fr',
              gap: '12px',
              marginBottom: '16px'
            }}
          >
            <div
              style={{
                padding: '12px 14px',
                borderRadius: 'var(--radius-sm)',
                background: 'var(--bg-surface)',
                border: '1px solid var(--border-hairline)'
              }}
            >
              <div style={{ fontSize: '11px', fontFamily: 'var(--font-mono)', textTransform: 'uppercase', color: 'var(--text-muted)' }}>
                Review Date &amp; Time
              </div>
              <div style={{ fontWeight: 600, fontSize: '14px', color: 'var(--text-primary)', marginTop: '4px' }}>
                <PiCalendarBlank style={{ display: 'inline', marginRight: 4, color: 'var(--accent-cyan)' }} />
                {schedule.formatted_date || schedule.date}
              </div>
              <div style={{ fontSize: '12.5px', color: 'var(--text-secondary)', marginTop: '3px' }}>
                <PiClock style={{ display: 'inline', marginRight: 4 }} />
                {schedule.start_time} — {schedule.end_time}
              </div>
            </div>

            <div
              style={{
                padding: '12px 14px',
                borderRadius: 'var(--radius-sm)',
                background: 'var(--bg-surface)',
                border: '1px solid var(--border-hairline)'
              }}
            >
              <div style={{ fontSize: '11px', fontFamily: 'var(--font-mono)', textTransform: 'uppercase', color: 'var(--text-muted)' }}>
                Assigned Scope
              </div>
              <div style={{ fontWeight: 600, fontSize: '14px', color: 'var(--text-primary)', marginTop: '4px' }}>
                <PiUsersThree style={{ display: 'inline', marginRight: 4, color: 'var(--accent-cyan)' }} />
                {schedule.teamsCount || 0} Project Teams
              </div>
              <div style={{ fontSize: '12.5px', color: 'var(--text-muted)', marginTop: '3px' }}>
                Batch Academic Year: {schedule.academic_year || '2026–27'}
              </div>
            </div>
          </div>

          {/* Panel Information */}
          <div
            style={{
              padding: '14px 16px',
              borderRadius: 'var(--radius-sm)',
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-hairline)',
              marginBottom: '16px'
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px' }}>
              <PiChalkboardTeacher style={{ fontSize: '18px', color: 'var(--accent-cyan)' }} />
              <div style={{ fontWeight: 600, fontSize: '14px', color: 'var(--text-primary)' }}>
                {schedule.panel_name || 'Evaluation Board'}
              </div>
            </div>
            <div style={{ fontSize: '13px', color: 'var(--text-secondary)', lineHeight: 1.5, paddingLeft: '26px' }}>
              <strong>Panel Members:</strong> {schedule.panel_members || 'Not assigned'}
            </div>
          </div>

          {/* Instructions */}
          <div
            style={{
              padding: '14px 16px',
              borderRadius: 'var(--radius-sm)',
              background: 'rgba(255, 255, 255, 0.02)',
              border: '1px solid var(--border-hairline)',
              marginBottom: '22px'
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '11.5px', fontFamily: 'var(--font-mono)', textTransform: 'uppercase', color: 'var(--text-muted)', marginBottom: '4px' }}>
              <PiInfo style={{ color: 'var(--accent-cyan)' }} /> Coordinator Instructions
            </div>
            <div style={{ fontSize: '13px', color: schedule.instructions ? 'var(--text-primary)' : 'var(--text-muted)', lineHeight: 1.5 }}>
              {schedule.instructions || 'No specific instructions provided for this stage.'}
            </div>
          </div>

          {/* Actions */}
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
            <button
              type="button"
              className="gd-btn gd-btn-outline"
              onClick={onClose}
              style={{ padding: '7px 16px', fontSize: '13px' }}
            >
              Close
            </button>
            <button
              type="button"
              className="gd-btn gd-btn-primary"
              onClick={() => {
                onClose();
                if (onEdit) onEdit(schedule);
              }}
              style={{ padding: '7px 18px', fontSize: '13px' }}
            >
              <PiPencilSimple /> Edit Schedule
            </button>
          </div>
        </motion.div>
      </div>
    </AnimatePresence>,
    document.body
  );
}
