from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.test.utils import override_settings

from api.v1.v1_forms.models import Forms
from api.v1.v1_profile.tests.mixins import ProfileTestHelperMixin


@override_settings(USE_TZ=False, TEST_ENV=True)
class TransformReportBaseTest(TestCase, ProfileTestHelperMixin):
    """Shared setup for the transform_form_data_for_report test modules.

    Seeds forms + fake data once per test and exposes the handles the
    split test cases rely on (self.form, self.repeatable_form, self.data,
    self.repeatable_data, self.user, self.administration). Not a test case
    itself; the leading underscore keeps it out of test discovery.
    """

    def call_command(self, *args, **kwargs):
        out = StringIO()
        call_command(
            "fake_complete_data_seeder",
            "--test=true",
            *args,
            stdout=out,
            stderr=StringIO(),
            **kwargs,
        )
        return out.getvalue()

    def setUp(self):
        call_command("administration_seeder", "--test", 1)
        call_command("default_roles_seeder", "--test", 1)
        call_command("form_seeder", "--test", 1)

        self.call_command(repeat=2, test=True, approved=True, draft=False)

        self.form = Forms.objects.get(pk=1)
        self.repeatable_form = Forms.objects.get(pk=4)

        self.data = (
            self.form.form_form_data.filter(is_pending=False)
            .order_by("?")
            .first()
        )

        self.repeatable_data = (
            self.repeatable_form.form_form_data.filter(is_pending=False)
            .order_by("?")
            .first()
        )

        self.user = self.data.created_by
        self.administration = self.data.administration
