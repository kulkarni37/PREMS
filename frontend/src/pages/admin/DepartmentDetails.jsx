import { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  PiArrowLeft,
  PiBuildings,
  PiClock,
  PiWarningCircle,
} from 'react-icons/pi';

import AdminSidebar from '../../components/admin/AdminSidebar';
import AdminHeader from '../../components/admin/AdminHeader';
import AdminSettingsModal from '../../components/admin/AdminSettingsModal';
import UserManagement from '../../components/admin/UserManagement';
import GuideAllocationManagement from '../../components/admin/GuideAllocationManagement';
import DomainManagement from '../../components/admin/DomainManagement';
import ProjectOverview from '../../components/admin/ProjectOverview';
import ReviewEvaluationManagement from '../../components/admin/ReviewEvaluationManagement';
import ReportsAnalytics from '../../components/admin/ReportsAnalytics';
import CoordinatorTeamDetailModal from '../../components/coordinator/CoordinatorTeamDetailModal';
import { fetchAdminDepartmentDetails } from '../../services/api';
import '../../styles/admin-dashboard.css';

export default function DepartmentDetails() {
  const { departmentId } = useParams();
  const navigate = useNavigate();

  const [user] = useState(() => {
    const saved = localStorage.getItem('prmes_user');
    if (saved) {
      try {
        return JSON.parse(saved);
      } catch (e) {
        return null;
      }
    }
    return null;
  });

  const [activeTab, setActiveTab] = useState('departments');
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);

  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [department, setDepartment] = useState(null);
  const [projects, setProjects] = useState([]);
  const [reviewProgress, setReviewProgress] = useState([]);
  const [selectedTeam, setSelectedTeam] = useState(null);

  const loadDepartmentDetails = useCallback(async (showSpinner = true) => {
    if (!departmentId) return;
    if (showSpinner) setLoading(true);
    setErrorMsg('');
    try {
      const email = user?.email || user?.student_id;
      const adminId = user?.admin_id || user?.student_id;
      const res = await fetchAdminDepartmentDetails(departmentId, email, adminId);
      if (res && res.success) {
        setDepartment(res.department || null);
        setProjects(Array.isArray(res.projects) ? res.projects : []);
        setReviewProgress(Array.isArray(res.review_progress) ? res.review_progress : []);
      } else {
        setErrorMsg(res?.message || 'Unable to load department details.');
      }
    } catch (err) {
      setErrorMsg(err?.message || 'Unable to load department details from database.');
    } finally {
      if (showSpinner) setLoading(false);
    }
  }, [departmentId, user?.email, user?.admin_id, user?.student_id]);

  useEffect(() => {
    loadDepartmentDetails(true);
  }, [loadDepartmentDetails]);

  const handleLogout = () => {
    localStorage.removeItem('prmes_user');
    navigate('/login');
  };

  const handleBackToDepartments = () => {
    navigate('/admin/dashboard');
  };

  return (
    <div className="ad-layout">
      <div className="blueprint-grid" style={{ opacity: 0.7 }} />

      <AdminSidebar
        activeTab={activeTab}
        setActiveTab={(tab) => {
          setActiveTab(tab);
          const deptSectionMap = {
            domains: 'domains',
            allocations: 'allocations',
            teams: 'projects',
            reviews: 'reviews',
            evaluations: 'reviews',
            reports: 'reports',
            'system-users': 'users',
          };
          const targetId = deptSectionMap[tab];
          if (targetId) {
            const el = document.getElementById(targetId);
            if (el) {
              el.scrollIntoView({ behavior: 'smooth', block: 'start' });
              return;
            }
          }
          if (tab !== 'departments') {
            navigate('/admin/dashboard');
          }
        }}
        user={user}
        onLogout={handleLogout}
        isOpen={mobileSidebarOpen}
        onClose={() => setMobileSidebarOpen(false)}
        unreadCount={0}
      />

      <div className="ad-main">
        <AdminHeader
          user={user}
          onLogout={handleLogout}
          onToggleMobileSidebar={() => setMobileSidebarOpen(!mobileSidebarOpen)}
          unreadCount={0}
          onOpenNotifications={() => navigate('/admin/dashboard')}
          onOpenSettings={() => setIsSettingsOpen(true)}
        />

        <div className="ad-content">
          {/* Top Navigation Bar */}
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '12px', marginBottom: '4px' }}>
            <button
              type="button"
              className="gd-btn gd-btn-outline"
              style={{ padding: '7px 14px', fontSize: '13px', display: 'inline-flex', alignItems: 'center', gap: '8px' }}
              onClick={handleBackToDepartments}
            >
              <PiArrowLeft /> Back to Departments
            </button>

            {department && (
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                <span
                  style={{
                    fontFamily: 'var(--font-mono)',
                    fontSize: '12px',
                    fontWeight: 700,
                    padding: '4px 10px',
                    borderRadius: '6px',
                    background: 'var(--accent-cyan-soft)',
                    color: 'var(--accent-cyan)',
                    border: '1px solid rgba(0, 229, 255, 0.25)',
                  }}
                >
                  {department.code}
                </span>
                <span className={`sd-doc-status-pill ${department.status === 'Active' ? 'sd-doc-status-pill--approved' : 'sd-urgency-pill--approaching'}`}>
                  {department.status}
                </span>
              </div>
            )}
          </div>

          {loading ? (
            <div className="ad-card" style={{ textAlign: 'center', padding: '48px 20px', color: 'var(--text-muted)' }}>
              <PiClock style={{ fontSize: 32, color: 'var(--accent-cyan)', marginBottom: 10 }} />
              <div style={{ fontSize: '14px', fontFamily: 'var(--font-mono)' }}>
                Loading department profile, students, faculty guides, projects &amp; review progress...
              </div>
            </div>
          ) : errorMsg || !department ? (
            <div className="ad-card" style={{ textAlign: 'center', padding: '40px 20px' }}>
              <PiWarningCircle style={{ fontSize: 34, color: '#ff6259', marginBottom: 10 }} />
              <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '18px', margin: '0 0 8px' }}>
                Department Details Unavailable
              </h3>
              <p style={{ color: 'var(--text-secondary)', fontSize: '13.5px', marginBottom: '16px' }}>
                {errorMsg || 'Selected department could not be found in the database.'}
              </p>
              <button type="button" className="gd-btn gd-btn-primary" onClick={handleBackToDepartments}>
                <PiArrowLeft /> Back to Departments
              </button>
            </div>
          ) : (
            <>
              {/* 1. Department Header Card */}
              <motion.div
                className="ad-welcome-card"
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
              >
                <div className="ad-welcome-card__glow" />
                <div className="ad-welcome-card__text">
                  <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap', marginBottom: '4px' }}>
                    <PiBuildings style={{ fontSize: 22, color: 'var(--accent-cyan)' }} />
                    <span style={{ fontFamily: 'var(--font-mono)', fontSize: '12px', color: 'var(--accent-cyan)', fontWeight: 700 }}>
                      DEPARTMENT CODE: {department.code}
                    </span>
                  </div>
                  <h2 className="ad-welcome-card__title" style={{ marginBottom: '4px' }}>
                    {department.name}
                  </h2>
                  <p className="ad-welcome-card__sub">
                    Department Head: <strong style={{ color: 'var(--text-primary)' }}>{department.head}</strong>
                  </p>
                </div>

                <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
                  <span className="sd-welcome-card__status-pill">
                    Total Projects: {department.total_projects ?? 0}
                  </span>
                </div>
              </motion.div>

              {/* Summary Metric Strip */}
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))',
                  gap: '14px',
                }}
              >
                {[
                  { label: 'Total Enrolled Students', value: department.total_students ?? 0, color: 'var(--accent-cyan)', icon: '🎓' },
                  { label: 'Total Faculty Guides', value: department.total_faculty ?? 0, color: 'var(--accent-amber)', icon: '👨‍🏫' },
                  { label: 'Total Active Projects', value: department.total_active_projects ?? 0, color: '#38bdf8', icon: '🚀' },
                  { label: 'Total Completed Projects', value: department.total_completed_projects ?? 0, color: '#2dd478', icon: '✅' },
                ].map((m) => (
                  <div
                    key={m.label}
                    className="ad-card"
                    style={{ padding: '16px 18px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', margin: 0 }}
                  >
                    <div>
                      <div style={{ fontSize: '11.5px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>
                        {m.label}
                      </div>
                      <div style={{ fontSize: '26px', fontWeight: 800, color: m.color, fontFamily: 'var(--font-mono)', marginTop: '4px' }}>
                        {m.value}
                      </div>
                    </div>
                    <span style={{ fontSize: '26px' }}>{m.icon}</span>
                  </div>
                ))}
              </div>

              {/* 2. Department User Account Management (Students, Faculty, Coordinators, Admins) */}
              <motion.div
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, delay: 0.08 }}
              >
                <UserManagement
                  adminUser={user}
                  departmentId={department.id}
                  departmentName={department.code}
                  onDataChanged={() => loadDepartmentDetails(false)}
                />
              </motion.div>

              {/* 3. Department Faculty Guide Workload & Automatic Allocation */}
              <motion.div
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, delay: 0.12 }}
              >
                <GuideAllocationManagement
                  adminUser={user}
                  departmentId={department.id}
                  departmentName={department.code}
                  onDataChanged={() => loadDepartmentDetails(false)}
                />
              </motion.div>

              {/* 4. Department Academic Project Domains & Real Team Distribution */}
              <motion.div
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, delay: 0.16 }}
              >
                <DomainManagement
                  adminUser={user}
                  departmentId={department.id}
                  departmentName={department.code}
                />
              </motion.div>

              {/* 5. Department Project Management (Reused ProjectOverview) */}
              <motion.div
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, delay: 0.2 }}
              >
                <ProjectOverview
                  teams={projects}
                  onSelectTeam={(t) => setSelectedTeam(t)}
                  departmentName={department.code}
                />
              </motion.div>

              {/* 6. Department Review Management & Evaluation Progress */}
              <motion.div
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, delay: 0.24 }}
              >
                <ReviewEvaluationManagement
                  adminUser={user}
                  departmentId={department.id}
                  departmentName={department.code}
                  reviewProgress={reviewProgress}
                  totalTeamsCount={projects.length}
                  onDataChanged={() => loadDepartmentDetails(false)}
                />
              </motion.div>

              {/* 7. Department Reports & Analytics */}
              <motion.div
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, delay: 0.28 }}
              >
                <ReportsAnalytics
                  adminUser={user}
                  departmentId={department.id}
                  departmentName={department.code}
                />
              </motion.div>
            </>
          )}
        </div>
      </div>

      <AdminSettingsModal isOpen={isSettingsOpen} onClose={() => setIsSettingsOpen(false)} />
      <CoordinatorTeamDetailModal
        isOpen={Boolean(selectedTeam)}
        onClose={() => setSelectedTeam(null)}
        team={selectedTeam}
      />
    </div>
  );
}
