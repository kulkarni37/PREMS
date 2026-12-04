import { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { PiFileText, PiDownloadSimple, PiEyeBold, PiX } from 'react-icons/pi';
import { fetchAdminReports, downloadAdminReportFile } from '../../services/api';

export default function ReportsAnalytics({ adminUser, departmentId = null, departmentName = null }) {
  const [loadingReport, setLoadingReport] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [scopeLabel, setScopeLabel] = useState('');
  const [notice, setNotice] = useState(null);
  const [previewModal, setPreviewModal] = useState(null);

  useEffect(() => {
    let active = true;
    const loadAnalytics = async () => {
      const res = await fetchAdminReports(departmentId);
      if (!active) return;
      if (res && res.success) {
        setAnalytics(res.analytics || null);
        setScopeLabel(res.scope_label || '');
      }
    };
    loadAnalytics();
    return () => {
      active = false;
    };
  }, [departmentId, adminUser]);

  const REPORTS = [
    {
      id: 'comprehensive-pdf',
      name: 'Comprehensive CIE Evaluation Report (PDF)',
      desc: 'Official formatted evaluation marks PDF report with student scores, team IDs, project titles, and guide records.',
      endpoint: '/admin/reports/comprehensive-pdf',
      filename: departmentName ? `PRMES_${departmentName}_Comprehensive_Report.pdf` : 'PRMES_Admin_Comprehensive_Report.pdf',
      actionType: 'download',
      badge: 'PDF',
    },
    {
      id: 'export-csv',
      name: 'Student Review Marks & Criteria Export (CSV)',
      desc: 'Real MySQL export of criteria scores, totals out of 100, evaluators, and evaluation dates.',
      endpoint: '/admin/reports/export-csv',
      filename: departmentName ? `PRMES_${departmentName}_Marks_Export.csv` : 'PRMES_Admin_Marks_Export.csv',
      actionType: 'download',
      badge: 'CSV',
    },
    {
      id: 'review-completion',
      name: 'Review Completion & Stage Analytics',
      desc: 'Live stage-by-stage completion rates across Phase 1 and Phase 2 reviews.',
      actionType: 'analytics',
      badge: 'LIVE SUMMARY',
    },
    {
      id: 'domain-distribution',
      name: 'Domain & Guide Allocation Analytics',
      desc: 'Real distribution of registered teams across domains and faculty guide assignment ratios.',
      actionType: 'analytics',
      badge: 'LIVE SUMMARY',
    },
  ];

  const handleAction = async (report, mode) => {
    setNotice(null);
    if (mode === 'preview' || report.actionType === 'analytics') {
      const fresh = await fetchAdminReports(departmentId);
      if (fresh && fresh.success && fresh.analytics) {
        setAnalytics(fresh.analytics);
        setScopeLabel(fresh.scope_label || scopeLabel);
      }
      setPreviewModal(report);
      return;
    }

    try {
      setLoadingReport(report.id);
      const res = await downloadAdminReportFile(report.endpoint, report.filename, departmentId);
      if (res && res.success) {
        setNotice({
          type: 'success',
          text: `'${report.name}' downloaded (${res.filename}).`,
        });
      }
    } catch (err) {
      setNotice({
        type: 'error',
        text: err?.message || `Failed to export '${report.name}'.`,
      });
    } finally {
      setLoadingReport(null);
    }
  };

  return (
    <div className="ad-card" id="reports">
      <div className="ad-card__head">
        <h2 className="ad-card__title">
          <PiFileText className="ad-card__title-icon" />{' '}
          {departmentName ? `Department Reports & Analytics — ${departmentName}` : 'System-Wide Analytics & Reports Engine'}
        </h2>
        {scopeLabel && (
          <span className="sd-welcome-card__status-pill">{scopeLabel}</span>
        )}
      </div>

      {/* Live MySQL Analytics Strip */}
      {analytics && (
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))',
            gap: '10px',
            marginBottom: '18px',
          }}
        >
          {[
            { label: 'Students', value: analytics.total_students ?? 0, color: 'var(--accent-cyan)' },
            { label: 'Faculty Guides', value: analytics.total_guides ?? 0, color: 'var(--accent-amber)' },
            { label: 'Project Teams', value: analytics.total_teams ?? 0, color: '#38bdf8' },
            { label: 'Guides Assigned', value: analytics.assigned_teams ?? 0, color: '#2dd478' },
            { label: 'Eval Records', value: analytics.evaluation_records ?? 0, color: 'var(--accent-cyan)' },
            { label: 'Avg Marks', value: `${analytics.average_marks ?? 0}/100`, color: '#2dd478' },
          ].map((stat) => (
            <div
              key={stat.label}
              style={{
                padding: '10px 12px',
                borderRadius: '6px',
                background: 'var(--bg-surface)',
                border: '1px solid var(--border-hairline)',
                textAlign: 'center',
              }}
            >
              <div style={{ fontSize: '10.5px', fontFamily: 'var(--font-mono)', color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                {stat.label}
              </div>
              <div style={{ fontSize: '18px', fontWeight: 700, fontFamily: 'var(--font-mono)', color: stat.color, marginTop: '3px' }}>
                {stat.value}
              </div>
            </div>
          ))}
        </div>
      )}

      {notice && (
        <div
          style={{
            padding: '10px 14px',
            borderRadius: 'var(--radius-sm)',
            background: notice.type === 'error' ? 'rgba(255, 98, 89, 0.1)' : 'var(--accent-cyan-soft)',
            border: `1px solid ${notice.type === 'error' ? '#ff6259' : 'var(--accent-cyan)'}`,
            color: notice.type === 'error' ? '#ff6259' : 'var(--accent-cyan)',
            fontSize: '13px',
            marginBottom: '16px',
          }}
        >
          {notice.text}
        </div>
      )}

      <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
        {REPORTS.map((rep) => (
          <div key={rep.id} className="gd-doc-row">
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                <span style={{ fontWeight: 700, fontSize: '14.5px', color: 'var(--text-primary)' }}>
                  {rep.name}
                </span>
                <span className="sd-doc-status-pill sd-doc-status-pill--pending" style={{ fontSize: '10px' }}>
                  {rep.badge}
                </span>
              </div>
              <div style={{ fontSize: '12.5px', color: 'var(--text-muted)', marginTop: '2px' }}>
                {rep.desc}
              </div>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <button
                type="button"
                className="gd-btn gd-btn-outline"
                style={{ padding: '5px 10px', fontSize: '12px' }}
                onClick={() => handleAction(rep, 'preview')}
              >
                <PiEyeBold /> View Summary
              </button>
              {rep.actionType === 'download' && (
                <button
                  type="button"
                  className="gd-btn gd-btn-primary"
                  style={{ padding: '5px 12px', fontSize: '12px' }}
                  onClick={() => handleAction(rep, 'download')}
                  disabled={loadingReport === rep.id}
                >
                  <PiDownloadSimple /> {loadingReport === rep.id ? 'Exporting...' : `Export ${rep.badge}`}
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Live Analytics Preview Modal */}
      <AnimatePresence>
        {previewModal && analytics && (
          <div className="sd-modal-backdrop" onClick={() => setPreviewModal(null)}>
            <motion.div
              className="sd-modal"
              style={{ maxWidth: 620 }}
              initial={{ opacity: 0, scale: 0.94, y: 20 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.94, y: 20 }}
              onClick={(e) => e.stopPropagation()}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' }}>
                <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '18px', margin: 0 }}>
                  {previewModal.name}
                </h3>
                <button
                  type="button"
                  style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', fontSize: 20, cursor: 'pointer' }}
                  onClick={() => setPreviewModal(null)}
                >
                  <PiX />
                </button>
              </div>

              <div style={{ fontSize: '12.5px', color: 'var(--accent-cyan)', marginBottom: '14px' }}>
                Scope: <strong>{scopeLabel || 'Institution Wide'}</strong>
              </div>

              {/* Stage Completion Table */}
              <div style={{ marginBottom: '16px' }}>
                <div style={{ fontSize: '11.5px', fontFamily: 'var(--font-mono)', color: 'var(--text-muted)', marginBottom: '8px', textTransform: 'uppercase' }}>
                  Stage-Wise Review Completion
                </div>
                <div className="cd-table-container">
                  <table className="cd-table">
                    <thead>
                      <tr>
                        <th>Review Stage</th>
                        <th>Approved</th>
                        <th>Completed</th>
                        <th>Rate</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(analytics.stage_completion || []).map((st) => (
                        <tr key={st.stage}>
                          <td style={{ fontWeight: 600 }}>{st.stage}</td>
                          <td>{st.approved_count} / {st.total_teams}</td>
                          <td>{st.completed_count} / {st.total_teams}</td>
                          <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, color: 'var(--accent-cyan)' }}>
                            {st.completion_pct}%
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Domain Distribution Breakdown */}
              <div style={{ marginBottom: '18px' }}>
                <div style={{ fontSize: '11.5px', fontFamily: 'var(--font-mono)', color: 'var(--text-muted)', marginBottom: '8px', textTransform: 'uppercase' }}>
                  Active Domain Distribution
                </div>
                {(analytics.domain_distribution || []).length === 0 ? (
                  <div style={{ fontSize: '13px', color: 'var(--text-muted)' }}>
                    No domain selections recorded for teams in this scope yet.
                  </div>
                ) : (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                    {(analytics.domain_distribution || []).map((item) => (
                      <span
                        key={item.domain}
                        style={{
                          padding: '4px 10px',
                          borderRadius: '6px',
                          background: 'var(--bg-surface)',
                          border: '1px solid var(--border-hairline)',
                          fontSize: '12px',
                        }}
                      >
                        {item.domain}: <strong style={{ color: 'var(--accent-cyan)' }}>{item.count}</strong>
                      </span>
                    ))}
                  </div>
                )}
              </div>

              <button type="button" className="gd-btn gd-btn-primary" style={{ width: '100%' }} onClick={() => setPreviewModal(null)}>
                Close Report Summary
              </button>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </div>
  );
}
