import { useState, useEffect } from 'react';
import {
  PiCalendar,
  PiClock,
  PiPlusBold,
  PiPencilSimple,
  PiTrashSimple,
  PiCheckCircle,
  PiWarningCircle,
} from 'react-icons/pi';
import { fetchSharedCalendarEvents } from '../../services/api';

function getEventStatusClass(status) {
  const norm = String(status || '').toLowerCase();
  if (norm === 'approaching') return 'sd-urgency-pill--approaching';
  if (norm === 'completed') return 'sd-doc-status-pill--approved';
  if (norm === 'past due') return 'sd-urgency-pill--overdue';
  return 'sd-urgency-pill--normal'; // Upcoming
}

export default function AcademicCalendarTimeline({
  events = null,
  canManage = false,
  onAddEvent,
  onEditEvent,
  onDeleteEvent,
  confirmDeleteId = null,
  setConfirmDeleteId,
  deleting = false,
  feedback = null,
  cardClassName = 'sd-card',
  headClassName = 'sd-card__head',
  titleClassName = 'sd-card__title',
  iconClassName = 'sd-card__title-icon',
  sectionId = 'academic-calendar',
}) {
  const [fetchedEvents, setFetchedEvents] = useState([]);
  const [loading, setLoading] = useState(events === null);
  const [phaseFilter, setPhaseFilter] = useState('All');

  useEffect(() => {
    let active = true;
    if (events !== null) {
      setLoading(false);
      return;
    }
    const load = async () => {
      setLoading(true);
      const res = await fetchSharedCalendarEvents();
      if (active && res && res.success) {
        setFetchedEvents(res.calendarEvents || res.events || []);
      }
      if (active) setLoading(false);
    };
    load();
    return () => {
      active = false;
    };
  }, [events]);

  const rawList = Array.isArray(events) ? events : fetchedEvents;

  const filteredList = rawList.filter((evt) => {
    if (phaseFilter === 'All') return true;
    const phaseVal = String(evt.phase_label || evt.phase || 'General').toLowerCase();
    return phaseVal === phaseFilter.toLowerCase();
  });

  const PHASE_FILTERS = ['All', 'Phase 1', 'Phase 2', 'General'];

  return (
    <div className={cardClassName} id={sectionId}>
      <div className={headClassName}>
        <div>
          <h2 className={titleClassName}>
            <PiCalendar className={iconClassName} /> Academic Calendar &amp; Timeline
          </h2>
          <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>
            Centralized department schedule, submission deadlines, review dates &amp; announcements
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
          <div className="gd-filter-pills" style={{ gap: '4px' }}>
            {PHASE_FILTERS.map((pf) => (
              <button
                key={pf}
                type="button"
                className={`gd-filter-pill ${phaseFilter === pf ? 'gd-filter-pill--active' : ''}`}
                style={{ padding: '4px 10px', fontSize: '11px' }}
                onClick={() => setPhaseFilter(pf)}
              >
                {pf}
              </button>
            ))}
          </div>

          {canManage && onAddEvent && (
            <button
              type="button"
              className="gd-btn gd-btn-outline"
              style={{ padding: '5px 12px', fontSize: '12px' }}
              onClick={onAddEvent}
            >
              <PiPlusBold /> Add Event
            </button>
          )}
        </div>
      </div>

      {feedback && (
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            padding: '9px 12px',
            borderRadius: 'var(--radius-sm)',
            background: feedback.type === 'error' ? 'rgba(239, 68, 68, 0.1)' : 'rgba(34, 197, 94, 0.1)',
            border: feedback.type === 'error' ? '1px solid rgba(239, 68, 68, 0.3)' : '1px solid rgba(34, 197, 94, 0.3)',
            color: feedback.type === 'error' ? '#f87171' : '#4ade80',
            fontSize: '12.5px',
            marginBottom: '12px',
          }}
        >
          {feedback.type === 'error' ? <PiWarningCircle /> : <PiCheckCircle />}
          <span>{feedback.text}</span>
        </div>
      )}

      {loading ? (
        <div style={{ textAlign: 'center', padding: '24px', color: 'var(--text-muted)', fontSize: '13.5px' }}>
          Loading academic calendar events...
        </div>
      ) : filteredList.length === 0 ? (
        <div className="gd-empty-state">
          <div className="gd-empty-state__icon"><PiCalendar /></div>
          <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '17px', fontWeight: 600, margin: 0 }}>
            No calendar events or deadlines scheduled.
          </h3>
          <p style={{ fontSize: '13.5px', color: 'var(--text-secondary)', margin: '4px 0 0 0' }}>
            Department academic schedule and submission deadlines will appear here once announced.
          </p>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
          {filteredList.map((evt) => {
            const isConfirming = canManage && confirmDeleteId === evt.id;
            const phaseText = (evt.phase_label || evt.phase || 'General').trim() || 'General';
            const descText = evt.description || evt.instructions || '';
            const categoryText = evt.type || evt.event_type || 'General Milestone';
            const statusText = evt.status || 'Upcoming';

            return (
              <div
                key={evt.id}
                className="sd-deadline-item"
                style={{ alignItems: 'flex-start', gap: '12px', flexWrap: 'wrap' }}
              >
                <div style={{ flex: '1 1 240px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap', marginBottom: '4px' }}>
                    <span
                      style={{
                        padding: '1px 7px',
                        borderRadius: '4px',
                        background: 'var(--accent-cyan-soft)',
                        color: 'var(--accent-cyan)',
                        fontSize: '10.5px',
                        fontFamily: 'var(--font-mono)',
                        fontWeight: 700,
                      }}
                    >
                      {phaseText}
                    </span>
                    <span
                      style={{
                        padding: '1px 7px',
                        borderRadius: '4px',
                        background: 'var(--bg-canvas)',
                        border: '1px solid var(--border-hairline)',
                        color: 'var(--text-secondary)',
                        fontSize: '10.5px',
                        fontFamily: 'var(--font-mono)',
                        fontWeight: 600,
                      }}
                    >
                      {categoryText}
                    </span>
                    {evt.review_stage && evt.review_stage !== evt.title && (
                      <span style={{ fontSize: '11px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>
                        • {evt.review_stage}
                      </span>
                    )}
                  </div>

                  <div style={{ fontWeight: 600, fontSize: '14px', color: 'var(--text-primary)' }}>
                    {evt.title}
                  </div>

                  <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '3px', display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                    <PiClock style={{ color: 'var(--accent-cyan)' }} />
                    <span>{evt.date || evt.formatted_date || evt.event_date}</span>
                  </div>

                  {descText && (
                    <div style={{ fontSize: '12.5px', color: 'var(--text-secondary)', marginTop: '4px', lineHeight: 1.45 }}>
                      {descText}
                    </div>
                  )}
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexShrink: 0 }}>
                  <span className={`sd-urgency-pill ${getEventStatusClass(statusText)}`}>
                    {statusText}
                  </span>

                  {canManage && (
                    isConfirming ? (
                      <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                        <button
                          type="button"
                          className="gd-btn"
                          style={{
                            padding: '3px 8px',
                            fontSize: '11px',
                            background: '#ef4444',
                            color: '#fff',
                            border: 'none',
                            borderRadius: 'var(--radius-sm)',
                          }}
                          disabled={deleting}
                          onClick={() => onDeleteEvent && onDeleteEvent(evt)}
                        >
                          {deleting ? '...' : 'Delete'}
                        </button>
                        <button
                          type="button"
                          className="gd-btn gd-btn-outline"
                          style={{ padding: '3px 6px', fontSize: '11px' }}
                          disabled={deleting}
                          onClick={() => setConfirmDeleteId && setConfirmDeleteId(null)}
                        >
                          No
                        </button>
                      </div>
                    ) : (
                      <>
                        {onEditEvent && (
                          <button
                            type="button"
                            className="gd-btn gd-btn-outline"
                            style={{ padding: '4px 7px', fontSize: '12px' }}
                            onClick={() => onEditEvent(evt)}
                            title={evt.source === 'review_schedule' ? 'Edit Review Schedule' : 'Edit Academic Event'}
                          >
                            <PiPencilSimple />
                          </button>
                        )}
                        {setConfirmDeleteId && (
                          <button
                            type="button"
                            className="gd-btn gd-btn-outline"
                            style={{
                              padding: '4px 7px',
                              fontSize: '12px',
                              color: '#f87171',
                              borderColor: 'rgba(239, 68, 68, 0.25)',
                            }}
                            onClick={() => setConfirmDeleteId(evt.id)}
                            title={evt.source === 'review_schedule' ? 'Delete Review Schedule' : 'Delete Academic Event'}
                          >
                            <PiTrashSimple />
                          </button>
                        )}
                      </>
                    )
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
