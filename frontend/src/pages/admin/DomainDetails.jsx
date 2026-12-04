import { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';

import AdminSidebar from '../../components/admin/AdminSidebar';
import AdminHeader from '../../components/admin/AdminHeader';
import AdminSettingsModal from '../../components/admin/AdminSettingsModal';
import DomainDetailsPanel from '../../components/admin/DomainDetailsPanel';
import CoordinatorTeamDetailModal from '../../components/coordinator/CoordinatorTeamDetailModal';
import { fetchAdminDomainDetails } from '../../services/api';
import '../../styles/admin-dashboard.css';

export default function DomainDetails() {
  const { domainName } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const decodedDomain = domainName ? decodeURIComponent(domainName) : '';
  const departmentIdParam = searchParams.get('department_id') || '';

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

  const [activeTab, setActiveTab] = useState('domains');
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);

  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [domainInfo, setDomainInfo] = useState(null);
  const [departmentScope, setDepartmentScope] = useState(null);
  const [teams, setTeams] = useState([]);
  const [students, setStudents] = useState([]);
  const [assignedGuides, setAssignedGuides] = useState([]);
  const [reviewProgress, setReviewProgress] = useState([]);
  const [selectedTeam, setSelectedTeam] = useState(null);

  const loadDomainDetails = useCallback(async () => {
    if (!decodedDomain) return;
    setLoading(true);
    setErrorMsg('');
    try {
      const res = await fetchAdminDomainDetails(decodedDomain, departmentIdParam || null);
      if (res && res.success) {
        setDomainInfo(res.domain || null);
        setDepartmentScope(
          res.department_id
            ? { id: res.department_id, name: res.department_name, code: res.department_code }
            : null
        );
        setTeams(Array.isArray(res.teams) ? res.teams : []);
        setStudents(Array.isArray(res.students) ? res.students : []);
        setAssignedGuides(Array.isArray(res.assigned_guides) ? res.assigned_guides : []);
        setReviewProgress(Array.isArray(res.review_progress) ? res.review_progress : []);
      } else {
        setErrorMsg(res?.message || 'Unable to load domain details.');
      }
    } catch (err) {
      setErrorMsg(err?.message || 'Unable to load domain details from MySQL database.');
    } finally {
      setLoading(false);
    }
  }, [decodedDomain, departmentIdParam]);

  useEffect(() => {
    loadDomainDetails();
  }, [loadDomainDetails]);

  const handleLogout = () => {
    localStorage.removeItem('prmes_user');
    navigate('/login');
  };

  const handleBackToDomains = () => {
    if (departmentIdParam) {
      navigate(`/admin/departments/${departmentIdParam}#domains`);
    } else {
      navigate('/admin/dashboard');
    }
  };

  return (
    <div className="ad-layout">
      <div className="blueprint-grid" style={{ opacity: 0.7 }} />

      <AdminSidebar
        activeTab={activeTab}
        setActiveTab={(tab) => {
          setActiveTab(tab);
          if (tab === 'domains' && departmentIdParam) {
            handleBackToDomains();
            return;
          }
          navigate('/admin/dashboard');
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
          <DomainDetailsPanel
            decodedDomain={decodedDomain}
            loading={loading}
            errorMsg={errorMsg}
            onRetry={loadDomainDetails}
            domainInfo={domainInfo}
            departmentScope={departmentScope}
            teams={teams}
            students={students}
            assignedGuides={assignedGuides}
            reviewProgress={reviewProgress}
            backButtonLabel="Back to Project Domains"
            onBack={handleBackToDomains}
            headerExtra={
              departmentScope ? (
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                  <span className="sd-welcome-card__status-pill">
                    Department Filter: {departmentScope.code || departmentScope.name}
                  </span>
                  <button
                    type="button"
                    className="gd-btn gd-btn-outline"
                    style={{ padding: '4px 10px', fontSize: '12px' }}
                    onClick={() => navigate(`/admin/domains/${encodeURIComponent(decodedDomain)}`)}
                  >
                    Show All Departments
                  </button>
                </div>
              ) : null
            }
            onSelectTeam={(t) => setSelectedTeam(t)}
          />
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
