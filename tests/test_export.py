import io
import unittest
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from fastapi import HTTPException
from pypdf import PdfReader

from app.api.screening import download_result_pdf


class ExportTests(unittest.IsolatedAsyncioTestCase):
    async def test_unfinished(self):
        db = Mock()
        with patch("app.api.screening._get_session", return_value=SimpleNamespace(status="in_progress")):
            with self.assertRaises(HTTPException) as raised:
                await download_result_pdf(uuid.uuid4(), db)
        self.assertEqual(raised.exception.status_code, 404)
        db.add.assert_not_called()

    async def test_reports(self):
        for level, score, label in [
            ("low", 1, "Низкая"), ("medium", 8, "Средняя"),
            ("high", 12, "Высокая"), ("red_flag", 0, "срочная"),
        ]:
            with self.subTest(level=level):
                token = uuid.uuid4()
                session = SimpleNamespace(status="completed", user_id=None, id=uuid.uuid4(),
                                          completed_at=datetime.now(timezone.utc), session_token=token)
                result = SimpleNamespace(id=uuid.uuid4(), weights_version="test", level=level, total_score=score,
                                         block_scores={"A": max(0, score-1), "B": 0, "G": 1},
                                         red_flag_codes=["V1"] if level == "red_flag" else [])
                db = Mock(execute=AsyncMock(return_value=Mock()), commit=AsyncMock())
                db.execute.return_value.scalar_one_or_none.return_value = result
                with patch("app.api.screening._get_session", return_value=session):
                    response = await download_result_pdf(token, db)
                self.assertIn("no-store", response.headers["cache-control"])
                self.assertEqual(response.media_type, "application/pdf")
                self.assertEqual(db.add.call_args.args[0].action, "export")
                db.commit.assert_awaited_once()
                reader = PdfReader(io.BytesIO(response.body))
                self.assertEqual(len(reader.pages), 1)
                self.assertEqual(reader.trailer["/Root"]["/Lang"], "ru-RU")
                self.assertIn("/StructTreeRoot", reader.trailer["/Root"])
                self.assertEqual(reader.pages[0]["/StructParents"], 0)
                text = reader.pages[0].extract_text()
                self.assertNotIn(str(token)[:8], text + str(response.headers) + str(reader.metadata))
                self.assertNotIn("диагноз", text.lower())
                self.assertIn(label, text)
                self.assertIn("Что делать дальше", text)
                if level == "red_flag":
                    self.assertNotIn("Сумма баллов —", text)
                    self.assertIn("досрочно", text)
                else:
                    self.assertIn(f"Сумма баллов — {score}", text)
                    self.assertIn("Блок Б · Системные проявления — 0", text)
                    self.assertIn("Блок Г · Факторы риска — 1", text)
