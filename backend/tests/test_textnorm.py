from backend.app.ai.textnorm import for_tts, ta_int, split_sentences

def test_tamil_numbers():
    assert ta_int(16) == "பதினாறு"
    assert ta_int(45) == "நாற்பத்து ஐந்து"
    assert ta_int(2350) == "இரண்டு ஆயிரத்து முன்னூற்று ஐம்பது"
    assert ta_int(1000) == "ஆயிரம்"

def test_tts_text():
    assert for_tts("4.8 ml", "ta") == "நான்கு புள்ளி எட்டு மில்லி"
    assert "டிஏபி" in for_tts("DAP 3", "ta")
    assert for_tts("26 tanks", "en") == "twenty six tanks"

def test_sentences():
    assert split_sentences("ஒன்று. இரண்டு? Three!") == ["ஒன்று.", "இரண்டு?", "Three!"]
