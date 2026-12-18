from django.contrib import admin

from .models import AuditFinding, AuditScan, StockAudit

admin.site.register(StockAudit)
admin.site.register(AuditScan)
admin.site.register(AuditFinding)
