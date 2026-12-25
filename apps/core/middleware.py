"""HTTP security headers middleware."""
from django.conf import settings


class SecurityHeadersMiddleware:
    """Attach baseline defensive HTTP headers to every response."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("X-Frame-Options", "DENY")
        response.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=(), payment=()",
        )

        # Baseline CSP allowing local assets + Bootstrap 5 / Chart.js / Icons CDNs.
        # In production, consider bundling static assets locally and removing CDN hosts.
        if "Content-Security-Policy" not in response:
            csp_directives = [
                "default-src 'self'",
                "script-src 'self' https://cdn.jsdelivr.net",
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com",
                "font-src 'self' https://cdn.jsdelivr.net https://fonts.gstatic.com data:",
                "img-src 'self' data: blob:",
                "connect-src 'self'",
                "frame-ancestors 'none'",
                "base-uri 'self'",
                "form-action 'self'",
            ]
            if not settings.DEBUG:
                csp_directives.append("upgrade-insecure-requests")
            response["Content-Security-Policy"] = "; ".join(csp_directives)

        return response
