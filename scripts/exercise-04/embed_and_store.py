import os
import git
import warnings
warnings.filterwarnings("ignore", message=".*langchain-community.*")
from langchain_community.document_loaders.generic import GenericLoader
from langchain_community.document_loaders.parsers import LanguageParser
from langchain_text_splitters import Language, RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain_ollama import OllamaEmbeddings

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# CHANGE THE REPO URL TO THE RELEVANT REPO URL
repo_url = "https://github.com/railsbridge/bridge_troll.git"
local_path = os.path.join(SCRIPT_DIR, "repo")

if os.path.isdir(local_path) and os.path.isdir(os.path.join(local_path, ".git")):
    print("Directory already contains a git repository.")
else:
    try:
        repo = git.Repo.clone_from(repo_url, local_path)
        print(f"Repository cloned into: {local_path}")
    except Exception as e:
        print(f"An error occurred while cloning the repository: {e}")

loader = GenericLoader.from_filesystem(
    local_path,
    glob="**/*",
    # CHANGE .rb TO THE RELEVANT FILE EXTENSION
    suffixes=[".rb"],
    # CHANGE Language.RUBY TO THE RELEVANT LANGUAGE
    parser=LanguageParser(language=Language.RUBY),
    show_progress=True,
)

documents = loader.load()

embeddings = OllamaEmbeddings(model="embeddinggemma")
# CHANGE Language.RUBY TO THE RELEVANT LANGUAGE
splitter = RecursiveCharacterTextSplitter.from_language(
    language=Language.RUBY, chunk_size=2000, chunk_overlap=100
)
texts = splitter.split_documents(documents)

# CHANGE THE DB NAME TO THE RELEVANT DB NAME
db_name = "bridge_troll"

batch_size = 16
db = FAISS.from_documents(texts[:batch_size], embeddings)
for start in range(batch_size, len(texts), batch_size):
    db.add_documents(texts[start:start + batch_size])
db.save_local(os.path.join(SCRIPT_DIR, "..", "..", "vector_databases", f"{db_name}.faiss"))
