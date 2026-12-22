from api.models import OpportunityAssessment
from api.services.opportunity_assessment_fte import _decimal


def process_summary(project):
    rows = OpportunityAssessment.objects.filter(migration_request_id=project.migration_request_id).values_list(
        "l2", "l3", "task_name", "l4", "migratable_to_gsc", "fte_calculation", "scope_details"
    )
    groups = {}
    exception_values = []
    exception_count = 0
    classified_count = 0
    for l2, l3, task, l4, migratable, fte, details in rows:
        key = (l2.strip(), l3.strip())
        group = groups.setdefault(key, {"tasks": set(), "routes": set(), "yes": [], "no": [], "exceptions": set()})
        if name := (task or l4).strip():
            group["tasks"].add(name.casefold())
        details = details if isinstance(details, dict) else {}
        route = str(details.get("mgsc") or migratable).strip().lower()
        if route not in {"yes", "no"}:
            group["routes"].add("Not assessed")
            continue
        classified_count += 1
        value = _decimal(fte)
        group[route].append(value)
        group["routes"].add("GSC" if route == "yes" else "Not migratable")
        if route == "no":
            exception_count += 1
            exception_values.append(value)
            group["exceptions"].add(str(details.get("exc") or "").strip() or "Not specified")

    def total(values):
        return format(sum(values), "f") if values and all(value is not None for value in values) else None

    all_classified = classified_count and all("Not assessed" not in group["routes"] for group in groups.values())
    return {
        "processes": [
            {"l2": l2, "l3": l3, "tasks": len(group["tasks"]), "gscRoute": " / ".join(sorted(group["routes"])),
             "migratableFte": total(group["yes"]), "exceptions": sorted(group["exceptions"]),
             "exceptionFte": total(group["no"])}
            for (l2, l3), group in sorted(groups.items())
        ],
        "exceptionFte": total(exception_values) if exception_count else (0 if all_classified else None),
        "exceptionCount": exception_count,
    }
