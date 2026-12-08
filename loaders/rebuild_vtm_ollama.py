"""Re-embed the course's bundled VTM documents for local Ollama retrieval."""

import os
import sys
from pathlib import Path

from langchain_community.vectorstores import FAISS
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter


def main():
    if sys.platform == "darwin":
        os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

    directory = Path(__file__).resolve().parents[1] / "vector_databases"
    embeddings = OllamaEmbeddings(model="embeddinggemma")
    splitter = RecursiveCharacterTextSplitter(chunk_size=2000, chunk_overlap=100)
    batch_size = 16
    for name in ("vtm_code", "vtm_session"):
        # Load the bundled course index only to recover its original documents.
        # Every searchable vector in the output is created by EmbeddingGemma.
        bundled = FAISS.load_local(
            str(directory / f"{name}.faiss"), embeddings, allow_dangerous_deserialization=True
        )
        documents = [bundled.docstore.search(key) for key in bundled.index_to_docstore_id.values()]
        chunks = splitter.split_documents(documents)
        index = FAISS.from_documents(chunks[:batch_size], embeddings)
        for start in range(batch_size, len(chunks), batch_size):
            index.add_documents(chunks[start:start + batch_size])
        output = directory / f"{name}_ollama.faiss"
        index.save_local(str(output))
        print(f"Saved {index.index.ntotal} vectors to {output}")


if __name__ == "__main__":
    main()
