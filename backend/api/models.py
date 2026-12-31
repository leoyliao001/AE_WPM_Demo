from django.db import models


class MigrationIntakeSubmission(models.Model):
    """Migration Project Intake Form — single-table storage."""

    migration_request_id = models.CharField(max_length=32, unique=True, db_index=True)
    requested_date = models.CharField(max_length=64)
    requestor = models.CharField(max_length=128)
    status = models.CharField(max_length=32, default="new")

    project_name = models.CharField(max_length=255)
    program = models.CharField(max_length=255, null=True, blank=True)
    migration_type = models.CharField(max_length=128)
    migration_type_value = models.CharField(max_length=64)
    region = models.CharField(max_length=16)

    areas = models.JSONField(default=list)
    countries = models.JSONField(default=list)
    area_country_pairs = models.JSONField(default=list)

    default_location_strategies = models.JSONField(default=list)
    custom_location_strategies = models.JSONField(default=list)
    location_strategy_custom = models.BooleanField(default=False)
    custom_location_strategy_justification = models.TextField(blank=True)
    custom_approval_file_name = models.CharField(max_length=255, blank=True)
    custom_approval_file_size = models.PositiveIntegerField(null=True, blank=True)
    custom_approval_file_type = models.CharField(max_length=128, blank=True)

    function_name = models.CharField(max_length=255)
    products = models.JSONField(default=list)
    proposed_scope = models.TextField()
    language_dependencies = models.JSONField(default=list)

    fte_number = models.CharField(max_length=8)
    business_owner = models.CharField(max_length=255, blank=True, default="")
    target_start_date = models.CharField(max_length=10, blank=True, default="")
    target_end_date = models.CharField(max_length=10, blank=True, default="")
    initial_rationale = models.TextField(blank=True, default="")
    intake_audit_log = models.JSONField(default=list)
    business_case_submission_date = models.DateTimeField(null=True, blank=True)
    business_case_file = models.FileField(
        upload_to="business_case/%Y/%m/", null=True, blank=True, max_length=255
    )
    business_case_file_name = models.CharField(max_length=255, blank=True)
    business_case_file_size = models.PositiveIntegerField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "migration_intake_submission"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.migration_request_id} — {self.project_name}"


class MigrationIntakeOption(models.Model):
    class Category(models.TextChoices):
        MIGRATION_TYPE = "migration_type", "Migration Type"
        PROGRAM = "program", "Program"
        REGION = "region", "Region"
        AREA = "area", "Area"
        COUNTRY = "country", "Country"
        DEFAULT_SITE = "default_site", "Default Location Strategy"
        CUSTOM_SITE = "custom_site", "Custom Location Strategy"
        FUNCTION = "function", "Function"
        PRODUCT = "product", "Product"
        LANGUAGE = "language", "Language"

    category = models.CharField(max_length=32, choices=Category.choices)
    value = models.CharField(max_length=255)
    label = models.CharField(max_length=255)
    parent_value = models.CharField(max_length=255, blank=True, default="")
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    revision = models.PositiveIntegerField(default=0)
    updated_by = models.CharField(max_length=254, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "migration_intake_option"
        ordering = ["category", "parent_value", "sort_order", "value"]
        constraints = [
            models.UniqueConstraint(
                fields=["category", "parent_value", "value"],
                name="migration_intake_option_unique_parent_value",
            ),
        ]

    def __str__(self):
        return f"{self.get_category_display()} — {self.label}"


class MigrationIntakeAttachment(models.Model):
    """Attachments for Migration Project Intake Form."""

    submission = models.ForeignKey(
        MigrationIntakeSubmission,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    file = models.FileField(upload_to="intake_attachments/%Y/%m/", max_length=255)
    file_name = models.CharField(max_length=255)
    file_size = models.PositiveIntegerField(null=True, blank=True)
    file_type = models.CharField(max_length=128, blank=True)
    is_custom_approval = models.BooleanField(default=False)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "migration_intake_attachment"
        ordering = ["id"]

    def __str__(self):
        return f"{self.submission.migration_request_id} — {self.file_name}"


class ScopeStatement(models.Model):
    """Per-project scope statement draft and submission record."""

    project = models.OneToOneField(
        MigrationIntakeSubmission,
        on_delete=models.CASCADE,
        related_name="scope_statement",
    )
    assumptions = models.TextField(blank=True, default="")
    review_required = models.BooleanField(default=False)
    status = models.CharField(max_length=16, default="draft")
    revision = models.PositiveIntegerField(default=0)
    ambition_fte = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    migratable_fte = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    migratable_fte_confirmed = models.BooleanField(default=False)
    submitted_at = models.DateTimeField(null=True, blank=True)
    submitted_by = models.CharField(max_length=254, blank=True, default="")
    audit_log = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "scope_statement"

    def __str__(self):
        return f"{self.project.migration_request_id} — Scope Statement"


class ProjectResources(models.Model):
    project = models.OneToOneField(MigrationIntakeSubmission, on_delete=models.CASCADE, related_name="resources")
    rows = models.JSONField(default=list)
    no_cohorts_required = models.BooleanField(default=False)
    use_custom_cohorts = models.BooleanField(default=False)
    status = models.CharField(max_length=16, default="draft")
    revision = models.PositiveIntegerField(default=0)
    source_version = models.CharField(max_length=64, blank=True, default="")
    audit_log = models.JSONField(default=list)
    updated_by = models.CharField(max_length=254, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "project_resources"


class LearningCapabilityRecord(models.Model):
    project = models.OneToOneField(
        MigrationIntakeSubmission,
        on_delete=models.CASCADE,
        related_name="learning_capability",
    )
    state = models.JSONField(default=dict)
    evidence = models.FileField(
        upload_to="learning_capability_evidence/%Y/%m/",
        max_length=255,
        null=True,
        blank=True,
    )
    evidence_name = models.CharField(max_length=255, blank=True, default="")
    evidence_size = models.PositiveIntegerField(null=True, blank=True)
    evidence_type = models.CharField(max_length=128, blank=True, default="")
    revision = models.PositiveIntegerField(default=0)
    updated_by = models.CharField(max_length=254, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "learning_capability_record"


class BaselineKpiRecord(models.Model):
    project = models.OneToOneField(
        MigrationIntakeSubmission,
        on_delete=models.CASCADE,
        related_name="baseline_kpis",
    )
    state = models.JSONField(default=dict)
    revision = models.PositiveIntegerField(default=0)
    updated_by = models.CharField(max_length=254, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "baseline_kpi_record"


class ProjectPageEditLease(models.Model):
    project = models.ForeignKey(MigrationIntakeSubmission, on_delete=models.CASCADE)
    page = models.CharField(max_length=64)
    owner_email = models.CharField(max_length=254, blank=True, default="")
    token_hash = models.CharField(max_length=64, blank=True, default="")
    expires_at = models.DateTimeField(null=True, blank=True)
    heartbeat_expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "project_page_edit_lease"
        constraints = [
            models.UniqueConstraint(fields=("project", "page"), name="uniq_project_page_edit_lease"),
        ]


class ProjectPageEditLeaseAudit(models.Model):
    project = models.ForeignKey(MigrationIntakeSubmission, on_delete=models.CASCADE)
    page = models.CharField(max_length=64)
    action = models.CharField(max_length=32)
    actor_email = models.CharField(max_length=254)
    previous_owner_email = models.CharField(max_length=254)
    reason = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "project_page_edit_lease_audit"


class LessonLearnt(models.Model):
    TYPE_CHOICES = [
        ("Repeat", "Repeat"),
        ("Improve", "Improve"),
        ("Avoid", "Avoid"),
        ("Adopt", "Adopt"),
    ]
    PHASE_CHOICES = [
        ("Initiate", "Initiate"),
        ("Plan", "Plan"),
        ("Execute", "Execute"),
        ("Monitor & Control", "Monitor & Control"),
        ("Close", "Close"),
    ]
    ARTEFACT_CHOICES = [
        ("Opportunity Assessment", "Opportunity Assessment"),
        ("Scope Statement", "Scope Statement"),
        ("Business Case", "Business Case"),
        ("Resources", "Resources"),
        ("Safety & Resilience", "Safety & Resilience"),
        ("Gantt", "Gantt"),
        ("Knowledge Transfer", "Knowledge Transfer"),
        ("Hypercare", "Hypercare"),
        ("Sign-off", "Sign-off"),
        ("Benefit Realisation", "Benefit Realisation"),
    ]
    RELEVANCE_CHOICES = [
        ("This migration", "This migration"),
        ("Similar migrations", "Similar migrations"),
        ("All WPM migrations", "All WPM migrations"),
    ]

    project = models.ForeignKey(
        MigrationIntakeSubmission,
        on_delete=models.CASCADE,
        related_name="lessons_learnt",
    )
    happened = models.TextField()
    learned = models.TextField()
    next_time = models.TextField()
    lesson_type = models.CharField(max_length=16, choices=TYPE_CHOICES)
    phase = models.CharField(max_length=32, choices=PHASE_CHOICES)
    related_artefact = models.CharField(max_length=64, choices=ARTEFACT_CHOICES)
    relevant_for = models.CharField(max_length=32, choices=RELEVANCE_CHOICES)
    created_by = models.CharField(max_length=254, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "lessons_learnt"
        ordering = ["-created_at", "-id"]


class BauControlAgreement(models.Model):
    REVIEW_CADENCE_CHOICES = [
        ("Weekly", "Weekly"),
        ("Bi-weekly", "Bi-weekly"),
        ("Monthly", "Monthly"),
        ("Quarterly", "Quarterly"),
        ("Other", "Other"),
    ]
    WORKING_CADENCE_CHOICES = [
        ("Weekly", "Weekly"),
        ("Bi-weekly", "Bi-weekly"),
        ("Monthly", "Monthly"),
        ("As needed", "As needed"),
        ("Other", "Other"),
    ]
    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("confirmed", "Confirmed"),
    ]

    project = models.OneToOneField(
        MigrationIntakeSubmission,
        on_delete=models.CASCADE,
        related_name="bau_control_agreement",
    )
    migration_name = models.CharField(max_length=255, blank=True, default="")
    product = models.CharField(max_length=255, blank=True, default="")
    area = models.CharField(max_length=255, blank=True, default="")
    effective_from = models.DateField(null=True, blank=True)
    area_owner = models.CharField(max_length=255, blank=True, default="")
    gsc_owner = models.CharField(max_length=255, blank=True, default="")
    scope_covered = models.TextField(blank=True, default="")
    kpi_reference = models.CharField(max_length=255, blank=True, default="")
    reporting_source = models.CharField(max_length=255, blank=True, default="")
    review_cadence = models.CharField(
        max_length=16,
        choices=REVIEW_CADENCE_CHOICES,
        default="Monthly",
    )
    performance_owner = models.CharField(max_length=255, blank=True, default="")
    bau_forum_channel = models.CharField(max_length=255, blank=True, default="")
    working_cadence = models.CharField(
        max_length=16,
        choices=WORKING_CADENCE_CHOICES,
        default="Monthly",
    )
    area_operational_contact = models.CharField(max_length=255, blank=True, default="")
    gsc_operational_contact = models.CharField(max_length=255, blank=True, default="")
    normal_issue_route = models.CharField(max_length=255, blank=True, default="")
    leadership_route = models.CharField(max_length=255, blank=True, default="")
    escalation_note = models.TextField(blank=True, default="")
    area_accepted = models.BooleanField(default=False)
    area_name_role = models.CharField(max_length=255, blank=True, default="")
    area_acceptance_date = models.DateField(null=True, blank=True)
    gsc_accepted = models.BooleanField(default=False)
    gsc_name_role = models.CharField(max_length=255, blank=True, default="")
    gsc_acceptance_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="draft")
    confirmed_at = models.DateTimeField(null=True, blank=True)
    confirmed_by = models.CharField(max_length=254, blank=True, default="")
    audit_log = models.JSONField(default=list, blank=True)
    created_by = models.CharField(max_length=254, blank=True, default="")
    updated_by = models.CharField(max_length=254, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "bau_control_agreement"
        ordering = ["-updated_at", "-id"]


class AccessEnablement(models.Model):
    project = models.OneToOneField(MigrationIntakeSubmission, on_delete=models.CASCADE, related_name="access_enablement")
    systems = models.JSONField(default=list)
    barriers = models.JSONField(default=list)
    it_items = models.JSONField(default=list)
    it_confirmation = models.JSONField(default=dict)
    status = models.CharField(max_length=16, default="draft")
    revision = models.PositiveIntegerField(default=0)
    source_version = models.CharField(max_length=64, blank=True, default="")
    audit_log = models.JSONField(default=list)
    updated_by = models.CharField(max_length=254, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "access_enablement"


class BusinessImpactAnalysis(models.Model):
    project = models.OneToOneField(MigrationIntakeSubmission, on_delete=models.CASCADE, related_name="business_impact_analysis")
    questionnaires = models.JSONField(default=dict)
    source_snapshot = models.JSONField(default=dict)
    source_version = models.CharField(max_length=64, blank=True, default="")
    revision = models.PositiveIntegerField(default=0)
    audit_log = models.JSONField(default=list)
    updated_by = models.CharField(max_length=254, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "business_impact_analysis"


class BusinessImpactAnalysisComment(models.Model):
    """Free-text review comments, one row per project / process / role so they stay queryable."""

    project = models.ForeignKey(
        MigrationIntakeSubmission,
        on_delete=models.CASCADE,
        related_name="business_impact_analysis_comments",
    )
    process_id = models.CharField(max_length=64)
    role = models.CharField(max_length=20, default="general")
    comment = models.TextField(blank=True, default="")
    updated_by = models.CharField(max_length=254, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "business_impact_analysis_comment"
        constraints = [
            models.UniqueConstraint(
                fields=["project", "process_id", "role"],
                name="uniq_business_impact_analysis_comment",
            )
        ]
        ordering = ["process_id", "role"]


class ScopeStatementLine(models.Model):
    statement = models.ForeignKey(
        ScopeStatement,
        on_delete=models.CASCADE,
        related_name="lines",
    )
    job_level = models.CharField(
        max_length=3,
        choices=[("JL1", "JL1"), ("JL2", "JL2"), ("JL3", "JL3"), ("JL4", "JL4")],
    )
    migratable_fte = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    not_agreed_fte = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    locked_at = models.DateTimeField(null=True, blank=True)
    locked_by = models.CharField(max_length=254, blank=True, default="")

    class Meta:
        db_table = "scope_statement_line"
        ordering = ["job_level"]
        constraints = [
            models.UniqueConstraint(fields=["statement", "job_level"], name="scope_unique_job_level"),
        ]

    def __str__(self):
        return f"{self.statement.project.migration_request_id} — {self.job_level}"


class ScopeStatementLineAllocation(models.Model):
    line = models.ForeignKey(
        ScopeStatementLine,
        on_delete=models.CASCADE,
        related_name="allocations",
    )
    gsc = models.CharField(max_length=128)
    country = models.CharField(max_length=128)
    migratable_fte = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "scope_statement_line_allocation"
        ordering = ["gsc", "country", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["line", "gsc", "country"],
                name="scope_alloc_unique_line_gsc_country",
            ),
        ]


class ScopeStatementEvidence(models.Model):
    statement = models.ForeignKey(
        ScopeStatement, on_delete=models.CASCADE, related_name="attachments",
    )
    # Retain original job-level provenance for files uploaded before shared attachments.
    line = models.ForeignKey(
        ScopeStatementLine,
        on_delete=models.CASCADE,
        related_name="evidence",
        null=True, blank=True,
    )
    file = models.FileField(upload_to="scope_evidence/%Y/%m/", max_length=255)
    file_name = models.CharField(max_length=255)
    file_size = models.PositiveIntegerField()
    uploaded_by = models.CharField(max_length=254)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "scope_statement_evidence"
        ordering = ["id"]


class StakeholderRegistration(models.Model):
    """Per-project manually maintained stakeholder registry for Toll Gates."""

    project = models.OneToOneField(
        MigrationIntakeSubmission,
        on_delete=models.CASCADE,
        related_name="stakeholder_registration",
    )
    team_members = models.JSONField(default=list)
    migration_team_defaults_applied = models.BooleanField(default=False)
    assignments = models.JSONField(default=dict)
    audit_log = models.JSONField(default=list)
    page_locked_at = models.DateTimeField(null=True, blank=True)
    page_locked_by = models.CharField(max_length=254, blank=True, default="")
    revision = models.PositiveIntegerField(default=0)
    updated_by = models.CharField(max_length=254, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "stakeholder_registration"

    def __str__(self):
        return f"{self.project.migration_request_id} — Stakeholder Registration"


class PeopleConsultationChecklist(models.Model):
    project = models.OneToOneField(
        MigrationIntakeSubmission,
        on_delete=models.CASCADE,
        related_name="people_consultation_checklist",
    )
    revision = models.PositiveIntegerField(default=0)
    version = models.PositiveIntegerField(default=0)
    confirmed_revision = models.PositiveIntegerField(default=0)
    locked_at = models.DateTimeField(null=True, blank=True)
    locked_by = models.CharField(max_length=254, blank=True, default="")
    lock_history = models.JSONField(default=list)
    updated_by = models.CharField(max_length=254, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "people_consultation_checklist"


class PeopleConsultationItem(models.Model):
    STATUS_CHOICES = [
        ("not_started", "Not started"),
        ("in_progress", "In progress"),
        ("confirmed", "Confirmed"),
        ("not_applicable", "Not applicable"),
    ]

    checklist = models.ForeignKey(
        PeopleConsultationChecklist,
        on_delete=models.CASCADE,
        related_name="items",
    )
    item_type = models.CharField(max_length=80)
    label = models.CharField(max_length=255)
    sort_order = models.PositiveSmallIntegerField(default=0)
    owner_role = models.CharField(max_length=128, blank=True, default="")
    owner_user_id = models.CharField(max_length=80, blank=True, default="")
    owner_name = models.CharField(max_length=255, blank=True, default="")
    owner_email = models.CharField(max_length=254, blank=True, default="")
    applicable = models.BooleanField(default=True)
    na_reason = models.CharField(max_length=500, blank=True, default="")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="not_started")
    status_date = models.DateField(null=True, blank=True)
    evidence_url = models.URLField(max_length=1000, blank=True, default="")
    evidence_file = models.FileField(
        upload_to="people_consultation/%Y/%m/",
        max_length=255,
        blank=True,
    )
    outcome_note = models.CharField(max_length=500, blank=True, default="")
    version = models.PositiveIntegerField(default=0)
    confirmed_by = models.CharField(max_length=254, blank=True, default="")
    confirmed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "people_consultation_item"
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["checklist", "item_type"],
                name="people_consultation_item_type_unique",
            ),
        ]


class PeopleConsultationAuditEntry(models.Model):
    item = models.ForeignKey(
        PeopleConsultationItem,
        on_delete=models.CASCADE,
        related_name="audit_entries",
    )
    field = models.CharField(max_length=80)
    old_value = models.TextField(blank=True, default="")
    new_value = models.TextField(blank=True, default="")
    user = models.CharField(max_length=254)
    reason = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "people_consultation_audit_entry"
        ordering = ["created_at", "id"]


class ProjectCharter(models.Model):
    project = models.OneToOneField(
        MigrationIntakeSubmission, on_delete=models.CASCADE, related_name="project_charter"
    )
    vision = models.TextField(blank=True, default="")
    deliverable_notes = models.JSONField(default=dict)
    extra_success_criteria = models.JSONField(default=list)
    source_fingerprint = models.CharField(max_length=64, blank=True, default="")
    locked_at = models.DateTimeField(null=True, blank=True)
    locked_by = models.CharField(max_length=254, blank=True, default="")
    locked_snapshot = models.JSONField(default=dict)
    revision = models.PositiveIntegerField(default=0)
    audit_log = models.JSONField(default=list)
    updated_by = models.CharField(max_length=254, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "project_charter"

    def __str__(self):
        return f"{self.project.migration_request_id} - Project Charter"


class ProjectCharterAuditArchive(models.Model):
    project = models.OneToOneField(MigrationIntakeSubmission, on_delete=models.CASCADE)
    audit_log = models.JSONField(default=list)
    last_revision = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "project_charter_audit_archive"


class BusinessCase(models.Model):
    project = models.OneToOneField(MigrationIntakeSubmission, on_delete=models.CASCADE, related_name="online_business_case")
    details = models.JSONField(default=dict)
    financial_inputs = models.JSONField(default=dict)
    revision = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=24, default="draft")
    source_fingerprint = models.CharField(max_length=64, blank=True, default="")
    review_required = models.BooleanField(default=False)
    audit_log = models.JSONField(default=list)
    financial_history = models.JSONField(default=list)
    saved_snapshot = models.JSONField(default=dict)
    submitted_at = models.DateTimeField(null=True, blank=True)
    updated_by = models.CharField(max_length=254, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "business_case"


class BusinessCaseCostRate(models.Model):
    location = models.CharField(max_length=255)
    job_level = models.CharField(max_length=3, choices=[("JL1", "JL1"), ("JL2", "JL2"), ("JL3", "JL3"), ("JL4", "JL4")])
    annual_cost = models.DecimalField(max_digits=18, decimal_places=4)
    currency = models.CharField(max_length=3, default="USD")
    usd_rate = models.DecimalField(max_digits=18, decimal_places=8, default=1)
    year = models.PositiveSmallIntegerField()
    version = models.CharField(max_length=64)
    audit_log = models.JSONField(default=list)
    updated_by = models.CharField(max_length=254, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "business_case_cost_rate"
        constraints = [models.UniqueConstraint(fields=["location", "job_level", "year"], name="bc_rate_location_level_year")]


class FpoMapping(models.Model):
    """FPO extended list — hierarchical process / FPO mapping."""

    l1 = models.CharField(max_length=128, blank=True, default="")
    gpl = models.CharField(max_length=64, blank=True, default="")
    l2 = models.CharField(max_length=128, blank=True, default="")
    sfpo = models.CharField(max_length=128, blank=True, default="")
    num_business_policy = models.CharField(max_length=16, blank=True, default="")
    l3 = models.CharField(max_length=128, blank=True, default="")
    fpo = models.CharField(max_length=255, blank=True, default="")
    risk_link = models.TextField(blank=True, default="")
    control_link = models.TextField(blank=True, default="")
    l4 = models.CharField(max_length=255, blank=True, default="")
    activity_type = models.CharField(max_length=64, blank=True, default="")
    sub_process_call_activity = models.CharField(max_length=255, blank=True, default="")
    activity_type_2 = models.CharField(max_length=64, blank=True, default="")
    assigned_models_from_l5 = models.CharField(max_length=255, blank=True, default="")
    process_level = models.CharField(max_length=16, blank=True, default="")
    process_grouping = models.CharField(max_length=32, blank=True, default="")
    last_change = models.CharField(max_length=64, blank=True, default="")
    guid = models.CharField(max_length=64, blank=True, default="", db_index=True)
    connect_link = models.TextField(blank=True, default="")
    num_automated_activities = models.CharField(max_length=16, blank=True, default="")
    num_system_supported_activities = models.CharField(max_length=16, blank=True, default="")
    num_manual_activities = models.CharField(max_length=16, blank=True, default="")
    num_undefined_activities = models.CharField(max_length=16, blank=True, default="")
    num_sub_process_activities = models.CharField(max_length=16, blank=True, default="")
    num_ms_office_activities = models.CharField(max_length=16, blank=True, default="")
    num_touchpoint_external_parties = models.CharField(max_length=16, blank=True, default="")
    num_risks = models.CharField(max_length=16, blank=True, default="")
    num_controls = models.CharField(max_length=16, blank=True, default="")
    num_manual_controls = models.CharField(max_length=16, blank=True, default="")
    num_business_rules = models.CharField(max_length=16, blank=True, default="")
    report_generation_date = models.CharField(max_length=32, blank=True, default="")
    sharepoint_link_sop = models.TextField(blank=True, default="")
    is_reference = models.BooleanField(
        default=False,
        db_index=True,
        help_text="True = Excel dictionary row for cascade dropdowns only; not shown in the grid.",
    )

    class Meta:
        db_table = "fpo_mapping"
        indexes = [
            models.Index(fields=["l1", "l2", "l3"]),
            models.Index(fields=["fpo"]),
            models.Index(fields=["sfpo"]),
        ]

    def __str__(self):
        return f"{self.l1} / {self.l2} / {self.l3} / {self.fpo}"


class OpportunityAssessment(models.Model):
    """Task-level Opportunity Assessment scoped to a migration request."""

    migration_request_id = models.CharField(max_length=32, db_index=True)
    product = models.CharField(max_length=128, blank=True, default="")
    owner = models.CharField(max_length=128, blank=True, default="")
    l1 = models.CharField(max_length=128, blank=True, default="")
    l2 = models.CharField(max_length=128, blank=True, default="")
    l3 = models.CharField(max_length=128, blank=True, default="")
    l4 = models.CharField(max_length=255, blank=True, default="")
    task_name = models.CharField(max_length=255, blank=True, default="")
    task_description = models.TextField(blank=True, default="")
    upstream = models.TextField(blank=True, default="")
    downstream = models.TextField(blank=True, default="")
    risks_related = models.TextField(blank=True, default="")
    business_criticality = models.CharField(max_length=64, blank=True, default="")
    sop_iop_exists = models.CharField(max_length=128, blank=True, default="")
    training_time_needed = models.CharField(max_length=255, blank=True, default="")
    recommended_handoff_duration = models.CharField(max_length=255, blank=True, default="")
    task_frequency = models.CharField(max_length=255, blank=True, default="")
    unit_of_measure = models.CharField(max_length=128, blank=True, default="")
    volume_monthly = models.CharField(max_length=64, blank=True, default="")
    task_time_per_unit_min = models.CharField(max_length=64, blank=True, default="")
    area = models.CharField(max_length=64, blank=True, default="")
    gsc_site = models.CharField(max_length=128, blank=True, default="")
    task_found_in_service_catalog = models.CharField(max_length=255, blank=True, default="")
    migratable_to_gsc = models.CharField(max_length=255, blank=True, default="")
    fte_calculation = models.CharField(max_length=64, blank=True, default="")
    scope_details = models.JSONField(default=dict, blank=True)
    system = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "opportunity_assessment"
        ordering = ["id"]
        indexes = [
            models.Index(fields=["migration_request_id", "l1", "l2", "l3"]),
        ]
    
    def __str__(self):
        return f"{self.migration_request_id} — {self.task_name or self.l4 or self.id}"


class OpportunityAssessmentScope(models.Model):
    project = models.OneToOneField(MigrationIntakeSubmission, on_delete=models.CASCADE, related_name="task_scope")
    state = models.JSONField(default=dict)
    revision = models.PositiveIntegerField(default=0)
    updated_by = models.CharField(max_length=254, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)
    locked_at = models.DateTimeField(null=True, blank=True)
    locked_by = models.CharField(max_length=254, blank=True, default="")
    unlock_history = models.JSONField(default=list)

    class Meta:
        db_table = "opportunity_assessment_scope"


class ApprovalInput(models.Model):
    """Activity Function / Product approval stakeholder email mapping."""

    activity_function = models.CharField(max_length=128, blank=True, default="", db_index=True)
    product = models.CharField(max_length=128, blank=True, default="", db_index=True)
    area_head = models.CharField(max_length=255, blank=True, default="", help_text="Area Head email(s).")
    pmo = models.CharField(max_length=255, blank=True, default="", help_text="PMO email(s).")
    bpm = models.CharField(max_length=255, blank=True, default="", help_text="BPM email(s).")
    fbp = models.CharField(max_length=255, blank=True, default="", help_text="FBP email(s).")
    wpm = models.CharField(max_length=255, blank=True, default="", help_text="WPM email(s).")
    elt = models.CharField(max_length=255, blank=True, default="", help_text="ELT email(s).")
    gsc_head = models.CharField(max_length=255, blank=True, default="", help_text="GSC Head email(s).")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "approval_input"
        ordering = ["activity_function", "product"]
        indexes = [
            models.Index(fields=["activity_function", "product"], name="approval_in_act_fun_idx"),
        ]

    def __str__(self):
        return f"{self.activity_function} / {self.product}"


class ProductOwnership(models.Model):
    """Region / Area / Migration Manager ownership mapping."""

    region = models.CharField(max_length=16, blank=True, default="", db_index=True)
    area = models.CharField(max_length=32, blank=True, default="", db_index=True)
    migration_manager = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Email address(es) of the migration manager(s). Comma-separate multiple emails.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "product_ownership"
        ordering = ["id"]
        indexes = [
            models.Index(fields=["region", "area"]),
            models.Index(fields=["migration_manager"]),
        ]

    def __str__(self):
        return f"{self.region} / {self.area} / {self.migration_manager}"


class GscSiteMapping(models.Model):
    """Region / Area / Supporting GSC Sites mapping (Sheet2)."""

    region = models.CharField(max_length=16, blank=True, default="", db_index=True)
    area = models.CharField(max_length=32, blank=True, default="", db_index=True)
    supporting_gsc_sites = models.CharField(max_length=255, blank=True, default="")
    all_options = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "gsc_site_mapping"
        ordering = ["id"]
        indexes = [
            models.Index(fields=["region", "area"]),
        ]

    def __str__(self):
        return f"{self.region} / {self.area} / {self.supporting_gsc_sites}"


class ServiceCatalogue(models.Model):
    """Service catalogue activities (Product / L1–L4 / ownership)."""

    catalogue = models.CharField(max_length=64, blank=True, default="", db_index=True)
    product = models.CharField(max_length=128, blank=True, default="", db_index=True)
    l1 = models.CharField(max_length=128, blank=True, default="", db_index=True)
    l2 = models.CharField(max_length=128, blank=True, default="")
    l3 = models.CharField(max_length=128, blank=True, default="")
    l4 = models.CharField(max_length=255, blank=True, default="")
    current_ownership = models.CharField(max_length=64, blank=True, default="")
    customer = models.CharField(max_length=128, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "service_catalogue"
        ordering = ["id"]
        indexes = [
            models.Index(fields=["product", "l1", "l2", "l3"]),
            models.Index(fields=["current_ownership"]),
        ]

    def __str__(self):
        return f"{self.product} / {self.l4 or self.l3 or self.id}"


class FpoCatalogueRequest(models.Model):
    project = models.ForeignKey(
        MigrationIntakeSubmission,
        on_delete=models.CASCADE,
        related_name="fpo_catalogue_requests",
    )
    batch_id = models.UUIDField(null=True, blank=True, db_index=True)
    product = models.CharField(max_length=128)
    l1 = models.CharField(max_length=128)
    l2 = models.CharField(max_length=128)
    l3 = models.CharField(max_length=128)
    l4 = models.CharField(max_length=255)
    requested_by = models.CharField(max_length=255)
    approver_email = models.CharField(max_length=255)
    request_comment = models.TextField(blank=True, default="")
    status = models.CharField(max_length=16, default="pending", db_index=True)
    decision_comment = models.TextField(blank=True, default="")
    decided_by = models.CharField(max_length=255, blank=True, default="")
    decided_at = models.DateTimeField(null=True, blank=True)
    catalogue_updated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "fpo_catalogue_request"
        ordering = ["-created_at", "id"]


class GscSiteRequest(models.Model):
    project = models.ForeignKey(
        MigrationIntakeSubmission,
        on_delete=models.CASCADE,
        related_name="gsc_site_requests",
    )
    site = models.CharField(max_length=128)
    requested_by = models.CharField(max_length=255)
    approver_emails = models.JSONField(default=list)
    request_comment = models.TextField()
    status = models.CharField(max_length=16, default="pending", db_index=True)
    decision_comment = models.TextField(blank=True, default="")
    decided_by = models.CharField(max_length=255, blank=True, default="")
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "gsc_site_request"
        ordering = ["-created_at", "id"]


class WorkingHours(models.Model):
    """Area / GSC working hours reference data."""

    area = models.CharField(max_length=64, blank=True, default="", db_index=True)
    aera_working_hours = models.CharField(max_length=32, blank=True, default="")
    gsc = models.CharField(max_length=64, blank=True, default="", db_index=True)
    gsc_working_hours = models.CharField(max_length=32, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "working_hours"
        ordering = ["id"]
        indexes = [
            models.Index(fields=["area", "gsc"], name="working_hou_area_gsc_idx"),
        ]

    def __str__(self):
        return f"{self.area or '-'} / {self.gsc or '-'} / {self.gsc_working_hours}"


class BpmRofo(models.Model):
    """BPM ROFO planning table by onboarding month and year."""

    # Field order below mirrors the "BPM ROFO" sheet column order in Migration Tracking (1).xlsx.
    status = models.CharField(max_length=32, blank=True, default="")
    country = models.CharField(max_length=128, blank=True, default="")
    region = models.CharField(max_length=64, blank=True, default="")
    area = models.CharField(max_length=128, blank=True, default="")
    gsc_site = models.CharField(max_length=64, blank=True, default="")
    function = models.CharField(max_length=128, blank=True, default="")
    function_id_description = models.CharField(max_length=255, blank=True, default="")
    product = models.CharField(max_length=255, blank=True, default="")
    cost_center = models.CharField(max_length=64, blank=True, default="")
    pid = models.CharField(max_length=512, blank=True, default="")
    project_name = models.CharField(max_length=255, blank=True, default="")
    part_not_part_of_rofo = models.CharField(max_length=16, blank=True, default="")
    gsc_leader = models.CharField(max_length=255, blank=True, default="")
    gsc1_leader = models.CharField(max_length=255, blank=True, default="")
    bpm_owner = models.CharField(max_length=255, blank=True, default="")
    bu = models.CharField(max_length=64, blank=True, default="")
    frontline_staff_cost_per_fte = models.CharField(max_length=32, blank=True, default="")
    gsc_staff_cost_per_fte = models.CharField(max_length=32, blank=True, default="")
    project_cost = models.CharField(max_length=32, blank=True, default="")
    x_column = models.CharField(max_length=32, blank=True, default="")
    base_pids = models.CharField(max_length=64, blank=True, default="")
    positions_to_be_offshored_in_gsc = models.CharField(max_length=64, blank=True, default="")
    positions_to_be_released_in_frontline = models.CharField(max_length=64, blank=True, default="")
    rofo_value = models.CharField(max_length=64, blank=True, default="")
    year = models.PositiveSmallIntegerField(default=0)
    onboarding_month = models.CharField(max_length=32, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "bpm_rofo"
        ordering = ["-year", "project_name", "id"]
        indexes = [
            models.Index(fields=["year", "onboarding_month"]),
            models.Index(fields=["project_name"]),
        ]

    def __str__(self):
        return f"{self.project_name or 'BPM ROFO'} ({self.year or self.onboarding_month})"


class BpmActual(models.Model):
    """BPM Actuals table by onboarding month and year."""

    # Field order below mirrors the "BPM Actual" sheet column order in Migration Tracking (1).xlsx.
    status = models.CharField(max_length=32, blank=True, default="")
    country = models.CharField(max_length=128, blank=True, default="")
    region = models.CharField(max_length=64, blank=True, default="")
    area = models.CharField(max_length=128, blank=True, default="")
    gsc_site = models.CharField(max_length=64, blank=True, default="")
    function = models.CharField(max_length=128, blank=True, default="")
    function_id_description = models.CharField(max_length=255, blank=True, default="")
    product = models.CharField(max_length=255, blank=True, default="")
    cost_center = models.CharField(max_length=64, blank=True, default="")
    pid = models.CharField(max_length=512, blank=True, default="")
    project_name = models.CharField(max_length=255, blank=True, default="")
    part_not_part_of_rofo = models.CharField(max_length=16, blank=True, default="")
    gsc_leader = models.CharField(max_length=255, blank=True, default="")
    gsc1_leader = models.CharField(max_length=255, blank=True, default="")
    bpm_owner = models.CharField(max_length=255, blank=True, default="")
    bu = models.CharField(max_length=64, blank=True, default="")
    frontline_staff_cost_per_fte = models.CharField(max_length=32, blank=True, default="")
    gsc_staff_cost_per_fte = models.CharField(max_length=32, blank=True, default="")
    project_cost = models.CharField(max_length=32, blank=True, default="")
    x_column = models.CharField(max_length=32, blank=True, default="")
    base_pids = models.CharField(max_length=64, blank=True, default="")
    positions_to_be_offshored_in_gsc = models.CharField(max_length=64, blank=True, default="")
    positions_to_be_released_in_frontline = models.CharField(max_length=64, blank=True, default="")
    actual_value = models.CharField(max_length=64, blank=True, default="")
    year = models.PositiveSmallIntegerField(default=0)
    onboarding_month = models.CharField(max_length=32, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "bpm_actual"
        ordering = ["-year", "project_name", "id"]
        indexes = [
            models.Index(fields=["year", "onboarding_month"]),
            models.Index(fields=["project_name"]),
        ]

    def __str__(self):
        return f"{self.project_name or 'BPM Actual'} ({self.year or self.onboarding_month})"


class ProjectAttributesAccess(models.Model):
    """SSO email-based access control for Project Attributes Database tables."""

    email = models.CharField(max_length=255, unique=True, db_index=True)
    is_super_admin = models.BooleanField(default=False)
    fpo_mapping = models.BooleanField(default=False)
    product_ownership = models.BooleanField(default=False)
    gsc_site_mapping = models.BooleanField(default=False)
    service_catalogue = models.BooleanField(default=False)
    working_hours = models.BooleanField(default=False)
    project_gantt = models.BooleanField(default=False)
    migration_intake = models.BooleanField(default=False)
    approval_workflow = models.BooleanField(default=False)
    input_for_approval = models.BooleanField(default=False)
    bpm_rofo = models.BooleanField(default=False)
    bpm_actual = models.BooleanField(default=False)
    access_control = models.BooleanField(default=False)
    scope_statement = models.BooleanField(default=False)
    stakeholder_registration = models.BooleanField(default=False)
    project_charter = models.BooleanField(default=False)
    business_case = models.BooleanField(default=False)
    cost_rates = models.BooleanField(default=False)
    resources = models.BooleanField(default=False)
    access_enablement = models.BooleanField(default=False)
    business_impact_analysis = models.BooleanField(default=False)
    user_name_list = models.BooleanField(default=False)
    migration_team = models.BooleanField(default=False)
    lessons_learnt = models.BooleanField(default=False)
    bau_control_agreement = models.BooleanField(default=False)
    baseline_kpis = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "project_attributes_access"
        ordering = ["email"]

    def __str__(self):
        role = "super_admin" if self.is_super_admin else "user"
        return f"{self.email} ({role})"


class UserNameList(models.Model):
    display_name = models.CharField(max_length=255, db_index=True)
    mail = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "user_name_list"
        ordering = ["display_name", "id"]

    def __str__(self):
        return f"{self.display_name} <{self.mail}>"


class MigrationTeam(models.Model):
    ROLE_CHOICES = [
        ("Manager", "Manager"),
        ("Member", "Member"),
        ("Wpm_Focal", "Wpm_Focal"),
    ]

    role = models.CharField(max_length=16, choices=ROLE_CHOICES)
    email = models.EmailField(max_length=254)

    class Meta:
        db_table = "migration_team"
        ordering = ["id"]

    def __str__(self):
        return f"{self.role} <{self.email}>"


class ApprovalEvidence(models.Model):
    project = models.ForeignKey(MigrationIntakeSubmission, on_delete=models.CASCADE)
    filename = models.CharField(max_length=255)
    content = models.BinaryField()
    uploaded_by = models.CharField(max_length=255)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class BudgetTransferEvidence(ApprovalEvidence):
    pass


class ManualEmailEvidence(ApprovalEvidence):
    pass


class ApprovalWorkflow(models.Model):
    """Approval Workflow statuses — synced automatically; UI is read-only."""

    migration_request_id = models.CharField(max_length=32, unique=True, db_index=True)
    business_case_submitted_date = models.DateTimeField(null=True, blank=True)
    area_head_approval_trigger_date = models.DateTimeField(null=True, blank=True)
    area_head_comments = models.TextField(blank=True, default="")
    area_head_final_date = models.DateTimeField(null=True, blank=True)
    area_head_status = models.CharField(max_length=64, blank=True, default="")
    area_head_approved_by = models.CharField(max_length=255, blank=True, default="")
    pmo_review_comment = models.TextField(blank=True, default="")
    pmo_review_date = models.DateTimeField(null=True, blank=True)
    pmo_status = models.CharField(max_length=64, blank=True, default="")
    pmo_approved_by = models.CharField(max_length=255, blank=True, default="")
    bpm_budget_status = models.CharField(max_length=64, blank=True, default="")
    project_approval = models.JSONField(default=dict, blank=True)
    bpm_status = models.CharField(max_length=64, blank=True, default="")
    bpm_comment = models.TextField(blank=True, default="")
    bpm_review_date = models.DateTimeField(null=True, blank=True)
    bpm_approved_by = models.CharField(max_length=255, blank=True, default="")
    fbp_review_date = models.DateTimeField(null=True, blank=True)
    fbp_comment = models.TextField(blank=True, default="")
    fbp_status = models.CharField(max_length=64, blank=True, default="")
    fbp_approved_by = models.CharField(max_length=255, blank=True, default="")
    wpm_review_date = models.DateTimeField(null=True, blank=True)
    wpm_review_comment = models.TextField(blank=True, default="")
    wpm_review_status = models.CharField(max_length=64, blank=True, default="")
    wpm_approved_by = models.CharField(max_length=255, blank=True, default="")
    gsc_head_date = models.DateTimeField(null=True, blank=True)
    gsc_head_comment = models.TextField(blank=True, default="")
    gsc_head_status = models.CharField(max_length=64, blank=True, default="")
    gsc_head_approved_by = models.CharField(max_length=255, blank=True, default="")
    elt_date = models.DateTimeField(null=True, blank=True)
    elt_comment = models.TextField(blank=True, default="")
    elt_status = models.CharField(max_length=64, blank=True, default="")
    elt_approved_by = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "approval_workflow"
        ordering = ["-updated_at", "id"]

    def __str__(self):
        return f"Approval Workflow — {self.migration_request_id}"


class ProjectGanttPlan(models.Model):
    """Per-project Gantt task week spans (editable bars)."""

    project = models.OneToOneField(
        MigrationIntakeSubmission,
        on_delete=models.CASCADE,
        related_name="gantt_plan",
    )
    migration_request_id = models.CharField(
        max_length=32,
        blank=True,
        default="",
        db_index=True,
        help_text="Denormalized Migration Request ID (e.g. WPM_PRJ_...) for easier lookup.",
    )
    tasks = models.JSONField(
        default=list,
        help_text=(
            "[{id, name, lifecycleStage, plan:{startWeek,endWeek}, actual, "
            "comments:[{id, at, text, updatedBy, fromPlan, toPlan}]}, ...]"
        ),
    )
    meta = models.JSONField(
        default=dict,
        blank=True,
        help_text="Project Gantt Attributes metadata.",
    )
    milestones = models.JSONField(
        default=dict,
        blank=True,
        help_text=(
            "{items: {<milestoneId>[::<cohort>]: {plan:{start,end}, owner:{email,name}, "
            "comments:[{id, at, text, updatedBy, fromPlan, toPlan}]}}}"
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "project_gantt_plan"

    def __str__(self):
        mid = self.migration_request_id or self.project_id
        return f"Gantt plan for {mid}"


class ProjectMilestoneCompletion(models.Model):
    """Manual Complete of a Gantt milestone (optionally per cohort); its time is the Actual date."""

    project = models.ForeignKey(
        MigrationIntakeSubmission,
        on_delete=models.CASCADE,
        related_name="milestone_completions",
    )
    milestone_id = models.CharField(max_length=80)
    cohort = models.CharField(max_length=255, blank=True, default="")
    completed_at = models.DateTimeField()
    completed_by = models.CharField(max_length=254, blank=True, default="")

    class Meta:
        db_table = "project_milestone_completion"
        constraints = [
            models.UniqueConstraint(
                fields=["project", "milestone_id", "cohort"],
                name="uniq_project_milestone_cohort",
            )
        ]


class ProjectPhaseArtefactRisk(models.Model):
    """Current manual At Risk override for one project, Gantt stage and artefact."""

    project = models.ForeignKey(
        MigrationIntakeSubmission,
        on_delete=models.CASCADE,
        related_name="phase_artefact_risks",
    )
    stage = models.CharField(max_length=32)
    artefact_id = models.CharField(max_length=80)
    is_at_risk = models.BooleanField(default=False)
    comment = models.TextField(blank=True, default="")
    updated_by = models.CharField(max_length=254, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "project_phase_artefact_risk"
        constraints = [
            models.UniqueConstraint(
                fields=["project", "stage", "artefact_id"],
                name="uniq_project_phase_artefact_risk",
            )
        ]


class ProjectPhaseArtefactRiskEvent(models.Model):
    MARKED = "marked"
    COMMENT_UPDATED = "comment_updated"
    CLEARED = "cleared"
    ACTION_CHOICES = [
        (MARKED, "Marked At Risk"),
        (COMMENT_UPDATED, "Updated At Risk comment"),
        (CLEARED, "Cleared At Risk"),
    ]

    project = models.ForeignKey(
        MigrationIntakeSubmission,
        on_delete=models.CASCADE,
        related_name="phase_artefact_risk_events",
    )
    stage = models.CharField(max_length=32)
    artefact_id = models.CharField(max_length=80)
    action = models.CharField(max_length=24, choices=ACTION_CHOICES)
    previous_at_risk = models.BooleanField(default=False)
    at_risk = models.BooleanField(default=False)
    previous_comment = models.TextField(blank=True, default="")
    comment = models.TextField(blank=True, default="")
    changed_by = models.CharField(max_length=254)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "project_phase_artefact_risk_event"
        indexes = [
            models.Index(
                fields=["project", "stage", "artefact_id"],
                name="idx_phase_risk_event_lookup",
            )
        ]
