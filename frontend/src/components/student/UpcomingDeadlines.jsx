import { PiCalendarBlank, PiClockCountdown, PiCheckCircle, PiFileText, PiWarningCircle } from 'react-icons/pi';

function getMilestonePillClass(status) {
  const normalized = (status || '').toLowerCase();
  if (normalized === 'overdue') return 'sd-urgency-pill--overdue';
  if (normalized === 'due soon') return 'sd-urgency-pill--approaching';
  if (normalized === 'submitted' || normalized === 'completed') return 'sd-doc-status-pill--approved';
  return 'sd-urgency-pill--normal';
}

export default function UpcomingDeadlines({ milestones = [] }) {
  const items = Array.isArray(milestones) ? milestones : [];

  return (
    <div className="sd-card" id="upcoming">
      <div className="sd-card__head">
        <h2 className="sd-card__title">
          <PiCalendarBlank className="sd-card__title-icon" /> Dynamic Upcoming Milestones
        </h2>
        <span className="sd-welcome-card__status-pill">
          {items.length} {items.length === 1 ? 'Active Deadline' : 'Active Deadlines'}
        </span>
      </div>

      {items.length === 0 ? (
        <div
          className="sd-doc-item"
          style={{
            justifyContent: 'center',
            padding: '22px 16px',
            color: 'var(--text-muted)',
            fontSize: '13.5px',
            textAlign: 'center',
          }}
        >
          No upcoming project deadlines scheduled yet.
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
          {items.map((item, idx) => {
            const status = item.status || 'Upcoming';
            const statusLower = status.toLowerCase();
            const isOverdue = statusLower === 'overdue';
            const isDueSoon = statusLower === 'due soon';
            const isSubmitted = statusLower === 'submitted' || statusLower === 'completed';

            return (
              <div
                key={item.id || idx}
                className="sd-doc-item"
                style={{ alignItems: 'flex-start', gap: '12px' }}
              >
                <div style={{ display: 'flex', alignItems: 'flex-start', gap: '10px', flex: 1, minWidth: 0 }}>
                  {isSubmitted ? (
                    <PiCheckCircle style={{ fontSize: 20, marginTop: '2px', flexShrink: 0, color: '#34d399' }} />
                  ) : isOverdue ? (
                    <PiWarningCircle style={{ fontSize: 20, marginTop: '2px', flexShrink: 0, color: '#ff6259' }} />
                  ) : (
                    <PiClockCountdown
                      style={{
                        fontSize: 20,
                        marginTop: '2px',
                        flexShrink: 0,
                        color: isDueSoon ? 'var(--accent-amber)' : 'var(--accent-cyan)',
                      }}
                    />
                  )}

                  <div style={{ minWidth: 0, flex: 1 }}>
                    <div style={{ fontWeight: 600, fontSize: '13.5px', color: 'var(--text-primary)' }}>
                      {item.title}
                    </div>

                    <div
                      style={{
                        display: 'flex',
                        flexWrap: 'wrap',
                        gap: '6px 12px',
                        fontSize: '12px',
                        color: 'var(--text-muted)',
                        marginTop: '4px',
                      }}
                    >
                      {item.phase_stage && (
                        <span>
                          Stage: <strong style={{ color: 'var(--text-secondary)', fontWeight: 600 }}>{item.phase_stage}</strong>
                        </span>
                      )}
                      {item.required_format && (
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                          <PiFileText style={{ fontSize: 13 }} />
                          Format: <strong style={{ color: 'var(--text-secondary)', fontWeight: 500 }}>{item.required_format}</strong>
                        </span>
                      )}
                    </div>

                    <div
                      style={{
                        display: 'flex',
                        flexWrap: 'wrap',
                        gap: '4px 14px',
                        fontSize: '12px',
                        color: 'var(--text-muted)',
                        marginTop: '4px',
                      }}
                    >
                      {item.submission_deadline_display && (
                        <span>
                          Deadline: <strong style={{ color: isOverdue ? '#ff6259' : 'var(--text-primary)' }}>{item.submission_deadline_display}</strong>
                        </span>
                      )}
                      {item.evaluation_date_display && (
                        <span>
                          Evaluation: <strong style={{ color: 'var(--accent-cyan)' }}>{item.evaluation_date_display}</strong>
                        </span>
                      )}
                    </div>

                    {item.instructions && (
                      <div style={{ fontSize: '11.5px', color: 'var(--text-muted)', marginTop: '4px', lineHeight: 1.4 }}>
                        {item.instructions}
                      </div>
                    )}
                  </div>
                </div>

                <span className={`sd-urgency-pill ${getMilestonePillClass(status)}`} style={{ flexShrink: 0, marginTop: '2px' }}>
                  {status}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
