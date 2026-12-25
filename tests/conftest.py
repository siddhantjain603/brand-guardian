import os

import pytest

# Never talk to real Azure from tests.
for name in list(os.environ):
    if name.startswith(("AZURE_", "API_KEY", "MAX_", "VI_", "APPLICATIONINSIGHTS")):
        os.environ.pop(name)


class FakeDoc:
    def __init__(self, text, source="youtube-ad-specs.pdf", page=0):
        self.page_content = text
        self.metadata = {"source": source, "page": page}


class FakeStore:
    """Vector store that returns rules from a list, in order."""

    def __init__(self, docs):
        self.docs = docs
        self.queries = []

    def similarity_search(self, query, k=4):
        self.queries.append(query)
        return self.docs[:k]


class FakeMessage:
    def __init__(self, content):
        self.content = content


class FakeLLM:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def invoke(self, messages):
        self.calls.append(messages)
        return FakeMessage(self.replies.pop(0))


@pytest.fixture
def fake_env(monkeypatch):
    for name in ("AZURE_VI_ACCOUNT_ID", "AZURE_VI_LOCATION", "AZURE_SUBSCRIPTION_ID",
                 "AZURE_RESOURCE_GROUP", "AZURE_VI_NAME"):
        monkeypatch.setenv(name, "x")
