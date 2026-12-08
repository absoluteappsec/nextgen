import os
import warnings
warnings.filterwarnings("ignore", message=".*langchain-community.*")

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain_community.document_loaders import PyPDFLoader

# Load Env Variables
from dotenv import load_dotenv

load_dotenv()

from langchain_ollama import OllamaEmbeddings

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

embeddings = OllamaEmbeddings(model="embeddinggemma")

loader = PyPDFLoader(
    os.path.join(SCRIPT_DIR, "Acme_Co_Security_Guide.pdf"),
)

documents = loader.load()

text_splitter = RecursiveCharacterTextSplitter(chunk_size=2000, chunk_overlap=100)

texts = text_splitter.split_documents(documents)
db = FAISS.from_documents(texts, embeddings)
db.save_local(os.path.join(SCRIPT_DIR, "..", "..", "vector_databases", "acmeco_sec_guide_ollama.faiss"))
