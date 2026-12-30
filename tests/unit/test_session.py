"""Cuándo se envía una imagen, qué contiene y qué se cobra."""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest

cv2 = pytest.importorskip("cv2")

import numpy as np

from hardwareguard.adapters.audit import JsonlAuditLog
from hardwareguard.adapters.ledger import SqliteLedger
from hardwareguard.adapters.sanitizer import (
    ImageSanitizer,
    TesseractReader,
    Word,
    _rotate_back,
)
from hardwareguard.application.budget import BudgetLimits, Cost
from hardwareguard.application.observation import Frame, Observation
from hardwareguard.application.proposal import Proposal
from hardwareguard.application.session import (
    ConsumptionMode,
    ReviewSession,
    SessionServices,
    SessionStatus,
)
from hardwareguard.application.vision import (
    Framing,
    Rect,
    SanitizationError,
    SanitizedImage,
    VisionError,
    VisionResult,
)
from hardwareguard.domain.circuit import Circuit

EMPTY = Circuit((), ())
FRAMING = Framing(Rect(0, 0, 200, 100))
FRAME = Frame(0, np.full((100, 200, 3), 200, np.uint8))
READY = Observation(changed=True, stable=True, sharp=True, reframed=False)


class Detector:
    seen = READY

    def observe(self, frame: Frame) -> Observation:
        return self.seen

    def mark_reviewed(self, frame: Frame) -> None:
        self.seen = Observation(changed=False, stable=True, sharp=True, reframed=False)

    def mark_framed(self, frame: Frame) -> None:
        pass


class Provider:
    name = "prueba"
    fails = False

    def __init__(self) -> None:
        self.sent: list[SanitizedImage] = []

    def max_cost(self, image: SanitizedImage) -> Cost:
        return Cost(100, 200)

    def propose(self, image: SanitizedImage, known: Circuit) -> VisionResult:
        self.sent.append(image)
        if self.fails:
            raise VisionError("sin respuesta")
        return VisionResult(Proposal((), ()), Cost(60, 120))


class Reader:
    def __init__(self, *words: Word, fails: bool = False) -> None:
        self.words = list(words)
        self.fails = fails

    def read(self, image: np.ndarray) -> list[Word]:
        if self.fails:
            raise SanitizationError("sin OCR")
        return self.words


class Setup:
    def __init__(
        self,
        folder: Path,
        mode: ConsumptionMode = ConsumptionMode.CONTINUOUS,
        limit: int = 1000,
        reader: Reader | None = None,
        audit: Path | None = None,
    ) -> None:
        self.detector = Detector()
        self.provider = Provider()
        self.audit = audit or folder / "envios.jsonl"
        services = SessionServices(
            detector=self.detector,
            sanitizer=ImageSanitizer(reader or Reader(), set()),
            provider=self.provider,
            ledger=SqliteLedger(folder / "gasto.sqlite3"),
            audit=JsonlAuditLog(self.audit),
            clock=lambda: datetime(2026, 12, 30, tzinfo=UTC),
        )
        limits = BudgetLimits(session=limit, month=limit)
        self.session = ReviewSession("s1", mode, limits, services)

    def step(self) -> SessionStatus:
        return self.session.step(FRAME, EMPTY)

    @property
    def tokens(self) -> int:
        return self.session.spending.session.tokens


def test_nothing_is_sent_without_consent(tmp_path: Path) -> None:
    setup = Setup(tmp_path)

    assert setup.step() is SessionStatus.CONSENT_REQUIRED
    assert setup.provider.sent == []


def test_nothing_is_sent_without_budget(tmp_path: Path) -> None:
    setup = Setup(tmp_path, limit=0)
    setup.session.authorize(FRAME, FRAMING)

    assert setup.step() is SessionStatus.BUDGET_BLOCKED
    assert setup.provider.sent == []
    assert not setup.audit.exists()


@pytest.mark.parametrize("mode", [ConsumptionMode.MANUAL, ConsumptionMode.STAGED])
def test_these_modes_wait_for_a_request(tmp_path: Path, mode: ConsumptionMode) -> None:
    setup = Setup(tmp_path, mode)
    setup.session.authorize(FRAME, FRAMING)

    assert setup.step() is SessionStatus.PENDING
    setup.session.request_review()
    assert setup.step() is SessionStatus.REVIEWED
    assert len(setup.provider.sent) == 1


def test_continuous_mode_sends_once_per_change(tmp_path: Path) -> None:
    setup = Setup(tmp_path)
    setup.session.authorize(FRAME, FRAMING)

    assert setup.step() is SessionStatus.REVIEWED
    setup.session.resolve_pending()
    assert setup.step() is SessionStatus.WATCHING
    assert len(setup.provider.sent) == 1
    assert setup.tokens == 60


def test_a_pending_proposal_stops_new_reviews(tmp_path: Path) -> None:
    setup = Setup(tmp_path)
    setup.session.authorize(FRAME, FRAMING)
    setup.step()
    setup.detector.seen = READY

    assert setup.step() is SessionStatus.AWAITING_CONFIRMATION
    assert setup.session.changed_since_review
    assert len(setup.provider.sent) == 1


@pytest.mark.parametrize(
    ("seen", "status"),
    [
        (Observation(True, False, True, False), SessionStatus.MOVING),
        (Observation(True, True, False, False), SessionStatus.BLURRY),
        (Observation(True, True, True, True), SessionStatus.CONSENT_REQUIRED),
    ],
    ids=["movimiento", "borrosa", "cámara movida"],
)
def test_unusable_frames_are_not_sent(
    tmp_path: Path, seen: Observation, status: SessionStatus
) -> None:
    setup = Setup(tmp_path)
    setup.session.authorize(FRAME, FRAMING)
    setup.detector.seen = seen

    assert setup.step() is status
    assert setup.provider.sent == []
    assert setup.session.authorized is not (status is SessionStatus.CONSENT_REQUIRED)


def test_provider_failure_costs_the_maximum_and_is_not_retried(tmp_path: Path) -> None:
    setup = Setup(tmp_path)
    setup.provider.fails = True
    setup.session.authorize(FRAME, FRAMING)

    assert setup.step() is SessionStatus.PROVIDER_FAILED
    assert setup.step() is SessionStatus.PENDING
    assert len(setup.provider.sent) == 1
    assert setup.tokens == 100
    setup.session.request_review()
    assert setup.step() is SessionStatus.PROVIDER_FAILED


def test_failed_sanitization_sends_and_costs_nothing(tmp_path: Path) -> None:
    setup = Setup(tmp_path, reader=Reader(fails=True))
    setup.session.authorize(FRAME, FRAMING)

    assert setup.step() is SessionStatus.SANITIZATION_FAILED
    assert setup.provider.sent == []
    assert setup.tokens == 0


def test_without_an_audit_record_nothing_is_sent(tmp_path: Path) -> None:
    setup = Setup(tmp_path, audit=tmp_path)
    setup.session.authorize(FRAME, FRAMING)

    assert setup.step() is SessionStatus.AUDIT_FAILED
    assert setup.provider.sent == []
    assert setup.tokens == 0


def test_audit_identifies_the_image_without_storing_it(tmp_path: Path) -> None:
    setup = Setup(tmp_path)
    setup.session.authorize(FRAME, FRAMING)
    setup.step()

    entry = json.loads(setup.audit.read_text("utf-8"))
    assert entry["sha256"] == setup.provider.sent[0].sha256
    assert entry["provider"] == "prueba"
    assert set(entry) == {
        "time",
        "session",
        "provider",
        "sha256",
        "bytes",
        "width",
        "height",
        "masked_words",
    }


def decode(image: SanitizedImage) -> np.ndarray:
    return cv2.imdecode(np.frombuffer(image.data, np.uint8), cv2.IMREAD_COLOR)


def test_sanitizer_crops_and_covers() -> None:
    reader = Reader(Word("SECRETO", Rect(60, 40, 20, 10)), Word("GND", Rect(10, 40, 20, 10)))
    framing = Framing(Rect(50, 0, 150, 100), (Rect(150, 0, 50, 20),))

    image = ImageSanitizer(reader, {"GND"}).prepare(FRAME, framing)
    pixels = decode(image)

    assert pixels.shape == (100, 150, 3)
    assert pixels[45, 70].max() == 0, "texto ajeno"
    assert pixels[10, 120].max() == 0, "máscara en coordenadas de la imagen completa"
    assert pixels[45, 20].min() == 200, "rótulo permitido"
    assert image.masked_words == 1
    assert FRAME.pixels.min() == 200, "la imagen original no se modifica"


def test_a_weaker_reading_of_a_known_label_is_ignored() -> None:
    box = Rect(10, 40, 20, 10)

    def masked(confidence: float) -> int:
        reader = Reader(Word("GND", box, 90), Word("CIN9", box, confidence))
        return ImageSanitizer(reader, {"GND"}).prepare(FRAME, FRAMING).masked_words

    assert masked(50) == 0
    assert masked(95) == 1


def test_roi_outside_the_image_is_rejected() -> None:
    with pytest.raises(SanitizationError):
        ImageSanitizer(Reader(), set()).prepare(FRAME, Framing(Rect(100, 0, 200, 100)))


@pytest.mark.parametrize("turns", range(4))
def test_boxes_return_to_the_original_orientation(turns: int) -> None:
    image = np.zeros((60, 100), np.uint8)
    image[10:15, 20:40] = 1
    rows, columns = np.nonzero(np.rot90(image, turns))
    box = Rect(int(columns.min()), int(rows.min()), int(np.ptp(columns)) + 1, int(np.ptp(rows)) + 1)

    assert _rotate_back(box, turns, image.shape) == Rect(20, 10, 20, 5)


def test_missing_ocr_program_blocks_the_image(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "")

    with pytest.raises(SanitizationError):
        TesseractReader().read(FRAME.pixels)


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract no está instalado")
@pytest.mark.parametrize("turns", range(4))
def test_tesseract_finds_text_in_every_orientation(turns: int) -> None:
    image = np.full((200, 500, 3), 255, np.uint8)
    cv2.putText(image, "SECRETO", (60, 120), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 0), 4)

    words = TesseractReader().read(np.rot90(image, turns).copy())

    assert "SECRETO" in {word.text for word in words}
