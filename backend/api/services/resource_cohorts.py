DEFAULT_COHORT = "Default Cohort"


def cohort_names(rows):
    return list(dict.fromkeys(
        name for row in rows if isinstance(row, dict)
        if (name := str(row.get("cohort") or "").strip())
    ))


def uses_custom_cohorts(record):
    return bool(record and (
        record.use_custom_cohorts or any(name != DEFAULT_COHORT for name in cohort_names(record.rows))
    ))


def resource_cohort_rows(record):
    rows = record.rows if record else []
    if uses_custom_cohorts(record):
        return rows
    return [{**row, "cohort": DEFAULT_COHORT} for row in rows]


def planning_cohort_names(record):
    if uses_custom_cohorts(record):
        return cohort_names(record.rows)
    return [DEFAULT_COHORT]
