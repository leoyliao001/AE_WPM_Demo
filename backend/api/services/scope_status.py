JOB_LEVELS = ("JL1", "JL2", "JL3", "JL4")


def scope_is_locked(lines):
    return (
        len(lines) == len(JOB_LEVELS)
        and {line.job_level for line in lines} == set(JOB_LEVELS)
        and all(line.locked_at for line in lines)
    )


def locked_final_fte(scope, lines):
    if not scope or not scope_is_locked(lines) or any(line.final_fte is None for line in lines):
        return None
    total = sum(line.final_fte for line in lines)
    if scope.status == "submitted" and scope.final_project_fte is not None and scope.final_project_fte != total:
        return None
    return total


def scope_status(scope, lines=None):
    if not scope:
        return "not_started"
    lines = list(scope.lines.all()) if lines is None else list(lines)
    if scope_is_locked(lines):
        return "secured"
    manual_fte = next(
        (entry["migratableFteManual"] for entry in reversed(scope.audit_log or [])
         if isinstance(entry, dict) and "migratableFteManual" in entry),
        False,
    )
    if (
        scope.assumptions.strip()
        or scope.migratable_fte_confirmed
        or (scope.migratable_fte is not None and (scope.migratable_fte != 0 or manual_fte))
        or any(line.agreed_fte is not None or line.final_fte is not None or line.not_agreed_fte is not None
               or bool(line.evidence.all()) for line in lines)
        or bool(scope.attachments.all())
    ):
        return "in_progress"
    return "not_started"
