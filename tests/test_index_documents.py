from backend.scripts import index_documents as idx


def test_keys_are_stable_and_unique():
    pdfs = sorted(str(p) for p in idx.DATA_DIR.glob("*.pdf"))
    assert len(pdfs) >= 2
    docs1, keys1 = idx.build_chunks(pdfs)
    docs2, keys2 = idx.build_chunks(pdfs)
    assert keys1 == keys2                      # re-running does not create new entries
    assert len(set(keys1)) == len(keys1) == len(docs1)
    assert {d.metadata["source"] for d in docs1} == {p.split("/")[-1] for p in pdfs}


def test_missing_env_returns_error(monkeypatch):
    for name in idx.REQUIRED:
        monkeypatch.delenv(name, raising=False)
    assert idx.index_docs() == 1
