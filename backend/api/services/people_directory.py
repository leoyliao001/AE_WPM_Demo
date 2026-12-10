from django.db.models import Q

from api.models import UserNameList


def search_people(query):
    matches = UserNameList.objects.filter(
        Q(display_name__icontains=query) | Q(mail__icontains=query)
    ).order_by("display_name", "id")
    count = matches.count()
    rows = [
        {"id": person.id, "displayName": person.display_name, "mail": person.mail}
        for person in matches[:20]
    ]
    return {"count": count, "rows": rows, "hasMore": count > len(rows)}
