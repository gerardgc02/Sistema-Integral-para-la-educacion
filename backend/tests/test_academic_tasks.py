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


if __name__ == "__main__":
    unittest.main()
