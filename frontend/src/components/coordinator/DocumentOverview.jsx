import { useState } from 'react';
import { PiFolderSimple, PiFilePdf, PiCheckCircle, PiEyeBold, PiChalkboardTeacher } from 'react-icons/pi';
import { openDocumentPreview } from '../../services/api';

export default function DocumentOverview({
  documents = [],
  metrics = null,
  onSelectTeam,
  onRefresh
}) {
  const list = Array.isArray(documents) ? documents : [];

  // Dynamic statistics matching actual database records
  const subCount = metrics?.submitted ?? list.length;
  const pendCount =
    metrics?.pending ??
    list.filter(
      (d) =>
        (d.status || '').toUpperCase() === 'SUBMITTED' ||
        (d.status || '').toUpperCase() === 'PENDING'
    ).length;
  const underReviewCount =
    metrics?.underReview ??
    list.filter((d) => (d.status || '').toUpperCase() === 'UNDER_REVIEW').length;
  const appCount =
    metrics?.approved ??
    list.filter(
      (d) =>
        (d.status || '').toUpperCase() === 'APPROVED' ||
        (d.status || '').toUpperCase() === 'COMPLETED'
    ).length;
  const rejCount =
    metrics?.rejected ??
    list.filter(
      (d) =>
        (d.status || '').toUpperCase() === 'REJECTED' ||
        (d.status || '').toUpperCase() === 'CHANGES_REQUESTED'
    ).length;

  const handleViewSubmission = async (doc) => {
    const res = await openDocumentPreview(doc);
    if (!res.ok) {
      alert(res.message || 'Document submission file could not be opened.');
    }
  };

  const renderStatusBadge = (status) => {
    const s = (status || 'SUBMITTED').toUpperCase();
    if (s === 'APPROVED' || s === 'COMPLETED') {
      return (
        <span
          className="sd-status-badge"
          style={{
            background: 'rgba(45, 212, 120, 0.1)',
            color: '#2dd478',
            border: '1px solid rgba(45, 212, 120, 0.3)'
          }}
        >
          APPROVED
        </span>
      );
    }
    if (s === 'REJECTED' || s === 'CHANGES_REQUESTED') {
      return (
        <span
          className="sd-status-badge"
          style={{
            background: 'rgba(239, 68, 68, 0.1)',
            color: '#f87171',
            border: '1px solid rgba(239, 68, 68, 0.3)'
          }}
        >
          REJECTED
        </span>
      );
    }
    if (s === 'UNDER_REVIEW') {
      return (
        <span
          className="sd-status-badge"
          style={{
            background: 'var(--accent-cyan-soft)',
            color: 'var(--accent-cyan)',
            border: '1px solid var(--accent-cyan)'
          }}
        >
          UNDER REVIEW
        </span>
      );
    }
    return (
      <span
        className="sd-status-badge"
        style={{
          background: 'var(--accent-amber-soft)',
          color: 'var(--accent-amber)',
          border: '1px solid var(--accent-amber)'
        }}
      >
        PENDING REVIEW
      </span>
    );
  };

  return (
    <div className="cd-card" id="documents">
      <div className="cd-card__head">
        <h2 className="cd-card__title">
          <PiFolderSimple className="cd-card__title-icon" /> Document Submission Overview
        </h2>
        <span className="cd-header__breadcrumb" style={{ color: 'var(--text-muted)' }}>
          {appCount} Approved • {pendCount} Pending Actions
        </span>
      </div>

      {/* Document Metrics Breakdown */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(5, 1fr)',
          gap: '12px',
          marginBottom: '20px'
        }}
      >
        <div
          style={{
            padding: '12px 14px',
            borderRadius: 'var(--radius-sm)',
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-hairline)',
            textAlign: 'center'
          }}
        >
          <div
            style={{
              fontSize: '10.5px',
              color: 'var(--text-muted)',
              fontFamily: 'var(--font-mono)',
              textTransform: 'uppercase'
            }}
          >
            Submitted
          </div>
          <div
            style={{
              fontFamily: 'var(--font-display)',
              fontSize: '18px',
              fontWeight: 700,
              marginTop: '2px'
            }}
          >
            {subCount} Files
          </div>
        </div>

        <div
          style={{
            padding: '12px 14px',
            borderRadius: 'var(--radius-sm)',
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-hairline)',
            textAlign: 'center'
          }}
        >
          <div
            style={{
              fontSize: '10.5px',
              color: 'var(--accent-amber)',
              fontFamily: 'var(--font-mono)',
              textTransform: 'uppercase'
            }}
          >
            Pending
          </div>
          <div
            style={{
              fontFamily: 'var(--font-display)',
              fontSize: '18px',
              fontWeight: 700,
              color: 'var(--accent-amber)',
              marginTop: '2px'
            }}
          >
            {pendCount} Files
          </div>
        </div>

        <div
          style={{
            padding: '12px 14px',
            borderRadius: 'var(--radius-sm)',
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-hairline)',
            textAlign: 'center'
          }}
        >
          <div
            style={{
              fontSize: '10.5px',
              color: 'var(--accent-cyan)',
              fontFamily: 'var(--font-mono)',
              textTransform: 'uppercase'
            }}
          >
            Under Review
          </div>
          <div
            style={{
              fontFamily: 'var(--font-display)',
              fontSize: '18px',
              fontWeight: 700,
              color: 'var(--accent-cyan)',
              marginTop: '2px'
            }}
          >
            {underReviewCount} Files
          </div>
        </div>

        <div
          style={{
            padding: '12px 14px',
            borderRadius: 'var(--radius-sm)',
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-hairline)',
            textAlign: 'center'
          }}
        >
          <div
            style={{
              fontSize: '10.5px',
              color: '#2dd478',
              fontFamily: 'var(--font-mono)',
              textTransform: 'uppercase'
            }}
          >
            Approved
          </div>
          <div
            style={{
              fontFamily: 'var(--font-display)',
              fontSize: '18px',
              fontWeight: 700,
              color: '#2dd478',
              marginTop: '2px'
            }}
          >
            {appCount} Files
          </div>
        </div>

        <div
          style={{
            padding: '12px 14px',
            borderRadius: 'var(--radius-sm)',
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-hairline)',
            textAlign: 'center'
          }}
        >
          <div
            style={{
              fontSize: '10.5px',
              color: 'var(--text-muted)',
              fontFamily: 'var(--font-mono)',
              textTransform: 'uppercase'
            }}
          >
            Rejected
          </div>
          <div
            style={{
              fontFamily: 'var(--font-display)',
              fontSize: '18px',
              fontWeight: 700,
              marginTop: '2px'
            }}
          >
            {rejCount} Files
          </div>
        </div>
      </div>

      {/* Submissions List or Empty State */}
      {list.length === 0 ? (
        <div className="gd-empty-state">
          <div className="gd-empty-state__icon">
            <PiCheckCircle />
          </div>
          <h3
            style={{
              fontFamily: 'var(--font-display)',
              fontSize: '17px',
              fontWeight: 600,
              margin: 0
            }}
          >
            No document submissions available yet.
          </h3>
          <p
            style={{
              fontSize: '13.5px',
              color: 'var(--text-secondary)',
              margin: '4px 0 0 0'
            }}
          >
            All project document submissions (synopsis, reports, presentations) will appear here once uploaded by student teams.
          </p>
        </div>
      ) : (
        <div className="gd-doc-table">
          {list.map((d) => {
            const isPpt = (d.docType || '').toLowerCase().includes('ppt');
            return (
              <div key={d.id} className="gd-doc-row">
                <div className="gd-doc-info">
                  {isPpt ? (
                    <PiChalkboardTeacher style={{ fontSize: 26, color: 'var(--accent-cyan)' }} />
                  ) : (
                    <PiFilePdf style={{ fontSize: 26, color: 'var(--accent-cyan)' }} />
                  )}
                  <div>
                    <div
                      style={{
                        fontWeight: 700,
                        fontSize: '14.5px',
                        color: 'var(--text-primary)'
                      }}
                    >
                      {d.title}
                    </div>
                    <div
                      style={{
                        fontSize: '12.5px',
                        color: 'var(--accent-cyan)',
                        marginTop: '2px'
                      }}
                    >
                      Team:{' '}
                      <strong
                        style={{
                          cursor: onSelectTeam ? 'pointer' : 'default',
                          textDecoration: onSelectTeam ? 'underline' : 'none'
                        }}
                        onClick={() =>
                          onSelectTeam &&
                          onSelectTeam({
                            team_id: d.teamId,
                            id: d.raw_team_id,
                            title: d.title
                          })
                        }
                        title="Click to view team details"
                      >
                        {d.teamId}
                      </strong>{' '}
                      • Type: {d.docType}
                    </div>
                    <div
                      style={{
                        fontSize: '11.5px',
                        color: 'var(--text-muted)',
                        marginTop: '2px'
                      }}
                    >
                      Submitted Date: {d.date}
                      {d.submitted_by && ` • By: ${d.submitted_by}`}
                    </div>
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                  {renderStatusBadge(d.status)}
                  <button
                    className="gd-btn gd-btn-outline"
                    style={{ padding: '5px 12px', fontSize: '12px' }}
                    onClick={() => handleViewSubmission(d)}
                    title={`Open ${d.fileName || 'uploaded document'}`}
                  >
                    <PiEyeBold /> View Submission
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
