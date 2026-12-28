from django.db import connection
from django.utils import timezone

from api.models import ServiceCatalogue


def _legacy_insert(cursor, fields):
    opts = ServiceCatalogue._meta
    quote_name = connection.ops.quote_name
    table = quote_name(opts.db_table)
    cursor.execute(f"SELECT * FROM {table} WHERE 1 = 0")
    columns = {column[0].casefold(): column[0] for column in cursor.description}
    legacy_fields = [key for key in ("direction", "average_handle_time", "task_name") if key in columns]
    if not legacy_fields:
        return None

    keys = (*fields, "created_at", "updated_at", *legacy_fields)
    column_sql = ", ".join(quote_name(columns[key]) for key in keys)
    placeholders = ", ".join(["%s"] * len(keys))
    sql = f"INSERT INTO {table} ({column_sql}) VALUES ({placeholders})"
    now = timezone.now()
    timestamps = [opts.get_field(key).get_db_prep_save(now, connection) for key in ("created_at", "updated_at")]

    def params(payload):
        return [
            *(payload[key] for key in fields),
            *timestamps,
            *(payload.get("l4", "") if key == "task_name" else "" for key in legacy_fields),
        ]

    return sql, params


def create_catalogue_row(payload: dict[str, str]) -> int:
    """Insert a catalogue row on both the legacy and Django-managed schemas."""
    with connection.cursor() as cursor:
        insert = _legacy_insert(cursor, tuple(payload))
        if insert:
            sql, params = insert
            if connection.vendor == "microsoft":
                cursor.execute(f"SET NOCOUNT ON; {sql}; SELECT CAST(SCOPE_IDENTITY() AS bigint);", params(payload))
                return cursor.fetchone()[0]
            cursor.execute(sql, params(payload))
            return cursor.lastrowid
    return ServiceCatalogue.objects.create(**payload).pk


def append_catalogue_rows(rows: list[dict[str, str]]) -> None:
    with connection.cursor() as cursor:
        insert = _legacy_insert(cursor, tuple(rows[0]))
        if insert:
            sql, params = insert
            cursor.executemany(sql, [params(row) for row in rows])
            return
    ServiceCatalogue.objects.bulk_create([ServiceCatalogue(**row) for row in rows], batch_size=100)
