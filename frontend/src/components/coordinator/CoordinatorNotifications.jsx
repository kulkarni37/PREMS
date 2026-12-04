import PersistentNotificationsPanel from '../common/PersistentNotificationsPanel';

export default function CoordinatorNotifications({ notifications = [], onMarkRead, onMarkAllRead }) {
  return (
    <PersistentNotificationsPanel
      notifications={notifications}
      onMarkRead={onMarkRead}
      onMarkAllRead={onMarkAllRead}
      title="Coordinator Notifications"
      historyTitle="Notification History"
      emptyUnreadText="No unread coordinator notifications. Alerts for allocations, documents, and reviews will appear here."
      emptyHistoryText="No previously read coordinator notifications in your history yet."
      cardClassName="cd-card"
      headClassName="cd-card__head"
      titleClassName="cd-card__title"
      iconClassName="cd-card__title-icon"
      btnOutlineClassName="gd-btn gd-btn-outline"
      sectionId="notifications"
    />
  );
}
