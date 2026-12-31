from api.models import MigrationTeam, StakeholderRegistration
from api.permissions.attributes_access import is_super_admin, normalize_email


def can_manage_phase_risk(project, email):
    if not email:
        return False
    if is_super_admin(email):
        return True

    registration = StakeholderRegistration.objects.filter(project=project).first()
    assignment = (registration.assignments or {}).get("migration_manager") if registration else None
    person_ids = assignment.get("personIds", []) if isinstance(assignment, dict) else []
    if not isinstance(person_ids, list):
        return False
    assigned_ids = {str(person_id) for person_id in person_ids}
    return any(
        normalize_email(manager.email) == email
        and f"migration-team-{manager.pk}" in assigned_ids
        for manager in MigrationTeam.objects.filter(role="Manager")
    )
