"""Photo pipeline tests. Pictures are generated here (not real crop photos); the vision model is faked
so tests are quick. The real Gemma vision and DINOv2 were checked by hand (see PROGRESS.md)."""
import io
import numpy as np
import pytest
from PIL import Image, ImageFilter
from fastapi.testclient import TestClient
from backend.app.ai import vision


def leafy(seed=0, spots=(140, 90, 40)):
    rng = np.random.default_rng(seed)
    a = np.zeros((480, 640, 3), np.uint8); a[...] = (60, 140, 50)
    a[:, ::30] = (40, 110, 35)
    a = np.clip(a + rng.normal(0, 18, a.shape), 0, 255).astype(np.uint8)
    for _ in range(20):
        y, x = rng.integers(0, 460), rng.integers(0, 620); a[y:y + 12, x:x + 18] = spots
    return Image.fromarray(a)


def save(im, path):
    im.save(path, "JPEG"); return path


def test_quality(tmp_path):
    assert vision.quality(save(leafy(), tmp_path / "a.jpg"))["ok"]
    q = vision.quality(save(leafy().filter(ImageFilter.GaussianBlur(10)), tmp_path / "b.jpg"))
    assert "blurry" in q["problems"]
    q = vision.quality(save(Image.new("RGB", (640, 480), (120, 120, 125)), tmp_path / "c.jpg"))
    assert "no_leaf" in q["problems"]
    assert "small" in vision.quality(save(leafy().resize((200, 150)), tmp_path / "d.jpg"))["problems"]


@pytest.fixture()
def tiny_index(tmp_path, monkeypatch):
    """Throwaway index from generated pictures: brown-spotted vs grey-spotted 'leaves'."""
    monkeypatch.setattr(vision, "INDEX", tmp_path / "photos.npz")
    vision._index_cache.clear()
    ims = [leafy(i, (140, 90, 40)) for i in range(4)] + [leafy(10 + i, (200, 200, 200)) for i in range(4)]
    emb = np.random.default_rng(1).normal(size=(8, 8)).astype(np.float32)
    emb[:4] += 4; emb /= np.linalg.norm(emb, axis=1, keepdims=True)
    np.savez(vision.INDEX, emb=emb, labels=np.array(["brown_spot"] * 4 + ["blast"] * 4), paths=np.array([f"x/{i}.jpg" for i in range(8)]))
    q = emb[0].copy()
    monkeypatch.setattr(vision, "embed", lambda images: q[None, :])
    yield
    vision._index_cache.clear()


def test_gate_agree_gives_final(tmp_path, tiny_index, monkeypatch):
    monkeypatch.setattr(vision, "verify", lambda im, c: {"answer": "brown_spot", "seen": "brown spots"})
    d = vision.diagnose(save(leafy(), tmp_path / "q.jpg"))
    assert d["final"] == "brown_spot" and len(d["matches"]) == 3 and d["index_loaded"]


def test_gate_disagree_is_not_final(tmp_path, tiny_index, monkeypatch):
    monkeypatch.setattr(vision, "verify", lambda im, c: {"answer": "blast", "seen": "grey spots"})
    d = vision.diagnose(save(leafy(), tmp_path / "q.jpg"))
    assert d["final"] is None and [c["pest_id"] for c in d["candidates"]] == ["brown_spot", "blast"]


def test_no_index_never_final(tmp_path, monkeypatch):
    monkeypatch.setattr(vision, "INDEX", tmp_path / "missing.npz")
    vision._index_cache.clear()
    monkeypatch.setattr(vision, "verify", lambda im, c: {"answer": "brown_spot", "seen": "spots"})
    d = vision.diagnose(save(leafy(), tmp_path / "q.jpg"))
    assert d["final"] is None and not d["index_loaded"]


def test_label_unknown_chemical_is_not_marked_known(tmp_path, monkeypatch):
    from backend.app.ai import llm
    monkeypatch.setattr(llm, "chat", lambda *a, **k: {"content": '{"readable": true, "chemical": "Monocrotophos", "strength": "36%", "formulation": "SL"}'})
    im = Image.new("RGB", (900, 1100), (250, 250, 245))
    from PIL import ImageDraw
    ImageDraw.Draw(im).text((50, 50), "Monocrotophos 36% SL " * 3, fill=(0, 0, 0))
    r = vision.read_label(save(im, tmp_path / "l.jpg"))
    assert r["readable"] and r["chemical"] == "Monocrotophos" and not r["known"]


def test_upload_endpoint(tmp_path):
    from backend.app.main import app
    with TestClient(app) as c:
        buf = io.BytesIO(); leafy().save(buf, "JPEG")
        r = c.post("/photos", files={"file": ("a.jpg", buf.getvalue(), "image/jpeg")}, data={"purpose": "ask"})
        assert r.status_code == 200 and r.json()["quality"]["ok"]
        assert c.post("/photos", files={"file": ("a.jpg", b"nope", "image/jpeg")}).status_code == 400
