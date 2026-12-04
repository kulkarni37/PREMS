import { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { PiSignOut, PiArrowLeft } from 'react-icons/pi';

import logo from '../../assets/logo.png';
import DomainDetailsPanel from '../../components/admin/DomainDetailsPanel';
import CoordinatorTeamDetailModal from '../../components/coordinator/CoordinatorTeamDetailModal';
import { fetchHodDomainDetails } from '../../services/api';
import '../../styles/admin-dashboard.css';

export default function HodDomainDetails() {
  const { domainName } = useParams();
  const navigate = useNavigate();
  const decodedDomain = domainName ? decodeURIComponent(domainName) : '';

  const [user] = useState(() => {
    const saved = localStorage.getItem('prmes_user');
    if (saved) {
      try {
        const parsed = JSON.parse(saved);
        if ((parsed.role || '').toUpperCase() === 'HOD' || (parsed.roles && parsed.roles.includes('HOD'))) {
          return parsed;
        }
      } catch (e) {}
    }
    return null;
  });

  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [domainInfo, setDomainInfo] = useState(null);
  const [departmentScope, setDepartmentScope] = useState(null);
  const [teams, setTeams] = useState([]);
  const [students, setStudents] = useState([]);
  const [assignedGuides, setAssignedGuides] = useState([]);
  const [reviewProgress, setReviewProgress] = useState([]);
  const [selectedTeam, setSelectedTeam] = useState(null);

  useEffect(() => {
    if (!user) {
      navigate('/login');
      return;
    }
    if (user.must_change_password) {
      navigate('/hod/dashboard');
    }
  }, [user, navigate]);

  const loadDomainDetails = useCallback(async () => {
    if (!decodedDomain || !user) return;
    setLoading(true);
    setErrorMsg('');
    try {
      const res = await fetchHodDomainDetails(decodedDomain);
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
      if (err?.password_change_required) {
        navigate('/hod/dashboard');
        return;
      }
      setErrorMsg(err?.message || 'Unable to load department domain details.');
    } finally {
      setLoading(false);
    }
  }, [decodedDomain, user, navigate]);

  useEffect(() => {
    loadDomainDetails();
  }, [loadDomainDetails]);

  const handleLogout = () => {
    localStorage.removeItem('prmes_user');
    navigate('/login');
  };

  if (!user) return null;

  return (
    <div className="ad-layout">
      <div className="blueprint-grid" style={{ opacity: 0.7 }} />

      <aside className="ad-sidebar">
        <div className="ad-sidebar__head">
          <div className="ad-sidebar__logo-mark">
            <img src={logo} alt="PRMES Logo" style={{ width: '100%', height: '100%', objectFit: 'contain' }} />
          </div>
          <div className="ad-sidebar__brand-text">
            <span className="ad-sidebar__brand-title">PRMES</span>
            <span className="ad-sidebar__brand-sub">HOD Portal</span>
          </div>
        </div>

        <nav className="ad-sidebar__nav">
          <button type="button" className="ad-nav-item" onClick={() => navigate('/hod/dashboard')}>
            <PiArrowLeft /> <span>Back to HOD Dashboard</span>
          </button>
        </nav>

        <div className="ad-sidebar__footer">
          <div className="ad-user-mini">
            <div className="ad-avatar">{user?.full_name ? user.full_name.charAt(0).toUpperCase() : 'H'}</div>
            <div className="ad-user-mini__info">
              <span className="ad-user-mini__name">{user?.full_name}</span>
              <span className="ad-user-mini__role">HOD · {departmentScope?.code || 'DEPT'}</span>
            </div>
          </div>
          <button className="gd-logout-btn" onClick={handleLogout} title="Logout" aria-label="Logout">
            <PiSignOut />
          </button>
        </div>
      </aside>

      <div className="ad-main">
        <header className="ad-header">
          <div className="ad-header__title-area">
            <span className="ad-header__breadcrumb">HOD Domain Administration Workspace</span>
            <h1 className="ad-header__title">
              {decodedDomain} — {departmentScope?.name || user.department || 'Assigned Department'}
            </h1>
          </div>
          <div className="ad-header__actions">
            {departmentScope && (
              <div className="ad-header__pill">
                <span className="ad-header__pill-item">
                  Dept: <strong>{departmentScope.code}</strong>
                </span>
                <span style={{ opacity: 0.3 }}>|</span>
                <span className="ad-header__pill-item">
                  ID: <strong>{user.student_id || 'HOD'}</strong>
                </span>
              </div>
            )}
            <button type="button" className="gd-btn gd-btn-outline" style={{ padding: '6px 12px', fontSize: '12px' }} onClick={handleLogout}>
              <PiSignOut /> Logout
            </button>
          </div>
        </header>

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
            backButtonLabel="Back to HOD Dashboard"
            onBack={() => navigate('/hod/dashboard')}
            headerExtra={
              departmentScope ? (
                <span className="sd-welcome-card__status-pill">
                  Department Scope: {departmentScope.code || departmentScope.name}
                </span>
              ) : null
            }
            onSelectTeam={(t) => setSelectedTeam(t)}
          />
        </div>
      </div>

      <CoordinatorTeamDetailModal
        isOpen={Boolean(selectedTeam)}
        onClose={() => setSelectedTeam(null)}
        team={selectedTeam}
      />
    </div>
  );
}
