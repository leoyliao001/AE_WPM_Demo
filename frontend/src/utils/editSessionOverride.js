export function askEditSessionOverride(details) {
  const reason = window.prompt(`An edit session is active${details.ownerEmail ? ` (${details.ownerEmail})` : ''}. Enter a reason to end it and continue:`)
  return reason?.trim() || ''
}

export async function withEditSessionOverride(write) {
  try {
    return await write({})
  } catch (failure) {
    const details = failure.response?.data
    if (failure.response?.status !== 423 || details?.code !== 'edit_lease_active' || !details.canOverride) throw failure
    const reason = askEditSessionOverride(details)
    if (!reason) throw failure
    return write({ overrideReason: reason })
  }
}
