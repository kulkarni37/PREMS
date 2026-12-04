import { motion } from 'framer-motion';

export default function AdminStats({ stats, loading = false, error = '', onRetry = null }) {
  if (error && !stats) {
    return (
      <div
        className="ad-card"
        style={{
          border: '1px solid rgba(255, 98, 89, 0.45)',
          background: 'rgba(255, 98, 89, 0.08)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '12px',
          flexWrap: 'wrap',
        }}
      >
        <div>
          <div style={{ fontWeight: 700, fontSize: '14px', color: '#ff6259' }}>
            Unable to load Admin Dashboard statistics
          </div>
          <div style={{ fontSize: '12.5px', color: 'var(--text-secondary)', marginTop: '3px' }}>
            {error}
          </div>
        </div>
        {onRetry && (
          <button type="button" className="gd-btn gd-btn-outline" style={{ padding: '5px 14px', fontSize: '12px' }} onClick={onRetry}>
            Retry
          </button>
        )}
      </div>
    );
  }

  const STAT_ITEMS = [
    { label: 'Total Students', value: loading || !stats ? '—' : (stats.totalStudents ?? stats.students ?? 0), icon: '🎓' },
    { label: 'Total Guides', value: loading || !stats ? '—' : (stats.totalGuides ?? stats.faculty ?? 0), icon: '👨‍🏫' },
    { label: 'Total Coordinators', value: loading || !stats ? '—' : (stats.totalCoordinators ?? stats.coordinators ?? 0), icon: '👔' },
    { label: 'Total Teams', value: loading || !stats ? '—' : (stats.totalTeams ?? stats.teams ?? 0), icon: '👥' },
    { label: 'Active Projects', value: loading || !stats ? '—' : (stats.activeProjects ?? 0), icon: '⚡' },
    { label: 'Pending Guide Allocations', value: loading || !stats ? '—' : (stats.pendingAllocations ?? 0), icon: '⏳' },
    { label: 'Upcoming Reviews', value: loading || !stats ? '—' : (stats.upcomingReviews ?? 0), icon: '📅' },
    { label: 'Pending Evaluations', value: loading || !stats ? '—' : (stats.pendingEvaluations ?? 0), icon: '📊' },
  ];

  return (
    <div className="ad-stats-grid">
      {STAT_ITEMS.map((item, idx) => (
        <motion.div
          key={item.label}
          className="ad-stat-card"
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, delay: idx * 0.04, ease: [0.16, 1, 0.3, 1] }}
        >
          <div className="ad-stat-card__head">
            <span className="ad-stat-card__icon">{item.icon}</span>
            <span className="ad-stat-card__value">{item.value}</span>
          </div>
          <div className="ad-stat-card__label">{item.label}</div>
        </motion.div>
      ))}
    </div>
  );
}
