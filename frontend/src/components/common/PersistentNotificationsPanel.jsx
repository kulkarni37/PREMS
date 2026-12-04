import { useState } from 'react';
import {
  PiBell,
  PiCheckCircle,
  PiWarningCircle,
  PiListChecks,
  PiFileText,
  PiEnvelopeOpen,
  PiClockCounterClockwise,
  PiCheck
} from 'react-icons/pi';

function formatNotifTimestamp(isoStr) {
  if (!isoStr) return 'Recently';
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
  return `${datePart}, ${timePart}`;
}

function sortNewestFirst(items) {
  return [...items].sort((a, b) => {
    const ta = a.created_at ? new Date(a.created_at).getTime() : 0;
    const tb = b.created_at ? new Date(b.created_at).getTime() : 0;
    if (tb !== ta) return tb - ta;
    return (b.id || 0) - (a.id || 0);
  });
}

function renderNotifIcon(n, isRead) {
  if (isRead) {
    return <PiEnvelopeOpen style={{ color: '#2dd478', fontSize: '20px', flexShrink: 0, marginTop: 2 }} />;
  }
  const typeStr = `${n.notif_type || n.type || ''} ${n.title || ''}`.toLowerCase();
  if (typeStr.includes('document') || typeStr.includes('synopsis') || typeStr.includes('report')) {
    return <PiFileText style={{ color: 'var(--accent-cyan)', fontSize: '20px', flexShrink: 0, marginTop: 2 }} />;
  }
  if (typeStr.includes('alert') || typeStr.includes('warning') || typeStr.includes('reject')) {
    return <PiWarningCircle style={{ color: 'var(--accent-amber)', fontSize: '20px', flexShrink: 0, marginTop: 2 }} />;
  }
  return <PiCheckCircle style={{ color: 'var(--accent-cyan)', fontSize: '20px', flexShrink: 0, marginTop: 2 }} />;
}

export default function PersistentNotificationsPanel({
  notifications = [],
  unreadNotifications = null,
  notificationHistory = null,
  onMarkRead,
  onMarkAllRead,
  title = 'Faculty Notifications',
  historyTitle = 'Notification History',
  emptyUnreadText = 'No unread notifications. You are all caught up!',
  emptyHistoryText = 'No read notifications in your history yet.',
  cardClassName = 'gd-card',
  headClassName = 'gd-card__head',
  titleClassName = 'gd-card__title',
  iconClassName = 'gd-card__title-icon',
  btnOutlineClassName = 'gd-btn gd-btn-outline',
  sectionId = 'notifications',
  wrapGridColumn = false,
}) {
  const [busyIds, setBusyIds] = useState({});
  const [markingAll, setMarkingAll] = useState(false);
  const [selectedHistoryId, setSelectedHistoryId] = useState(null);

  const list = Array.isArray(notifications) ? notifications : [];
  const unreadList = sortNewestFirst(
    Array.isArray(unreadNotifications)
      ? unreadNotifications
      : list.filter((n) => !(n.read || n.is_read))
  );
  const historyList = sortNewestFirst(
    Array.isArray(notificationHistory)
      ? notificationHistory
      : list.filter((n) => Boolean(n.read || n.is_read))
  );

  const handleOpenUnread = async (notif) => {
    if (!notif || busyIds[notif.id]) return;
    setSelectedHistoryId(notif.id);
    if (onMarkRead) {
      setBusyIds((prev) => ({ ...prev, [notif.id]: true }));
      try {
        await onMarkRead(notif.id);
      } finally {
        setBusyIds((prev) => {
          const next = { ...prev };
          delete next[notif.id];
          return next;
        });
      }
    }
  };

  const handleMarkAll = async () => {
    if (markingAll || unreadList.length === 0 || !onMarkAllRead) return;
    setMarkingAll(true);
    try {
      await onMarkAllRead();
    } finally {
      setMarkingAll(false);
    }
  };

  const renderNotifMeta = (n, isRead) => {
    const typeLabel = n.notif_type || n.type || 'System';
    const senderLabel = n.sender_name || n.sender || 'PRMES System';
    return (
      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '8px', marginTop: '6px', fontSize: '11px', color: 'var(--text-muted)' }}>
        <span
          style={{
            padding: '2px 7px',
            borderRadius: '4px',
            background: 'var(--bg-canvas)',
            border: '1px solid var(--border-hairline)',
            fontFamily: 'var(--font-mono)',
            fontSize: '10px',
            fontWeight: 600,
            color: 'var(--text-secondary)',
            textTransform: 'uppercase',
          }}
        >
          {typeLabel}
        </span>
        <span>From: <strong style={{ color: 'var(--text-secondary)' }}>{senderLabel}</strong></span>
        <span>&bull; {formatNotifTimestamp(n.created_at) || n.time || 'Recently'}</span>
        {isRead && n.read_at && (
          <span style={{ color: '#2dd478' }}>
            &bull; Read: {formatNotifTimestamp(n.read_at)}
          </span>
        )}
      </div>
    );
  };

  const content = (
    <>
      {/* Section 1: Active Unread Notifications */}
      <div className={cardClassName} id={wrapGridColumn ? undefined : sectionId}>
        <div className={headClassName}>
          <h2 className={titleClassName}>
            <PiBell className={iconClassName} /> {title}
          </h2>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <span
              className={`sd-doc-status-pill ${unreadList.length > 0 ? 'sd-urgency-pill--approaching' : 'sd-doc-status-pill--approved'}`}
            >
              {unreadList.length > 0 ? `${unreadList.length} Unread` : 'All Read ✓'}
            </span>
            {unreadList.length > 0 && onMarkAllRead && (
              <button
                type="button"
                className={btnOutlineClassName}
                style={{ padding: '4px 10px', fontSize: '11.5px', opacity: markingAll ? 0.6 : 1 }}
                disabled={markingAll}
                onClick={handleMarkAll}
              >
                <PiListChecks /> {markingAll ? 'Updating...' : 'Mark all as read'}
              </button>
            )}
          </div>
        </div>

        {unreadList.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '22px 12px', color: 'var(--text-muted)', fontSize: '13.5px' }}>
            {emptyUnreadText}
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
            {unreadList.map((n) => {
              const isBusy = Boolean(busyIds[n.id]);
              const bodyText = n.message || n.text || n.title || 'Notification alert';
              return (
                <div
                  key={n.id}
                  role="button"
                  tabIndex={0}
                  onClick={() => handleOpenUnread(n)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      handleOpenUnread(n);
                    }
                  }}
                  style={{
                    padding: '12px 16px',
                    borderRadius: 'var(--radius-sm)',
                    background: 'var(--accent-cyan-soft)',
                    border: '1px solid var(--accent-cyan)',
                    display: 'flex',
                    alignItems: 'flex-start',
                    gap: '12px',
                    cursor: isBusy ? 'wait' : 'pointer',
                    opacity: isBusy ? 0.7 : 1,
                    transition: 'all 0.2s ease',
                  }}
                  title="Click to open and mark as read"
                >
                  {renderNotifIcon(n, false)}

                  <div style={{ flex: 1, minWidth: 0 }}>
                    {n.title && (
                      <div style={{ fontSize: '13.5px', color: 'var(--text-primary)', fontWeight: 700, marginBottom: '2px' }}>
                        {n.title}
                      </div>
                    )}
                    <div style={{ fontSize: '13px', color: 'var(--text-primary)', lineHeight: 1.45 }}>
                      {bodyText}
                    </div>
                    {renderNotifMeta(n, false)}
                  </div>

                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: '6px', flexShrink: 0 }}>
                    <span
                      style={{
                        fontSize: '10.5px',
                        fontFamily: 'var(--font-mono)',
                        fontWeight: 700,
                        color: 'var(--accent-cyan)',
                        textTransform: 'uppercase',
                      }}
                    >
                      ● Unread
                    </span>
                    <button
                      type="button"
                      className={btnOutlineClassName}
                      style={{ padding: '3px 8px', fontSize: '11px' }}
                      disabled={isBusy}
                      onClick={(e) => {
                        e.stopPropagation();
                        handleOpenUnread(n);
                      }}
                    >
                      <PiCheck /> {isBusy ? 'Saving...' : 'Open & Read'}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Section 2: Persistent Notification History (Read Notifications, Newest First) */}
      <div className={cardClassName} id="notification-history">
        <div className={headClassName}>
          <h2 className={titleClassName}>
            <PiClockCounterClockwise className={iconClassName} /> {historyTitle}
          </h2>
          <span
            style={{
              fontFamily: 'var(--font-mono)',
              fontSize: '11px',
              fontWeight: 700,
              color: '#2dd478',
              background: 'rgba(45, 212, 120, 0.12)',
              border: '1px solid rgba(45, 212, 120, 0.3)',
              padding: '3px 9px',
              borderRadius: '999px',
            }}
          >
            {historyList.length} Read
          </span>
        </div>

        {historyList.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '22px 12px', color: 'var(--text-muted)', fontSize: '13.5px' }}>
            {emptyHistoryText}
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', maxHeight: '420px', overflowY: 'auto', paddingRight: '4px' }}>
            {historyList.map((n) => {
              const isHighlighted = selectedHistoryId === n.id;
              const bodyText = n.message || n.text || n.title || 'Notification';
              return (
                <div
                  key={n.id}
                  onClick={() => setSelectedHistoryId((prev) => (prev === n.id ? null : n.id))}
                  style={{
                    padding: '12px 16px',
                    borderRadius: 'var(--radius-sm)',
                    background: isHighlighted ? 'rgba(45, 212, 120, 0.08)' : 'var(--bg-surface)',
                    border: isHighlighted ? '1px solid rgba(45, 212, 120, 0.45)' : '1px solid var(--border-hairline)',
                    display: 'flex',
                    alignItems: 'flex-start',
                    gap: '12px',
                    cursor: 'pointer',
                    transition: 'all 0.2s ease',
                  }}
                >
                  {renderNotifIcon(n, true)}

                  <div style={{ flex: 1, minWidth: 0 }}>
                    {n.title && (
                      <div style={{ fontSize: '13.5px', color: 'var(--text-primary)', fontWeight: 600, marginBottom: '2px' }}>
                        {n.title}
                      </div>
                    )}
                    <div style={{ fontSize: '13px', color: 'var(--text-secondary)', lineHeight: 1.45 }}>
                      {bodyText}
                    </div>
                    {renderNotifMeta(n, true)}
                  </div>

                  <span
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: '4px',
                      fontSize: '10px',
                      fontFamily: 'var(--font-mono)',
                      fontWeight: 700,
                      color: '#2dd478',
                      background: 'rgba(45, 212, 120, 0.12)',
                      border: '1px solid rgba(45, 212, 120, 0.3)',
                      padding: '2px 8px',
                      borderRadius: '999px',
                      flexShrink: 0,
                    }}
                  >
                    <PiCheckCircle style={{ fontSize: 12 }} /> READ
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </>
  );

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }} id={wrapGridColumn ? sectionId : undefined}>
      {content}
    </div>
  );
}
