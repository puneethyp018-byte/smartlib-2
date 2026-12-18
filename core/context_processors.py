CRUMBS = [
    ("/dashboard", ["Dashboard"]), ("/books/shelves", ["Collection", "Department shelves"]),
    ("/books/add", ["Collection", "Add book"]), ("/books/import", ["Collection", "Import from CSV"]),
    ("/books/recommendations", ["Collection", "Recommended"]), ("/books/requests", ["Collection", "Purchase requests"]),
    ("/books/currencies", ["Management", "Currency rates"]), ("/books/", ["Collection", "Catalogue"]),
    ("/circulation/desk", ["Circulation", "Issue & return desk"]), ("/circulation/loans", ["Circulation", "Loans"]),
    ("/circulation/fines", ["Circulation", "Fines"]), ("/circulation/reservations", ["Circulation", "Reservations"]), ("/circulation/my-books", ["My account", "My books & dues"]),
    ("/accounts/members", ["Circulation", "Members"]), ("/accounts/profile", ["My account", "Profile"]),
    ("/accounts/password", ["My account", "Password"]), ("/finance", ["Management", "Financial year"]),
    ("/audit", ["Management", "Stock audit"]), ("/elibrary", ["Collection", "Digital library"]),
    ("/alerts", ["My account", "Alerts"]),
]


def app_context(request):
    data = {"app_name": "SmartLib", "role": None, "profile": None, "unread_count": 0, "crumbs": ["SmartLib"]}
    for prefix, crumbs in CRUMBS:
        if request.path.startswith(prefix):
            data["crumbs"] = crumbs
            break
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and hasattr(user, "profile"):
        data["profile"] = user.profile
        data["role"] = user.profile.role
        data["unread_count"] = user.notifications.filter(is_read=False).count()
    return data
