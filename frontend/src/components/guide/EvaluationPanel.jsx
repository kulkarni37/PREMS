import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { PiX, PiCheckCircle, PiWarningCircle, PiPaperPlaneRight, PiFilePdf, PiKanban, PiDownloadSimple, PiUserBold } from 'react-icons/pi';
import { submitGuideEvaluation, openDocumentPreview, fetchReviewStudentMarks } from '../../services/api';

const DEFAULT_CRITERIA_100 = [
  { name: 'Project Report / Document Quality', db_field: 'criteria1', max_marks: 50, is_common: true },
  { name: 'Project Presentation', db_field: 'criteria2', max_marks: 25, is_common: false },
  { name: 'Question and Answer (Viva)', db_field: 'criteria3', max_marks: 25, is_common: false },
];

export default function EvaluationPanel({ isOpen, onClose, evalItem, onEvaluationSubmitted }) {
  // decision starts null so Guide explicitly chooses Approve Document or Reject Document first
  const [decision, setDecision] = useState(null); // null | 'APPROVED' | 'REJECTED'
  const [feedback, setFeedback] = useState('');
  const [commonDocMarks, setCommonDocMarks] = useState('');
  const [studentMarks, setStudentMarks] = useState([]);
  const [maxMarks, setMaxMarks] = useState(100);
  const [criteriaList, setCriteriaList] = useState(DEFAULT_CRITERIA_100);
  const [marksAllowed, setMarksAllowed] = useState(false);
  const [stageDocsApproved, setStageDocsApproved] = useState(false);
  const [loadingMembers, setLoadingMembers] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [statusNotice, setStatusNotice] = useState('');
  const [errorNotice, setErrorNotice] = useState('');

  const hydrateMemberMarks = (members, activeMax, activeCriteriaList) =>
    members.map((m) => {
      const c1 = m.criteria1 !== null && m.criteria1 !== undefined ? m.criteria1 : '';
      const c2 = m.criteria2 !== null && m.criteria2 !== undefined ? m.criteria2 : '';
      const c3 = m.criteria3 !== null && m.criteria3 !== undefined ? m.criteria3 : '';
      const activeFields = (activeCriteriaList || DEFAULT_CRITERIA_100).map((c) => c.db_field);
      const cVals = activeFields.map((fk) => (fk === 'criteria1' ? c1 : fk === 'criteria2' ? c2 : fk === 'criteria3' ? c3 : ''));
      const hasAnyCrit = cVals.some((v) => v !== '');
      const computedTotal = hasAnyCrit
        ? Math.round(cVals.reduce((acc, v) => acc + (parseFloat(v) || 0), 0) * 100) / 100
        : (m.marks_obtained !== null && m.marks_obtained !== undefined ? m.marks_obtained : '');
      return {
        student_id: m.student_id,
        full_name: m.full_name,
        usn: m.usn,
        role: m.role,
        is_leader: m.is_leader,
        marks_obtained: computedTotal,
        max_marks: m.max_marks || activeMax,
        criteria1: c1,
        criteria2: c2,
        criteria3: c3,
      };
    });

  const loadReviewState = async (item) => {
    if (!item) return;
    setLoadingMembers(true);
    const params = {
      team_id: item.teamId || item.team_id,
      doc_id: item.doc_id || item.docId || (item.isDocumentReview ? item.id : null),
      review_id: item.review_id || item.id,
      phase_number: item.phase_number || 1,
      review_number: item.review_number || 1
    };

    const res = await fetchReviewStudentMarks(params);
    if (res && res.success) {
      const activeMax = res.max_marks || 100;
      setMaxMarks(activeMax);
      const loadedCrit = Array.isArray(res.criteria) && res.criteria.length >= 3 ? res.criteria : DEFAULT_CRITERIA_100;
      setCriteriaList(loadedCrit);
      const allowed = Boolean(res.marks_allowed);
      setMarksAllowed(allowed);
      setStageDocsApproved(Boolean(res.stage_docs_approved));
      if (allowed && Array.isArray(res.members)) {
        const hydrated = hydrateMemberMarks(res.members, activeMax, loadedCrit);
        setStudentMarks(hydrated);
        const firstC1 = hydrated.find((m) => m.criteria1 !== '' && m.criteria1 !== null && m.criteria1 !== undefined)?.criteria1;
        setCommonDocMarks(firstC1 !== undefined && firstC1 !== null ? String(firstC1) : '');
        if (res.evaluation_completed && res.feedback) {
          setFeedback(res.feedback);
        }
      } else {
        setStudentMarks([]);
        setCommonDocMarks('');
      }
    } else {
      setMarksAllowed(false);
      setStageDocsApproved(false);
      setStudentMarks([]);
      setCommonDocMarks('');
    }
    setLoadingMembers(false);
  };

  useEffect(() => {
    if (evalItem) {
      setDecision(null);
      setFeedback('');
      setCommonDocMarks('');
      setMarksAllowed(false);
      setStageDocsApproved(false);
      setStudentMarks([]);
      setStatusNotice('');
      setErrorNotice('');
      loadReviewState(evalItem);
    }
  }, [evalItem]);

  if (!isOpen || !evalItem) return null;

  const activeCriteria = Array.isArray(criteriaList) && criteriaList.length >= 3 ? criteriaList : DEFAULT_CRITERIA_100;
  const commonCrit = activeCriteria.find((c) => c.is_common || c.db_field === 'criteria1') || activeCriteria[0];
  const individualCriteria = activeCriteria.filter((c) => c.db_field !== commonCrit.db_field);

  const computeStudentTotal = (m) => {
    const vals = activeCriteria.map((c) => m[c.db_field]);
    const anyEntered = vals.some((v) => v !== '' && v !== null && v !== undefined);
    if (!anyEntered) return '';
    const sum = vals.reduce((acc, v) => acc + (parseFloat(v) || 0), 0);
    return Math.round(sum * 100) / 100;
  };

  const handleCommonDocQualityChange = (value) => {
    setCommonDocMarks(value);
    setStudentMarks((prev) =>
      prev.map((m) => {
        const updated = { ...m, [commonCrit.db_field]: value };
        updated.marks_obtained = computeStudentTotal(updated);
        return updated;
      })
    );
  };

  const handleCriterionChange = (studentId, fieldKey, value) => {
    if (fieldKey === commonCrit.db_field) {
      handleCommonDocQualityChange(value);
      return;
    }
    setStudentMarks((prev) =>
      prev.map((m) => {
        if (m.student_id !== studentId) return m;
        const updated = { ...m, [fieldKey]: value };
        updated.marks_obtained = computeStudentTotal(updated);
        return updated;
      })
    );
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setStatusNotice('');
    setErrorNotice('');

    const hasDocs = (Array.isArray(evalItem.submitted_documents) && evalItem.submitted_documents.length > 0) || docFileName;
    const basePayload = {
      doc_id: evalItem.doc_id || evalItem.docId || (evalItem.isDocumentReview ? evalItem.id : null),
      eval_id: evalItem.id,
      review_id: evalItem.review_id || evalItem.id,
      team_id: evalItem.teamId || evalItem.team_id,
      phase_number: evalItem.phase_number || 1,
      review_number: evalItem.review_number || 1,
      evaluated_at: new Date().toISOString(),
    };

    // STEP 1: Mandatory Document Decision (Approve Document or Reject Document) BEFORE Marks Panel
    if (!marksAllowed) {
      if (!hasDocs) {
        setErrorNotice('Cannot make a review decision: The student team has not uploaded the required document(s) yet.');
        return;
      }

      if (!decision) {
        setErrorNotice('Please choose either Approve Document or Reject Document before continuing.');
        return;
      }

      if (decision === 'REJECTED' && !feedback.trim()) {
        setErrorNotice('Rejection feedback / required corrections must be provided when rejecting a document.');
        return;
      }

      const step1Payload = {
        ...basePayload,
        action: decision === 'REJECTED' ? 'REJECTED' : 'APPROVE_DOCUMENT',
        feedback: feedback.trim(),
      };

      try {
        setSubmitting(true);
        const res = await submitGuideEvaluation(step1Payload);
        if (res && res.success) {
          if (decision === 'REJECTED') {
            setStatusNotice(res.message || 'Document rejected and Team Leader notified.');
            if (onEvaluationSubmitted) onEvaluationSubmitted(step1Payload);
            setTimeout(() => onClose(), 800);
          } else {
            // Approval saved in MySQL -> unlock marks panel if all required stage docs are approved
            if (onEvaluationSubmitted) onEvaluationSubmitted(step1Payload);
            if (res.marks_allowed) {
              setStatusNotice(res.message || 'Document approved! Now enter individual student marks below (Max 100 per student).');
              setFeedback('');
              await loadReviewState(evalItem);
            } else {
              setStatusNotice(res.message || 'Document approved! Approve remaining stage document(s) to unlock student marks.');
              setTimeout(() => onClose(), 1000);
            }
          }
        } else {
          setErrorNotice(res?.message || 'Failed to save document review decision.');
        }
      } catch (err) {
        setErrorNotice(err?.message || 'Failed to save document review decision.');
      } finally {
        setSubmitting(false);
      }
      return;
    }

    // STEP 2: Document Approved in MySQL -> Validate & Save Individual Marks (100M per student)
    if (studentMarks.length === 0) {
      setErrorNotice('No registered team members found for marks entry.');
      return;
    }

    for (const sm of studentMarks) {
      for (let idx = 0; idx < activeCriteria.length; idx++) {
        const crit = activeCriteria[idx];
        const fieldKey = crit.db_field || `criteria${idx + 1}`;
        const rawVal = sm[fieldKey];
        if (rawVal === '' || rawVal === null || rawVal === undefined) {
          setErrorNotice(`Please enter "${crit.name}" marks (0–${crit.max_marks}) for ${sm.full_name} (${sm.usn}).`);
          return;
        }
        const numVal = parseFloat(rawVal);
        if (isNaN(numVal) || numVal < 0 || numVal > crit.max_marks) {
          setErrorNotice(`"${crit.name}" marks for ${sm.full_name} must be between 0 and ${crit.max_marks}.`);
          return;
        }
      }
      const totalVal = parseFloat(sm.marks_obtained);
      const currMax = sm.max_marks || maxMarks || 100;
      if (isNaN(totalVal) || totalVal <= 0 || totalVal > currMax) {
        setErrorNotice(`Total marks for ${sm.full_name} must be greater than 0 and at most ${currMax}. Zero marks cannot be treated as a completed evaluation.`);
        return;
      }
    }

    const step2Payload = {
      ...basePayload,
      action: 'COMPLETE_EVALUATION',
      feedback: feedback.trim() || 'Evaluation completed with individual student marks.',
      document_quality_marks: commonDocMarks !== '' ? parseFloat(commonDocMarks) : undefined,
      student_marks: studentMarks.map((s) => ({
        student_id: s.student_id,
        criteria1: parseFloat(s.criteria1),
        criteria2: parseFloat(s.criteria2),
        criteria3: parseFloat(s.criteria3),
        marks_obtained: parseFloat(s.marks_obtained)
      })),
    };

    try {
      setSubmitting(true);
      const res = await submitGuideEvaluation(step2Payload);
      if (res && res.success) {
        setStatusNotice(res.message || 'Individual student marks saved and review completed!');
        setTimeout(() => {
          if (onEvaluationSubmitted) onEvaluationSubmitted(step2Payload);
          onClose();
        }, 700);
      } else {
        setErrorNotice(res?.message || 'Failed to save student evaluation marks.');
      }
    } catch (err) {
      setErrorNotice(err?.message || 'Failed to save student evaluation marks.');
    } finally {
      setSubmitting(false);
    }
  };

  const stageTitle = evalItem.docTitle || evalItem.reviewTitle || evalItem.title || 'Review Stage';
  const teamIdStr = evalItem.teamId || evalItem.team_id || 'PRMES-TEAM-2026-001';
  const teamTitleStr = evalItem.teamTitle || evalItem.project_title || 'Project Team';
  const docFileName = evalItem.fileName || evalItem.file_name;
  const docFilePath = evalItem.filePath || evalItem.file_path;
  const hasSubmittedDocs = (Array.isArray(evalItem.submitted_documents) && evalItem.submitted_documents.length > 0) || Boolean(docFileName);

  return (
    <div className="sd-modal-backdrop" onClick={onClose}>
      <motion.div
        className="sd-modal"
        style={{ maxWidth: 660 }}
        initial={{ opacity: 0, scale: 0.92, y: 20 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        exit={{ opacity: 0, scale: 0.92, y: 20 }}
        onClick={(e) => e.stopPropagation()}
      >
        <button className="sd-modal__close" onClick={onClose}>
          <PiX />
        </button>

        {/* Modal Header */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '16px' }}>
          <PiKanban style={{ color: 'var(--accent-cyan)', fontSize: '26px' }} />
          <div>
            <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '20px', fontWeight: 700, margin: 0, color: 'var(--text-primary)' }}>
              Faculty Review &amp; Student Evaluation Panel
            </h3>
            <span style={{ fontSize: '12.5px', color: 'var(--text-secondary)' }}>
              Target: <strong style={{ color: 'var(--accent-cyan)' }}>{stageTitle}</strong>
            </span>
          </div>
        </div>

        {/* Project & Team Summary Box */}
        <div style={{ padding: '12px 16px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', marginBottom: '18px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ fontSize: '13px', fontWeight: 700, color: 'var(--accent-cyan)', fontFamily: 'var(--font-mono)' }}>
              {teamIdStr}
            </span>
            <span className="sd-welcome-card__status-pill" style={{ fontSize: '11px' }}>
              Workflow Active
            </span>
          </div>
          <div style={{ fontSize: '14.5px', fontWeight: 600, color: 'var(--text-primary)' }}>
            {teamTitleStr}
          </div>
        </div>

        {/* Document Requirements Label */}
        {evalItem.doc_requirements_label && (
          <div style={{ padding: '8px 12px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', marginBottom: '14px', fontSize: '12px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span style={{ color: 'var(--text-muted)', fontFamily: 'var(--font-mono)', fontSize: '11px', textTransform: 'uppercase', fontWeight: 700 }}>
              Prerequisite Stage Documents:
            </span>
            <span style={{ fontWeight: 600, color: 'var(--text-primary)' }}>
              {evalItem.doc_requirements_label}
            </span>
          </div>
        )}

        {/* Submitted Documents for this Stage */}
        {Array.isArray(evalItem.submitted_documents) && evalItem.submitted_documents.length > 0 ? (
          <div style={{ marginBottom: '18px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
            <div style={{ fontSize: '11px', fontFamily: 'var(--font-mono)', textTransform: 'uppercase', color: 'var(--text-muted)', fontWeight: 700 }}>
              Submitted Stage Files ({evalItem.submitted_documents.length}):
            </div>
            {evalItem.submitted_documents.map((doc) => (
              <div
                key={doc.id || doc.doc_id}
                style={{
                  padding: '10px 14px',
                  borderRadius: 'var(--radius-sm)',
                  background: 'var(--bg-canvas)',
                  border: '1px solid var(--border-hairline)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: '12px'
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', minWidth: 0 }}>
                  <PiFilePdf style={{ color: 'var(--accent-cyan)', fontSize: 24, flexShrink: 0 }} />
                  <div style={{ minWidth: 0, overflow: 'hidden' }}>
                    <div style={{ fontSize: '13px', fontWeight: 600, color: 'var(--text-primary)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {doc.file_name}
                    </div>
                    <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                      {doc.doc_type} &bull; Submitted: {doc.submitted_date}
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
                    style={{ padding: '6px 12px', fontSize: '12px', display: 'inline-flex', alignItems: 'center', gap: '6px', whiteSpace: 'nowrap', flexShrink: 0 }}
                  >
                    <PiDownloadSimple style={{ fontSize: 15 }} /> View / Open File
                  </button>
                )}
              </div>
            ))}
          </div>
        ) : docFileName ? (
          <div style={{ padding: '12px 14px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-canvas)', border: '1px solid var(--border-hairline)', marginBottom: '18px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <PiFilePdf style={{ color: 'var(--accent-cyan)', fontSize: 24 }} />
              <div>
                <div style={{ fontSize: '13px', fontWeight: 600, color: 'var(--text-primary)' }}>
                  File: {docFileName}
                </div>
                {evalItem.submittedDate && (
                  <div style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>
                    Submitted: {evalItem.submittedDate}
                  </div>
                )}
              </div>
            </div>

            {(docFilePath || evalItem.doc_id) && (
              <button
                type="button"
                onClick={async () => {
                  const target = evalItem.doc_id
                    ? { id: evalItem.doc_id, file_path: docFilePath, file_name: docFileName }
                    : docFilePath;
                  const res = await openDocumentPreview(target);
                  if (!res.ok) alert(res.message || 'Unable to open document preview.');
                }}
                className="gd-btn gd-btn-outline"
                style={{ padding: '6px 12px', fontSize: '12px', display: 'inline-flex', alignItems: 'center', gap: '6px', whiteSpace: 'nowrap' }}
              >
                <PiDownloadSimple style={{ fontSize: 15 }} /> View / Open File
              </button>
            )}
          </div>
        ) : (
          <div style={{ padding: '12px 14px', borderRadius: 'var(--radius-sm)', background: 'rgba(0, 229, 255, 0.05)', border: '1px dashed rgba(0, 229, 255, 0.3)', color: 'var(--accent-cyan)', fontSize: '12.5px', marginBottom: '16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <PiWarningCircle style={{ fontSize: 18, flexShrink: 0 }} />
            No documents submitted yet by students for this review stage. Waiting for team submission.
          </div>
        )}

        {evalItem.is_locked && (
          <div style={{ padding: '10px 14px', borderRadius: 'var(--radius-sm)', background: 'rgba(255, 98, 89, 0.12)', border: '1px solid rgba(255, 98, 89, 0.3)', color: '#ff6259', fontSize: '13px', marginBottom: '16px' }}>
            ⚠️ This review stage is LOCKED. Please evaluate and approve earlier reviews first.
          </div>
        )}

        {statusNotice && (
          <div style={{ padding: '10px 14px', borderRadius: 'var(--radius-sm)', background: 'var(--accent-cyan-soft)', border: '1px solid var(--accent-cyan)', color: 'var(--accent-cyan)', fontSize: '13px', marginBottom: '16px' }}>
            ℹ️ {statusNotice}
          </div>
        )}

        {errorNotice && (
          <div style={{ padding: '10px 14px', borderRadius: 'var(--radius-sm)', background: 'rgba(255, 98, 89, 0.12)', border: '1px solid rgba(255, 98, 89, 0.3)', color: '#ff6259', fontSize: '13px', marginBottom: '16px' }}>
            ⚠️ {errorNotice}
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
          {loadingMembers ? (
            <div style={{ padding: '16px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', fontSize: '13px', color: 'var(--text-muted)', textAlign: 'center' }}>
              Checking document approval status and loading review details...
            </div>
          ) : !marksAllowed ? (
            <>
              {/* Step 1: Mandatory Document Review First */}
              <div style={{ padding: '10px 14px', borderRadius: 'var(--radius-sm)', background: 'rgba(0, 212, 255, 0.06)', border: '1px solid rgba(0, 212, 255, 0.25)', fontSize: '12.5px', color: 'var(--text-secondary)', lineHeight: 1.5 }}>
                <strong style={{ color: 'var(--accent-cyan)' }}>Step 1 of 2 — Document Review First:</strong>{' '}
                {hasSubmittedDocs
                  ? 'Inspect the submitted file(s) above and choose Approve Document or Reject Document. Individual student marks unlock only after approval.'
                  : 'Awaiting student document submission for this review stage.'}
              </div>

              <div>
                <label style={{ display: 'block', marginBottom: '8px', fontFamily: 'var(--font-mono)', fontSize: '11px', textTransform: 'uppercase', color: 'var(--text-muted)' }}>
                  Document Review Decision *
                </label>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                  <div
                    onClick={() => !evalItem.is_locked && hasSubmittedDocs && setDecision('APPROVED')}
                    style={{
                      padding: '12px 14px',
                      borderRadius: 'var(--radius-sm)',
                      border: decision === 'APPROVED' ? '1px solid var(--accent-cyan)' : '1px solid var(--border-hairline)',
                      background: decision === 'APPROVED' ? 'var(--accent-cyan-soft)' : 'var(--bg-surface)',
                      cursor: evalItem.is_locked || !hasSubmittedDocs ? 'not-allowed' : 'pointer',
                      opacity: evalItem.is_locked || !hasSubmittedDocs ? 0.6 : 1,
                      display: 'flex',
                      alignItems: 'center',
                      gap: '10px',
                      transition: 'all 0.2s ease'
                    }}
                  >
                    <PiCheckCircle style={{ fontSize: 20, color: decision === 'APPROVED' ? 'var(--accent-cyan)' : 'var(--text-muted)' }} />
                    <div>
                      <div style={{ fontSize: '13.5px', fontWeight: 700, color: decision === 'APPROVED' ? 'var(--accent-cyan)' : 'var(--text-primary)' }}>
                        Approve Document
                      </div>
                      <div style={{ fontSize: '11.5px', color: 'var(--text-secondary)' }}>
                        Accept file &amp; unlock student marks
                      </div>
                    </div>
                  </div>

                  <div
                    onClick={() => !evalItem.is_locked && hasSubmittedDocs && setDecision('REJECTED')}
                    style={{
                      padding: '12px 14px',
                      borderRadius: 'var(--radius-sm)',
                      border: decision === 'REJECTED' ? '1px solid #ff6259' : '1px solid var(--border-hairline)',
                      background: decision === 'REJECTED' ? 'rgba(255, 98, 89, 0.12)' : 'var(--bg-surface)',
                      cursor: evalItem.is_locked || !hasSubmittedDocs ? 'not-allowed' : 'pointer',
                      opacity: evalItem.is_locked || !hasSubmittedDocs ? 0.6 : 1,
                      display: 'flex',
                      alignItems: 'center',
                      gap: '10px',
                      transition: 'all 0.2s ease'
                    }}
                  >
                    <PiWarningCircle style={{ fontSize: 20, color: decision === 'REJECTED' ? '#ff6259' : 'var(--text-muted)' }} />
                    <div>
                      <div style={{ fontSize: '13.5px', fontWeight: 700, color: decision === 'REJECTED' ? '#ff6259' : 'var(--text-primary)' }}>
                        Reject Document
                      </div>
                      <div style={{ fontSize: '11.5px', color: 'var(--text-secondary)' }}>
                        Require team revision &amp; re-upload
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </>
          ) : (
            <>
              {/* Step 2: Document Approved Banner + Individual Student Marks Panel */}
              <div style={{ padding: '12px 14px', borderRadius: 'var(--radius-sm)', background: 'rgba(16, 185, 129, 0.1)', border: '1px solid rgba(16, 185, 129, 0.35)', display: 'flex', alignItems: 'center', gap: '10px' }}>
                <PiCheckCircle style={{ fontSize: 22, color: '#10b981', flexShrink: 0 }} />
                <div>
                  <div style={{ fontSize: '13.5px', fontWeight: 700, color: '#10b981' }}>
                    Step 2 of 2 — Document Approved
                  </div>
                  <div style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>
                    Stage document(s) approved in database. Enter individual student marks below (Max {maxMarks} per student) to complete evaluation.
                  </div>
                </div>
              </div>

              {/* Individual Student-Wise Marks Breakdown */}
              <div style={{ background: 'var(--bg-canvas)', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-hairline)', padding: '14px 16px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
                  <label style={{ fontFamily: 'var(--font-mono)', fontSize: '11px', textTransform: 'uppercase', color: 'var(--accent-cyan)', fontWeight: 700, letterSpacing: '0.5px', margin: 0 }}>
                    🎯 Student-Wise Individual Marks (Max: {maxMarks} Marks)
                  </label>
                  <span style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>
                    Each student evaluated separately
                  </span>
                </div>

                {studentMarks.length === 0 ? (
                  <div style={{ fontSize: '13px', color: 'var(--text-muted)', padding: '8px 0' }}>
                    No registered student members found for this team.
                  </div>
                ) : (
                  <>
                    {criteriaList.length > 0 && (
                      <div style={{ marginBottom: '12px', padding: '8px 12px', borderRadius: 'var(--radius-sm)', background: 'var(--bg-surface)', border: '1px solid var(--border-hairline)', fontSize: '11.5px', color: 'var(--text-secondary)' }}>
                        <div style={{ fontWeight: 600, color: 'var(--text-primary)', marginBottom: '4px' }}>
                          VTU Evaluation Rubrics &amp; Criteria Breakdown (100 Marks / Student):
                        </div>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                          {criteriaList.map((crit, idx) => (
                            <span key={idx} style={{ background: 'var(--bg-canvas)', border: '1px solid var(--border-hairline-strong)', padding: '2px 8px', borderRadius: '4px', fontSize: '11px', fontFamily: 'var(--font-mono)' }}>
                              {crit.name}: <strong style={{ color: 'var(--accent-cyan)' }}>{crit.max_marks}M</strong>
                              {crit.is_common || crit.db_field === 'criteria1' ? ' (Team Common)' : ' (Individual)'}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Common Team Criterion: Project Report / Document Quality (Max 50) */}
                    {(() => {
                      const numCommon = parseFloat(commonDocMarks);
                      const isCommonInvalid = commonDocMarks !== '' && commonDocMarks !== null && commonDocMarks !== undefined && (isNaN(numCommon) || numCommon < 0 || numCommon > commonCrit.max_marks);
                      return (
                        <div style={{ marginBottom: '12px', padding: '12px 14px', borderRadius: 'var(--radius-sm)', background: 'rgba(0, 229, 255, 0.05)', border: '1px solid rgba(0, 229, 255, 0.25)', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '12px' }}>
                          <div style={{ flex: 1, minWidth: 200 }}>
                            <div style={{ fontSize: '13px', fontWeight: 700, color: 'var(--text-primary)' }}>
                              {commonCrit.name} <span style={{ color: 'var(--accent-cyan)', fontFamily: 'var(--font-mono)' }}>({commonCrit.max_marks}M)</span>
                            </div>
                            <div style={{ fontSize: '11.5px', color: 'var(--text-secondary)', marginTop: '2px' }}>
                              Common report/document quality score applied uniformly across all members of this team.
                            </div>
                          </div>
                          <div style={{ width: '130px' }}>
                            <input
                              type="number"
                              min="0"
                              max={commonCrit.max_marks}
                              step="0.5"
                              style={{
                                width: '100%',
                                padding: '8px 10px',
                                borderRadius: 'var(--radius-sm)',
                                border: isCommonInvalid ? '1px solid #ff6259' : '1px solid var(--accent-cyan)',
                                background: 'var(--bg-canvas)',
                                color: 'var(--text-primary)',
                                fontFamily: 'var(--font-mono)',
                                fontSize: '14px',
                                fontWeight: 700,
                                textAlign: 'center',
                                outline: 'none'
                              }}
                              value={commonDocMarks}
                              onChange={(e) => handleCommonDocQualityChange(e.target.value)}
                              placeholder={`0–${commonCrit.max_marks}`}
                              required
                            />
                          </div>
                        </div>
                      );
                    })()}

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                      {studentMarks.map((student) => (
                        <div
                          key={student.student_id}
                          style={{
                            padding: '12px 14px',
                            borderRadius: 'var(--radius-sm)',
                            background: 'var(--bg-surface)',
                            border: student.is_leader ? '1px solid var(--border-hairline-strong)' : '1px solid var(--border-hairline)',
                            display: 'flex',
                            flexDirection: 'column',
                            gap: '10px'
                          }}
                        >
                          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px' }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flex: 1 }}>
                              <PiUserBold style={{ color: student.is_leader ? 'var(--accent-amber)' : 'var(--accent-cyan)', fontSize: 20 }} />
                              <div>
                                <div style={{ fontSize: '14px', fontWeight: 700, color: 'var(--text-primary)', display: 'flex', alignItems: 'center', gap: '8px' }}>
                                  <span>{student.full_name}</span>
                                  <span className={`sd-role-badge ${student.is_leader ? 'sd-role-badge--leader' : 'sd-role-badge--member'}`} style={{ fontSize: '10px', padding: '2px 6px' }}>
                                    {student.role}
                                  </span>
                                </div>
                                <div style={{ fontSize: '12px', color: 'var(--text-secondary)', marginTop: '2px' }}>
                                  USN: <strong style={{ color: 'var(--text-primary)', fontFamily: 'var(--font-mono)' }}>{student.usn}</strong>
                                </div>
                              </div>
                            </div>

                            <div style={{ textAlign: 'right' }}>
                              <div style={{ fontSize: '10.5px', fontFamily: 'var(--font-mono)', color: 'var(--text-muted)', textTransform: 'uppercase' }}>
                                Total Score
                              </div>
                              <div style={{ fontSize: '15px', fontWeight: 800, color: 'var(--accent-cyan)', fontFamily: 'var(--font-mono)' }}>
                                {student.marks_obtained !== '' && student.marks_obtained !== null && student.marks_obtained !== undefined ? student.marks_obtained : 0} / {student.max_marks || maxMarks}
                              </div>
                            </div>
                          </div>

                          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: '10px', alignItems: 'end' }}>
                            <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                              <label style={{ fontSize: '10.5px', fontWeight: 600, color: 'var(--text-secondary)', lineHeight: 1.25 }}>
                                {commonCrit.name} <span style={{ color: 'var(--accent-cyan)', fontFamily: 'var(--font-mono)' }}>({commonCrit.max_marks}M)</span>
                              </label>
                              <div
                                style={{
                                  width: '100%',
                                  padding: '6px 8px',
                                  borderRadius: 'var(--radius-sm)',
                                  border: '1px dashed var(--border-hairline-strong)',
                                  background: 'var(--bg-canvas-alt)',
                                  color: 'var(--accent-cyan)',
                                  fontFamily: 'var(--font-mono)',
                                  fontSize: '13.5px',
                                  fontWeight: 700,
                                  textAlign: 'center',
                                }}
                                title="Synced from Common Team Report / Document Quality input above"
                              >
                                {student[commonCrit.db_field] !== '' && student[commonCrit.db_field] !== null && student[commonCrit.db_field] !== undefined ? student[commonCrit.db_field] : '—'}
                              </div>
                            </div>

                            {individualCriteria.map((crit, cIdx) => {
                              const fieldKey = crit.db_field || `criteria${cIdx + 2}`;
                              const rawVal = student[fieldKey];
                              const numVal = parseFloat(rawVal);
                              const isOutOfRange = rawVal !== '' && rawVal !== null && rawVal !== undefined && (isNaN(numVal) || numVal < 0 || numVal > crit.max_marks);
                              return (
                                <div key={fieldKey} style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                                  <label style={{ fontSize: '10.5px', fontWeight: 600, color: 'var(--text-secondary)', lineHeight: 1.25 }}>
                                    {crit.name} <span style={{ color: 'var(--accent-cyan)', fontFamily: 'var(--font-mono)' }}>({crit.max_marks}M)</span>
                                  </label>
                                  <input
                                    type="number"
                                    min="0"
                                    max={crit.max_marks}
                                    step="0.5"
                                    style={{
                                      width: '100%',
                                      padding: '6px 8px',
                                      borderRadius: 'var(--radius-sm)',
                                      border: isOutOfRange ? '1px solid #ff6259' : '1px solid var(--border-hairline-strong)',
                                      background: 'var(--bg-canvas)',
                                      color: 'var(--text-primary)',
                                      fontFamily: 'var(--font-mono)',
                                      fontSize: '13.5px',
                                      fontWeight: 700,
                                      textAlign: 'center',
                                      outline: 'none'
                                    }}
                                    value={rawVal !== null && rawVal !== undefined ? rawVal : ''}
                                    onChange={(e) => handleCriterionChange(student.student_id, fieldKey, e.target.value)}
                                    placeholder={`0–${crit.max_marks}`}
                                    required
                                  />
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      ))}
                    </div>

                    {/* Total Calculated Score Summary */}
                    <div style={{ marginTop: '12px', paddingTop: '10px', borderTop: '1px dashed var(--border-hairline)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ fontSize: '12.5px', fontWeight: 600, color: 'var(--text-secondary)' }}>
                        Total Evaluated Team Score:
                      </span>
                      <span style={{ fontSize: '15px', fontWeight: 800, color: 'var(--accent-cyan)', fontFamily: 'var(--font-mono)' }}>
                        Total: {Math.round(studentMarks.reduce((acc, s) => acc + (parseFloat(s.marks_obtained) || 0), 0) * 100) / 100} / {studentMarks.reduce((acc, s) => acc + (parseFloat(s.max_marks || maxMarks) || 100), 0)}
                      </span>
                    </div>
                  </>
                )}
              </div>
            </>
          )}

          {/* Feedback Text Area */}
          <div>
            <label style={{ display: 'block', marginBottom: '6px', fontFamily: 'var(--font-mono)', fontSize: '11px', textTransform: 'uppercase', color: !marksAllowed && decision === 'REJECTED' ? '#ff6259' : 'var(--text-muted)' }}>
              {marksAllowed
                ? 'Evaluation Remarks & Faculty Feedback (Optional)'
                : `Faculty Feedback & Rejection Reason ${decision === 'REJECTED' ? '*' : '(Optional)'}`}
            </label>
            <textarea
              rows={3}
              style={{
                width: '100%',
                padding: '12px 14px',
                borderRadius: 'var(--radius-sm)',
                border: !marksAllowed && decision === 'REJECTED' ? '1px solid #ff6259' : '1px solid var(--border-hairline-strong)',
                background: 'var(--bg-canvas)',
                color: 'var(--text-primary)',
                fontFamily: 'var(--font-body)',
                fontSize: '13.5px',
                outline: 'none',
                resize: 'vertical'
              }}
              placeholder={
                !marksAllowed && decision === 'REJECTED'
                  ? 'Provide specific reason for rejection and instructions on required revisions...'
                  : marksAllowed
                  ? 'Optional evaluation comments for the student team...'
                  : 'Optional review remarks or recommendations for the project team...'
              }
              value={feedback}
              onChange={(e) => setFeedback(e.target.value)}
              required={!marksAllowed && decision === 'REJECTED'}
            />
          </div>

          {/* Action Buttons */}
          <div style={{ display: 'flex', gap: '12px', marginTop: '4px' }}>
            <button
              type="button"
              className="gd-btn gd-btn-outline"
              style={{ flex: 1 }}
              onClick={onClose}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="gd-btn gd-btn-primary"
              style={{
                flex: 1.5,
                background: !marksAllowed && decision === 'REJECTED' ? '#ff6259' : undefined,
                borderColor: !marksAllowed && decision === 'REJECTED' ? '#ff6259' : undefined,
                opacity:
                  submitting ||
                  loadingMembers ||
                  evalItem.is_locked ||
                  (!marksAllowed && (!hasSubmittedDocs || !decision)) ||
                  (marksAllowed && studentMarks.length === 0)
                    ? 0.6
                    : 1
              }}
              disabled={
                submitting ||
                loadingMembers ||
                evalItem.is_locked ||
                (!marksAllowed && (!hasSubmittedDocs || !decision)) ||
                (marksAllowed && studentMarks.length === 0)
              }
            >
              <PiPaperPlaneRight />{' '}
              {evalItem.is_locked
                ? 'Stage is Locked'
                : !marksAllowed && !hasSubmittedDocs
                ? 'Awaiting Student Submission'
                : submitting
                ? marksAllowed
                  ? 'Saving Marks...'
                  : 'Saving Decision...'
                : marksAllowed
                ? 'Save Marks & Complete Review'
                : decision === 'APPROVED'
                ? 'Approve Document'
                : decision === 'REJECTED'
                ? 'Reject Document'
                : 'Select Approve or Reject'}
            </button>
          </div>
        </form>
      </motion.div>
    </div>
  );
}

