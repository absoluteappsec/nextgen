import os
import sys
from pathlib import Path

import git
from langchain_community.document_loaders import DirectoryLoader, TextLoader
from langchain_community.vectorstores import FAISS
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter


def main():
    if sys.platform == "darwin":
        os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    repo_url = "https://github.com/juice-shop/juice-shop.git"
    repo_path = "./repo"

    if os.path.isdir(repo_path) and os.path.isdir(os.path.join(repo_path, ".git")):
        print("Directory already contains a git repository.")
    else:
        git.Repo.clone_from(repo_url, repo_path)
        print(f"Repository cloned into: {repo_path}")

    embeddings = OllamaEmbeddings(model="embeddinggemma")
    loader = DirectoryLoader(
        repo_path,
        glob=["**/*.ts", "**/*.js", "**/*.json", "**/*.md", "**/*.html"],
        loader_cls=TextLoader,
        loader_kwargs={"encoding": "utf-8"},
        silent_errors=True,
    )
    documents = loader.load()

    text_splitter = RecursiveCharacterTextSplitter(chunk_size=2000, chunk_overlap=100)
    texts = text_splitter.split_documents(documents)
    batch_size = 16
    db = FAISS.from_documents(texts[:batch_size], embeddings)
    for start in range(batch_size, len(texts), batch_size):
        db.add_documents(texts[start:start + batch_size])
    db.save_local(str(Path(__file__).resolve().parents[1] / "vector_databases" / "juice_shop_ollama.faiss"))


if __name__ == "__main__":
    main()
