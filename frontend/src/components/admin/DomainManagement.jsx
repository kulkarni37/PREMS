import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { PiGridFour, PiArrowRight } from 'react-icons/pi';
import { FIXED_PROJECT_DOMAINS } from '../../constants/domains';
import { fetchAdminDomainStats } from '../../services/api';

export default function DomainManagement({
  adminUser,
  departmentId = null,
  departmentName = null,
  fetchDomainsFn = null,
  onSelectDomain = null,
}) {
  const navigate = useNavigate();
  const [domainStats, setDomainStats] = useState(() =>
    FIXED_PROJECT_DOMAINS.map((domainName) => ({
      id: domainName.toLowerCase().replace(/\s+/g, '_'),
      name: domainName,
      domain: domainName,
      teamsCount: 0,
      status: 'Active'
    }))
  );
  const [loading, setLoading] = useState(false);

  const handleOpenDomain = (domainName) => {
    if (!domainName) return;
    if (typeof onSelectDomain === 'function') {
      onSelectDomain(domainName);
      return;
    }
    const basePath = `/admin/domains/${encodeURIComponent(domainName)}`;
    const target = departmentId ? `${basePath}?department_id=${encodeURIComponent(departmentId)}` : basePath;
    navigate(target);
  };

  useEffect(() => {
    const loadDomainStats = async () => {
      try {
        setLoading(true);
        const res = typeof fetchDomainsFn === 'function'
          ? await fetchDomainsFn()
          : await fetchAdminDomainStats(adminUser?.email || adminUser?.student_id, departmentId);
        if (res && res.success && (res.domain_stats || res.domains)) {
          setDomainStats(res.domain_stats || res.domains);
        }
      } catch (err) {
        console.error('Failed to load real domain stats:', err);
      } finally {
        setLoading(false);
      }
    };
    loadDomainStats();
  }, [adminUser, departmentId, fetchDomainsFn]);

  return (
    <div className="ad-card" id="domains">
      <div className="ad-card__head">
        <h2 className="ad-card__title">
          <PiGridFour className="ad-card__title-icon" /> Academic Project Domains &amp; Real Team Distribution
          {departmentName ? ` — ${departmentName}` : ''}
        </h2>
        <span className="sd-welcome-card__status-pill">
          {FIXED_PROJECT_DOMAINS.length} Predefined System Domains
        </span>
      </div>

      <div className="cd-table-container">
        <table className="cd-table">
          <thead>
            <tr>
              <th style={{ width: '40px' }}>#</th>
              <th>Predefined Domain Name</th>
              <th>Registered Teams (Real MySQL Count)</th>
              <th>Allocation Status</th>
            </tr>
          </thead>
          <tbody>
            {domainStats.map((d, index) => {
              const dName = d.name || d.domain;
              return (
                <tr
                  key={dName}
                  role="button"
                  tabIndex={0}
                  onClick={() => handleOpenDomain(dName)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      handleOpenDomain(dName);
                    }
                  }}
                  style={{ cursor: 'pointer' }}
                  title={`View teams, students, and assigned faculty guides for ${dName}`}
                >
                  <td style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-muted)' }}>
                    {index + 1}
                  </td>
                  <td style={{ fontWeight: 700, color: 'var(--accent-cyan)' }}>
                    <span style={{ textDecoration: 'underline', textUnderlineOffset: '3px', display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                      {dName}
                      <PiArrowRight style={{ fontSize: '13px', opacity: 0.75 }} />
                    </span>
                  </td>
                  <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: d.teamsCount > 0 ? 'var(--accent-cyan)' : 'var(--text-muted)' }}>
                    {d.teamsCount ?? d.teams ?? 0} Teams
                  </td>
                  <td>
                    <span className="sd-doc-status-pill sd-doc-status-pill--approved">
                      Active System Option ✓
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
