import { useState } from 'react';
import AcademicCalendarTimeline from '../common/AcademicCalendarTimeline';
import CalendarEventModal from './CalendarEventModal';
import ScheduleReviewModal from './ScheduleReviewModal';
import {
  deleteCoordinatorCalendarEvent,
  deleteCoordinatorReview,
} from '../../services/api';

export default function ReviewCalendarCard({ events = [], onRefresh }) {
  const [eventModalOpen, setEventModalOpen] = useState(false);
  const [eventToEdit, setEventToEdit] = useState(null);

  // When editing an event that originates from ReviewSchedule, reuse ScheduleReviewModal directly
  const [reviewModalOpen, setReviewModalOpen] = useState(false);
  const [scheduleToEdit, setScheduleToEdit] = useState(null);

  const [confirmDeleteId, setConfirmDeleteId] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [feedback, setFeedback] = useState(null);

  const handleAddEvent = () => {
    setEventToEdit(null);
    setEventModalOpen(true);
  };

  const handleEditEvent = (evt) => {
    setFeedback(null);
    if (evt.source === 'review_schedule' && evt.schedule_data) {
      setScheduleToEdit(evt.schedule_data);
      setReviewModalOpen(true);
    } else {
      setEventToEdit(evt);
      setEventModalOpen(true);
    }
  };

  const handleDeleteEvent = async (evt) => {
    setDeleting(true);
    setFeedback(null);
    try {
      const res =
        evt.source === 'review_schedule'
          ? await deleteCoordinatorReview(evt.schedule_id)
          : await deleteCoordinatorCalendarEvent(evt.event_id);

      if (res && res.success) {
        setFeedback({ type: 'success', text: res.message || 'Calendar event deleted.' });
        setConfirmDeleteId(null);
        if (onRefresh) onRefresh();
        setTimeout(() => setFeedback(null), 3000);
      } else {
        setFeedback({ type: 'error', text: res?.message || 'Failed to delete calendar event.' });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: err?.message || 'Error deleting calendar event.' });
    } finally {
      setDeleting(false);
    }
  };

  return (
    <>
      <AcademicCalendarTimeline
        events={events}
        canManage={true}
        onAddEvent={handleAddEvent}
        onEditEvent={handleEditEvent}
        onDeleteEvent={handleDeleteEvent}
        confirmDeleteId={confirmDeleteId}
        setConfirmDeleteId={setConfirmDeleteId}
        deleting={deleting}
        feedback={feedback}
        cardClassName="cd-card"
        headClassName="cd-card__head"
        titleClassName="cd-card__title"
        iconClassName="cd-card__title-icon"
      />

      {/* Custom Academic Calendar Event Modal (Add / Edit) */}
      <CalendarEventModal
        isOpen={eventModalOpen}
        onClose={() => setEventModalOpen(false)}
        initialData={eventToEdit}
        onSaveSuccess={() => {
          if (onRefresh) onRefresh();
        }}
      />

      {/* Connected Review Schedule Modal when editing a review event from Calendar */}
      <ScheduleReviewModal
        isOpen={reviewModalOpen}
        onClose={() => setReviewModalOpen(false)}
        initialData={scheduleToEdit}
        onSaveSuccess={() => {
          if (onRefresh) onRefresh();
        }}
      />
    </>
  );
}
