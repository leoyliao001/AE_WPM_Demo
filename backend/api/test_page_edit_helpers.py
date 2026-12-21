from api.permissions.attributes_access import normalize_email
from api.services import project_page_edit_lease as leases


class PageEditTestMixin:
    """Supply a real lease for business-rule tests without changing request permissions."""

    def edit_request(self, method, url, data, *, project=None, page=None, format="json", **extra):
        send = getattr(self.client, method)
        # APIClient credentials take precedence over per-request headers.
        email = normalize_email(self.client._credentials.get(
            "HTTP_X_USER_EMAIL", extra.get("HTTP_X_USER_EMAIL", ""),
        ))
        if not email:
            return send(url, data, format=format, **extra)
        page = page or self.edit_page
        lease, token = leases.acquire(project or self.project, page, email)
        self.assertIsNotNone(token, f"Could not acquire {page} edit lease for {email}")
        try:
            return send(url, data, format=format, HTTP_X_PROJECT_EDIT_TOKEN=token, **extra)
        finally:
            leases.release(lease)

    def edit_post(self, url, data, **kwargs):
        return self.edit_request("post", url, data, **kwargs)
