import { useState } from 'react';
import { PiFileText, PiDownloadSimple, PiUploadSimple, PiFileCsv, PiCheckCircle, PiWarningCircle, PiX } from 'react-icons/pi';
import {
  downloadCoordinatorReportFile,
  importCoordinatorMarksExcel,
} from '../../services/api';

export default function ReportsCard() {
  const [loadingReport, setLoadingReport] = useState(null);
  const [notice, setNotice] = useState(null); // { type: 'success' | 'error', text: string }
  const [showImportModal, setShowImportModal] = useState(false);
  const [importPhase, setImportPhase] = useState(1);
  const [importReview, setImportReview] = useState(1);
  const [importFile, setImportFile] = useState(null);
  const [importing, setImporting] = useState(false);
  const [importResult, setImportResult] = useState(null);
  const [importError, setImportError] = useState('');

  const REPORTS = [
    {
      id: 'comprehensive',
      name: 'Comprehensive CIE Evaluation Report (PDF)',
      desc: 'Official multi-page formatted academic marks report with college header, all student criteria scores, and signatures.',
      isPdf: true,
      badgeText: 'OFFICIAL PDF',
      endpoint: '/coordinator/reports/comprehensive-pdf',
      defaultFilename: 'PRMES_Comprehensive_Evaluation_Report.pdf',
      actionLabel: 'Download',
    },
    {
      id: 'csv',
      name: 'Student Review Marks & Criteria Export (CSV)',
      desc: 'Raw tabulated student-wise marks across all phases, review stages, and 4 criteria components.',
      isCsv: true,
      badgeText: 'DATA CSV',
      endpoint: '/coordinator/reports/export-csv',
      defaultFilename: 'PRMES_Marks_Export.csv',
      actionLabel: 'Download',
    },
    {
      id: 'prog',
      name: 'Project Progress Report',
      desc: 'Batch-wide stage completion percentages, milestone tracking, and pending milestones from live records.',
      isPdf: true,
      badgeText: 'PDF REPORT',
      endpoint: '/coordinator/reports/project-progress',
      defaultFilename: 'PRMES_Project_Progress_Report.pdf',
      actionLabel: 'Generate Report',
    },
    {
      id: 'guide',
      name: 'Guide Allocation Report',
      desc: 'Faculty guide workload, team allocations, saved domain preferences, and capacity slots.',
      isPdf: true,
      badgeText: 'PDF REPORT',
      endpoint: '/coordinator/reports/guide-allocation',
      defaultFilename: 'PRMES_Guide_Allocation_Report.pdf',
      actionLabel: 'Generate Report',
    },
    {
      id: 'review',
      name: 'Review Completion Rate Report',
      desc: 'Review stage completion rates, pending evaluations, and approved vs rejected submission records.',
      isPdf: true,
      badgeText: 'PDF REPORT',
      endpoint: '/coordinator/reports/review-completion',
      defaultFilename: 'PRMES_Review_Completion_Report.pdf',
      actionLabel: 'Generate Report',
    },
    {
      id: 'domain',
      name: 'Domain Distribution Report',
      desc: 'Categorized counts of project teams and student enrollment per academic domain.',
      isPdf: true,
      badgeText: 'PDF REPORT',
      endpoint: '/coordinator/reports/domain-distribution',
      defaultFilename: 'PRMES_Domain_Distribution_Report.pdf',
      actionLabel: 'Generate Report',
    },
  ];

  const handleAction = async (report) => {
    setNotice(null);
    setLoadingReport(report.id);
    try {
      const res = await downloadCoordinatorReportFile(report.endpoint, report.defaultFilename);
      if (res && res.success) {
        setNotice({
          type: 'success',
          text: `'${report.name}' generated and downloaded successfully (${res.filename}).`,
        });
      } else {
        setNotice({
          type: 'error',
          text: res?.message || `Failed to generate '${report.name}'.`,
        });
      }
    } catch (err) {
      setNotice({
        type: 'error',
        text: err?.message || `Failed to generate '${report.name}'. Please check backend logs.`,
      });
    } finally {
      setLoadingReport(null);
    }
  };

  const handleImportSubmit = async (e) => {
    e.preventDefault();
    setImportError('');
    setImportResult(null);

    if (!importFile) {
      setImportError('Please select a valid .xlsx Excel file.');
      return;
    }

    const formData = new FormData();
    formData.append('phase', importPhase);
    formData.append('review', importReview);
    formData.append('file', importFile);

    try {
      setImporting(true);
      const res = await importCoordinatorMarksExcel(formData);
      if (res && res.success) {
        setImportResult(res);
      } else {
        setImportError(res?.message || 'Failed to import Excel marks.');
      }
    } catch (err) {
      setImportError(err?.message || 'Error occurred while importing Excel marks.');
    } finally {
      setImporting(false);
    }
  };

  return (
    <div className="cd-card" id="reports">
      <div className="cd-card__head" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
        <h2 className="cd-card__title" style={{ margin: 0 }}>
          <PiFileText className="cd-card__title-icon" /> Academic Reports &amp; CIE Evaluation Analytics
        </h2>

        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <button
            className="gd-btn gd-btn-outline"
            style={{ padding: '6px 14px', fontSize: '12.5px', display: 'flex', alignItems: 'center', gap: '6px' }}
            onClick={() => {
              setShowImportModal(true);
              setImportResult(null);
              setImportError('');
            }}
          >
            <PiUploadSimple /> Import Marks (.xlsx)
          </button>

          <button
            className="gd-btn gd-btn-outline"
            style={{ padding: '6px 14px', fontSize: '12.5px', display: 'flex', alignItems: 'center', gap: '6px' }}
            onClick={() => handleAction(REPORTS[1])}
            disabled={loadingReport === REPORTS[1].id}
          >
            <PiFileCsv /> {loadingReport === REPORTS[1].id ? 'Exporting...' : 'Export CSV'}
          </button>

          <button
            className="gd-btn gd-btn-primary"
            style={{ padding: '6px 14px', fontSize: '12.5px', display: 'flex', alignItems: 'center', gap: '6px' }}
            onClick={() => handleAction(REPORTS[0])}
            disabled={loadingReport === REPORTS[0].id}
          >
            <PiDownloadSimple /> {loadingReport === REPORTS[0].id ? 'Generating...' : 'Official CIE PDF'}
          </button>
        </div>
      </div>

      {notice && (
        <div
          style={{
            padding: '10px 14px',
            borderRadius: 'var(--radius-sm)',
            background: notice.type === 'error' ? 'rgba(255, 98, 89, 0.12)' : 'rgba(52, 211, 153, 0.12)',
            border: notice.type === 'error' ? '1px solid rgba(255, 98, 89, 0.35)' : '1px solid rgba(52, 211, 153, 0.35)',
            color: notice.type === 'error' ? '#ff6259' : '#34d399',
            fontSize: '13px',
            marginBottom: '16px',
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
          }}
        >
          {notice.type === 'error' ? (
            <PiWarningCircle style={{ fontSize: '17px', flexShrink: 0 }} />
          ) : (
            <PiCheckCircle style={{ fontSize: '17px', flexShrink: 0 }} />
          )}
          <span>{notice.text}</span>
        </div>
      )}

      <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
        {REPORTS.map((rep) => {
          const isBusy = loadingReport === rep.id;
          return (
            <div key={rep.id} className="gd-doc-row" style={{ alignItems: 'center' }}>
              <div style={{ flex: 1 }}>
                <div style={{ fontWeight: 700, fontSize: '14.5px', color: 'var(--text-primary)', display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <span>{rep.name}</span>
                  {rep.isPdf && (
                    <span style={{ fontSize: '10px', background: 'rgba(56, 189, 248, 0.15)', color: 'var(--accent-cyan)', padding: '2px 6px', borderRadius: '4px', fontFamily: 'var(--font-mono)' }}>
                      {rep.badgeText}
                    </span>
                  )}
                  {rep.isCsv && (
                    <span style={{ fontSize: '10px', background: 'rgba(52, 211, 153, 0.15)', color: '#34d399', padding: '2px 6px', borderRadius: '4px', fontFamily: 'var(--font-mono)' }}>
                      {rep.badgeText}
                    </span>
                  )}
                </div>
                <div style={{ fontSize: '12.5px', color: 'var(--text-muted)', marginTop: '3px' }}>
                  {rep.desc}
                </div>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <button
                  className="gd-btn gd-btn-primary"
                  style={{ padding: '6px 14px', fontSize: '12px', display: 'flex', alignItems: 'center', gap: '6px' }}
                  onClick={() => handleAction(rep)}
                  disabled={isBusy}
                >
                  <PiDownloadSimple /> {isBusy ? 'Generating...' : rep.actionLabel}
                </button>
              </div>
            </div>
          );
        })}
      </div>

      {/* Excel Marks Import Modal */}
      {showImportModal && (
        <div className="sd-modal-backdrop" onClick={() => setShowImportModal(false)}>
          <div
            className="sd-modal"
            style={{ maxWidth: 540 }}
            onClick={(e) => e.stopPropagation()}
          >
            <button className="sd-modal__close" onClick={() => setShowImportModal(false)}>
              <PiX />
            </button>

            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '16px' }}>
              <PiUploadSimple style={{ color: 'var(--accent-cyan)', fontSize: 24 }} />
              <div>
                <h3 style={{ fontSize: '18px', fontWeight: 700, margin: 0, color: 'var(--text-primary)' }}>
                  Import Review Marks from Excel (.xlsx)
                </h3>
                <span style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>
                  Calculates criteria breakdown dynamically and updates MySQL student records.
                </span>
              </div>
            </div>

            {importError && (
              <div style={{ padding: '10px 14px', borderRadius: 'var(--radius-sm)', background: 'rgba(255, 98, 89, 0.12)', border: '1px solid rgba(255, 98, 89, 0.3)', color: '#ff6259', fontSize: '13px', marginBottom: '14px' }}>
                <PiWarningCircle style={{ verticalAlign: 'middle', marginRight: '6px' }} />
                {importError}
              </div>
            )}

            {importResult && (
              <div style={{ padding: '12px 14px', borderRadius: 'var(--radius-sm)', background: 'rgba(52, 211, 153, 0.12)', border: '1px solid rgba(52, 211, 153, 0.3)', color: '#34d399', fontSize: '13px', marginBottom: '14px' }}>
                <div style={{ fontWeight: 700, marginBottom: '4px' }}>
                  <PiCheckCircle style={{ verticalAlign: 'middle', marginRight: '6px' }} />
                  {importResult.message}
                </div>
                {importResult.matched_students?.length > 0 && (
                  <div style={{ fontSize: '12px', color: 'var(--text-secondary)', marginTop: '6px' }}>
                    Updated Students: {importResult.matched_students.slice(0, 5).join(', ')}
                    {importResult.matched_students.length > 5 ? ` and ${importResult.matched_students.length - 5} more...` : ''}
                  </div>
                )}
              </div>
            )}

            <form onSubmit={handleImportSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                <div>
                  <label style={{ display: 'block', marginBottom: '6px', fontSize: '11.5px', fontFamily: 'var(--font-mono)', textTransform: 'uppercase', color: 'var(--text-muted)' }}>
                    Phase Number *
                  </label>
                  <select
                    value={importPhase}
                    onChange={(e) => setImportPhase(parseInt(e.target.value))}
                    style={{ width: '100%', padding: '8px 12px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-canvas)', border: '1px solid var(--border-hairline-strong)', color: 'var(--text-primary)', outline: 'none' }}
                  >
                    <option value={1}>Phase 1 (Review 1 &amp; 2)</option>
                    <option value={2}>Phase 2 (Review 1 &amp; 2)</option>
                  </select>
                </div>

                <div>
                  <label style={{ display: 'block', marginBottom: '6px', fontSize: '11.5px', fontFamily: 'var(--font-mono)', textTransform: 'uppercase', color: 'var(--text-muted)' }}>
                    Review Number *
                  </label>
                  <select
                    value={importReview}
                    onChange={(e) => setImportReview(parseInt(e.target.value))}
                    style={{ width: '100%', padding: '8px 12px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-canvas)', border: '1px solid var(--border-hairline-strong)', color: 'var(--text-primary)', outline: 'none' }}
                  >
                    <option value={1}>Review 1</option>
                    <option value={2}>Review 2</option>
                  </select>
                </div>
              </div>

              <div>
                <label style={{ display: 'block', marginBottom: '6px', fontSize: '11.5px', fontFamily: 'var(--font-mono)', textTransform: 'uppercase', color: 'var(--text-muted)' }}>
                  Excel File (.xlsx) *
                </label>
                <input
                  type="file"
                  accept=".xlsx"
                  onChange={(e) => setImportFile(e.target.files[0])}
                  required
                  style={{ width: '100%', padding: '8px 12px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-canvas)', border: '1px solid var(--border-hairline-strong)', color: 'var(--text-primary)', outline: 'none', fontSize: '13px' }}
                />
                <span style={{ display: 'block', fontSize: '11.5px', color: 'var(--text-muted)', marginTop: '4px' }}>
                  Accepted columns: Student Name, USN/Seat No, Total Marks, or Individual Criteria columns.
                </span>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '10px' }}>
                <button
                  type="button"
                  className="gd-btn gd-btn-outline"
                  onClick={() => setShowImportModal(false)}
                >
                  Close
                </button>
                <button
                  type="submit"
                  className="gd-btn gd-btn-primary"
                  disabled={importing}
                >
                  {importing ? 'Importing Marks...' : 'Upload & Process Marks'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
