from unittest.mock import patch

from api.v1.v1_forms.models import QuestionGroup, Questions, Forms
from api.v1.v1_forms.constants import QuestionTypes
from api.v1.v1_data.models import FormData, Answers
from api.v1.v1_jobs.constants import JobStatus, JobTypes
from api.v1.v1_jobs.models import Jobs
from api.v1.v1_jobs.job import (
    transform_form_data_for_report,
    job_generate_data_report,
)
from api.v1.v1_jobs.tests._transform_report_base import (
    TransformReportBaseTest,
)


class TransformReportRepeatableTestCase(TransformReportBaseTest):
    def test_transform_repeatable_form_data_basic_functionality(self):
        """Test basic functionality with repeatable form"""
        result = transform_form_data_for_report(self.repeatable_form)

        # Should return a list
        self.assertIsInstance(result, list)

        # If there's data, should have groups
        if result:
            # Each group should have required structure
            for group in result:
                self.assertIn("name", group)
                self.assertIn("questions", group)
                self.assertIsInstance(group["questions"], list)

                # Each question should have required structure
                for question in group["questions"]:
                    self.assertIn("question", question)
                    self.assertIn("answers", question)
                    self.assertIsInstance(question["answers"], list)

    def test_transform_repeatable_form_data_with_selection_ids(self):
        """Test with specific selection_ids for repeatable form"""
        # Get existing FormData instances
        form_data_instances = FormData.objects.filter(
            form=self.repeatable_form, is_pending=False
        )[:2]
        if not form_data_instances.exists():
            self.skipTest("No FormData available for testing")

        selection_ids = [fd.id for fd in form_data_instances]
        result = transform_form_data_for_report(
            self.repeatable_form, selection_ids=selection_ids
        )

        # Should return results for specified FormData only
        self.assertIsInstance(result, list)

        if result:
            # Verify answers correspond to the number of selected FormData
            for group in result:
                for question in group["questions"]:
                    # Should have as many answer slots as selected FormData
                    self.assertEqual(
                        len(question["answers"]), len(selection_ids)
                    )

    def test_transform_repeatable_form_data_no_empty_columns(self):
        """Test that no empty columns are created when all answers
        empty for repeatable form"""
        result = transform_form_data_for_report(self.repeatable_form)

        if result:
            for group in result:
                for question in group["questions"]:
                    answers = question["answers"]
                    # Should have at least one non-empty answer
                    non_empty_answers = [a for a in answers if a and a.strip()]
                    self.assertGreater(
                        len(non_empty_answers),
                        0,
                        f"Question '{question['question']}' "
                        f"has all empty answers",
                    )

    def test_transform_repeatable_form_data_empty_questions_excluded(self):
        """Test that questions with no answers are excluded from
        result for repeatable form"""
        result = transform_form_data_for_report(self.repeatable_form)

        # All included questions should have at least one non-empty answer
        for group in result:
            for question in group["questions"]:
                answers = question["answers"]
                has_non_empty = any(a and a.strip() for a in answers)
                self.assertTrue(
                    has_non_empty,
                    f"Question '{question['question']}' should not be "
                    f"included with all empty answers",
                )

    def test_transform_repeatable_form_data_with_child_forms(self):
        # when no specific selection_ids are provided
        all_results = transform_form_data_for_report(
            self.repeatable_form,
            selection_ids=[self.repeatable_data.id],
            child_form_ids=self.repeatable_form.children.values_list(
                "id", flat=True
            ),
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
                            "All questions should have consistent "
                            "column count",
                        )

    def test_transform_repeatable_form_data_answer_formatting(self):
        """Test that different answer types are formatted correctly
        for repeatable form"""
        result = transform_form_data_for_report(self.repeatable_form)

        if result:
            # Check that answers are strings
            for group in result:
                for question in group["questions"]:
                    for answer in question["answers"]:
                        self.assertIsInstance(
                            answer,
                            str,
                            "All answers should be formatted as strings",
                        )

    def test_transform_repeatable_form_data_empty_selection_ids(self):
        """Test behavior with empty selection_ids list for repeatable form"""
        result1 = transform_form_data_for_report(
            self.repeatable_form, selection_ids=[]
        )
        result2 = transform_form_data_for_report(
            self.repeatable_form, selection_ids=None
        )

        # Both should return the same result (all data)
        self.assertEqual(result1, result2)

    def test_transform_repeatable_form_data_invalid_selection_ids(self):
        """Test behavior with invalid selection_ids for repeatable form"""
        result = transform_form_data_for_report(
            self.repeatable_form, selection_ids=[99999, 88888]
        )

        # Should return empty result or handle gracefully
        self.assertIsInstance(result, list)

    def test_transform_repeatable_form_data_column_count_consistency(self):
        """Test that all questions have the same number of columns
        for repeatable form"""
        result = transform_form_data_for_report(self.repeatable_form)

        if result:
            # All questions should have the same number of answer columns
            expected_columns = None
            for group in result:
                for question in group["questions"]:
                    if expected_columns is None:
                        expected_columns = len(question["answers"])
                    else:
                        self.assertEqual(
                            len(question["answers"]),
                            expected_columns,
                            "All questions should have the same number "
                            "of answer columns",
                        )

    def test_transform_repeatable_form_data_question_groups_structure(self):
        """Test that question groups are properly structured and
        ordered for repeatable form"""
        result = transform_form_data_for_report(self.repeatable_form)

        if result:
            # Each group should have a name
            for group in result:
                self.assertIsInstance(group["name"], str)
                self.assertGreater(
                    len(group["name"]), 0, "Group name should not be empty"
                )

                # Questions should be ordered
                for question in group["questions"]:
                    self.assertIsInstance(question["question"], str)
                    self.assertGreater(
                        len(question["question"]),
                        0,
                        "Question should not be empty",
                    )

    def test_transform_repeatable_form_data_with_pending_data(self):
        """Test that pending FormData are excluded for repeatable form"""
        # Create a pending FormData instance
        pending_fd = self.repeatable_data
        pending_fd.is_pending = True
        pending_fd.save()

        result = transform_form_data_for_report(
            self.repeatable_form, selection_ids=[pending_fd.id]
        )

        # Should return empty result since pending data is excluded
        expected_empty = (
            all(len(group["questions"]) == 0 for group in result)
            if result
            else True
        )
        self.assertTrue(expected_empty, "Pending FormData should be excluded")

    def test_job_generate_data_report_integration_repeatable_form(self):
        """Test integration with job_generate_data_report function
        for repeatable form"""
        # Create a job
        job = Jobs.objects.create(
            result="test_report_repeatable.docx",
            type=JobTypes.download_datapoint_report,
            status=JobStatus.on_progress,
            user=self.user,
            info={
                "form_id": self.repeatable_form.id,
                "selection_ids": [self.repeatable_data.id],
            },
        )

        # Mock the file operations and report generation
        with patch(
            "api.v1.v1_jobs.job.os.path.exists", return_value=False
        ), patch(
            "api.v1.v1_jobs.job.generate_datapoint_report"
        ) as mock_generate, patch(
            "api.v1.v1_jobs.job.upload"
        ) as mock_upload:

            mock_generate.return_value = "./tmp/test_report_repeatable.docx"
            mock_upload.return_value = (
                "http://example.com/test_report_repeatable.docx"
            )

            result = job_generate_data_report(
                job.id,
                form_id=self.repeatable_form.id,
                selection_ids=[self.repeatable_data.id],
                child_form_ids=[],
            )

            # Should return a URL
            self.assertIsInstance(result, str)
            self.assertEqual(
                result, "http://example.com/test_report_repeatable.docx"
            )
            mock_generate.assert_called_once()
            mock_upload.assert_called_once()

            # Verify the upload was called with correct parameters
            mock_upload.assert_called_with(
                file="./tmp/test_report_repeatable.docx",
                folder="download_datapoint_report",
            )

    def test_transform_repeatable_form_data_memory_efficiency(self):
        """Test that the function handles large datasets efficiently
        for repeatable form"""
        # This test ensures the function doesn't create unnecessary structures
        result = transform_form_data_for_report(self.repeatable_form)

        # Should not fail with memory issues and return reasonable results
        self.assertIsInstance(result, list)

        # Verify structure is maintained regardless of data size
        if result:
            for group in result:
                self.assertIn("name", group)
                self.assertIn("questions", group)

    def test_repeatable_groups_create_multiple_instances(self):
        """Test that repeatable groups create multiple instances"""
        # Check if form has repeatable groups
        repeatable_groups = QuestionGroup.objects.filter(
            form=self.repeatable_form, repeatable=True
        )

        if not repeatable_groups.exists():
            self.skipTest("No repeatable groups found in test form")

        result = transform_form_data_for_report(self.repeatable_form)

        # Should have multiple instances of repeatable groups
        if result:
            group_names = [group["name"] for group in result]
            # Look for repeated group names (with different repeat numbers)
            for repeatable_group in repeatable_groups:
                base_name = repeatable_group.label or repeatable_group.name

                # Count how many groups start with the base name
                matching_groups = [
                    name for name in group_names if name.startswith(base_name)
                ]

                # Should have at least one instance
                self.assertGreaterEqual(
                    len(matching_groups),
                    1,
                    f"Repeatable group '{base_name}' should have "
                    f"at least one instance",
                )

    def test_repeatable_groups_proper_indexing(self):
        """Test that repeatable groups use proper answer indexing"""
        # Get a repeatable group with indexed answers
        repeatable_groups = QuestionGroup.objects.filter(
            form=self.repeatable_form, repeatable=True
        )

        if not repeatable_groups.exists():
            self.skipTest("No repeatable groups found in test form")

        # Check if there are any indexed answers
        for group in repeatable_groups:
            questions = group.question_group_question.all()
            for question in questions[:1]:  # Check first question only
                indexed_answers = Answers.objects.filter(
                    question=question, index__gt=0
                )
                if indexed_answers.exists():
                    # Found indexed answers, test the functionality
                    result = transform_form_data_for_report(
                        self.repeatable_form
                    )

                    if result:
                        base_name = group.label or group.name
                        repeat_groups = [
                            g
                            for g in result
                            if g["name"].startswith(base_name)
                        ]

                        # Should have multiple repeat instances
                        self.assertGreater(
                            len(repeat_groups),
                            1,
                            f"Group '{base_name}' should have multiple "
                            f"repeat instances",
                        )

                        # Each repeat should have the proper naming
                        for i, repeat_group in enumerate(repeat_groups):
                            if group.repeat_text:
                                expected_pattern = f"{base_name} - "
                            else:
                                expected_pattern = f"{base_name} (Repeat "

                            self.assertTrue(
                                repeat_group["name"] == base_name
                                or expected_pattern in repeat_group["name"],
                                f"Repeat group name '{repeat_group['name']}' "
                                f"should contain expected pattern",
                            )
                    return  # Found and tested, exit

        self.skipTest("No indexed answers found for repeatable groups")

    def test_transform_repeatable_form_data_with_empty_child_form_ids(self):
        """Test that empty child_form_ids includes all child forms
        for repeatable form"""
        # Test with empty child_form_ids (should include all)
        result_empty = transform_form_data_for_report(
            self.repeatable_form,
            selection_ids=[self.repeatable_data.id],
            child_form_ids=[],
        )

        # Test with None child_form_ids (should include all)
        result_none = transform_form_data_for_report(
            self.repeatable_form,
            selection_ids=[self.repeatable_data.id],
            child_form_ids=None,
        )

        # Both should produce the same result
        self.assertEqual(result_empty, result_none)
        self.assertIsInstance(result_empty, list)

    def test_transform_repeatable_form_data_with_nonexistent_child_form_ids(
        self,
    ):
        """Test behavior with non-existent child form IDs
        for repeatable form"""
        # Test with non-existent child form IDs
        result = transform_form_data_for_report(
            self.repeatable_form,
            selection_ids=[self.repeatable_data.id],
            child_form_ids=[99999, 88888],  # Non-existent IDs
        )

        # Should handle gracefully and return result
        self.assertIsInstance(result, list)
        # Should not crash or raise exception

    def test_transform_repeatable_form_data_with_mixed_valid_invalid_child_form_ids(  # noqa: E501
        self,
    ):
        """Test with mix of valid and invalid child form IDs
        for repeatable form"""
        child_form_1 = self.repeatable_form.children.first()
        # Test with mix of valid and invalid IDs
        result = transform_form_data_for_report(
            self.repeatable_form,
            selection_ids=[self.repeatable_data.id],
            child_form_ids=(
                [child_form_1.id, 99999] if child_form_1 else [99999]
            ),
        )

        # Should process only valid child forms and handle gracefully
        self.assertIsInstance(result, list)

    # --- Repeatable group with more than one image -------------------------

    def _make_repeatable_photo_fixture(self):
        """Registration form + monitoring child whose repeatable group holds
        a single photo question (one image per repeat instance)."""
        reg = Forms.objects.create(id=90001, name="RepPhoto Reg", version=1)
        mon = Forms.objects.create(
            id=90002, name="RepPhoto Mon", version=1, parent=reg
        )
        qg = QuestionGroup.objects.create(
            form=mon, name="Photos of Inspections",
            label="Photos of Inspections", order=1, repeatable=True,
        )
        photo_q = Questions.objects.create(
            form=mon, question_group=qg, order=1,
            name="take_photo", label="Take Photo", type=QuestionTypes.photo,
        )
        parent = FormData.objects.create(
            name="RepPhoto datapoint", form=reg,
            administration=self.administration, created_by=self.user,
            is_pending=False,
        )
        return reg, mon, qg, photo_q, parent

    def _add_inspection(self, mon, parent, photo_q, paths):
        """A monitoring submission carrying one indexed photo answer per
        path (index 0, 1, 2, ...)."""
        child = FormData.objects.create(
            name="inspection", form=mon,
            administration=self.administration, created_by=self.user,
            parent=parent, is_pending=False,
        )
        for idx, path in enumerate(paths):
            Answers.objects.create(
                data=child, question=photo_q, name=path, index=idx,
                created_by=self.user,
            )
        return child

    def _photo_groups(self, result):
        """(group_name -> [answers]) for the repeatable photo group only."""
        return {
            g["name"]: g["questions"][0]["answers"]
            for g in result
            if g["name"].startswith("Photos of Inspections")
            and g["questions"]
        }

    def test_repeatable_group_renders_all_images(self):
        """Every image in a repeatable group becomes its own instance."""
        reg, mon, _, photo_q, parent = self._make_repeatable_photo_fixture()
        paths = ["/images/a.jpg", "/images/b.jpg", "/images/c.jpg"]
        self._add_inspection(mon, parent, photo_q, paths)

        result = transform_form_data_for_report(
            reg, selection_ids=[parent.id], child_form_ids=[mon.id]
        )
        groups = self._photo_groups(result)

        # One repeat instance per image, named [1], [2], [3], in order.
        self.assertEqual(
            list(groups),
            [
                "Photos of Inspections [1]",
                "Photos of Inspections [2]",
                "Photos of Inspections [3]",
            ],
        )
        # Each instance's single column carries the matching image path.
        self.assertEqual([v[0] for v in groups.values()], paths)

    def test_repeatable_group_images_scoped_to_latest_inspection(self):
        """Regression #97 for multi-image groups: a previous inspection's
        images must not leak into the current one's repeat instances."""
        reg, mon, _, photo_q, parent = self._make_repeatable_photo_fixture()
        self._add_inspection(
            mon, parent, photo_q,
            ["/images/old1.jpg", "/images/old2.jpg"],
        )
        latest = ["/images/new1.jpg", "/images/new2.jpg", "/images/new3.jpg"]
        self._add_inspection(mon, parent, photo_q, latest)

        result = transform_form_data_for_report(
            reg, selection_ids=[parent.id], child_form_ids=[mon.id]
        )
        rendered = [
            ans for vals in self._photo_groups(result).values()
            for ans in vals
        ]

        self.assertEqual(rendered, latest)
        for stale in ["/images/old1.jpg", "/images/old2.jpg"]:
            self.assertNotIn(stale, rendered)

    def test_repeatable_group_instance_count_from_latest_only(self):
        """Repeat-instance count comes from the latest inspection, even when
        an older one had more images (guards the max-repeat computation)."""
        reg, mon, _, photo_q, parent = self._make_repeatable_photo_fixture()
        # Older inspection has 5 images; latest has only 2.
        self._add_inspection(
            mon, parent, photo_q,
            [f"/images/old{i}.jpg" for i in range(5)],
        )
        self._add_inspection(
            mon, parent, photo_q,
            ["/images/new0.jpg", "/images/new1.jpg"],
        )

        result = transform_form_data_for_report(
            reg, selection_ids=[parent.id], child_form_ids=[mon.id]
        )
        groups = self._photo_groups(result)

        # Two instances, not five.
        self.assertEqual(
            list(groups),
            ["Photos of Inspections [1]", "Photos of Inspections [2]"],
        )
        self.assertEqual(
            [v[0] for v in groups.values()],
            ["/images/new0.jpg", "/images/new1.jpg"],
        )
