from api.models import MigrationIntakeOption


PARENT_CATEGORIES = {
    MigrationIntakeOption.Category.AREA: MigrationIntakeOption.Category.REGION,
    MigrationIntakeOption.Category.COUNTRY: MigrationIntakeOption.Category.AREA,
    MigrationIntakeOption.Category.DEFAULT_SITE: MigrationIntakeOption.Category.AREA,
    MigrationIntakeOption.Category.PRODUCT: MigrationIntakeOption.Category.FUNCTION,
}


def get_intake_options():
    rows = list(
        MigrationIntakeOption.objects.filter(is_active=True).order_by(
            "category", "parent_value", "sort_order", "label", "value",
        )
    )
    result = {
        "migrationTypes": [],
        "programs": [],
        "regionAreaMapping": {},
        "areaCountryMapping": {},
        "areaLocationMapping": {},
        "customLocationStrategyOptions": [],
        "functionProductMapping": {},
        "languageOptions": [],
    }
    for row in rows:
        if row.category == MigrationIntakeOption.Category.REGION:
            result["regionAreaMapping"][row.value] = []
        elif row.category == MigrationIntakeOption.Category.FUNCTION:
            result["functionProductMapping"][row.value] = []
    for row in rows:
        if row.category == MigrationIntakeOption.Category.MIGRATION_TYPE:
            result["migrationTypes"].append({"value": row.value, "label": row.label})
        elif row.category == MigrationIntakeOption.Category.PROGRAM:
            result["programs"].append({"value": row.value, "label": row.label})
        elif row.category == MigrationIntakeOption.Category.REGION:
            continue
        elif row.category == MigrationIntakeOption.Category.AREA:
            result["regionAreaMapping"].setdefault(row.parent_value, []).append(row.value)
            result["areaCountryMapping"].setdefault(row.value, [])
            result["areaLocationMapping"].setdefault(row.value, {"supportingSites": []})
        elif row.category == MigrationIntakeOption.Category.COUNTRY:
            result["areaCountryMapping"].setdefault(row.parent_value, []).append(row.value)
        elif row.category == MigrationIntakeOption.Category.DEFAULT_SITE:
            result["areaLocationMapping"].setdefault(row.parent_value, {"supportingSites": []})
            result["areaLocationMapping"][row.parent_value]["supportingSites"].append(row.value)
        elif row.category == MigrationIntakeOption.Category.CUSTOM_SITE:
            result["customLocationStrategyOptions"].append(row.value)
        elif row.category == MigrationIntakeOption.Category.FUNCTION:
            continue
        elif row.category == MigrationIntakeOption.Category.PRODUCT:
            result["functionProductMapping"].setdefault(row.parent_value, []).append(row.value)
        elif row.category == MigrationIntakeOption.Category.LANGUAGE:
            result["languageOptions"].append(row.label)
    return result


def all_location_strategy_options():
    intake_options = get_intake_options()
    options = []
    for mapping in intake_options["areaLocationMapping"].values():
        options.extend(mapping.get("supportingSites", []))
    options.extend(intake_options["customLocationStrategyOptions"])
    return list(dict.fromkeys(value for value in options if value))


def validate_intake_selections(project, changes):
    intake_options = get_intake_options()

    def options_for(mapping, parents):
        return {value for parent in parents for value in mapping.get(parent, [])}

    areas = project.areas or []
    rules = {
        "migration_type": ([item["label"] for item in intake_options["migrationTypes"]], set()),
        "program": ({item["value"] for item in intake_options["programs"]}, set()),
        "region": (intake_options["regionAreaMapping"], set()),
        "areas": (intake_options["regionAreaMapping"].get(project.region, []), {"region"}),
        "countries": (options_for(intake_options["areaCountryMapping"], areas), {"region", "areas"}),
        "function_name": (intake_options["functionProductMapping"], set()),
        "products": (intake_options["functionProductMapping"].get(project.function_name, []), {"function_name"}),
        "default_location_strategies": (
            {site for area in areas for site in intake_options["areaLocationMapping"].get(area, {}).get("supportingSites", [])},
            {"region", "areas", "location_strategy_custom"},
        ),
        "custom_location_strategies": (intake_options["customLocationStrategyOptions"], {"location_strategy_custom"}),
    }
    for field, (options, parents) in rules.items():
        if field not in changes and not parents.intersection(changes):
            continue
        if field == "default_location_strategies" and project.location_strategy_custom:
            continue
        if field == "custom_location_strategies" and not project.location_strategy_custom:
            continue
        raw = getattr(project, field)
        if field == "program" and not raw:
            continue
        values = raw if isinstance(raw, list) else [raw]
        if any(value not in options for value in values):
            raise ValueError(f"{field} contains selections unavailable for the selected parent. Review the Intake choices.")
    if project.location_strategy_custom:
        old_strategy = changes.get("location_strategy_custom", {}).get("old", True)
        old_sites = changes.get("custom_location_strategies", {}).get("old", project.custom_location_strategies)
        if not old_strategy or set(project.custom_location_strategies) - set(old_sites):
            raise ValueError("New custom destination selections require approval at the Intake source before use in Business Case.")


def validate_intake_payload(payload):
    options = get_intake_options()
    migration_types = {item["label"] for item in options["migrationTypes"]}
    if payload.get("migrationType") not in migration_types:
        raise ValueError("Choose an available Migration Type.")
    program = payload.get("program")
    if isinstance(program, str) and program.strip() and program.strip() not in {
        item["value"] for item in options["programs"]
    }:
        raise ValueError("Choose an available Program.")
    region = payload.get("region")
    areas = payload.get("areas") or []
    countries = payload.get("countries") or []
    if region not in options["regionAreaMapping"]:
        raise ValueError("Choose an available Region.")
    valid_areas = set(options["regionAreaMapping"].get(region, []))
    if not set(areas).issubset(valid_areas):
        raise ValueError("Choose Areas available for the selected Region.")
    valid_countries = {
        country
        for area in areas
        for country in options["areaCountryMapping"].get(area, [])
    }
    if not set(countries).issubset(valid_countries):
        raise ValueError("Choose Countries available for the selected Areas.")
    function = payload.get("function")
    if function not in options["functionProductMapping"]:
        raise ValueError("Choose an available Function.")
    if not set(payload.get("products") or []).issubset(set(options["functionProductMapping"].get(function, []))):
        raise ValueError("Choose Products available for the selected Function.")
    if not set(payload.get("languageDependencies") or []).issubset(set(options["languageOptions"])):
        raise ValueError("Choose available Languages.")
    if payload.get("locationStrategyCustom"):
        if not set(payload.get("customLocationStrategies") or []).issubset(set(options["customLocationStrategyOptions"])):
            raise ValueError("Choose available custom Location Strategies.")
    else:
        valid_sites = {
            site
            for area in areas
            for site in options["areaLocationMapping"].get(area, {}).get("supportingSites", [])
        }
        if not set(payload.get("defaultLocationStrategies") or []).issubset(valid_sites):
            raise ValueError("Choose Location Strategies available for the selected Areas.")
