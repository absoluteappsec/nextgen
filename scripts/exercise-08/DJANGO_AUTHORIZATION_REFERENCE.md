# Django authorization examples for the instructor walkthrough

Use these examples when students need to see how the checks in the [Broken Access Control skill](skills/broken-access-control/SKILL.md) appear in Django and Django REST Framework (DRF). The examples assume private reports whose owners can read and modify their own records. An application with role-based exceptions or shared ownership needs to express those rules where it performs each operation.

## Track the owner and scope reads

An ownership field records who owns a report. The lookup enforces that relationship by selecting the record using both the caller-supplied ID and the authenticated user. A UUID can make IDs harder to predict. The lookup still needs the ownership condition.

```python
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import models
from django.shortcuts import get_object_or_404, render


class Report(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=250)


@login_required
def report_detail(request, report_id):
    report = get_object_or_404(Report, pk=report_id, owner=request.user)
    return render(request, "reports/detail.html", {"report": report})
```

Ask students to trace the route to this view and identify where the application establishes identity and where it restricts the object lookup. A login decorator on a different view provides no evidence about this route. [Django authentication and authorization](https://docs.djangoproject.com/en/6.0/topics/auth/default/)

## Scope a DRF queryset and assign ownership on the server

This viewset scopes existing records to the caller. Its serializer makes ownership read-only, and creation assigns the owner from the authenticated request. This example assumes every authenticated user may create their own report. A stricter creation policy belongs at the create action or serializer validation.

```python
from rest_framework import serializers, viewsets
from rest_framework.permissions import IsAuthenticated


class ReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = Report
        fields = ("id", "title", "owner")
        read_only_fields = ("owner",)


class ReportViewSet(viewsets.ModelViewSet):
    serializer_class = ReportSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Report.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)
```

Ask which queryset backs the list and detail actions, and where the write gets its owner. Inspect custom actions separately if they use their own lookups. [DRF access restrictions and object permissions](https://www.django-rest-framework.org/api-guide/permissions/)

## Apply an object-level permission to a detail operation

DRF generic detail views invoke object permissions through `get_object()`. When a custom lookup replaces that method, call `check_object_permissions()` on the returned object. List actions need queryset scoping, and creation needs its own policy because those actions do not retrieve a single existing object.

```python
from rest_framework.generics import RetrieveUpdateDestroyAPIView
from rest_framework.permissions import BasePermission, IsAuthenticated


class IsReportOwner(BasePermission):
    def has_object_permission(self, request, view, obj):
        return obj.owner_id == request.user.pk


class ReportDetail(RetrieveUpdateDestroyAPIView):
    queryset = Report.objects.all()
    serializer_class = ReportSerializer
    permission_classes = [IsAuthenticated, IsReportOwner]
```

Ask students to follow the configured route and show where the permission is called. Defining the class is only the first step. [DRF object-level permissions](https://www.django-rest-framework.org/api-guide/permissions/#object-level-permissions)

## Check authorization on mutations

Review the write route independently from the read route. The example uses a POST-only delete action, Django's normal CSRF middleware, and an owner-scoped lookup before deletion. A route prefix supplies no ownership policy.

```python
from django.shortcuts import redirect
from django.views.decorators.http import require_POST


@require_POST
@login_required
def report_delete(request, report_id):
    report = get_object_or_404(Report, pk=report_id, owner=request.user)
    report.delete()
    return redirect("report-list")
```

For VTM, have students find the write route, identify the expected authorization rule, and cite the evidence that enforces it. When the selected files omit the view or its controls, record which evidence is missing and leave the conclusion unresolved. [Django HTTP method decorators](https://docs.djangoproject.com/en/6.0/topics/http/decorators/#allowed-http-methods)
