DEFAULT_ITEMS = [
    ("hr_team_informed", "HR team informed"),
    ("people_impact_assessment", "People impact assessment"),
    ("employee_relations_engaged", "Employee Relations engaged"),
    ("works_council_consultation", "Works council / union consultation"),
    ("local_labour_law_check", "Local labour law check"),
    ("data_privacy", "Data privacy (cross-border work)"),
    ("employee_communication_plan", "Employee communication plan"),
    ("retention_of_key_talent", "Retention of key talent"),
]


def checklist_started(checklist):
    if not checklist:
        return False
    if checklist.version:
        return True
    defaults = dict(DEFAULT_ITEMS)
    return any(
        item.item_type not in defaults or item.label != defaults[item.item_type]
        or item.owner_role or item.owner_user_id or item.owner_name or item.owner_email
        or not item.applicable or item.na_reason or item.status != "not_started"
        or item.status_date or item.evidence_url or item.evidence_file or item.outcome_note
        for item in checklist.items.all()
    )
