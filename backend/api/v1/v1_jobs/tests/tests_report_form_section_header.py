import os
import tempfile

from django.test import TestCase
from docx import Document

from api.v1.v1_forms.constants import QuestionTypes
from api.v1.v1_data.models import FormData, Answers
from api.v1.v1_jobs.job import transform_form_data_for_report
from api.v1.v1_jobs.tests._transform_report_base import (
    TransformReportBaseTest,
)
from utils.report_generator import generate_datapoint_report


def _cell_texts(path):
    doc = Document(path)
    return [
        cell.text
        for table in doc.tables
        for row in table.rows
        for cell in row.cells
    ]


class ReportFormSectionHeaderRenderTestCase(TestCase):
    """Renderer: the DOCX divides groups by their monitoring form name.

    Without a divider, groups from different monitoring forms stack in one
    column and a reader reads one form's answers (e.g. a CBT value) as the
    inspection they actually did on a different form.
    """

    def _render(self, report_data, form_name, display_names):
        tmp = tempfile.NamedTemporaryFile(suffix=".docx", delete=False)
        tmp.close()
        self.addCleanup(lambda: os.path.exists(tmp.name)
                        and os.unlink(tmp.name))
        path = generate_datapoint_report(
            report_data,
            file_path=tmp.name,
            form_name=form_name,
            display_names=display_names,
        )
        return _cell_texts(path)

    def test_monitoring_form_gets_labelled_section_header(self):
        report_data = [
            {"questions": [
                {"question": "Display Name", "answers": ["DP-1"]},
            ]},
            {
                "name": "Registration Group",
                "form_name": "Registration Form",
                "questions": [
                    {"question": "Village Name", "answers": ["Namau"]},
                ],
            },
            {
                "name": "Inspection Group",
                "form_name": "Water Quality Monitoring",
                "questions": [
                    {"question": "E.Coli", "answers": ["2.87"]},
                ],
            },
        ]
        texts = self._render(
            report_data, "Registration Form", ["DP-1"]
        )
        self.assertTrue(
            any("Monitoring Form: Water Quality Monitoring" in t
                for t in texts),
            "monitoring form section header must be rendered",
        )

    def test_registration_form_has_no_redundant_header(self):
        # Registration form name equals the report title, so repeating it as
        # a section header would be noise.
        report_data = [
            {
                "name": "Registration Group",
                "form_name": "Registration Form",
                "questions": [
                    {"question": "Village Name", "answers": ["Namau"]},
                ],
            },
        ]
        texts = self._render(
            report_data, "Registration Form", ["DP-1"]
        )
        self.assertFalse(
            any("Monitoring Form: Registration Form" in t for t in texts),
            "registration form should not get a redundant section header",
        )

    def test_each_monitoring_form_gets_its_own_header(self):
        report_data = [
            {
                "name": "Reg Group",
                "form_name": "Registration Form",
                "questions": [
                    {"question": "Village Name", "answers": ["Namau"]},
                ],
            },
            {
                "name": "WQ Group",
                "form_name": "Water Quality Monitoring",
                "questions": [{"question": "E.Coli", "answers": ["2.87"]}],
            },
            {
                "name": "EPS Group",
                "form_name": "EPS Monitoring",
                "questions": [{"question": "Turbidity", "answers": ["0.08"]}],
            },
        ]
        texts = self._render(
            report_data, "Registration Form", ["DP-1"]
        )
        self.assertTrue(
            any("Monitoring Form: Water Quality Monitoring" in t
                for t in texts)
        )
        self.assertTrue(
            any("Monitoring Form: EPS Monitoring" in t for t in texts)
        )

    def test_groups_without_form_name_render_no_header(self):
        # Legacy / datapoint-info groups carry no form_name and must not
        # trigger a divider.
        report_data = [
            {
                "name": "Some Group",
                "questions": [
                    {"question": "Village Name", "answers": ["Namau"]},
                ],
            },
        ]
        texts = self._render(
            report_data, "Registration Form", ["DP-1"]
        )
        self.assertFalse(
            any(t.startswith("Monitoring Form:") for t in texts)
        )


class ReportFormSectionHeaderTransformTestCase(TransformReportBaseTest):
    """Transform: every emitted group is tagged with its owning form name."""

    def test_groups_tagged_with_form_name(self):
        child_form = self.form.children.first()
        if not child_form:
            self.skipTest("No child form available for testing")

        child_fd = FormData.objects.create(
            name="Child inspection",
            form=child_form,
            administration=self.administration,
            created_by=self.user,
            parent=self.data,
            is_pending=False,
        )
        # Answer a question in each child group so the groups aren't dropped
        # as empty and the child form's name reaches the result.
        for qg in child_form.form_question_group.all():
            q = qg.question_group_question.filter(
                type__in=[QuestionTypes.text, QuestionTypes.input]
            ).first()
            if q:
                Answers.objects.create(
                    data=child_fd, question=q,
                    name="an answer", created_by=self.user,
                )

        result = transform_form_data_for_report(
            self.form,
            selection_ids=[self.data.id],
            child_form_ids=[child_form.id],
        )

        named_groups = [g for g in result if "name" in g]
        self.assertTrue(named_groups, "expected at least one named group")
        for group in named_groups:
            self.assertIn(
                "form_name", group,
                "every named group must carry its owning form name",
            )

        child_groups = [
            g for g in result if g.get("form_name") == child_form.name
        ]
        self.assertTrue(
            child_groups,
            "monitoring form groups must be labelled with the child "
            "form name so they are distinguishable in the report",
        )
        self.assertNotEqual(child_form.name, self.form.name)

        child_fd.delete(hard=True)
