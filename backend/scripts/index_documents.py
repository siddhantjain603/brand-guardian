"""
Builds the knowledge base: reads the PDFs in backend/data, splits them into chunks
and uploads them to Azure AI Search.

Safe to run again: every chunk gets a stable key (hash of source, page, position and
text), so re-running updates the same entries instead of adding duplicates.
"""

import glob
import hashlib
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from langchain_community.document_loaders import PyPDFLoader  # noqa: E402
from langchain_community.vectorstores import AzureSearch  # noqa: E402
from langchain_openai import AzureOpenAIEmbeddings  # noqa: E402
from langchain_text_splitters import RecursiveCharacterTextSplitter  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("indexer")

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
REQUIRED = (
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_API_KEY",
    "AZURE_SEARCH_ENDPOINT",
    "AZURE_SEARCH_API_KEY",
    "AZURE_SEARCH_INDEX_NAME",
)


def chunk_key(source: str, page, index: int, content: str) -> str:
    raw = f"{source}|{page}|{index}|{content}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def build_chunks(pdf_paths):
    """Returns (documents, keys) for the given PDF files."""
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    documents, keys = [], []
    for pdf_path in pdf_paths:
        name = os.path.basename(pdf_path)
        splits = splitter.split_documents(PyPDFLoader(str(pdf_path)).load())
        for i, split in enumerate(splits):
            split.metadata["source"] = name
            documents.append(split)
            keys.append(chunk_key(name, split.metadata.get("page"), i, split.page_content))
        logger.info("%s -> %d chunks", name, len(splits))
    return documents, keys


def index_docs() -> int:
    missing = [v for v in REQUIRED if not os.getenv(v)]
    if missing:
        logger.error("Missing required environment variables: %s", missing)
        return 1

    pdfs = sorted(glob.glob(str(DATA_DIR / "*.pdf")))
    if not pdfs:
        logger.error("No PDFs found in %s", DATA_DIR)
        return 1

    embeddings = AzureOpenAIEmbeddings(
        azure_deployment=os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-small"),
        azure_endpoint=os.getenv("AZURE_OPENAI_EMBEDDING_ENDPOINT") or os.getenv("AZURE_OPENAI_ENDPOINT"),
        api_key=os.getenv("AZURE_OPENAI_EMBEDDING_API_KEY") or os.getenv("AZURE_OPENAI_API_KEY"),
        openai_api_version="2024-02-01",
    )
    store = AzureSearch(
        azure_search_endpoint=os.getenv("AZURE_SEARCH_ENDPOINT"),
        azure_search_key=os.getenv("AZURE_SEARCH_API_KEY"),
        index_name=os.getenv("AZURE_SEARCH_INDEX_NAME"),
        embedding_function=embeddings.embed_query,
    )

    documents, keys = build_chunks(pdfs)
    store.add_documents(documents=documents, keys=keys)
    logger.info("Indexed %d chunks into '%s'.", len(documents), os.getenv("AZURE_SEARCH_INDEX_NAME"))
    return 0


if __name__ == "__main__":
    sys.exit(index_docs())
