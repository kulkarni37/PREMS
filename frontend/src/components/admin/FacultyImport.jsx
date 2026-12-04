import { useState } from 'react';
import { motion } from 'framer-motion';
import {
  PiUploadSimple,
  PiFileCsv,
  PiCheckCircle,
  PiInfo,
  PiWarningCircle,
  PiDownloadSimple,
  PiEnvelopeSimple,
  PiArrowsClockwise,
} from 'react-icons/pi';
import { importAdminFaculty, resendAdminFacultyCredentials } from '../../services/api';

function escapeCsvCell(val) {
  const s = String(val ?? '');
  const safe = /^[=+\-@\t\r]/.test(s) ? `'${s}` : s;
  return `"${safe.replace(/"/g, '""')}"`;
}

export default function FacultyImport() {
  const [selectedFile, setSelectedFile] = useState(null);
  const [importing, setImporting] = useState(false);
  const [importResult, setImportResult] = useState(null);
  const [notice, setNotice] = useState({ type: '', text: '' });
  const [resendingId, setResendingId] = useState(null);

  const handleFileSelect = (e) => {
    const file = e.target.files[0];
    if (file) {
      setSelectedFile(file);
      setNotice({ type: '', text: '' });
    }
  };

  const handleImportSubmit = async (e) => {
    e.preventDefault();
    if (!selectedFile) return;

    const formData = new FormData();
    formData.append('file', selectedFile);
    setNotice({ type: '', text: '' });
    setImportResult(null);

    try {
      setImporting(true);
      const res = await importAdminFaculty(formData);
      if (res && res.success) {
        setImportResult(res);
        const hasIssues =
          (res.stats?.invalidRecords || 0) > 0 || (res.stats?.emailsFailed || 0) > 0;
        setNotice({
          type: hasIssues ? 'warning' : 'success',
          text: res.message || `Successfully processed '${selectedFile.name}'.`,
        });
      } else {
        if (res) setImportResult(res);
        setNotice({
          type: 'error',
          text: res?.message || 'Faculty import failed.',
        });
      }
    } catch (err) {
      if (err && (err.detectedColumns || err.missingColumns)) {
        setImportResult(err);
      }
      setNotice({
        type: 'error',
        text: err?.message || `Failed to import '${selectedFile.name}'.`,
      });
    } finally {
      setImporting(false);
    }
  };

  const handleResendEmail = async (failureRow) => {
    if (!failureRow?.userId) return;
    setResendingId(failureRow.userId);
    try {
      const res = await resendAdminFacultyCredentials(failureRow.userId);
      if (res && res.success && res.email_sent) {
        setImportResult((prev) => {
          if (!prev) return prev;
          const remainingFailures = (prev.emailFailures || []).filter(
            (f) => f.userId !== failureRow.userId
          );
          const updatedCreated = (prev.createdAccounts || []).map((acc) =>
            acc.userId === failureRow.userId ? { ...acc, emailStatus: 'Sent' } : acc
          );
          return {
            ...prev,
            stats: {
              ...(prev.stats || {}),
              emailsSent: (prev.stats?.emailsSent || 0) + 1,
              emailsFailed: Math.max(0, (prev.stats?.emailsFailed || 1) - 1),
            },
            emailFailures: remainingFailures,
            createdAccounts: updatedCreated,
          };
        });
        setNotice({
          type: 'success',
          text: res.message || `Credentials resent successfully to ${failureRow.email}.`,
        });
      }
    } catch (err) {
      setNotice({
        type: 'error',
        text: err?.message || `Failed to resend email to ${failureRow.email}.`,
      });
    } finally {
      setResendingId(null);
    }
  };

  const handleDownloadErrorReport = () => {
    if (!importResult) return;
    const rows = [
      ['Row Number', 'Issue Type', 'Faculty Name', 'Email', 'Department', 'Reason'],
    ];

    (importResult.invalidRows || []).forEach((r) => {
      rows.push([
        r.rowNumber,
        'Validation Error',
        r.fullName || '',
        r.email || '',
        r.department || '',
        r.reason || '',
      ]);
    });

    (importResult.emailFailures || []).forEach((f) => {
      rows.push([
        f.rowNumber,
        'Email Delivery Failed',
        f.fullName || '',
        f.email || '',
        f.department || '',
        f.reason || '',
      ]);
    });

    const csvContent = rows.map((r) => r.map(escapeCsvCell).join(',')).join('\r\n');
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'faculty_import_error_report.csv';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const importStats = importResult?.stats || null;
  const invalidRows = Array.isArray(importResult?.invalidRows) ? importResult.invalidRows : [];
  const emailFailures = Array.isArray(importResult?.emailFailures) ? importResult.emailFailures : [];
  const createdAccounts = Array.isArray(importResult?.createdAccounts) ? importResult.createdAccounts : [];
  const updatedAccounts = Array.isArray(importResult?.updatedAccounts) ? importResult.updatedAccounts : [];

  const noticeColors =
    notice.type === 'error'
      ? { bg: 'rgba(255, 98, 89, 0.12)', border: '#ff6259', color: '#ff6259' }
      : notice.type === 'warning'
      ? { bg: 'rgba(242, 169, 59, 0.12)', border: 'var(--accent-amber)', color: 'var(--accent-amber)' }
      : { bg: 'rgba(45, 212, 120, 0.12)', border: '#2dd478', color: '#2dd478' };

  return (
    <div className="ad-card" id="import">
      <div className="ad-card__head">
        <h2 className="ad-card__title">
          <PiUploadSimple className="ad-card__title-icon" /> Import Faculty Roster (Google Form Excel / CSV)
        </h2>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '10px 14px', background: 'var(--accent-cyan-soft)', border: '1px solid var(--border-hairline-strong)', borderRadius: 'var(--radius-sm)', color: 'var(--accent-cyan)', fontSize: '13px', marginBottom: '20px' }}>
        <PiInfo style={{ fontSize: 18, flexShrink: 0 }} />
        <span>Faculty registration is closed to the public. Upload the exported Google Form CSV/XLSX containing Faculty Name, Email Address, Employee ID, Department, Designation, Specialization, and Team Capacity.</span>
      </div>

      {notice.text && (
        <div
          style={{
            padding: '10px 14px',
            borderRadius: 'var(--radius-sm)',
            background: noticeColors.bg,
            border: `1px solid ${noticeColors.border}`,
            color: noticeColors.color,
            fontSize: '13px',
            marginBottom: '20px',
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
          }}
        >
          {notice.type === 'error' || notice.type === 'warning' ? <PiWarningCircle style={{ fontSize: 18, flexShrink: 0 }} /> : <PiCheckCircle style={{ fontSize: 18, flexShrink: 0 }} />}
          <span>{notice.text}</span>
        </div>
      )}

      {/* File Dropzone */}
      <form onSubmit={handleImportSubmit}>
        <div
          className="ad-import-dropzone"
          onClick={() => document.getElementById('facultyFileInput')?.click()}
        >
          <input
            id="facultyFileInput"
            type="file"
            accept=".csv,.xlsx,.xlsm"
            style={{ display: 'none' }}
            onChange={handleFileSelect}
          />
          <div className="ad-import-icon">
            <PiFileCsv />
          </div>
          <div>
            <div style={{ fontWeight: 700, fontSize: '15px', color: 'var(--text-primary)' }}>
              {selectedFile ? selectedFile.name : 'Click or Drag & Drop Faculty Excel/CSV File'}
            </div>
            <div style={{ fontSize: '12.5px', color: 'var(--text-muted)', marginTop: '4px' }}>
              Supported Formats: .CSV, .XLSX (Max file size: 10MB)
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '16px' }}>
          <motion.button
            type="submit"
            className="gd-btn gd-btn-primary"
            disabled={!selectedFile || importing}
            whileHover={{ y: -2 }}
            whileTap={{ scale: 0.98 }}
          >
            <PiUploadSimple /> {importing ? 'Processing Import...' : 'Import Faculty Roster'}
          </motion.button>
        </div>
      </form>

      {/* Import Result Summary Cards */}
      {importStats && (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '12px', marginTop: '24px' }}>
            <div style={{ padding: '14px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', textAlign: 'center' }}>
              <div style={{ fontSize: '11px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>Records Found</div>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: '20px', fontWeight: 700, marginTop: '2px' }}>{importStats.recordsFound}</div>
            </div>
            <div style={{ padding: '14px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', textAlign: 'center' }}>
              <div style={{ fontSize: '11px', color: '#2dd478', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>New Faculty Created</div>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: '20px', fontWeight: 700, color: '#2dd478', marginTop: '2px' }}>{importStats.newFaculty}</div>
            </div>
            <div style={{ padding: '14px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', textAlign: 'center' }}>
              <div style={{ fontSize: '11px', color: 'var(--accent-cyan)', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>Profiles Updated</div>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: '20px', fontWeight: 700, color: 'var(--accent-cyan)', marginTop: '2px' }}>{importStats.updatedFaculty}</div>
            </div>
            <div style={{ padding: '14px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', textAlign: 'center' }}>
              <div style={{ fontSize: '11px', color: 'var(--accent-amber)', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>Invalid Records</div>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: '20px', fontWeight: 700, color: 'var(--accent-amber)', marginTop: '2px' }}>{importStats.invalidRecords}</div>
            </div>
            <div style={{ padding: '14px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', textAlign: 'center' }}>
              <div style={{ fontSize: '11px', color: '#38bdf8', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>Emails Sent</div>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: '20px', fontWeight: 700, color: '#38bdf8', marginTop: '2px' }}>{importStats.emailsSent ?? 0}</div>
            </div>
            <div style={{ padding: '14px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', textAlign: 'center' }}>
              <div style={{ fontSize: '11px', color: '#ff6259', fontFamily: 'var(--font-mono)', textTransform: 'uppercase' }}>Email Failures</div>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: '20px', fontWeight: 700, color: '#ff6259', marginTop: '2px' }}>{importStats.emailsFailed ?? 0}</div>
            </div>
          </div>

          {(invalidRows.length > 0 || emailFailures.length > 0) && (
            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '14px' }}>
              <button
                type="button"
                className="gd-btn gd-btn-outline"
                style={{ padding: '6px 14px', fontSize: '12.5px' }}
                onClick={handleDownloadErrorReport}
              >
                <PiDownloadSimple /> Download Error Report (.CSV)
              </button>
            </div>
          )}
        </>
      )}

      {/* Validation Error Breakdown */}
      {invalidRows.length > 0 && (
        <div style={{ marginTop: '18px', borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '14px' }}>
          <h3 style={{ margin: '0 0 10px', fontSize: '14px', fontWeight: 700, color: 'var(--accent-amber)' }}>
            Validation Errors ({invalidRows.length})
          </h3>
          <div className="cd-table-container">
            <table className="cd-table">
              <thead>
                <tr>
                  <th>Row #</th>
                  <th>Name</th>
                  <th>Email</th>
                  <th>Department</th>
                  <th>Validation Error Reason</th>
                </tr>
              </thead>
              <tbody>
                {invalidRows.map((r, idx) => (
                  <tr key={`inv-${r.rowNumber}-${idx}`}>
                    <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 700 }}>Row {r.rowNumber}</td>
                    <td>{r.fullName}</td>
                    <td style={{ color: 'var(--text-secondary)' }}>{r.email}</td>
                    <td>{r.department}</td>
                    <td style={{ color: '#ff6259', fontSize: '12.5px' }}>{r.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Email Delivery Failures with Safe Resend */}
      {emailFailures.length > 0 && (
        <div style={{ marginTop: '18px', borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '14px' }}>
          <h3 style={{ margin: '0 0 10px', fontSize: '14px', fontWeight: 700, color: '#ff6259', display: 'flex', alignItems: 'center', gap: '6px' }}>
            <PiEnvelopeSimple /> Accounts Created — Email Delivery Failed ({emailFailures.length})
          </h3>
          <div className="cd-table-container">
            <table className="cd-table">
              <thead>
                <tr>
                  <th>Row #</th>
                  <th>Faculty Name</th>
                  <th>Email</th>
                  <th>SMTP Error</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {emailFailures.map((f) => (
                  <tr key={`fail-${f.userId}`}>
                    <td style={{ fontFamily: 'var(--font-mono)' }}>Row {f.rowNumber}</td>
                    <td style={{ fontWeight: 600 }}>{f.fullName}</td>
                    <td style={{ color: 'var(--text-secondary)' }}>{f.email}</td>
                    <td style={{ color: '#ff6259', fontSize: '12.5px' }}>{f.reason}</td>
                    <td>
                      <button
                        type="button"
                        className="gd-btn gd-btn-outline"
                        style={{ padding: '4px 10px', fontSize: '11.5px' }}
                        disabled={resendingId === f.userId}
                        onClick={() => handleResendEmail(f)}
                      >
                        <PiArrowsClockwise /> {resendingId === f.userId ? 'Sending...' : 'Resend Email'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Created / Updated Accounts Summary */}
      {(createdAccounts.length > 0 || updatedAccounts.length > 0) && (
        <div style={{ marginTop: '18px', borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '14px' }}>
          <h3 style={{ margin: '0 0 10px', fontSize: '14px', fontWeight: 700, color: '#2dd478' }}>
            Imported Faculty Accounts ({createdAccounts.length + updatedAccounts.length})
          </h3>
          <div className="cd-table-container">
            <table className="cd-table">
              <thead>
                <tr>
                  <th>Row #</th>
                  <th>Name</th>
                  <th>Email</th>
                  <th>Employee ID</th>
                  <th>Department</th>
                  <th>Status</th>
                  <th>Email Status</th>
                </tr>
              </thead>
              <tbody>
                {createdAccounts.map((acc) => (
                  <tr key={`cr-${acc.userId}`}>
                    <td style={{ fontFamily: 'var(--font-mono)' }}>Row {acc.rowNumber}</td>
                    <td style={{ fontWeight: 600 }}>{acc.fullName}</td>
                    <td style={{ color: 'var(--text-secondary)' }}>{acc.email}</td>
                    <td style={{ fontFamily: 'var(--font-mono)' }}>{acc.employeeId || '—'}</td>
                    <td>{acc.department}</td>
                    <td><span className="sd-doc-status-pill sd-doc-status-pill--approved">Created</span></td>
                    <td>
                      <span className={`sd-doc-status-pill ${acc.emailStatus === 'Sent' ? 'sd-doc-status-pill--approved' : 'sd-urgency-pill--overdue'}`}>
                        {acc.emailStatus}
                      </span>
                    </td>
                  </tr>
                ))}
                {updatedAccounts.map((acc) => (
                  <tr key={`up-${acc.userId}`}>
                    <td style={{ fontFamily: 'var(--font-mono)' }}>Row {acc.rowNumber}</td>
                    <td style={{ fontWeight: 600 }}>{acc.fullName}</td>
                    <td style={{ color: 'var(--text-secondary)' }}>{acc.email}</td>
                    <td style={{ fontFamily: 'var(--font-mono)' }}>{acc.employeeId || '—'}</td>
                    <td>{acc.department}</td>
                    <td><span className="sd-doc-status-pill sd-doc-status-pill--pending">Updated</span></td>
                    <td>
                      <span className="sd-doc-status-pill sd-doc-status-pill--pending">{acc.emailStatus}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
