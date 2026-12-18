from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    """Allow only logged-in users whose profile role is in roles."""

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            profile = getattr(request.user, "profile", None)
            if profile is None or profile.role not in roles:
                raise PermissionDenied("You do not have access to this page.")
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


librarian_required = role_required("LIBRARIAN")
member_required = role_required("STAFF", "STUDENT")
any_role_required = role_required("LIBRARIAN", "STAFF", "STUDENT")
