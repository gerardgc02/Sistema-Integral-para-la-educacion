import asyncio
import io
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import HTTPException, UploadFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main


class AcademicTaskWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "tasks.db"
        self.original_database_path = main.DB_NAME
        main.DB_NAME = str(self.database_path)
        with sqlite3.connect(self.database_path) as conn:
            conn.executescript((Path(main.__file__).with_name("schema.sql")).read_text())
            conn.executemany(
                "INSERT INTO roles (id, name, description) VALUES (?, ?, ?)",
                [
                    (1, "alumno", "Alumno"),
                    (2, "maestro", "Maestro"),
                    (3, "control", "Control Escolar"),
                    (4, "soporte", "Soporte"),
                ],
            )
            conn.executemany(
                """
                INSERT INTO users (id, username, password_hash, full_name, role_id)
                VALUES (?, ?, 'test', ?, ?)
                """,
                [
                    (1, "student1", "Alumno Uno", 1),
                    (2, "teacher1", "Maestro Uno", 2),
                    (3, "student2", "Alumno Dos", 1),
                    (4, "control1", "Control Escolar", 3),
                ],
            )
            conn.execute(
                """
                INSERT INTO subjects (id, code, name, credits, semester_level, group_name)
                VALUES (1, 'MAT1', 'Matemáticas', 5, 1, 'A')
                """
            )
            conn.execute(
                """
                INSERT INTO schedules (
                    user_id, subject_id, semester_period, day_of_week,
                    start_time, end_time, room
                ) VALUES (2, 1, '2026-A', 'Lunes', '08:00', '09:00', 'Aula 1')
                """
            )
            conn.executemany(
                """
                INSERT INTO student_grades (user_id, subject_id, semester_period)
                VALUES (?, 1, '2026-A')
                """,
                [(1,), (3,)],
            )
        main.migrate_roles()

    def tearDown(self):
        main.DB_NAME = self.original_database_path
        main.TASK_PDF_DIRECTORY = Path(main.__file__).resolve().parent / "uploads" / "tasks"
        main.MAX_PDF_SIZE = 500 * 1024 * 1024
        self.temp_dir.cleanup()

    def create_pdf_task(self):
        return main.create_academic_task(
            main.TaskPayload(
                teacher_id=2,
                subject_id=1,
                semester_period="2026-A",
                title="Entrega PDF",
                task_type="pdf",
                due_at=datetime.now(timezone.utc) + timedelta(hours=1),
                max_points=10,
            )
        )

    def test_existing_database_migration_adds_assessment_weight_columns(self):
        with sqlite3.connect(":memory:") as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("CREATE TABLE exams (id TEXT PRIMARY KEY)")
            conn.execute("CREATE TABLE academic_tasks (id TEXT PRIMARY KEY)")

            main._migrate_assessment_weight_columns(conn)
            main._migrate_assessment_weight_columns(conn)

            for table in ("exams", "academic_tasks"):
                columns = {
                    row["name"] for row in conn.execute(f"PRAGMA table_info({table})")
                }
                self.assertIn("unit_number", columns)
                self.assertIn("weight_percent", columns)

    def test_legacy_unit_limit_migration_preserves_assessment_relations(self):
        schema = Path(main.__file__).with_name("schema.sql").read_text()
        legacy_schema = schema.replace(
            "unit_number BETWEEN 1 AND 12",
            "unit_number BETWEEN 1 AND 4",
        )
        with sqlite3.connect(":memory:") as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            conn.executescript(legacy_schema)
            conn.execute("INSERT INTO roles (id, name, description) VALUES (2, 'maestro', 'Maestro')")
            conn.execute(
                """
                INSERT INTO users (id, username, password_hash, full_name, role_id)
                VALUES (2, 'teacher1', 'test', 'Maestro Uno', 2)
                """
            )
            conn.execute(
                """
                INSERT INTO subjects (id, code, name, credits, semester_level, group_name)
                VALUES (1, 'MAT1', 'Matemáticas', 5, 1, 'A')
                """
            )
            conn.execute(
                """
                INSERT INTO exams (
                    id, subject_id, teacher_id, semester_period, title,
                    opens_at, closes_at, duration_minutes, attempts_allowed,
                    status, unit_number, weight_percent
                ) VALUES ('EX1', 1, 2, '2026-A', 'Examen', '2026-01-01', '2026-01-02',
                          30, 1, 'published', 4, 100)
                """
            )
            conn.execute(
                """
                INSERT INTO exam_questions (
                    exam_id, position, question_type, prompt, options_json, correct_index, points
                ) VALUES ('EX1', 1, 'multiple_choice', 'Pregunta', '["A","B"]', 0, 1)
                """
            )
            conn.execute(
                """
                INSERT INTO academic_tasks (
                    id, subject_id, teacher_id, semester_period, title, task_type,
                    due_at, max_points, unit_number, weight_percent
                ) VALUES ('TK1', 1, 2, '2026-A', 'Tarea', 'pdf', '2026-01-02', 10, 4, 100)
                """
            )
            conn.execute(
                """
                INSERT INTO academic_task_questions (
                    task_id, position, question_type, prompt, options_json, correct_index, points
                ) VALUES ('TK1', 1, 'multiple_choice', 'Pregunta', '["A","B"]', 0, 1)
                """
            )

            main._migrate_assessment_weight_columns(conn)

            conn.execute("UPDATE exams SET unit_number = 5 WHERE id = 'EX1'")
            conn.execute("UPDATE academic_tasks SET unit_number = 6 WHERE id = 'TK1'")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM exam_questions").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM academic_task_questions").fetchone()[0], 1)
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_control_configures_units_and_cannot_reduce_below_assigned_assessments(self):
        task = self.create_pdf_task()
        self.assertEqual(main.get_subject_unit_configurations(4)[0]["unitCount"], 4)
        self.assertEqual(main.get_subject_unit_configurations(1)[0]["unitCount"], 4)

        main.update_assessment_weights(
            main.AssessmentWeightsPayload(
                teacher_id=2,
                subject_id=1,
                semester_period="2026-A",
                assessments=[
                    main.AssessmentWeightItem(
                        assessment_type="task",
                        assessment_id=task["id"],
                        unit_number=4,
                        weight_percent=100,
                    )
                ],
            )
        )
        with self.assertRaises(HTTPException) as reduction_error:
            main.update_subject_unit_configuration(
                main.SubjectUnitCountPayload(
                    user_id=4,
                    subject_id=1,
                    semester_period="2026-A",
                    unit_count=3,
                )
            )
        self.assertEqual(reduction_error.exception.status_code, 409)

        main.update_assessment_weights(
            main.AssessmentWeightsPayload(
                teacher_id=2,
                subject_id=1,
                semester_period="2026-A",
                assessments=[
                    main.AssessmentWeightItem(
                        assessment_type="task",
                        assessment_id=task["id"],
                        unit_number=2,
                        weight_percent=100,
                    )
                ],
            )
        )
        saved = main.update_subject_unit_configuration(
            main.SubjectUnitCountPayload(
                user_id=4,
                subject_id=1,
                semester_period="2026-A",
                unit_count=2,
            )
        )
        self.assertEqual(saved["unitCount"], 2)
        self.assertEqual(main.get_subject_unit_configurations(4)[0]["unitCount"], 2)

        with self.assertRaises(HTTPException) as invalid_unit:
            main.update_assessment_weights(
                main.AssessmentWeightsPayload(
                    teacher_id=2,
                    subject_id=1,
                    semester_period="2026-A",
                    assessments=[
                        main.AssessmentWeightItem(
                            assessment_type="task",
                            assessment_id=task["id"],
                            unit_number=3,
                            weight_percent=100,
                        )
                    ],
                )
            )
        self.assertEqual(invalid_unit.exception.status_code, 400)

    def test_quiz_autogrades_objective_answers_and_waits_for_open_review(self):
        created = main.create_academic_task(
            main.TaskPayload(
                teacher_id=2,
                subject_id=1,
                semester_period="2026-A",
                title="Cuestionario mixto",
                task_type="quiz",
                due_at=datetime.now(timezone.utc) - timedelta(minutes=1),
                questions=[
                    main.ExamQuestionPayload(
                        question_type="multiple_choice",
                        prompt="Elige la respuesta correcta",
                        options=["Incorrecta", "Correcta"],
                        correct_index=1,
                        points=2,
                    ),
                    main.ExamQuestionPayload(
                        question_type="true_false",
                        prompt="Afirmación verdadera",
                        correct_index=0,
                        points=1,
                    ),
                    main.ExamQuestionPayload(
                        question_type="open_response",
                        prompt="Explica el procedimiento",
                        points=3,
                    ),
                ],
            )
        )
        student_task = main.get_academic_tasks(1)[0]
        self.assertNotIn("correctIndex", student_task["questions"][0])
        self.assertEqual(student_task["maxPoints"], 6)
        question_ids = [question["id"] for question in student_task["questions"]]

        submission = main.submit_academic_task_quiz(
            created["id"],
            main.TaskQuizSubmissionPayload(
                student_id=1,
                answers=[
                    main.TaskAnswerPayload(question_id=question_ids[0], answer_index=1),
                    main.TaskAnswerPayload(question_id=question_ids[1], answer_index=0),
                    main.TaskAnswerPayload(question_id=question_ids[2], answer_text="Desarrollo"),
                ],
            ),
        )
        self.assertTrue(submission["isLate"])
        self.assertEqual(submission["status"], "pending_review")
        self.assertIsNone(submission["score"])
        self.assertEqual(submission["pendingReviewCount"], 1)
        self.assertNotIn("correctAnswer", submission["answers"][0])

        result = main.grade_academic_task_open_answer(
            submission["id"],
            question_ids[2],
            main.TaskGradePayload(teacher_id=2, points=2.5, feedback="Bien explicado"),
        )
        self.assertEqual(result["status"], "graded")
        self.assertEqual(result["score"], 5.5)
        self.assertEqual(result["answers"][2]["feedback"], "Bien explicado")

    def test_pdf_submission_is_stored_and_manually_graded(self):
        created = self.create_pdf_task()
        old_upload_dir = main.TASK_PDF_DIRECTORY
        main.TASK_PDF_DIRECTORY = Path(self.temp_dir.name) / "uploads"
        pdf_contents = b"%PDF-1.4\ncontenido"
        main.MAX_PDF_SIZE = len(pdf_contents)
        upload = UploadFile(filename="respuesta.pdf", file=io.BytesIO(pdf_contents))

        submission = asyncio.run(
            main.submit_academic_task_pdf(created["id"], 1, "Mi entrega", upload)
        )
        self.assertEqual(submission["fileName"], "respuesta.pdf")
        self.assertTrue(submission["fileUrl"].startswith("/tasks/"))
        self.assertEqual(submission["status"], "pending_review")
        file_response = main.get_academic_task_submission_file(submission["id"], 1)
        self.assertEqual(Path(file_response.path).read_bytes(), pdf_contents)
        with self.assertRaises(HTTPException) as denied:
            main.get_academic_task_submission_file(submission["id"], 3)
        self.assertEqual(denied.exception.status_code, 403)

        result = main.grade_academic_task_pdf(
            submission["id"],
            main.TaskGradePayload(teacher_id=2, points=8.5, feedback="Buen trabajo"),
        )
        self.assertEqual(result["score"], 8.5)
        self.assertEqual(result["status"], "graded")
        main.TASK_PDF_DIRECTORY = old_upload_dir

    def test_non_pdf_and_over_limit_files_are_rejected_without_saved_submission(self):
        created = self.create_pdf_task()
        main.TASK_PDF_DIRECTORY = Path(self.temp_dir.name) / "uploads"
        invalid = UploadFile(filename="not-a-pdf.pdf", file=io.BytesIO(b"plain text"))
        with self.assertRaises(HTTPException) as invalid_error:
            asyncio.run(main.submit_academic_task_pdf(created["id"], 1, "", invalid))
        self.assertEqual(invalid_error.exception.status_code, 400)

        main.MAX_PDF_SIZE = 5
        oversized = UploadFile(filename="large.pdf", file=io.BytesIO(b"%PDF-1.4"))
        with self.assertRaises(HTTPException) as size_error:
            asyncio.run(main.submit_academic_task_pdf(created["id"], 1, "", oversized))
        self.assertEqual(size_error.exception.status_code, 413)
        self.assertEqual(list((Path(self.temp_dir.name) / "uploads").iterdir()), [])
        with sqlite3.connect(self.database_path) as conn:
            count = conn.execute("SELECT COUNT(*) FROM academic_task_submissions").fetchone()[0]
        self.assertEqual(count, 0)

    def test_assessment_weights_cover_tasks_and_published_exams_and_require_100_percent(self):
        first_task = self.create_pdf_task()
        second_task = main.create_academic_task(
            main.TaskPayload(
                teacher_id=2,
                subject_id=1,
                semester_period="2026-A",
                title="Otra tarea",
                task_type="pdf",
                due_at=datetime.now(timezone.utc) + timedelta(days=1),
                max_points=20,
            )
        )
        now = datetime.now(timezone.utc)
        exam = main.create_exam(
            main.ExamPayload(
                teacher_id=2,
                subject_id=1,
                semester_period="2026-A",
                title="Examen de unidad",
                opens_at=now + timedelta(minutes=1),
                closes_at=now + timedelta(hours=2),
                duration_minutes=30,
                attempts_allowed=2,
                questions=[
                    main.ExamQuestionPayload(
                        question_type="multiple_choice",
                        prompt="Pregunta de prueba",
                        options=["A", "B"],
                        correct_index=0,
                    )
                ],
            )
        )
        main.publish_exam(exam["id"], 2)

        payload = main.AssessmentWeightsPayload(
            teacher_id=2,
            subject_id=1,
            semester_period="2026-A",
            assessments=[
                main.AssessmentWeightItem(
                    assessment_type="task",
                    assessment_id=first_task["id"],
                    unit_number=1,
                    weight_percent=40,
                ),
                main.AssessmentWeightItem(
                    assessment_type="task",
                    assessment_id=second_task["id"],
                    unit_number=1,
                    weight_percent=30,
                ),
                main.AssessmentWeightItem(
                    assessment_type="exam",
                    assessment_id=exam["id"],
                    unit_number=1,
                    weight_percent=30,
                ),
            ],
        )
        result = main.update_assessment_weights(payload)
        self.assertEqual(result["configuredUnits"], [1])
        self.assertEqual(
            {task["id"]: (task["unitNumber"], task["weightPercent"]) for task in main.get_academic_tasks(2)},
            {
                first_task["id"]: (1, 40),
                second_task["id"]: (1, 30),
            },
        )
        saved_exam = next(item for item in main.get_exams(2) if item["id"] == exam["id"])
        self.assertEqual((saved_exam["unitNumber"], saved_exam["weightPercent"]), (1, 30))

        payload.assessments[2].weight_percent = 20
        with self.assertRaises(HTTPException) as invalid_weights:
            main.update_assessment_weights(payload)
        self.assertEqual(invalid_weights.exception.status_code, 400)
        saved_exam = next(item for item in main.get_exams(2) if item["id"] == exam["id"])
        self.assertEqual(saved_exam["weightPercent"], 30)


if __name__ == "__main__":
    unittest.main()
