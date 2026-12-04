import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  PiCalendarBlank,
  PiPlusBold,
  PiClock,
  PiUsersThree,
  PiEyeBold,
  PiPencilSimple,
  PiTrashSimple,
  PiFileText,
  PiChalkboardTeacher,
  PiCheckCircle,
  PiWarningCircle
} from 'react-icons/pi';
import ScheduleReviewModal from './ScheduleReviewModal';
import ReviewDetailsModal from './ReviewDetailsModal';
import { deleteCoordinatorReview } from '../../services/api';

export default function ReviewScheduleCard({
  reviews = [],
  onScheduleReview,
  onRefresh
}) {
  const list = Array.isArray(reviews) ? reviews : [];

  // Modal States
  const [scheduleModalOpen, setScheduleModalOpen] = useState(false);
  const [scheduleToEdit, setScheduleToEdit] = useState(null);
  const [detailsModalOpen, setDetailsModalOpen] = useState(false);
  const [selectedSchedule, setSelectedSchedule] = useState(null);

  // Deletion States
  const [deleteConfirmId, setDeleteConfirmId] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [actionError, setActionError] = useState('');
  const [actionSuccess, setActionSuccess] = useState('');

  const handleOpenNewSchedule = () => {
    setScheduleToEdit(null);
    setScheduleModalOpen(true);
    if (onScheduleReview) {
      // Optional external hook
    }
  };

  const handleOpenEditSchedule = (sch) => {
    setScheduleToEdit(sch);
    setScheduleModalOpen(true);
  };

  const handleOpenDetails = (sch) => {
    setSelectedSchedule(sch);
    setDetailsModalOpen(true);
  };

  const handleDelete = async (sch) => {
    setActionError('');
    setActionSuccess('');
    setDeleting(true);
    try {
      const res = await deleteCoordinatorReview(sch.id);
      if (res && res.success) {
        setActionSuccess(res.message || 'Review schedule deleted successfully.');
        setDeleteConfirmId(null);
        if (onRefresh) onRefresh();
        setTimeout(() => setActionSuccess(''), 3000);
      } else {
        setActionError(res?.message || 'Failed to delete review schedule.');
      }
    } catch (err) {
      console.error('Delete schedule error:', err);
      setActionError(err?.message || 'Error occurred while deleting schedule.');
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="cd-card" id="schedule">
      <div className="cd-card__head">
        <h2 className="cd-card__title">
          <PiCalendarBlank className="cd-card__title-icon" /> Department Review Schedule
        </h2>
        <button
          className="gd-btn gd-btn-primary"
          style={{ padding: '6px 14px', fontSize: '12.5px' }}
          onClick={handleOpenNewSchedule}
        >
          <PiPlusBold /> Schedule New Review Stage
        </button>
      </div>

      {actionSuccess && (
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            padding: '10px 14px',
            borderRadius: 'var(--radius-sm)',
            background: 'rgba(34, 197, 94, 0.1)',
            border: '1px solid rgba(34, 197, 94, 0.3)',
            color: '#4ade80',
            fontSize: '12.5px',
            marginBottom: '12px'
          }}
        >
          <PiCheckCircle style={{ fontSize: '16px' }} />
          <span>{actionSuccess}</span>
        </div>
      )}

      {actionError && (
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            padding: '10px 14px',
            borderRadius: 'var(--radius-sm)',
            background: 'rgba(239, 68, 68, 0.1)',
            border: '1px solid rgba(239, 68, 68, 0.3)',
            color: '#f87171',
            fontSize: '12.5px',
            marginBottom: '12px'
          }}
        >
          <PiWarningCircle style={{ fontSize: '16px' }} />
          <span>{actionError}</span>
        </div>
      )}

      {list.length === 0 ? (
        <div className="gd-empty-state">
          <div className="gd-empty-state__icon"><PiCalendarBlank /></div>
          <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '17px', fontWeight: 600, margin: 0 }}>
            No reviews scheduled yet.
          </h3>
          <p style={{ fontSize: '13.5px', color: 'var(--text-secondary)', margin: '4px 0 16px 0' }}>
            Schedule upcoming department review stages and assign evaluation panels.
          </p>
          <button
            className="gd-btn gd-btn-primary"
            style={{ padding: '7px 16px', fontSize: '13px' }}
            onClick={handleOpenNewSchedule}
          >
            <PiPlusBold /> Schedule Review Stage
          </button>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          {list.map((sch) => {
            const isConfirmingDelete = deleteConfirmId === sch.id;
            const phaseLabel = `PHASE ${sch.phase_number || (sch.stage && sch.stage.includes('Phase 2') ? 2 : 1)}`;

            return (
              <div
                key={sch.id}
                className="gd-doc-row"
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  padding: '14px 16px',
                  borderRadius: 'var(--radius-sm)',
                  background: 'var(--bg-surface)',
                  border: '1px solid var(--border-hairline)',
                  gap: '16px',
                  flexWrap: 'wrap'
                }}
              >
                <div style={{ flex: '1 1 320px', minWidth: 260 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px' }}>
                    <span
                      style={{
                        padding: '2px 8px',
                        borderRadius: '4px',
                        background: 'var(--accent-cyan-soft)',
                        color: 'var(--accent-cyan)',
                        fontSize: '11px',
                        fontFamily: 'var(--font-mono)',
                        fontWeight: 700
                      }}
                    >
                      {phaseLabel}
                    </span>
                    <span className="sd-status-badge sd-status-badge--reviewed" style={{ fontSize: '11px' }}>
                      {sch.status || 'Scheduled'}
                    </span>
                  </div>

                  <div style={{ fontWeight: 700, fontSize: '15px', color: 'var(--text-primary)' }}>
                    {sch.stage_name || sch.stage}
                  </div>

                  {sch.document_requirement && (
                    <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px', display: 'flex', alignItems: 'center', gap: '4px' }}>
                      <PiFileText style={{ color: 'var(--accent-cyan)' }} />
                      <span>Required: {sch.document_requirement}</span>
                    </div>
                  )}

                  <div
                    style={{
                      fontSize: '12.5px',
                      color: 'var(--text-secondary)',
                      marginTop: '6px',
                      display: 'flex',
                      alignItems: 'center',
                      flexWrap: 'wrap',
                      gap: '14px'
                    }}
                  >
                    <span>
                      <PiCalendarBlank style={{ display: 'inline', marginRight: 4, color: 'var(--accent-cyan)' }} />
                      {sch.formatted_date || sch.date}
                    </span>
                    <span>
                      <PiClock style={{ display: 'inline', marginRight: 4, color: 'var(--accent-cyan)' }} />
                      {sch.time || `${sch.start_time} - ${sch.end_time}`}
                    </span>
                    <span>
                      <PiUsersThree style={{ display: 'inline', marginRight: 4, color: 'var(--accent-cyan)' }} />
                      {sch.teamsCount ?? 0} Teams
                    </span>
                    {sch.panel && (
                      <span>
                        <PiChalkboardTeacher style={{ display: 'inline', marginRight: 4, color: 'var(--accent-cyan)' }} />
                        {sch.panel_name || sch.panel}
                      </span>
                    )}
                  </div>
                </div>

                {/* Actions & Delete Confirmation */}
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  {isConfirmingDelete ? (
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <span style={{ fontSize: '12px', color: '#f87171' }}>Confirm delete?</span>
                      <button
                        className="gd-btn"
                        style={{
                          padding: '4px 10px',
                          fontSize: '11.5px',
                          background: '#ef4444',
                          color: '#fff',
                          border: 'none',
                          borderRadius: 'var(--radius-sm)'
                        }}
                        disabled={deleting}
                        onClick={() => handleDelete(sch)}
                      >
                        {deleting ? 'Deleting...' : 'Yes, Delete'}
                      </button>
                      <button
                        className="gd-btn gd-btn-outline"
                        style={{ padding: '4px 8px', fontSize: '11.5px' }}
                        disabled={deleting}
                        onClick={() => setDeleteConfirmId(null)}
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <>
                      <button
                        className="gd-btn gd-btn-outline"
                        style={{ padding: '5px 10px', fontSize: '12px' }}
                        onClick={() => handleOpenDetails(sch)}
                      >
                        <PiEyeBold /> Details
                      </button>
                      <button
                        className="gd-btn gd-btn-outline"
                        style={{ padding: '5px 10px', fontSize: '12px' }}
                        onClick={() => handleOpenEditSchedule(sch)}
                      >
                        <PiPencilSimple /> Edit
                      </button>
                      <button
                        className="gd-btn gd-btn-outline"
                        style={{
                          padding: '5px 8px',
                          fontSize: '12px',
                          color: '#f87171',
                          borderColor: 'rgba(239, 68, 68, 0.25)'
                        }}
                        onClick={() => setDeleteConfirmId(sch.id)}
                        title="Delete Review Schedule"
                      >
                        <PiTrashSimple />
                      </button>
                    </>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Schedule Create / Edit Modal */}
      <ScheduleReviewModal
        isOpen={scheduleModalOpen}
        onClose={() => setScheduleModalOpen(false)}
        initialData={scheduleToEdit}
        onSaveSuccess={() => {
          if (onRefresh) onRefresh();
        }}
      />

      {/* Schedule Full Details Modal */}
      <ReviewDetailsModal
        isOpen={detailsModalOpen}
        onClose={() => setDetailsModalOpen(false)}
        schedule={selectedSchedule}
        onEdit={(sch) => handleOpenEditSchedule(sch)}
      />
    </div>
  );
}
