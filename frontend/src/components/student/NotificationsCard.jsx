import { PiClockCounterClockwise } from 'react-icons/pi';
import PersistentNotificationsPanel from '../common/PersistentNotificationsPanel';

function formatRelativeTimestamp(isoStr) {
  if (!isoStr) return '';
  const normalized = isoStr.endsWith('Z') || isoStr.includes('+') ? isoStr : `${isoStr}Z`;
  const dateObj = new Date(normalized);
  if (Number.isNaN(dateObj.getTime())) return isoStr;

  const now = new Date();
  const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const targetStart = new Date(dateObj.getFullYear(), dateObj.getMonth(), dateObj.getDate());
  const diffDays = Math.round((todayStart - targetStart) / (1000 * 60 * 60 * 24));

  const timePart = dateObj.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  const datePart = dateObj.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });

  if (diffDays === 0) return `Today • ${datePart}, ${timePart}`;
  if (diffDays === 1) return `Yesterday • ${datePart}, ${timePart}`;
  if (diffDays > 1 && diffDays < 7) return `${diffDays} days ago • ${datePart}, ${timePart}`;
  return `${datePart}, ${timePart}`;
}

export default function NotificationsCard({
  notifications: initialNotifications,
  activities: initialActivities = [],
  onNotificationRead,
  onMarkAllRead,
}) {
  const list = Array.isArray(initialNotifications) ? initialNotifications : [];
  const activities = Array.isArray(initialActivities) ? initialActivities : [];

  return (
    <div className="sd-grid-2" id="notifications">
      {/* Notifications Panel & Persistent Notification History */}
      <PersistentNotificationsPanel
        notifications={list}
        onMarkRead={(id) => onNotificationRead && onNotificationRead(id)}
        onMarkAllRead={() => onMarkAllRead && onMarkAllRead()}
        title="Notifications"
        historyTitle="Notification History"
        emptyUnreadText="No unread notifications. Real-time alerts for team, guide, and review updates will appear here."
        emptyHistoryText="Opened notifications will be archived here with their read timestamp."
        cardClassName="sd-card"
        headClassName="sd-card__head"
        titleClassName="sd-card__title"
        iconClassName="sd-card__title-icon"
        btnOutlineClassName="sd-btn sd-btn-outline"
      />

      {/* Recent Activity Timeline */}
      <div className="sd-card">
        <div className="sd-card__head">
          <h2 className="sd-card__title">
            <PiClockCounterClockwise className="sd-card__title-icon" /> Recent Activity Audit
          </h2>
        </div>

        {activities.length === 0 ? (
          <div className="sd-empty-state" style={{ padding: '24px 12px' }}>
            <div className="sd-empty-state__icon"><PiClockCounterClockwise /></div>
            <h3 className="sd-empty-state__title" style={{ fontSize: '15.5px' }}>No activity recorded yet.</h3>
            <p className="sd-empty-state__sub" style={{ fontSize: '13px', margin: 0 }}>
              Account, team, domain, guide allocation, document, diary, and review actions will appear here.
            </p>
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '14px', position: 'relative', paddingLeft: '8px' }}>
            {activities.map((act, idx) => (
              <div key={act.id || idx} style={{ display: 'flex', alignItems: 'flex-start', gap: '14px', position: 'relative' }}>
                <div
                  style={{
                    width: 10,
                    height: 10,
                    borderRadius: '50%',
                    background: idx === 0 ? 'var(--accent-cyan)' : 'var(--border-hairline-strong)',
                    boxShadow: idx === 0 ? '0 0 10px var(--accent-cyan)' : 'none',
                    marginTop: 5,
                    flexShrink: 0
                  }}
                />
                <div>
                  <div style={{ fontSize: '13.5px', color: 'var(--text-primary)', fontWeight: 500 }}>
                    {act.text || act.description}
                  </div>
                  <div style={{ fontSize: '11.5px', color: 'var(--text-muted)', marginTop: '2px' }}>
                    {formatRelativeTimestamp(act.created_at) || act.time}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
