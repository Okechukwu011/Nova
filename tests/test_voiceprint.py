"""Voiceprint enrollment, owner acceptance, rejection, and thresholding."""

from __future__ import annotations

from pathlib import Path

from nova.voiceprint.backends import NumpySpeakerBackend
from nova.voiceprint.enrollment import EnrollmentSession
from nova.voiceprint.features import cosine_similarity, embedding_from_audio
from nova.voiceprint.verifier import SpeakerVerifier


def test_enrollment_saves_profile(isolated_data_dir: Path, owner_voice) -> None:
    session = EnrollmentSession(
        backend=NumpySpeakerBackend(),
        storage_dir=isolated_data_dir / "voiceprint",
        required_samples=4,
    )
    for i in range(4):
        info = session.add_sample(owner_voice(seed=i), phrase="Hey Nova")
    assert info["complete"] is True
    profile = session.finalize(threshold=0.90)
    loaded = EnrollmentSession.load_profile(isolated_data_dir / "voiceprint")
    assert loaded is not None
    assert loaded.sample_count == 4
    assert loaded.embedding.shape == profile.embedding.shape
    assert cosine_similarity(loaded.embedding, profile.embedding) > 0.99


def test_owner_accepted_and_impostor_rejected(isolated_data_dir: Path, owner_voice, impostor_voice) -> None:
    storage = isolated_data_dir / "voiceprint"
    session = EnrollmentSession(backend=NumpySpeakerBackend(), storage_dir=storage, required_samples=4)
    for i in range(4):
        session.add_sample(owner_voice(seed=i), phrase="Hey Nova")
    profile = session.finalize(threshold=0.90)
    verifier = SpeakerVerifier(profile=profile, backend=NumpySpeakerBackend(), threshold=0.90)
    owner = verifier.verify(owner_voice(seed=11, f0=128.0, formants=(700.0, 1280.0, 2460.0), rate=3.8))
    stranger = verifier.verify(impostor_voice(seed=21))
    assert owner.accepted is True
    assert owner.score >= 0.90
    assert stranger.accepted is False
    assert stranger.score < owner.score


def test_threshold_sensitivity(isolated_data_dir: Path, owner_voice) -> None:
    storage = isolated_data_dir / "voiceprint"
    session = EnrollmentSession(backend=NumpySpeakerBackend(), storage_dir=storage, required_samples=3)
    for i in range(3):
        session.add_sample(owner_voice(seed=i))
    profile = session.finalize()
    verifier = SpeakerVerifier(profile=profile, backend=NumpySpeakerBackend(), threshold=0.50)
    probe = owner_voice(seed=11, f0=128.0, formants=(700.0, 1280.0, 2460.0), rate=3.8)
    low = verifier.verify(probe)
    assert low.accepted is True
    verifier.set_threshold(0.995)
    high = verifier.verify(probe)
    assert high.score == low.score
    assert high.accepted is False


def test_owner_lock_disabled_always_accepts(owner_voice, impostor_voice) -> None:
    verifier = SpeakerVerifier(profile=None, enabled=False)
    result = verifier.verify(impostor_voice())
    assert result.accepted is True
    assert "disabled" in result.reason


def test_short_utterance_rejected(owner_voice) -> None:
    session = EnrollmentSession(backend=NumpySpeakerBackend(), required_samples=3)
    for i in range(3):
        session.add_sample(owner_voice(seed=i))
    profile = session.finalize()
    verifier = SpeakerVerifier(profile=profile, backend=NumpySpeakerBackend())
    result = verifier.verify(owner_voice()[:800])
    assert result.accepted is False
    assert "short" in result.reason


def test_embedding_is_deterministic(owner_voice) -> None:
    audio = owner_voice(seed=1)
    a = embedding_from_audio(audio)
    b = embedding_from_audio(audio)
    assert cosine_similarity(a, b) > 0.999
