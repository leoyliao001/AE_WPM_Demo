import axios from 'axios'

export function isPendingBudgetReview(row) {
  const submittedForRecheck = row.businessCaseStatus === 'needs_review' && Boolean(row.businessCaseSubmittedAt)
  return row.currentRole === 'bpm' && (!row.businessCaseBlocked || submittedForRecheck)
}

export function submitBudget(row, choice, evidence, comment = '') {
  const data = new FormData()
  data.set('migration_request_id', row.id)
  data.set('role', 'bpm')
  data.set('action', 'approved')
  data.set('budget_status', choice)
  data.set('version', row.projectApproval.version)
  data.set('comment', comment)
  if (choice === 'beyond' && evidence) data.set('evidence', evidence)
  return axios.post('/api/approval-cycle/decision/', data)
}

function download(blob, name) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

export function downloadTransfer(row) {
  return downloadApprovalEvidence(row.projectId, row.transferEvidence, 'transfer')
}

export async function downloadApprovalEvidence(projectId, { id, filename }, kind) {
  const response = await axios.get(`/api/approval-cycle/projects/${projectId}/${kind}/${id}/`, { responseType: 'blob' })
  download(response.data, filename)
}

export function exportCsv(name, rows) {
  const quote = value => {
    const text = String(value ?? '').replaceAll('"', '""')
    return `"${/^\s*[=+@-]/.test(text) ? "'" : ''}${text}"`
  }
  const csv = rows.map(row => row.map(quote).join(',')).join('\r\n')
  download(new Blob(['\ufeff', csv], { type: 'text/csv;charset=utf-8' }), name)
}
