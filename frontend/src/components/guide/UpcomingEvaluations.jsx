import { useState, useMemo } from 'react';
import { motion } from 'framer-motion';
import {
  PiStarBold,
  PiCalendarBlank,
  PiCheckCircle,
  PiClock,
  PiLock,
  PiNotePencil,
  PiFilePdf,
  PiDownloadSimple,
  PiSparkle,
  PiWarningCircle
} from 'react-icons/pi';
import { openDocumentPreview } from '../../services/api';

export default function UpcomingEvaluations({ evaluations = [], onOpenEvalModal }) {
  const evalList = Array.isArray(evaluations) ? evaluations : [];

  // Group evaluations by team
  const teamsMap = useMemo(() => {
    const map = {};
    evalList.forEach((item) => {
      const tId = item.teamId || `TEAM-${item.team_id || 'DEFAULT'}`;
      if (!map[tId]) {
        map[tId] = {
          teamId: tId,
          teamTitle: item.teamTitle || 'Project Team',
          items: [],
          isProjectCompleted: false
        };
      }
      map[tId].items.push(item);
      if (item.is_project_completed) {
        map[tId].isProjectCompleted = true;
      }
    });
    return map;
  }, [evalList]);

  const teamKeys = Object.keys(teamsMap);
  const [selectedTeamKey, setSelectedTeamKey] = useState(teamKeys[0] || null);

  // Synchronize active team if selected key is not in map
  const activeKey = teamKeys.includes(selectedTeamKey) ? selectedTeamKey : (teamKeys[0] || null);
  const activeTeam = activeKey ? teamsMap[activeKey] : null;

  if (evalList.length === 0 || !activeTeam) {
    return (
      <div className="gd-card" id="evaluations">
        <div className="gd-card__head">
          <h2 className="gd-card__title">
            <PiStarBold className="gd-card__title-icon" /> Upcoming &amp; Completed Evaluations
          </h2>
        </div>
        <div className="gd-empty-state">
          <div className="gd-empty-state__icon">
            <PiCheckCircle />
          </div>
          <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '17px', fontWeight: 600, color: 'var(--text-primary)', margin: 0 }}>
            No evaluations scheduled yet.
          </h3>
          <p style={{ fontSize: '13.5px', color: 'var(--text-secondary)', margin: 0 }}>
            Allocated teams and phase review stages will appear here sequentially.
          </p>
        </div>
      </div>
    );
  }

  const teamItems = activeTeam.items;
  const phase1Items = teamItems.filter((it) => it.phase_number === 1);
  const phase2Items = teamItems.filter((it) => it.phase_number === 2);

  // Sort reviews within each phase by review_number
  phase1Items.sort((a, b) => a.review_number - b.review_number);
  phase2Items.sort((a, b) => a.review_number - b.review_number);

  // Check if project is completely evaluated: ALL 4 reviews must have approved docs AND completed non-zero marks
  const isAllApproved =
    teamItems.length >= 4 &&
    teamItems.every(
      (it) => Boolean(it.marks_completed && it.document_approved && it.marks !== null && Number(it.marks) > 0)
    );
  const showCompletedCelebration = Boolean(isAllApproved && activeTeam.isProjectCompleted);

  const DEFAULT_CRITERIA = [
    { name: 'Project Report / Document Quality', db_field: 'criteria1', max_marks: 50 },
    { name: 'Project Presentation', db_field: 'criteria2', max_marks: 25 },
    { name: 'Question and Answer (Viva)', db_field: 'criteria3', max_marks: 25 }
  ];

  const renderStatusBadge = (status) => {
    const norm = String(status || '').toUpperCase();
    if (norm === 'EVALUATION COMPLETED' || norm === 'COMPLETED') {
      return (
        <span
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '5px',
            padding: '4px 10px',
            borderRadius: '999px',
            fontSize: '11px',
            fontWeight: 700,
            fontFamily: 'var(--font-mono)',
            background: 'rgba(45, 212, 120, 0.15)',
            border: '1px solid #2dd478',
            color: '#2dd478',
            textTransform: 'uppercase'
          }}
        >
          <PiCheckCircle style={{ fontSize: '14px' }} /> EVALUATION COMPLETED
        </span>
      );
    }
    if (norm === 'MARKS ALLOCATION PENDING' || norm === 'DOCUMENT_APPROVED') {
      return (
        <span
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '5px',
            padding: '4px 10px',
            borderRadius: '999px',
            fontSize: '11px',
            fontWeight: 700,
            fontFamily: 'var(--font-mono)',
            background: 'rgba(255, 171, 0, 0.16)',
            border: '1px solid #ffab00',
            color: '#ffab00',
            textTransform: 'uppercase'
          }}
        >
          <PiClock style={{ fontSize: '14px' }} /> Marks Allocation Pending
        </span>
      );
    }
    if (norm.includes('PENDING') || norm.includes('SUBMITTED')) {
      return (
        <span
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '5px',
            padding: '4px 10px',
            borderRadius: '999px',
            fontSize: '11px',
            fontWeight: 700,
            fontFamily: 'var(--font-mono)',
            background: 'rgba(255, 171, 0, 0.16)',
            border: '1px solid #ffab00',
            color: '#ffab00',
            textTransform: 'uppercase',
            boxShadow: '0 0 10px rgba(255, 171, 0, 0.2)'
          }}
        >
          <PiClock style={{ fontSize: '14px' }} /> PENDING APPROVAL
        </span>
      );
    }
    if (norm.includes('REJECT') || norm.includes('CHANGES')) {
      return (
        <span
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '5px',
            padding: '4px 10px',
            borderRadius: '999px',
            fontSize: '11px',
            fontWeight: 700,
            fontFamily: 'var(--font-mono)',
            background: 'rgba(255, 98, 89, 0.15)',
            border: '1px solid #ff6259',
            color: '#ff6259',
            textTransform: 'uppercase'
          }}
        >
          <PiWarningCircle style={{ fontSize: '14px' }} /> REJECTED
        </span>
      );
    }
    if (norm === 'OPEN') {
      return (
        <span
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '5px',
            padding: '4px 10px',
            borderRadius: '999px',
            fontSize: '11px',
            fontWeight: 700,
            fontFamily: 'var(--font-mono)',
            background: 'rgba(0, 229, 255, 0.15)',
            border: '1px solid var(--accent-cyan)',
            color: 'var(--accent-cyan)',
            textTransform: 'uppercase'
          }}
        >
          <span
            style={{
              width: 7,
              height: 7,
              borderRadius: '50%',
              background: 'var(--accent-cyan)',
              display: 'inline-block',
              boxShadow: '0 0 6px var(--accent-cyan)'
            }}
          />
          OPEN
        </span>
      );
    }
    // Default LOCKED
    return (
      <span
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          gap: '5px',
          padding: '4px 10px',
          borderRadius: '999px',
          fontSize: '11px',
          fontWeight: 700,
          fontFamily: 'var(--font-mono)',
          background: 'rgba(148, 163, 184, 0.1)',
          border: '1px solid rgba(148, 163, 184, 0.25)',
          color: 'var(--text-muted)',
          textTransform: 'uppercase'
        }}
      >
        <PiLock style={{ fontSize: '13px' }} /> LOCKED
      </span>
    );
  };

  const renderReviewCard = (item) => {
    const statusNorm = String(item.display_status || '').toUpperCase();
    const isCompleted = Boolean(
      item.marks_completed &&
      item.document_approved &&
      item.marks !== null &&
      item.marks !== undefined &&
      Number(item.marks) > 0
    );
    const isMarksPending = !isCompleted && (
      statusNorm === 'MARKS ALLOCATION PENDING' ||
      Boolean(item.document_approved && item.status !== 'LOCKED' && !statusNorm.includes('REJECT'))
    );
    const isPendingDocApproval = !isCompleted && !isMarksPending && (
      statusNorm === 'PENDING APPROVAL' || statusNorm === 'SUBMITTED'
    );
    const isRejected = !isCompleted && !isMarksPending && (
      statusNorm.includes('REJECT') || statusNorm.includes('CHANGES')
    );
    const isOpen = !isCompleted && !isMarksPending && !isPendingDocApproval && !isRejected && statusNorm === 'OPEN';
    const isLocked = statusNorm === 'LOCKED' || (!isCompleted && !isMarksPending && !isPendingDocApproval && !isRejected && !isOpen);
    const submittedDocs = Array.isArray(item.submitted_documents) ? item.submitted_documents : [];
    const savedStudentMarks = isCompleted && Array.isArray(item.student_marks) ? item.student_marks : [];
    const stageCriteria = Array.isArray(item.criteria) && item.criteria.length >= 3 ? item.criteria : DEFAULT_CRITERIA;
    const isPendingAction = isMarksPending || isPendingDocApproval;

    return (
      <div
        key={item.id || `${item.phase_number}-${item.review_number}`}
        style={{
          padding: '18px 20px',
          borderRadius: 'var(--radius-sm)',
          background: isCompleted
            ? 'rgba(45, 212, 120, 0.04)'
            : isPendingAction
            ? 'rgba(255, 171, 0, 0.05)'
            : isRejected
            ? 'rgba(255, 98, 89, 0.04)'
            : isOpen
            ? 'rgba(0, 229, 255, 0.04)'
            : 'var(--bg-surface)',
          border: isPendingAction
            ? '1px solid #ffab00'
            : isCompleted
            ? '1px solid rgba(45, 212, 120, 0.3)'
            : isRejected
            ? '1px solid #ff6259'
            : isOpen
            ? '1px solid var(--accent-cyan)'
            : '1px solid var(--border-hairline)',
          boxShadow: isPendingAction
            ? '0 0 16px -4px rgba(255, 171, 0, 0.2)'
            : isOpen
            ? '0 0 16px -4px rgba(0, 229, 255, 0.15)'
            : 'none',
          display: 'flex',
          flexDirection: 'column',
          gap: '14px',
          transition: 'all 0.25s ease'
        }}
      >
        {/* Top Header of Card */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '10px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
            <div
              style={{
                width: 38,
                height: 38,
                borderRadius: '50%',
                background: isCompleted
                  ? 'rgba(45, 212, 120, 0.18)'
                  : isPendingAction
                  ? 'rgba(255, 171, 0, 0.18)'
                  : isRejected
                  ? 'rgba(255, 98, 89, 0.18)'
                  : isOpen
                  ? 'var(--accent-cyan-soft)'
                  : 'rgba(148, 163, 184, 0.12)',
                color: isCompleted
                  ? '#2dd478'
                  : isPendingAction
                  ? '#ffab00'
                  : isRejected
                  ? '#ff6259'
                  : isOpen
                  ? 'var(--accent-cyan)'
                  : 'var(--text-muted)',
                display: 'grid',
                placeItems: 'center',
                fontSize: 19,
                flexShrink: 0
              }}
            >
              {isCompleted ? <PiCheckCircle /> : isLocked ? <PiLock /> : isPendingAction ? <PiClock /> : isRejected ? <PiWarningCircle /> : <PiStarBold />}
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: '15px', color: 'var(--text-primary)' }}>
                {item.review_title || item.title}
              </div>
              <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>
                <PiCalendarBlank style={{ display: 'inline', marginRight: 4, verticalAlign: 'middle' }} />
                Scheduled Date: {item.date || 'TBD'}
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            {renderStatusBadge(isCompleted ? 'EVALUATION COMPLETED' : isMarksPending ? 'MARKS ALLOCATION PENDING' : item.display_status)}
          </div>
        </div>

        {/* Required Documents Callout */}
        <div
          style={{
            padding: '9px 12px',
            borderRadius: 'var(--radius-sm)',
            background: 'var(--bg-canvas-alt)',
            border: '1px solid var(--border-hairline)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '8px'
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12.5px' }}>
            <span style={{ fontFamily: 'var(--font-mono)', fontSize: '10.5px', textTransform: 'uppercase', color: 'var(--text-muted)', fontWeight: 700 }}>
              Required Documents:
            </span>
            <span style={{ fontWeight: 600, color: 'var(--text-primary)' }}>
              {item.doc_requirements_label || (Array.isArray(item.doc_requirements) ? item.doc_requirements.join(' + ') : 'Submission')}
            </span>
          </div>

          <div style={{ fontSize: '11.5px', color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
            <span>
              Document Status:{' '}
              <strong style={{ color: isCompleted || isMarksPending ? '#2dd478' : isRejected ? '#ff6259' : isPendingDocApproval ? '#ffab00' : 'var(--text-primary)' }}>
                {isCompleted || isMarksPending ? 'APPROVED' : isRejected ? 'REJECTED' : isPendingDocApproval ? `${submittedDocs.length} Submitted (Needs Review)` : isOpen ? 'Pending Submission' : 'Locked'}
              </strong>
            </span>
            {(isCompleted || isMarksPending) && (
              <span>
                &bull; Evaluation Status:{' '}
                <strong style={{ color: isCompleted ? '#2dd478' : '#ffab00' }}>
                  {isCompleted ? 'COMPLETED' : 'Marks Allocation Pending'}
                </strong>
              </span>
            )}
          </div>
        </div>

        {/* Submitted Documents List */}
        {submittedDocs.length > 0 ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            <div style={{ fontSize: '11px', fontFamily: 'var(--font-mono)', textTransform: 'uppercase', color: 'var(--text-muted)', fontWeight: 700 }}>
              Submitted Project Documents:
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: submittedDocs.length > 1 ? '1fr 1fr' : '1fr', gap: '8px' }}>
              {submittedDocs.map((doc) => (
                <div
                  key={doc.id || doc.doc_id}
                  style={{
                    padding: '8px 12px',
                    borderRadius: 'var(--radius-sm)',
                    background: 'var(--bg-surface)',
                    border: '1px solid var(--border-hairline)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: '10px'
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', minWidth: 0 }}>
                    <PiFilePdf style={{ color: 'var(--accent-cyan)', fontSize: 20, flexShrink: 0 }} />
                    <div style={{ minWidth: 0, overflow: 'hidden' }}>
                      <div style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-primary)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                        {doc.file_name}
                      </div>
                      <div style={{ fontSize: '10.5px', color: 'var(--text-muted)' }}>
                        {doc.doc_type} &bull; {doc.submitted_date} &bull; <strong style={{ color: doc.status === 'APPROVED' ? '#2dd478' : doc.status === 'REJECTED' ? '#ff6259' : '#ffab00' }}>{doc.status}</strong>
                      </div>
                    </div>
                  </div>

                  {(doc.file_path || doc.id) && (
                    <button
                      type="button"
                      onClick={async () => {
                        const res = await openDocumentPreview(doc);
                        if (!res.ok) alert(res.message || 'Unable to open document preview.');
                      }}
                      className="gd-btn gd-btn-outline"
                      style={{ padding: '4px 8px', fontSize: '11px', gap: '4px', flexShrink: 0 }}
                      title="View / Download Document"
                    >
                      <PiDownloadSimple /> View
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>
        ) : isOpen ? (
          <div style={{ padding: '8px 12px', borderRadius: 'var(--radius-sm)', background: 'rgba(0, 229, 255, 0.05)', border: '1px dashed rgba(0, 229, 255, 0.3)', color: 'var(--accent-cyan)', fontSize: '12px', display: 'flex', alignItems: 'center', gap: '6px' }}>
            <PiWarningCircle style={{ fontSize: '16px', flexShrink: 0 }} />
            Awaiting student submission. The student team has not uploaded the required document(s) yet.
          </div>
        ) : isRejected ? (
          <div style={{ padding: '8px 12px', borderRadius: 'var(--radius-sm)', background: 'rgba(255, 98, 89, 0.08)', border: '1px dashed rgba(255, 98, 89, 0.3)', color: '#ff6259', fontSize: '12px', display: 'flex', alignItems: 'center', gap: '6px' }}>
            <PiWarningCircle style={{ fontSize: '16px', flexShrink: 0 }} />
            Submission rejected. Awaiting student revision and resubmission.
          </div>
        ) : null}

        {/* Completed Evaluation Details: Student Totals + 4 Criteria Breakdown */}
        {isCompleted && savedStudentMarks.length > 0 && (
          <div
            style={{
              padding: '12px 14px',
              borderRadius: 'var(--radius-sm)',
              background: 'var(--bg-canvas)',
              border: '1px solid rgba(45, 212, 120, 0.25)',
              display: 'flex',
              flexDirection: 'column',
              gap: '10px'
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
              <span style={{ fontSize: '11px', fontFamily: 'var(--font-mono)', textTransform: 'uppercase', color: '#2dd478', fontWeight: 700 }}>
                Saved Individual Student Evaluation ({savedStudentMarks.length} Members)
              </span>
              <span style={{ fontSize: '12.5px', fontWeight: 700, color: '#2dd478', fontFamily: 'var(--font-mono)' }}>
                Marks Awarded: {item.marks} / {item.maxMarks || 100}
              </span>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
              {savedStudentMarks.map((sm) => (
                <div
                  key={sm.student_id}
                  style={{
                    padding: '10px 12px',
                    borderRadius: 'var(--radius-sm)',
                    background: 'var(--bg-surface)',
                    border: '1px solid var(--border-hairline)',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '6px'
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
                    <div style={{ fontSize: '13px', fontWeight: 700, color: 'var(--text-primary)' }}>
                      {sm.full_name}{' '}
                      <span style={{ fontSize: '11px', fontWeight: 600, color: 'var(--accent-cyan)', fontFamily: 'var(--font-mono)' }}>
                        ({sm.usn})
                      </span>{' '}
                      <span style={{ fontSize: '10px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>
                        • {sm.role}
                      </span>
                    </div>
                    <div style={{ fontSize: '13px', fontWeight: 800, color: '#2dd478', fontFamily: 'var(--font-mono)' }}>
                      Total: {sm.marks_obtained} / {sm.max_marks || item.maxMarks || 100}
                    </div>
                  </div>

                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: '6px' }}>
                    {stageCriteria.map((crit, cIdx) => {
                      const fKey = crit.db_field || `criteria${cIdx + 1}`;
                      const scoreVal = sm[fKey] !== undefined && sm[fKey] !== null ? sm[fKey] : 0;
                      return (
                        <div
                          key={fKey}
                          style={{
                            padding: '4px 8px',
                            borderRadius: '4px',
                            background: 'var(--bg-canvas)',
                            border: '1px solid var(--border-hairline)',
                            fontSize: '11px',
                            color: 'var(--text-secondary)',
                            display: 'flex',
                            justifyContent: 'space-between',
                            gap: '6px'
                          }}
                        >
                          <span>{crit.name}:</span>
                          <strong style={{ color: 'var(--text-primary)', fontFamily: 'var(--font-mono)' }}>
                            {scoreVal}/{crit.max_marks}
                          </strong>
                        </div>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Card Footer: Evaluation Feedback & Actions */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', borderTop: '1px solid var(--border-hairline)', paddingTop: '12px', flexWrap: 'wrap', gap: '10px' }}>
          <div>
            {isCompleted ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '12px', fontSize: '12.5px', fontFamily: 'var(--font-mono)' }}>
                  <span style={{ color: '#2dd478', fontWeight: 700 }}>
                    Document Status: APPROVED
                  </span>
                  <span style={{ color: '#2dd478', fontWeight: 700 }}>
                    Marks Awarded: {item.marks} / {item.maxMarks || 100}
                  </span>
                  <span style={{ color: '#2dd478', fontWeight: 700 }}>
                    Evaluation Status: COMPLETED
                  </span>
                </div>
                {item.feedback && (
                  <div style={{ fontSize: '11.5px', color: 'var(--text-secondary)', marginTop: '2px' }}>
                    Feedback: &ldquo;{item.feedback}&rdquo;
                  </div>
                )}
              </div>
            ) : isMarksPending ? (
              <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '12px', fontSize: '12.5px', fontFamily: 'var(--font-mono)' }}>
                <span style={{ color: '#2dd478', fontWeight: 700 }}>
                  Document Status: APPROVED
                </span>
                <span style={{ color: '#ffab00', fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: '5px' }}>
                  <PiClock style={{ fontSize: 14 }} /> Evaluation Status: Marks Allocation Pending
                </span>
              </div>
            ) : isPendingDocApproval ? (
              <div style={{ fontSize: '12px', color: '#ffab00', display: 'flex', alignItems: 'center', gap: '6px' }}>
                <PiClock style={{ fontSize: 14 }} />{' '}
                Student document submitted. Review &amp; approve document before entering marks.
              </div>
            ) : isRejected ? (
              <div style={{ fontSize: '12px', color: '#ff6259', display: 'flex', alignItems: 'center', gap: '6px' }}>
                <PiWarningCircle style={{ fontSize: 14 }} /> Changes requested: &ldquo;{item.feedback || 'Revision required'}&rdquo;
              </div>
            ) : isLocked ? (
              <div style={{ fontSize: '12px', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                <PiLock style={{ fontSize: 14 }} /> Locked until prerequisite review is completed and approved.
              </div>
            ) : (
              <div style={{ fontSize: '12px', color: 'var(--accent-cyan)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                <PiSparkle style={{ fontSize: 15 }} /> Open for student submission.
              </div>
            )}
          </div>

          <div>
            {isMarksPending ? (
              <motion.button
                className="gd-btn gd-btn-primary"
                style={{ padding: '8px 18px', fontSize: '13px', fontWeight: 700, background: 'linear-gradient(120deg, #ffab00, #ffd066)', color: '#1a1000' }}
                onClick={() => onOpenEvalModal(item)}
                whileHover={{ y: -2 }}
                whileTap={{ scale: 0.98 }}
              >
                <PiNotePencil style={{ fontSize: 16 }} /> Allocate Marks
              </motion.button>
            ) : isPendingDocApproval ? (
              <motion.button
                className="gd-btn gd-btn-primary"
                style={{ padding: '8px 18px', fontSize: '13px', fontWeight: 700, background: 'linear-gradient(120deg, #ffab00, #ffd066)', color: '#1a1000' }}
                onClick={() => onOpenEvalModal(item)}
                whileHover={{ y: -2 }}
                whileTap={{ scale: 0.98 }}
              >
                <PiNotePencil style={{ fontSize: 16 }} /> Open Evaluation
              </motion.button>
            ) : isRejected ? (
              <motion.button
                className="gd-btn gd-btn-outline"
                style={{ padding: '7px 14px', fontSize: '12.5px', borderColor: '#ff6259', color: '#ff6259' }}
                onClick={() => onOpenEvalModal(item)}
                whileHover={{ y: -2 }}
                whileTap={{ scale: 0.98 }}
              >
                <PiNotePencil style={{ fontSize: 15 }} /> View Rejection / Re-evaluate
              </motion.button>
            ) : isOpen ? (
              <motion.button
                className="gd-btn gd-btn-outline"
                style={{ padding: '7px 14px', fontSize: '12.5px' }}
                onClick={() => onOpenEvalModal(item)}
                whileHover={{ y: -2 }}
                whileTap={{ scale: 0.98 }}
              >
                <PiNotePencil style={{ fontSize: 15 }} /> Open Evaluation Panel
              </motion.button>
            ) : isCompleted ? (
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                <motion.button
                  className="gd-btn gd-btn-outline"
                  style={{ padding: '6px 12px', fontSize: '12px', borderColor: 'rgba(45, 212, 120, 0.45)', color: '#2dd478' }}
                  onClick={() => onOpenEvalModal(item)}
                  whileHover={{ y: -2 }}
                  whileTap={{ scale: 0.98 }}
                >
                  <PiNotePencil style={{ fontSize: 14 }} /> Edit Marks
                </motion.button>
                <span
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '6px',
                    fontSize: '12px',
                    fontWeight: 600,
                    color: '#2dd478',
                    padding: '6px 14px',
                    background: 'rgba(45, 212, 120, 0.1)',
                    borderRadius: 'var(--radius-sm)',
                    border: '1px solid rgba(45, 212, 120, 0.25)'
                  }}
                >
                  <PiCheckCircle /> EVALUATION COMPLETED
                </span>
              </div>
            ) : (
              <span
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '6px',
                  fontSize: '12px',
                  color: 'var(--text-muted)',
                  padding: '6px 12px',
                  background: 'rgba(148, 163, 184, 0.08)',
                  borderRadius: 'var(--radius-sm)',
                  border: '1px solid rgba(148, 163, 184, 0.15)'
                }}
              >
                <PiLock /> Locked
              </span>
            )}
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="gd-card" id="evaluations">
      {/* Card Header */}
      <div className="gd-card__head">
        <div>
          <h2 className="gd-card__title">
            <PiStarBold className="gd-card__title-icon" /> Upcoming &amp; Completed Evaluations
          </h2>
          <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>
            Sequential Phase 1 and Phase 2 review workflow with individual student evaluation
          </div>
        </div>

        {/* Team Selector Tabs if multiple teams assigned */}
        {teamKeys.length > 1 && (
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
            <span style={{ fontSize: '11px', fontFamily: 'var(--font-mono)', textTransform: 'uppercase', color: 'var(--text-muted)', marginRight: '4px' }}>
              Select Team:
            </span>
            {teamKeys.map((key) => {
              const tm = teamsMap[key];
              const isSelected = key === activeKey;
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => setSelectedTeamKey(key)}
                  style={{
                    padding: '5px 12px',
                    borderRadius: '999px',
                    fontSize: '11.5px',
                    fontFamily: 'var(--font-mono)',
                    fontWeight: 700,
                    cursor: 'pointer',
                    background: isSelected ? 'var(--accent-cyan)' : 'var(--bg-surface)',
                    color: isSelected ? '#06171d' : 'var(--text-secondary)',
                    border: isSelected ? '1px solid var(--accent-cyan)' : '1px solid var(--border-hairline)',
                    transition: 'all 0.2s ease'
                  }}
                >
                  {tm.teamId}
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* Selected Team Banner */}
      <div
        style={{
          padding: '12px 16px',
          borderRadius: 'var(--radius-sm)',
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-hairline)',
          marginBottom: '20px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: '10px'
        }}
      >
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <span style={{ fontFamily: 'var(--font-mono)', fontSize: '12.5px', fontWeight: 700, color: 'var(--accent-cyan)' }}>
              {activeTeam.teamId}
            </span>
            <span style={{ color: 'var(--text-muted)' }}>•</span>
            <span style={{ fontSize: '13.5px', fontWeight: 600, color: 'var(--text-primary)' }}>
              {activeTeam.teamTitle}
            </span>
          </div>
        </div>

        <div>
          {showCompletedCelebration ? (
            <span
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                padding: '4px 12px',
                borderRadius: '999px',
                fontSize: '11.5px',
                fontWeight: 700,
                fontFamily: 'var(--font-mono)',
                background: 'rgba(45, 212, 120, 0.16)',
                border: '1px solid #2dd478',
                color: '#2dd478'
              }}
            >
              <PiCheckCircle /> PROJECT COMPLETED
            </span>
          ) : (
            <span style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>
              Workflow in progress
            </span>
          )}
        </div>
      </div>

      {/* Project Completed Celebration Banner */}
      {showCompletedCelebration && (
        <motion.div
          initial={{ opacity: 0, scale: 0.98 }}
          animate={{ opacity: 1, scale: 1 }}
          style={{
            padding: '16px 20px',
            borderRadius: 'var(--radius-sm)',
            background: 'linear-gradient(135deg, rgba(45, 212, 120, 0.15) 0%, rgba(0, 229, 255, 0.08) 100%)',
            border: '1px solid #2dd478',
            marginBottom: '24px',
            display: 'flex',
            alignItems: 'center',
            gap: '14px'
          }}
        >
          <div
            style={{
              width: 44,
              height: 44,
              borderRadius: '50%',
              background: '#2dd478',
              color: '#06171d',
              display: 'grid',
              placeItems: 'center',
              fontSize: 24,
              flexShrink: 0
            }}
          >
            <PiSparkle />
          </div>
          <div>
            <div style={{ fontSize: '16px', fontWeight: 700, color: '#2dd478', fontFamily: 'var(--font-display)' }}>
              🎉 Project Completed Successfully!
            </div>
            <div style={{ fontSize: '13px', color: 'var(--text-secondary)', marginTop: '2px' }}>
              All four review stages (Phase 1 &amp; Phase 2) and required documentation have been fully approved by the Faculty Guide.
            </div>
          </div>
        </motion.div>
      )}

      {/* Container for the Two Distinct Phases */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: '28px' }}>
        {/* PHASE 1 SECTION */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              paddingBottom: '8px',
              borderBottom: '1px solid var(--border-hairline-strong)'
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <span
                style={{
                  fontFamily: 'var(--font-mono)',
                  fontSize: '11px',
                  fontWeight: 800,
                  letterSpacing: '1px',
                  background: 'var(--accent-cyan-soft)',
                  color: 'var(--accent-cyan)',
                  padding: '3px 8px',
                  borderRadius: '4px',
                  border: '1px solid var(--border-hairline-strong)'
                }}
              >
                PHASE 1
              </span>
              <h3 style={{ fontSize: '16px', fontWeight: 700, margin: 0, color: 'var(--text-primary)' }}>
                Project Initiation &amp; Foundation
              </h3>
            </div>
            <span style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>
              Review 1 (Synopsis) &bull; Review 2 (Report + PPT)
            </span>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            {phase1Items.map((item) => renderReviewCard(item))}
          </div>
        </div>

        {/* PHASE 2 SECTION */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              paddingBottom: '8px',
              borderBottom: '1px solid var(--border-hairline-strong)'
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <span
                style={{
                  fontFamily: 'var(--font-mono)',
                  fontSize: '11px',
                  fontWeight: 800,
                  letterSpacing: '1px',
                  background: 'rgba(255, 193, 7, 0.12)',
                  color: '#ffc107',
                  padding: '3px 8px',
                  borderRadius: '4px',
                  border: '1px solid rgba(255, 193, 7, 0.3)'
                }}
              >
                PHASE 2
              </span>
              <h3 style={{ fontSize: '16px', fontWeight: 700, margin: 0, color: 'var(--text-primary)' }}>
                Implementation, Final Defense &amp; Conclusion
              </h3>
            </div>
            <span style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>
              Review 1 (PPT) &bull; Review 2 (Final Report + Final PPT)
            </span>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            {phase2Items.map((item) => renderReviewCard(item))}
          </div>
        </div>
      </div>
    </div>
  );
}
