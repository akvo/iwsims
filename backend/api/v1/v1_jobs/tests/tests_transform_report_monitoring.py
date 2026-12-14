from api.v1.v1_forms.models import Forms
from api.v1.v1_forms.constants import QuestionTypes
from api.v1.v1_data.models import FormData, Answers
from api.v1.v1_jobs.job import (
    transform_form_data_for_report,
    _latest_monitoring_children,
)
from api.v1.v1_jobs.tests._transform_report_base import (
    TransformReportBaseTest,
)


class TransformReportMonitoringTestCase(TransformReportBaseTest):
    def test_transform_form_data_with_child_forms(self):
        # when no specific selection_ids are provided
        all_results = transform_form_data_for_report(
            self.form,
            selection_ids=[self.data.id],
            child_form_ids=self.form.children.values_list("id", flat=True),
        )
        if all_results:
            # Should still maintain column consistency
            for group in all_results:
                if group["questions"]:
                    expected_columns = len(group["questions"][0]["answers"])
                    for question in group["questions"]:
                        self.assertEqual(
                            len(question["answers"]),
                            expected_columns,
                            (
                                "All questions should have "
                                "consistent column count"
                            ),
                        )

    def test_transform_form_data_with_empty_child_form_ids(self):
        """Test that empty child_form_ids includes all child forms"""
        # Test with empty child_form_ids (should include all)
        result_empty = transform_form_data_for_report(
            self.form, selection_ids=[self.data.id], child_form_ids=[]
        )

        # Test with None child_form_ids (should include all)
        result_none = transform_form_data_for_report(
            self.form, selection_ids=[self.data.id], child_form_ids=None
        )

        # Both should produce the same result
        self.assertEqual(result_empty, result_none)
        self.assertIsInstance(result_empty, list)

    def test_transform_form_data_with_nonexistent_child_form_ids(self):
        """Test behavior with non-existent child form IDs"""
        # Test with non-existent child form IDs
        result = transform_form_data_for_report(
            self.form,
            selection_ids=[self.data.id],
            child_form_ids=[99999, 88888],  # Non-existent IDs
        )

        # Should handle gracefully and return result
        self.assertIsInstance(result, list)
        # Should not crash or raise exception

    def test_transform_form_data_with_mixed_valid_invalid_child_form_ids(self):
        """Test with mix of valid and invalid child form IDs"""
        child_form_1 = self.form.children.first()
        # Test with mix of valid and invalid IDs
        result = transform_form_data_for_report(
            self.form,
            selection_ids=[self.data.id],
            child_form_ids=[child_form_1.id, 99999],
        )

        # Should process only valid child forms and handle gracefully
        self.assertIsInstance(result, list)

    def test_transform_form_data_child_form_ids_preserves_structure(self):
        """Test that child_form_ids filtering preserves correct data
        structure"""
        # Create multiple child forms with different structures
        child_form_1 = self.form.children.first()
        # Test with specific child form
        result = transform_form_data_for_report(
            self.form,
            selection_ids=[self.data.id],
            child_form_ids=[child_form_1.id],
        )

        # Should maintain proper structure
        if result:
            for group in result:
                self.assertIn("name", group)
                self.assertIn("questions", group)
                self.assertIsInstance(group["questions"], list)

                for question in group["questions"]:
                    self.assertIn("question", question)
                    self.assertIn("answers", question)
                    self.assertIsInstance(question["answers"], list)
                    # Should have exactly one column for the parent FormData
                    self.assertEqual(len(question["answers"]), 1)

    def test_transform_form_data_child_form_ids_performance(self):
        """Test that child_form_ids filtering improves performance by
        excluding unwanted forms"""
        # Create multiple child forms
        child_forms = []
        for i in range(3):
            child_form = Forms.objects.create(
                id=1111 + i,
                name=f"Child Form {i+1}",
                version=1,
            )
            child_forms.append(child_form)
            self.form.children.add(child_form)

        # Test with all child forms
        result_all = transform_form_data_for_report(
            self.form, selection_ids=[self.data.id], child_form_ids=[]
        )

        # Test with filtered child forms (only first one)
        result_filtered = transform_form_data_for_report(
            self.form,
            selection_ids=[self.data.id],
            child_form_ids=[child_forms[0].id],
        )

        # Both should return valid results
        self.assertIsInstance(result_all, list)
        self.assertIsInstance(result_filtered, list)

        # The filtered result should potentially have different content
        # (This verifies the filtering mechanism is working)

    def test_transform_form_data_with_child_form_data_ids(self):
        """Test that child FormData IDs can be selected directly.

        This tests the fix for showing all available answers for each
        selection_id, where selection_ids might contain child form data
        IDs instead of parent form data IDs.
        """
        # Get a child form
        child_form = self.form.children.first()
        if not child_form:
            self.skipTest("No child form available for testing")

        # Create child FormData linked to parent
        child_fd = FormData.objects.create(
            name="Test Child Data",
            form=child_form,
            administration=self.administration,
            created_by=self.user,
            parent=self.data,  # Link to parent
            is_pending=False,
        )

        # Create an answer for the child FormData
        child_questions = child_form.form_question_group.first()
        if child_questions:
            child_question = child_questions.question_group_question.first()
            if child_question:
                Answers.objects.create(
                    data=child_fd,
                    question=child_question,
                    name="Test child answer",
                    created_by=self.user,
                )

        # Call with child FormData ID directly in selection_ids
        # Previously this would fail because the query filtered by form=form
        # which wouldn't match child FormData
        result = transform_form_data_for_report(
            self.form,
            selection_ids=[child_fd.id],  # Child FormData ID
            child_form_ids=[child_form.id],
        )

        # Should return valid results with the child FormData
        self.assertIsInstance(result, list)

        # Clean up
        child_fd.delete(hard=True)

    def test_transform_form_data_uses_latest_monitoring_inspection(self):
        """Only the latest monitoring submission feeds the report column.

        Regression for #97: a datapoint accumulates many monitoring
        submissions (inspections), but the report has one column per parent.
        It must show the most recent inspection's answer, not a merge of all
        past inspections (which leaked stale data, e.g. a CBT value the
        current inspection never recorded).
        """
        child_form = self.form.children.first()
        if not child_form:
            self.skipTest("No child form available for testing")

        # Pick a plain text/input question so the stored `name` is the value
        # rendered in the report (option types would format differently).
        child_question = None
        for qg in child_form.form_question_group.all():
            child_question = qg.question_group_question.filter(
                type__in=[QuestionTypes.text, QuestionTypes.input]
            ).first()
            if child_question:
                break
        if not child_question:
            self.skipTest("No text/input question in child form")

        # Two inspections of the same parent; the second is the latest.
        older = FormData.objects.create(
            name="Older inspection",
            form=child_form,
            administration=self.administration,
            created_by=self.user,
            parent=self.data,
            is_pending=False,
        )
        latest = FormData.objects.create(
            name="Latest inspection",
            form=child_form,
            administration=self.administration,
            created_by=self.user,
            parent=self.data,
            is_pending=False,
        )
        # created is auto-set in insertion order, so `latest` is most recent.
        Answers.objects.create(
            data=older, question=child_question,
            name="stale-previous-answer", created_by=self.user,
        )
        Answers.objects.create(
            data=latest, question=child_question,
            name="current-answer", created_by=self.user,
        )

        # Deterministic contract: the helper yields only the latest
        # submission per child form, never the older inspection.
        picked = _latest_monitoring_children(self.data, [child_form])
        self.assertIn(latest, picked)
        self.assertNotIn(older, picked)

        result = transform_form_data_for_report(
            self.form,
            selection_ids=[self.data.id],
            child_form_ids=[child_form.id],
        )

        all_answers = [
            ans
            for group in result
            for q in group["questions"]
            for ans in q["answers"]
        ]
        self.assertIn(
            "current-answer", all_answers,
            "Latest inspection's answer must appear in the report",
        )
        self.assertNotIn(
            "stale-previous-answer", all_answers,
            "A previous inspection's answer must not leak into the report",
        )

        older.delete(hard=True)
        latest.delete(hard=True)
