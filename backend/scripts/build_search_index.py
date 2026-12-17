"""Build the keyword search index. Run: .venv/bin/python -m backend.scripts.build_search_index"""
from backend.app.db import init_db
from backend.app.ai import rag

if __name__ == "__main__":
    init_db()
    n = rag.save_index()
    print(f"indexed {n} chunks -> {rag.INDEX}")
    for q in ["leaf folder spray", "brown spots on leaves", "urea top dressing", "crop insurance"]:
        print(q, "->", [(d["id"], d["score"]) for d in rag.search(q, 3)])
