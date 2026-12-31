import hashlib
import json
from datetime import date
from decimal import Decimal, InvalidOperation, localcontext

from api.models import ApprovalWorkflow, BusinessCase, BusinessCaseCostRate, ProjectGanttPlan, ScopeStatement

INTAKE_FIELDS = (
    "project_name", "migration_type", "function_name", "proposed_scope", "products", "countries",
    "default_location_strategies", "custom_location_strategies", "location_strategy_custom",
    "business_owner", "target_start_date", "target_end_date", "initial_rationale", "region", "areas",
)
DETAIL_FIELDS = ("rationale", "expectedBenefits", "risks", "dependencies", "recommendation")
LEVELS = ("JL1", "JL2", "JL3", "JL4")
BUSINESS_CASE_OWNER_MILESTONE_ID = "business-case-submitted"


def business_case_owner(project):
    plan = ProjectGanttPlan.objects.filter(project=project).only("milestones").first()
    milestones = plan.milestones if plan and isinstance(plan.milestones, dict) else {}
    items = milestones.get("items") if isinstance(milestones.get("items"), dict) else {}
    milestone = items.get(BUSINESS_CASE_OWNER_MILESTONE_ID)
    owner = milestone.get("owner") if isinstance(milestone, dict) else None
    if not isinstance(owner, dict):
        return ""
    return str(owner.get("name") or owner.get("email") or "").strip()


def decimal_value(value, label, *, signed=False):
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a finite decimal.")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{label} must be a finite decimal.")
    if not result.is_finite() or abs(result) > Decimal("9999999999999") or (not signed and result < 0):
        raise ValueError(f"{label} is outside the permitted range.")
    return result


def money(value):
    return str(value.quantize(Decimal("0.01")))


def source_data(project):
    from api.services.scope_status import locked_migratable_fte

    statement = ScopeStatement.objects.filter(project=project).prefetch_related("lines").first()
    lines = list(statement.lines.all()) if statement else []
    locked_migratable = locked_migratable_fte(statement, lines)
    scope = {
        "inScope": project.proposed_scope or "",
        "assumptions": statement.assumptions if statement else "",
        "status": statement.status if statement else "missing",
        "reviewRequired": statement.review_required if statement else False,
        "revision": statement.revision if statement else 0,
        "migratableFte": locked_migratable,
        "migratableFteConfirmed": bool(statement and statement.migratable_fte_confirmed),
        "auditLog": statement.audit_log if statement else [],
        "lines": [
            {"jobLevel": line.job_level,
             "migratableFte": int(line.migratable_fte) if line.migratable_fte is not None else None,
             "lockedAt": line.locked_at.isoformat() if line.locked_at else None}
            for line in lines
        ],
    }
    intake = {field: getattr(project, field) for field in INTAKE_FIELDS}
    intake["business_owner"] = business_case_owner(project)
    # Keep untouched historical source fingerprints stable until a manual value is saved.
    if statement and statement.migratable_fte is not None:
        scope["migratableFte"] = str(statement.migratable_fte)
        scope["migratableFteConfirmed"] = statement.migratable_fte_confirmed
    return intake, scope


def scope_ready(scope):
    return bool(
        not scope.get("reviewRequired")
        and scope["migratableFte"] is not None
        and scope.get("migratableFteConfirmed")
        and {line["jobLevel"] for line in scope["lines"]} == set(LEVELS)
        and all(line["lockedAt"] and line["migratableFte"] is not None for line in scope["lines"])
    )


def calculate_financials(intake, scope, inputs):
    with localcontext() as context:
        context.prec = 50
        return _calculate_financials(intake, scope, inputs)


def _calculate_financials(intake, scope, inputs):
    errors = []
    warnings = []
    countries = intake["countries"]
    sites = intake["custom_location_strategies"] if intake["location_strategy_custom"] else intake["default_location_strategies"]
    if len(countries) != 1 or len(sites) != 1:
        errors.append("Exactly one source country and one destination GSC site are required. Multi-location FTE allocation is not yet captured.")
    if scope.get("reviewRequired"):
        errors.append(
            "The locked Scope Statement is out of date because the Intake source data changed. "
            "Review the updated information and lock Scope again before submitting the Business Case."
        )
    elif not scope_ready(scope):
        errors.append("Lock Scope with a confirmed Migratable FTE and all four job levels complete.")
    try:
        year = date.fromisoformat(intake["target_start_date"]).year
        end = date.fromisoformat(intake["target_end_date"])
        if end < date.fromisoformat(intake["target_start_date"]):
            raise ValueError
    except (ValueError, TypeError):
        year = None
        errors.append("Valid target start and end dates are required; the start year selects cost rates.")
    rates = []
    rows = []
    current = Decimal(0)
    future = Decimal(0)
    if len(countries) == len(sites) == 1 and year and scope_ready(scope):
        for line in scope["lines"]:
            fte = line["migratableFte"]
            if not fte:
                continue
            pair = []
            for location in (countries[0], sites[0]):
                rate = BusinessCaseCostRate.objects.filter(location__iexact=location, job_level=line["jobLevel"], year=year).first()
                if not rate:
                    errors.append(f"Missing {year} {line['jobLevel']} cost rate for {location}.")
                    pair.append(None)
                    continue
                rates.append({
                    "id": rate.id, "location": rate.location, "jobLevel": rate.job_level,
                    "annualCost": str(rate.annual_cost), "currency": rate.currency,
                    "usdRate": str(rate.usd_rate), "year": rate.year, "version": rate.version,
                })
                pair.append(rate.annual_cost * rate.usd_rate)
            if all(value is not None for value in pair):
                source_rate, destination_rate = pair
                current_cost, future_cost = source_rate * fte, destination_rate * fte
                current += current_cost
                future += future_cost
                rows.append({"jobLevel": line["jobLevel"], "fte": fte, "sourceRate": money(source_rate),
                             "destinationRate": money(destination_rate), "currentCost": money(current_cost),
                             "futureCost": money(future_cost)})
    metrics = {key: None for key in (
        "currentAnnualCost", "futureAnnualCost", "annualGrossBenefit", "benefitPercent",
        "netFirstYearBenefit", "recurringAnnualBenefit", "paybackMonths", "adjustedOneTimeCost",
    )}
    baseline = inputs.get("oneTimeCost", "")
    if baseline in ("", None):
        errors.append("Enter the one-time migration cost baseline, including zero when applicable.")
    else:
        one_time = decimal_value(baseline, "One-time cost")
        adjustment = decimal_value(inputs.get("adjustment", "0"), "Adjustment", signed=True)
        if one_time + adjustment < 0:
            errors.append("Adjusted one-time cost cannot be negative.")
        if not errors:
            gross = current - future
            adjusted = one_time + adjustment
            metrics.update({
                "currentAnnualCost": money(current), "futureAnnualCost": money(future),
                "annualGrossBenefit": money(gross), "benefitPercent": money(gross / current * 100) if current else None,
                "netFirstYearBenefit": money(gross - adjusted), "recurringAnnualBenefit": money(gross),
                "paybackMonths": money(adjusted * 12 / gross) if gross > 0 else None,
                "adjustedOneTimeCost": money(adjusted),
            })
            if current == 0:
                warnings.append("Benefit percentage is undefined because current annual cost is zero.")
            if gross <= 0:
                warnings.append("There is no positive annual benefit; a payback period cannot be calculated.")
    warnings.append("First-year benefit follows the specified full run-rate formula.")
    return {"ready": not errors, "errors": errors, "warnings": warnings, "currency": "USD",
            "metrics": metrics, "rows": rows, "rateBasis": rates}


# Revision, audit log and line lock *timestamps* are bookkeeping. Lock *state* (status / locked) is kept so
# a Scope that is open for editing shows the case as needing review, but re-completing it with unchanged
# values makes the case current again (the signal never makes a lock-only change sticky).
SCOPE_FINGERPRINT_KEYS = ("inScope", "assumptions", "status", "reviewRequired", "migratableFte", "migratableFteConfirmed")


def material_scope(scope):
    result = {key: scope[key] for key in SCOPE_FINGERPRINT_KEYS if key in scope}
    result["lines"] = sorted(
        ({"jobLevel": line["jobLevel"], "migratableFte": line["migratableFte"], "locked": bool(line["lockedAt"])}
         for line in scope.get("lines") or []),
        key=lambda line: line["jobLevel"],
    )
    return result


def source_fingerprint(intake, scope, financials):
    basis = {"intake": intake, "scope": material_scope(scope), "rates": financials["rateBasis"]}
    return hashlib.sha256(json.dumps(basis, sort_keys=True).encode()).hexdigest()


def legacy_source_fingerprint(project, record=None):
    """Pre-0107 algorithm; used only by the migration to tell untouched cases from genuinely stale ones."""
    intake, scope = source_data(project)
    financials = calculate_financials(intake, scope, record.financial_inputs if record else {})
    basis = {"intake": intake, "scope": {**scope, "waves": []}, "rates": financials["rateBasis"]}
    return hashlib.sha256(json.dumps(basis, sort_keys=True).encode()).hexdigest()


def build_business_case(project, record=None):
    intake, scope = source_data(project)
    inputs = record.financial_inputs if record else {}
    financials = calculate_financials(intake, scope, inputs)
    return intake, scope, financials, source_fingerprint(intake, scope, financials)


def approval_progress(project):
    from api.views.approval_cycle import ROLE_FIELD_MAP, _progress

    workflow = ApprovalWorkflow.objects.filter(migration_request_id=project.migration_request_id).first()
    if not workflow:
        return None
    progress = _progress(workflow)
    progress["statuses"] = {
        role: getattr(workflow, fields["status"]) or "pending"
        for role, fields in ROLE_FIELD_MAP.items()
    }
    return progress


def case_status(record, fingerprint, progress):
    if record.review_required or (record.status == "submitted" and record.source_fingerprint != fingerprint):
        return "needs_review"
    if record.status == "submitted" and progress and progress["step"] > progress["seqLen"] and progress["completed"]:
        return "approved"
    return record.status


def business_case_completion(record):
    if not record:
        return "not_started"
    if record.status == "submitted":
        return "secured"
    inputs = record.financial_inputs or {}
    original_intake = {}
    for entry in record.audit_log or []:
        for field, change in entry.get("intakeChanges", {}).items():
            if field in INTAKE_FIELDS and field not in original_intake:
                original_intake[field] = change["old"]
    has_data = (
        any(str(value or "").strip() for value in (record.details or {}).values())
        or inputs.get("oneTimeCost") not in (None, "")
        or decimal_value(inputs.get("adjustment") or "0", "Adjustment", signed=True) != 0
        or bool(str(inputs.get("adjustmentReason") or "").strip())
        or any(
            getattr(record.project, field) != original
            and getattr(record.project, field) not in (None, "", [])
            for field, original in original_intake.items()
        )
    )
    return "in_progress" if has_data else "not_started"


def online_case_is_approved(project):
    record = BusinessCase.objects.filter(project=project).first()
    if not record:
        return None
    *_, fingerprint = build_business_case(project, record)
    return case_status(record, fingerprint, approval_progress(project)) == "approved"
