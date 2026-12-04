import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';

import AdminSidebar from '../../components/admin/AdminSidebar';
import AdminHeader from '../../components/admin/AdminHeader';
import AdminStats from '../../components/admin/AdminStats';
import DepartmentManagement from '../../components/admin/DepartmentManagement';
import StudentManagement from '../../components/admin/StudentManagement';
import GuideFacultyManagement from '../../components/admin/GuideFacultyManagement';
import FacultyImport from '../../components/admin/FacultyImport';
import PastProjectsTable from '../../components/admin/PastProjectsTable';
import SystemAlerts from '../../components/admin/SystemAlerts';
import Announcements from '../../components/admin/Announcements';
import SystemHealth from '../../components/admin/SystemHealth';
import ReportsAnalytics from '../../components/admin/ReportsAnalytics';
import AdminSettingsModal from '../../components/admin/AdminSettingsModal';

import {
  fetchAdminDashboard,
  fetchSystemHealth,
} from '../../services/api';

import '../../styles/admin-dashboard.css';

export default function AdminDashboard() {
  const navigate = useNavigate();

  const [user, setUser] = useState(() => {
    const saved = localStorage.getItem('prmes_user');
    if (saved) {
      try {
        const parsed = JSON.parse(saved);
        const roleUpper = (parsed.role || '').toUpperCase();
        if (roleUpper === 'ADMIN' || (Array.isArray(parsed.roles) && parsed.roles.includes('ADMIN')) || parsed.admin_id) {
          return parsed;
        }
      } catch (e) {}
    }
    return null;
  });

  const [stats, setStats] = useState(null);

  const [departments, setDepartments] = useState([]);
  const [health, setHealth] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [guides, setGuides] = useState([]);
  const [dashboardLoading, setDashboardLoading] = useState(true);
  const [dashboardError, setDashboardError] = useState('');

  const [activeTab, setActiveTab] = useState('overview');
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);

  const loadAdminData = async () => {
    if (!user) {
      navigate('/login');
      return;
    }
    setDashboardLoading(true);
    setDashboardError('');
    try {
      const email = user?.email || user?.student_id;
      const adminId = user?.admin_id || user?.student_id;
      const [dbData, healthCheck] = await Promise.all([
        fetchAdminDashboard(email, adminId),
        fetchSystemHealth(),
      ]);

      if (dbData && dbData.success) {
        if (dbData.user) setUser((prev) => ({ ...prev, ...dbData.user }));
        setStats(dbData.stats || null);
        if (Array.isArray(dbData.departments)) setDepartments(dbData.departments);
        if (Array.isArray(dbData.health)) {
          setHealth(dbData.health);
        } else if (healthCheck) {
          setHealth([
            { name: 'Backend Flask API', status: healthCheck.networkError ? 'Offline' : (healthCheck.api || 'Operational'), ping: healthCheck.networkError ? 'Unreachable' : 'Live', ok: !healthCheck.networkError },
            { name: 'Database Engine (MySQL)', status: healthCheck.database || 'Disconnected', ping: healthCheck.ping_ms ? `${healthCheck.ping_ms}ms` : 'Unavailable', ok: Boolean(healthCheck.success) },
          ]);
        }
        if (Array.isArray(dbData.alerts)) setAlerts(dbData.alerts);
        if (Array.isArray(dbData.guides)) setGuides(dbData.guides);
      } else {
        setStats(null);
        setDashboardError(dbData?.message || 'Unable to load Admin Dashboard metrics from MySQL.');
      }
    } catch (err) {
      setStats(null);
      const hc = await fetchSystemHealth();
      if (hc) {
        setHealth([
          { name: 'Backend Flask API', status: hc.networkError ? 'Offline' : (hc.api || 'Operational'), ping: hc.networkError ? 'Unreachable' : 'Live', ok: !hc.networkError },
          { name: 'Database Engine (MySQL)', status: hc.database || 'Disconnected', ping: hc.ping_ms ? `${hc.ping_ms}ms` : 'Unavailable', ok: Boolean(hc.success) },
        ]);
      }
      setDashboardError(err?.message || 'Unable to load Admin Dashboard metrics from MySQL.');
    } finally {
      setDashboardLoading(false);
    }
  };

  useEffect(() => {
    loadAdminData();
  }, []);

  const handleLogout = () => {
    localStorage.removeItem('prmes_user');
    navigate('/login');
  };

  return (
    <div className="ad-layout">
      <div className="blueprint-grid" style={{ opacity: 0.7 }} />

      <AdminSidebar
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        user={user}
        onLogout={handleLogout}
        isOpen={mobileSidebarOpen}
        onClose={() => setMobileSidebarOpen(false)}
        unreadCount={alerts.length}
      />

      <div className="ad-main">
        <AdminHeader
          user={user}
          onLogout={handleLogout}
          onToggleMobileSidebar={() => setMobileSidebarOpen(!mobileSidebarOpen)}
          unreadCount={alerts.length}
          onOpenNotifications={() => {
            setActiveTab('announcements');
            document.getElementById('announcements')?.scrollIntoView({ behavior: 'smooth' });
          }}
          onOpenSettings={() => setIsSettingsOpen(true)}
        />

        <div className="ad-content">
          {dashboardError && (
            <div style={{ padding: '12px 16px', borderRadius: 'var(--radius-sm)', background: 'rgba(255, 98, 89, 0.1)', border: '1px solid #ff6259', color: '#ff6259', fontSize: '13.5px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '12px', flexWrap: 'wrap' }}>
              <span>⚠️ {dashboardError}</span>
              <button type="button" className="gd-btn gd-btn-outline" style={{ padding: '4px 12px', fontSize: '12px' }} onClick={loadAdminData}>
                Retry
              </button>
            </div>
          )}

          {/* Welcome Card Section */}
          <motion.div
            className="ad-welcome-card"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
          >
            <div className="ad-welcome-card__glow" />
            <div className="ad-welcome-card__text">
              <h2 className="ad-welcome-card__title">
                Welcome, {user?.full_name || 'Administrator'} 👋
              </h2>
              <p className="ad-welcome-card__sub">
                Managing <strong>{user?.college || 'Registered Organization'}</strong> ({user?.institution_code || 'PRMES'}).
              </p>
            </div>
            <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap' }}>
              <span className="sd-welcome-card__status-pill">
                Institution: {user?.institution_code || 'GNDEC'}
              </span>
              {(() => {
                const dbHealth = health.find((h) => (h.name || '').includes('Database'));
                const apiHealth = health.find((h) => (h.name || '').includes('Backend'));
                const isDbDown = Boolean(dashboardError) || (dbHealth && dbHealth.ok === false) || (apiHealth && apiHealth.ok === false);
                const label = dashboardLoading
                  ? 'Checking Connection...'
                  : isDbDown
                  ? (dbHealth && !dbHealth.ok ? 'MySQL Disconnected' : 'API / DB Offline')
                  : (dbHealth?.ok ? 'MySQL Connected' : 'Operational');
                return (
                  <span className="ad-health-badge">
                    <span className="ad-health-dot" style={{ background: dashboardLoading ? 'var(--accent-amber)' : isDbDown ? '#ff6259' : '#2dd478' }} />{' '}
                    {label}
                  </span>
                );
              })()}
            </div>
          </motion.div>

          {/* 8 System Statistics Cards */}
          <AdminStats stats={stats} loading={dashboardLoading} error={dashboardError} onRetry={loadAdminData} />

          {/* System Architecture Health */}
          <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay: 0.15 }}>
            <SystemHealth health={health} loading={dashboardLoading} error={dashboardError} />
          </motion.div>

          {/* Department Management Section */}
          <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay: 0.18 }}>
            <DepartmentManagement user={user} departments={departments} onDepartmentAdded={loadAdminData} />
          </motion.div>

          {/* Student Account Management */}
          <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay: 0.2 }}>
            <StudentManagement portalRole="ADMIN" onAccountUpdated={loadAdminData} />
          </motion.div>

          {/* Project Guide Account Management */}
          <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay: 0.22 }}>
            <GuideFacultyManagement portalRole="ADMIN" onAccountUpdated={loadAdminData} />
          </motion.div>

          {/* Faculty Account Batch Import */}
          <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay: 0.25 }}>
            <FacultyImport />
          </motion.div>

          {/* 5-Year Past Project Repository */}
          <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay: 0.48 }}>
            <PastProjectsTable />
          </motion.div>

          {/* 2-Column Grid: Alerts & Announcements */}
          <div className="sd-grid-2">
            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay: 0.5 }}>
              <SystemAlerts alerts={alerts} loading={dashboardLoading} error={dashboardError} />
            </motion.div>

            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay: 0.55 }}>
              <Announcements />
            </motion.div>
          </div>

          {/* Reports & Analytics */}
          <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay: 0.6 }}>
            <ReportsAnalytics />
          </motion.div>
        </div>
      </div>

      <AdminSettingsModal isOpen={isSettingsOpen} onClose={() => setIsSettingsOpen(false)} />
    </div>
  );
}
