import hashlib
import json
import re
from copy import deepcopy

from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from api.models import OpportunityAssessment, ScopeStatement, StakeholderRegistration
from api.permissions.attributes_access import build_access_snapshot, normalize_email
from api.services.project_artefacts import date_value, migration_manager_emails, rows_list, scope_source, text

REVIEW_ROLES = {
    "migration": {"label": "Migration", "codes": ["wpm_focals"]},
    "area": {"label": "Area", "codes": ["area_poc", "area_sme"]},
    "execution": {"label": "Execution", "codes": ["gsc_leaders", "gsc_head_1"]},
    "resilience": {"label": "Business Resilience", "codes": ["business_resilience"]},
}
FLAG_LABELS = {
    "critical": "Critical", "single_site": "Single-site", "system_sensitive": "System-sensitive",
    "backlog_prone": "Backlog-prone", "complex": "Complex", "crisis_impacting": "Crisis-impacting",
    "second_site": "Second site recommended",
}
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
# scopeRevision bumps on every Scope unlock / re-lock even when nothing material changed.
FINGERPRINT_EXCLUDED = {"version", "scopeRevision"}
APPLICATIONS = ["SAP", "Salesforce", "ServiceNow", "SharePoint", "Documentation system", "Outlook / shared mailbox"]


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def context(project, email):
    registration = StakeholderRegistration.objects.filter(project=project).first()
    members = registration.team_members if registration else []
    assignments = registration.assignments if registration else {}
    reviewers = {}
    for role, definition in REVIEW_ROLES.items():
        ids = {
            person for code in definition["codes"]
            for person in assignments.get(code, {}).get("personIds", [])
            if assignments.get(code, {}).get("lockedAt") and not assignments.get(code, {}).get("notApplicable")
        }
        reviewers[role] = [
            {"id": person["id"], "name": person["fullName"], "email": normalize_email(person["email"])}
            for person in members if person["id"] in ids
        ]
    access = build_access_snapshot(email)
    admin = bool(access["tables"].get("business_impact_analysis"))
    lead = email == normalize_email(project.requestor) or any(person["email"] == email for person in reviewers["migration"])
    area = any(person["email"] == email for person in reviewers["area"])
    # Reopening a submitted / signed-off questionnaire is limited to these two roles.
    unlock = bool(email) and (bool(access.get("is_super_admin")) or email in migration_manager_emails(project, registration))
    permissions = {
        "admin": admin, "view": admin or lead or unlock or any(normalize_email(person.get("email")) == email for person in members),
        "edit": area,
        "unlock": unlock,
        "reviewRoles": [role for role, people in reviewers.items() if any(person["email"] == email for person in people)],
    }
    scope = ScopeStatement.objects.filter(project=project).first()
    source = {
        **scope_source(project), "verticals": project.products,
        "region": project.region, "areas": project.areas,
        "sites": list(dict.fromkeys((project.default_location_strategies or []) + (project.custom_location_strategies or []))),
        "subprocesses": project.proposed_scope or "",
        "languageDependencies": project.language_dependencies,
        "reviewers": reviewers,
        "reviewAssignments": {
            code: review_assignment(assignments.get(code))
            for definition in REVIEW_ROLES.values() for code in definition["codes"]
        },
    }
    processes = {}
    for row in OpportunityAssessment.objects.filter(migration_request_id=project.migration_request_id).order_by("id"):
        if not row.l3.strip():
            continue
        path = [row.l1.strip(), row.l2.strip(), row.l3.strip()]
        key = fingerprint(path)[:24]
        processes.setdefault(key, {
            "id": key, "name": path[-1], "path": " / ".join(part for part in path if part),
            "origin": "Opportunity Assessment / Task details", "activities": [],
        })
        activity = row.l4.strip() or row.task_name.strip()
        if activity and activity not in processes[key]["activities"]:
            processes[key]["activities"].append(activity)
    if not processes:
        # Intake / Scope are free text today; never infer several processes by splitting prose.
        processes["intake-scope"] = {
            "id": "intake-scope", "name": project.function_name.strip() or project.project_name,
            "path": project.function_name.strip() or project.project_name,
            "origin": "Intake function (project-wide fallback)", "activities": [],
        }
    source["processes"] = list(processes.values())
    return normalize_source(source), permissions


def review_assignment(value):
    # Only who is assigned and whether the role is locked matter; lock timestamps change on every re-lock.
    value = value or {}
    return {
        "personIds": list(value.get("personIds") or []),
        "notApplicable": bool(value.get("notApplicable")),
        "locked": bool(value.get("locked", value.get("lockedAt"))),
    }


def normalize_source(source):
    """Shared by runtime and migrations so stored snapshots hash exactly like live sources."""
    result = {**source, "reviewAssignments": {
        code: review_assignment(value) for code, value in (source.get("reviewAssignments") or {}).items()
    }}
    result["version"] = fingerprint({key: value for key, value in result.items() if key not in FINGERPRINT_EXCLUDED})
    return result


def empty_questionnaire(process_id):
    return {"id": process_id, "answers": {}, "flags": [], "mitigations": [], "status": "draft", "reviews": {}}


def normalize_answers(raw):
    if not isinstance(raw, dict):
        raise ValueError("Answers must be an object.")
    result = {
        key: text(raw.get(key, ""), label, limit)
        for key, label, limit in [
            ("processType", "Process type", 20), ("sla", "SLA", 2000),
            ("peakDays", "Peak volume days", 500), ("peakMonths", "Peak volume months", 500),
            ("languageFte", "Language-dependent FTE (or None)", 500),
            ("startUtc", "Start time", 5), ("endUtc", "End time", 5),
            ("currentGsc", "Current GSC", 500), ("secondSite", "Second-site recommendation", 10),
            ("secondSiteReason", "Second-site rationale", 2000),
            ("retainSupport", "Contingency support", 10), ("retainedDetails", "Retained support details", 2000),
            ("otherInformation", "Other BCP information (or None)", 4000),
        ]
    }
    for key, choices in [("processType", {"", "new", "existing"}), ("secondSite", {"", "yes", "no", "maybe"}), ("retainSupport", {"", "yes", "no"})]:
        if result[key] not in choices:
            raise ValueError(f"Choose a valid {key} option.")
    for key in ("startUtc", "endUtc"):
        if result[key] and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", result[key]):
            raise ValueError("Operating times must use HH:MM in UTC.")
    days = raw.get("operatingDays", [])
    if not isinstance(days, list) or any(day not in DAYS for day in days) or len(days) != len(set(days)):
        raise ValueError("Choose unique operating days from the list.")
    apps = raw.get("applications", [])
    if not isinstance(apps, list) or len(apps) > 50:
        raise ValueError("Applications must be a list of at most 50 names.")
    apps = [text(app, "Application", 128, True) for app in apps]
    if len({app.casefold() for app in apps}) != len(apps):
        raise ValueError("Application names must be unique.")
    result.update({"operatingDays": days, "applications": apps})
    if result["processType"] == "new":
        result["currentGsc"] = ""
    if result["retainSupport"] != "yes":
        result["retainedDetails"] = ""
    return result


def owner_date(row, label):
    owner = text(row.get("owner", ""), f"{label} owner", 254)
    if owner:
        try:
            validate_email(owner)
        except ValidationError:
            raise ValueError(f"{label} owner must be a valid email address.")
    return {"owner": owner.lower(), "dueDate": date_value(row.get("dueDate", ""), f"{label} target date")}


def normalize_questionnaire(raw, source, previous):
    answers = normalize_answers(raw.get("answers", {}))
    flags = []
    for flag in rows_list(raw.get("flags", []), "Attention flags", len(FLAG_LABELS)):
        if flag["id"] not in FLAG_LABELS:
            raise ValueError("Choose an attention flag from the list.")
        if flag["id"] != "second_site" or answers["secondSite"] in {"yes", "maybe"}:
            flags.append({"id": flag["id"], **owner_date(flag, "Attention flag")})
    if answers["secondSite"] in {"yes", "maybe"} and not any(flag["id"] == "second_site" for flag in flags):
        flags.append({"id": "second_site", "owner": "", "dueDate": ""})
    mitigations = []
    for action in rows_list(raw.get("mitigations", []), "Mitigation actions", 100):
        state = action.get("status", "open")
        if state not in {"open", "completed"}:
            raise ValueError("Mitigation status must be open or completed.")
        mitigations.append({
            "id": action["id"], "description": text(action.get("description", ""), "Mitigation description", 2000),
            **owner_date(action, "Mitigation action"), "status": state,
        })
    return {
        "id": raw["id"], "answers": answers, "flags": flags, "mitigations": mitigations,
        "status": previous["status"], "reviews": deepcopy(previous["reviews"]),
    }


def completion(questionnaire, process, source):
    a = questionnaire["answers"]
    answered = [
        bool(a.get("processType")),
        bool(process["name"] and source["verticals"] and source["subprocesses"]),
        all(a.get(key) for key in ("sla", "peakDays", "peakMonths")) and bool(source["region"]),
        source["ready"] and bool(a.get("languageFte")),
        all(a.get(key) for key in ("startUtc", "endUtc", "operatingDays")),
        bool(a.get("applications")),
        bool(source["sites"]) and (a.get("processType") == "new" or bool(a.get("currentGsc"))),
        bool(a.get("secondSite")),
        a.get("retainSupport") == "no" or a.get("retainSupport") == "yes" and bool(a.get("retainedDetails")),
        bool(a.get("otherInformation")),
    ]
    blockers = [f"Q{i + 1}" for i, done in enumerate(answered) if not done]
    if any(not flag["owner"] or not flag["dueDate"] for flag in questionnaire["flags"]):
        blockers.append("Attention flag owner / target date")
    if any(not all(action[key] for key in ("description", "owner", "dueDate")) for action in questionnaire["mitigations"]):
        blockers.append("Mitigation description / owner / target date")
    if questionnaire["flags"] and not questionnaire["mitigations"]:
        blockers.append("At least one mitigation action for flagged risks")
    return {"answered": sum(bool(item) for item in answered), "questions": answered, "blockers": blockers}


def effective_questionnaire(raw, process, source, changed):
    result = deepcopy(raw or empty_questionnaire(process["id"]))
    if changed:
        result["status"] = "needs_review" if result["status"] != "draft" else "draft"
        result["reviews"] = {}
    result.update({"process": process, "progress": completion(result, process, source)})
    return result


ROLE_LABELS = {
    "wpm_focals": "WPM Focals", "area_poc": "Area POC (Migration Owner)", "area_sme": "Area SME",
    "gsc_leaders": "GSC Leaders", "gsc_head_1": "GSC Head-1", "business_resilience": "Business Resilience",
}
SCOPE_FIELDS = {
    "population": "Population", "migratableFteByLevel": "Migratable FTE by level", "status": "Scope status",
    "reviewRequired": "Scope review required", "ready": "Scope ready",
}
INTAKE_FIELDS = {
    "verticals": "Verticals", "region": "Region", "areas": "Areas", "sites": "Location strategy / sites",
    "subprocesses": "Proposed scope", "languageDependencies": "Language dependencies",
}
STATUS_LABELS = {"draft": "Draft", "submitted": "Submitted", "signed_off": "Signed off", "needs_review": "Needs review"}


def _display(value):
    if value in (None, "", [], {}):
        return "—"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, dict):
        return ", ".join(f"{key}: {_display(item)}" for key, item in value.items())
    if isinstance(value, list):
        return ", ".join(_display(item) if not isinstance(item, dict) else str(item.get("name") or item) for item in value)
    return str(value)


def _latest_actor(log, since):
    # Prefer the latest event after the BIA was last saved; that is the edit which invalidated it.
    entries = [entry for entry in (log or []) if isinstance(entry, dict) and entry.get("at")]
    after = [entry for entry in entries if since and entry["at"] > since]
    entry = (after or entries or [{}])[-1]
    return {"by": entry.get("by", ""), "at": entry.get("at", "")}


def source_changes(project, record, source):
    """Explain why a saved BIA no longer matches its sources: what changed, who changed it and what to do next."""
    if not record or not record.source_snapshot:
        return {"changes": [], "affected": [], "actions": []}
    old = normalize_source(record.source_snapshot)
    since = record.updated_at.isoformat() if record.updated_at else ""
    registration = StakeholderRegistration.objects.filter(project=project).first()
    members = registration.team_members if registration else []
    names = {person["id"]: person.get("fullName") or person.get("email") for person in members}
    for people in (old.get("reviewers") or {}).values():
        for person in people:
            names.setdefault(person["id"], person.get("name") or person.get("email"))
    emails = {normalize_email(person.get("email")): person.get("fullName") for person in members}
    scope = ScopeStatement.objects.filter(project=project).first()
    actors = {
        "Scope Statement": _latest_actor(scope.audit_log if scope else [], since),
        "Migration Intake / Business Case": _latest_actor(project.intake_audit_log, since),
        "Stakeholder Registration": _latest_actor(registration.audit_log if registration else [], since),
    }
    latest_row = OpportunityAssessment.objects.filter(migration_request_id=project.migration_request_id).order_by("-updated_at").first()
    actors["Opportunity Assessment"] = {"by": "", "at": latest_row.updated_at.isoformat() if latest_row else ""}
    changes = []

    def add(area, field, before, after, summary=""):
        actor = actors[area]
        changes.append({
            "area": area, "field": field, "before": before, "after": after,
            "summary": summary or f"{field}: {before} → {after}",
            "by": actor["by"], "byName": emails.get(normalize_email(actor["by"])) or actor["by"], "at": actor["at"],
        })

    for key, label in SCOPE_FIELDS.items():
        if old.get(key) != source.get(key):
            add("Scope Statement", label, _display(old.get(key)), _display(source.get(key)))
    for key, label in INTAKE_FIELDS.items():
        if old.get(key) != source.get(key):
            add("Migration Intake / Business Case", label, _display(old.get(key)), _display(source.get(key)))
    for code, label in ROLE_LABELS.items():
        before, after = old["reviewAssignments"].get(code) or review_assignment(None), source["reviewAssignments"].get(code) or review_assignment(None)
        if before == after:
            continue
        added = [names.get(pid, "Removed member") for pid in after["personIds"] if pid not in before["personIds"]]
        removed = [names.get(pid, "Removed member") for pid in before["personIds"] if pid not in after["personIds"]]
        people = lambda ids: ", ".join(names.get(pid, "Removed member") for pid in ids) or "—"
        parts = []
        if added:
            parts.append("added " + ", ".join(added))
        if removed:
            parts.append("removed " + ", ".join(removed))
        if before["notApplicable"] != after["notApplicable"]:
            parts.append("marked Not applicable" if after["notApplicable"] else "no longer Not applicable")
        if before["locked"] != after["locked"]:
            parts.append("locked" if after["locked"] else "unlocked (assignment is being edited)")
        add("Stakeholder Registration", label, people(before["personIds"]), people(after["personIds"]),
            f"{label}: " + "; ".join(parts))
    old_processes = {item["id"]: item for item in old.get("processes") or []}
    new_processes = {item["id"]: item for item in source.get("processes") or []}
    for pid in new_processes.keys() - old_processes.keys():
        add("Opportunity Assessment", "Process", "—", new_processes[pid]["path"], f"New process added: {new_processes[pid]['path']}")
    for pid in old_processes.keys() - new_processes.keys():
        add("Opportunity Assessment", "Process", old_processes[pid]["path"], "—", f"Process removed: {old_processes[pid]['path']} (its questionnaire is archived)")
    for pid in old_processes.keys() & new_processes.keys():
        if old_processes[pid] != new_processes[pid]:
            add("Opportunity Assessment", "Process activities", _display(old_processes[pid]["activities"]),
                _display(new_processes[pid]["activities"]), f"Activities changed for {new_processes[pid]['path']}")

    affected = [
        {"processId": process["id"], "name": process["name"],
         "previousStatus": STATUS_LABELS.get(record.questionnaires[process["id"]].get("status"), "Draft"),
         "lostReviews": len(record.questionnaires[process["id"]].get("reviews") or {})}
        for process in source["processes"]
        if record.questionnaires.get(process["id"], {}).get("status", "draft") != "draft"
    ]
    actions = []
    unlocked = [ROLE_LABELS[code] for code, value in source["reviewAssignments"].items()
                if not value["locked"] and not value["notApplicable"] and value["personIds"]]
    if unlocked:
        actions.append({"owner": "Migration Manager", "text": "Finish editing Stakeholder Registration and click Complete Artefact so "
                        + ", ".join(unlocked) + " are locked again; unlocked people cannot review this questionnaire."})
    if source.get("status") != old.get("status") and not source.get("ready"):
        actions.append({"owner": "Scope owner", "text": "Complete the Scope Statement again so the scope values are final."})
    if affected:
        actions.extend([
            {"owner": "Area POC / Area SME", "text": "Open each affected questionnaire, check the refreshed pre-filled values, then Save and Submit it again."},
            {"owner": "Migration, Area, Execution, Business Resilience reviewers", "text": "Record the joint review again; earlier reviews no longer count."},
            {"owner": "Area or Execution", "text": "Give the final sign-off again once all four reviews are recorded."},
        ])
    else:
        actions.append({"owner": "Area POC / Area SME", "text": "Save the questionnaire once to accept the refreshed source values."})
    return {"changes": changes, "affected": affected, "actions": actions}
