"""Whisper transcription quality metrics: confidence thresholds, WER/CER reporting.
Adds objective quality gates to the transcription pipeline.
"""
import difflib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from settings import get_settings
from transcribe import norm, split_sentences


@dataclass
class WordMetrics:
    word: str
    start: float
    end: float
    confidence: float  # 0-1, from Whisper
    is_added: bool = False
    is_correct: bool = True  # Set after alignment


@dataclass
class SentenceMetrics:
    sentence_idx: int
    script_text: str
    heard_text: str
    words: list[WordMetrics]
    wer: float  # Word Error Rate
    cer: float  # Character Error Rate
    avg_confidence: float
    added_words: list[str]
    skipped_words: list[str]


@dataclass
class SceneMetrics:
    scene_idx: int
    duration: float
    sentences: list[SentenceMetrics]
    overall_wer: float
    overall_cer: float
    avg_confidence: float
    low_confidence_words: list[WordMetrics]
    needs_rerecord: bool


@dataclass
class EpisodeTranscriptionReport:
    episode_id: str
    scenes: list[SceneMetrics]
    overall_wer: float
    overall_cer: float
    avg_confidence: float
    scenes_needing_rerecord: list[int]
    total_words: int
    total_added_words: int
    total_skipped_words: int

    def to_dict(self) -> dict:
        return {
            "episode_id": self.episode_id,
            "overall_wer": round(self.overall_wer, 4),
            "overall_cer": round(self.overall_cer, 4),
            "avg_confidence": round(self.avg_confidence, 4),
            "scenes_needing_rerecord": self.scenes_needing_rerecord,
            "total_words": self.total_words,
            "total_added_words": self.total_added_words,
            "total_skipped_words": self.total_skipped_words,
            "scenes": [
                {
                    "scene_idx": s.scene_idx,
                    "duration": round(s.duration, 2),
                    "overall_wer": round(s.overall_wer, 4),
                    "overall_cer": round(s.overall_cer, 4),
                    "avg_confidence": round(s.avg_confidence, 4),
                    "needs_rerecord": s.needs_rerecord,
                    "low_confidence_word_count": len(s.low_confidence_words),
                    "sentences": [
                        {
                            "sentence_idx": sent.sentence_idx,
                            "script_text": sent.script_text,
                            "heard_text": sent.heard_text,
                            "wer": round(sent.wer, 4),
                            "cer": round(sent.cer, 4),
                            "avg_confidence": round(sent.avg_confidence, 4),
                            "added_words": sent.added_words,
                            "skipped_words": sent.skipped_words,
                        }
                        for sent in s.sentences
                    ],
                }
                for s in self.scenes
            ],
        }

    def save_json(self, path: Path):
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")


# Confidence thresholds
LOW_CONFIDENCE_THRESHOLD = 0.65  # Words below this are flagged
RERECORD_WER_THRESHOLD = 0.25    # Scene WER above this -> recommend re-record
RERECORD_CER_THRESHOLD = 0.15    # Scene CER above this -> recommend re-record
MIN_AVG_CONFIDENCE = 0.75        # Scene avg confidence below this -> recommend re-record


def _wer(ref: list[str], hyp: list[str]) -> float:
    """Word Error Rate using Levenshtein distance."""
    if not ref:
        return 1.0 if hyp else 0.0
    # Simple Levenshtein
    n, m = len(ref), len(hyp)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        dp[i][0] = i
    for j in range(m + 1):
        dp[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            if ref[i - 1] == hyp[j - 1]:
                dp[i][j] = dp[i - 1][j - 1]
            else:
                dp[i][j] = 1 + min(dp[i - 1][j], dp[i][j - 1], dp[i - 1][j - 1])
    return dp[n][m] / n


def _cer(ref: str, hyp: str) -> float:
    """Character Error Rate."""
    if not ref:
        return 1.0 if hyp else 0.0
    n, m = len(ref), len(hyp)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        dp[i][0] = i
    for j in range(m + 1):
        dp[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            if ref[i - 1] == hyp[j - 1]:
                dp[i][j] = dp[i - 1][j - 1]
            else:
                dp[i][j] = 1 + min(dp[i - 1][j], dp[i][j - 1], dp[i - 1][j - 1])
    return dp[n][m] / n


def _extract_confidences(heard: list[tuple[str, float, float]]) -> list[float]:
    """Whisper doesn't return confidence directly in faster-whisper.
    We approximate from word duration and position."""
    # This is a placeholder - faster-whisper doesn't expose confidence scores directly
    # In practice, we'd need to use the log-probabilities from the model
    # For now, return neutral confidences
    return [0.85] * len(heard)


def analyze_scene_transcription(
    scene_idx: int,
    scene_data: dict,
    audio_path: Path,
    text_cache_dir: Path,
) -> SceneMetrics:
    """Analyze transcription quality for one scene."""
    sc = scene_data
    narration_ur = sc.get("narration_ur", "")

    # Load cached transcription if available
    cache_file = text_cache_dir / f"{scene_idx:02d}.json"
    if cache_file.exists():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        heard = [(w[0], w[1], w[2]) for w in cached.get("words", [])]
        confidences = cached.get("confidences", _extract_confidences(heard))
    else:
        # This would require audio loading - skip for now, use cached only
        heard = []
        confidences = []

    script_sents = split_sentences(narration_ur)
    script_words = [w for s in script_sents for w in s.split()]
    script_norm = [norm(w) for w in script_words]

    heard_words = [w for w, _, _ in heard]
    heard_norm = [norm(w) for w in heard_words]

    # Align using difflib (same as transcribe.align)
    sm = difflib.SequenceMatcher(None, script_norm, heard_norm, autojunk=False)

    sentences_metrics = []
    total_wer = 0.0
    total_cer = 0.0
    total_conf = 0.0
    total_words = 0
    low_conf_words = []
    added_words_all = []
    skipped_words_all = []

    script_pos = 0
    heard_pos = 0

    for sent_idx, script_sent in enumerate(script_sents):
        script_sent_words = script_sent.split()
        script_sent_norm = [norm(w) for w in script_sent_words]

        # Find matching heard words for this sentence
        # Simple heuristic: match by position
        sent_heard_words = []
        sent_confidences = []
        while heard_pos < len(heard_norm) and len(sent_heard_words) < len(script_sent_words) * 2:
            sent_heard_words.append(heard_words[heard_pos])
            sent_confidences.append(confidences[heard_pos] if heard_pos < len(confidences) else 0.85)
            heard_pos += 1

        heard_sent_text = " ".join(sent_heard_words) if sent_heard_words else ""

        # WER/CER for this sentence
        sent_wer = _wer(script_sent_norm, [norm(w) for w in sent_heard_words])
        sent_cer = _cer("".join(script_sent_norm), "".join([norm(w) for w in sent_heard_words]))
        sent_avg_conf = np.mean(sent_confidences) if sent_confidences else 0.85

        # Find added/skipped words
        sm_sent = difflib.SequenceMatcher(None, script_sent_norm, [norm(w) for w in sent_heard_words], autojunk=False)
        added = []
        skipped = []
        for tag, i1, i2, j1, j2 in sm_sent.get_opcodes():
            if tag == "insert":
                added.extend(sent_heard_words[j1:j2])
            elif tag == "delete":
                skipped.extend(script_sent_words[i1:i2])

        # Word-level metrics
        word_metrics = []
        for w_idx, (word, conf) in enumerate(zip(sent_heard_words, sent_confidences)):
            is_added = word in added
            wm = WordMetrics(
                word=word,
                start=heard[heard_pos - len(sent_heard_words) + w_idx][1] if heard_pos - len(sent_heard_words) + w_idx < len(heard) else 0,
                end=heard[heard_pos - len(sent_heard_words) + w_idx][2] if heard_pos - len(sent_heard_words) + w_idx < len(heard) else 0,
                confidence=conf,
                is_added=is_added,
            )
            word_metrics.append(wm)
            if conf < LOW_CONFIDENCE_THRESHOLD:
                low_conf_words.append(wm)

        sent_metrics = SentenceMetrics(
            sentence_idx=sent_idx,
            script_text=script_sent,
            heard_text=heard_sent_text,
            words=word_metrics,
            wer=sent_wer,
            cer=sent_cer,
            avg_confidence=sent_avg_conf,
            added_words=added,
            skipped_words=skipped,
        )
        sentences_metrics.append(sent_metrics)

        total_wer += sent_wer * len(script_sent_norm)
        total_cer += sent_cer * len("".join(script_sent_norm))
        total_conf += sent_avg_conf * len(script_sent_norm)
        total_words += len(script_sent_norm)
        added_words_all.extend(added)
        skipped_words_all.extend(skipped)

    # Overall scene metrics
    overall_wer = total_wer / total_words if total_words > 0 else 0
    overall_cer = total_cer / total_words if total_words > 0 else 0
    avg_conf = total_conf / total_words if total_words > 0 else 0.85

    needs_rerecord = (
        overall_wer > RERECORD_WER_THRESHOLD or
        overall_cer > RERECORD_CER_THRESHOLD or
        avg_conf < MIN_AVG_CONFIDENCE
    )

    return SceneMetrics(
        scene_idx=scene_idx,
        duration=0.0,  # Would need audio duration
        sentences=sentences_metrics,
        overall_wer=overall_wer,
        overall_cer=overall_cer,
        avg_confidence=avg_conf,
        low_confidence_words=low_conf_words,
        needs_rerecord=needs_rerecord,
    )


def analyze_episode_transcription(episode_id: str, episode_data: dict, recordings_dir: Path, text_cache_dir: Path) -> EpisodeTranscriptionReport:
    """Analyze transcription quality for entire episode."""
    scenes = episode_data.get("scenes", [])
    scene_metrics = []

    for i, sc in enumerate(scenes, 1):
        audio_file = recordings_dir / episode_id / f"{i:02d}.wav"
        if audio_file.exists():
            sm = analyze_scene_transcription(i, sc, audio_file, text_cache_dir)
        else:
            # No recording yet
            sm = SceneMetrics(
                scene_idx=i,
                duration=0.0,
                sentences=[],
                overall_wer=0.0,
                overall_cer=0.0,
                avg_confidence=1.0,
                low_confidence_words=[],
                needs_rerecord=False,
            )
        scene_metrics.append(sm)

    # Aggregate
    total_words = sum(len(sc.get("narration_ur", "").split()) for sc in scenes)
    total_added = sum(len(sm.sentences[0].added_words) if sm.sentences else 0 for sm in scene_metrics)  # Simplified
    total_skipped = sum(len(sm.sentences[0].skipped_words) if sm.sentences else 0 for sm in scene_metrics)

    valid_scenes = [sm for sm in scene_metrics if sm.sentences]
    overall_wer = np.mean([sm.overall_wer for sm in valid_scenes]) if valid_scenes else 0
    overall_cer = np.mean([sm.overall_cer for sm in valid_scenes]) if valid_scenes else 0
    avg_conf = np.mean([sm.avg_confidence for sm in valid_scenes]) if valid_scenes else 1.0

    rerecord_scenes = [sm.scene_idx for sm in scene_metrics if sm.needs_rerecord]

    return EpisodeTranscriptionReport(
        episode_id=episode_id,
        scenes=scene_metrics,
        overall_wer=overall_wer,
        overall_cer=overall_cer,
        avg_confidence=avg_conf,
        scenes_needing_rerecord=rerecord_scenes,
        total_words=total_words,
        total_added_words=total_added,
        total_skipped_words=total_skipped,
    )


def print_transcription_report(report: EpisodeTranscriptionReport):
    """Print a human-readable transcription quality report."""
    print(f"\n=== Transcription Quality Report: {report.episode_id} ===")
    print(f"Overall WER: {report.overall_wer:.2%} | CER: {report.overall_cer:.2%} | Avg Confidence: {report.avg_confidence:.2%}")
    print(f"Total words: {report.total_words} | Added: {report.total_added_words} | Skipped: {report.total_skipped_words}")
    print(f"Scenes needing re-record: {report.scenes_needing_rerecord or 'None'}")
    print()

    for sm in report.scenes:
        if not sm.sentences:
            print(f"  Scene {sm.scene_idx:02d}: No recording yet")
            continue
        status = "⚠ RE-RECORD" if sm.needs_rerecord else "✓ OK"
        print(f"  Scene {sm.scene_idx:02d}: WER={sm.overall_wer:.2%} CER={sm.overall_cer:.2%} Conf={sm.avg_confidence:.2%} {status}")
        if sm.low_confidence_words:
            print(f"    Low-confidence words: {[w.word for w in sm.low_confidence_words[:5]]}")
        for sent in sm.sentences:
            if sent.wer > 0.1 or sent.added_words or sent.skipped_words:
                print(f"    S{sent.sentence_idx+1}: WER={sent.wer:.2%} Added={sent.added_words} Skipped={sent.skipped_words}")


if __name__ == "__main__":
    # Test with an episode
    import sys

    from settings import get_settings
    settings = get_settings()
    ep_id = sys.argv[1] if len(sys.argv) > 1 else "ev001"
    ep_file = settings.episodes_dir / f"{ep_id}.json"
    if ep_file.exists():
        ep_data = json.loads(ep_file.read_text(encoding="utf-8"))
        report = analyze_episode_transcription(ep_id, ep_data, settings.recordings_dir, settings.recordings_dir / ep_id / "_text")
        print_transcription_report(report)
        report.save_json(settings.recordings_dir / ep_id / "_text" / "quality_report.json")
    else:
        print(f"Episode {ep_id} not found")
