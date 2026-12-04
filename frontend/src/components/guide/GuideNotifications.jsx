import PersistentNotificationsPanel from '../common/PersistentNotificationsPanel';

export default function GuideNotifications({
  notifications = [],
  unreadNotifications = null,
  notificationHistory = null,
  onMarkRead,
  onMarkAllRead,
}) {
  return (
    <PersistentNotificationsPanel
      notifications={notifications}
      unreadNotifications={unreadNotifications}
      notificationHistory={notificationHistory}
      onMarkRead={onMarkRead}
      onMarkAllRead={onMarkAllRead}
      title="Faculty Notifications"
      historyTitle="Notification History"
      emptyUnreadText="No unread faculty notifications. You are all caught up!"
      emptyHistoryText="No previously read notifications in your history yet."
      cardClassName="gd-card"
      headClassName="gd-card__head"
      titleClassName="gd-card__title"
      iconClassName="gd-card__title-icon"
      btnOutlineClassName="gd-btn gd-btn-outline"
      sectionId="notifications"
    />
  );
}
