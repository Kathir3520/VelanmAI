"""Round 4 voice: the Mac's Tamil voice (Vani), 15 % slower, with pauses from the punctuation."""
import shutil
import pytest
import soundfile as sf


def test_pause_comes_from_punctuation():
    from backend.app.ai.tts import pause_after
    assert pause_after("முதலில் வேப்ப எண்ணெய் தெளிக்கலாம்,") == 0.3
    assert pause_after("போட்டோ அனுப்புங்க.") == 0.5
    assert pause_after("என்ன செய்யணும்?") == 0.5
    assert pause_after("இலை மஞ்சளா இருக்கு") == 0.5        # list line without a full stop = end of a sentence


def test_list_lines_get_a_full_stop():
    from backend.app.ai.agent import end_stop
    assert end_stop("- இலை மஞ்சளா இருக்கு") == "- இலை மஞ்சளா இருக்கு."
    assert end_stop("போட்டோ அனுப்புங்க.") == "போட்டோ அனுப்புங்க."
    assert end_stop("சரியா?") == "சரியா?"
    assert end_stop("") == ""


@pytest.mark.skipif(not shutil.which("say"), reason="Mac voice not available")
def test_mac_voice_is_slower_and_pauses(tmp_path, monkeypatch):
    from backend.app.ai import tts
    from backend.app.config import settings
    monkeypatch.setattr(settings, "audio_dir", tmp_path)
    monkeypatch.setattr(settings, "tts_ta_engine", "mac_say")
    monkeypatch.setattr(settings, "tts_neural", "off")                         # the offline voice (used when there is no internet)
    text = "வயலில் தண்ணீர் தேங்காமல் பார்த்துக்கொள்ளுங்கள்."
    monkeypatch.setattr(settings, "tts_ta_speed", 1.0)
    normal = sf.info(tmp_path / tts.synth(text, "ta")).duration
    monkeypatch.setattr(settings, "tts_ta_speed", 0.85)
    f = tts.synth(text, "ta")
    wav, sr = sf.read(tmp_path / f)
    assert sr == 24000 and len(wav) / sr > normal * 1.1                       # 15 % slower = a new, longer file
    tail = wav[-int(0.45 * sr):]
    assert abs(tail).max() < 0.01                                              # ends with the full-stop pause
    assert tts.synth(text, "ta") == f                                          # same text again = the saved file
