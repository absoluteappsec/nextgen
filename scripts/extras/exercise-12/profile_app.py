import os
import sys
import git
import warnings
if sys.platform == "darwin":
    os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
warnings.filterwarnings("ignore", message=".*langchain-community.*")
from langchain_community.document_loaders import TextLoader

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnablePassthrough
from langchain_core.output_parsers import StrOutputParser
from pathlib import Path

# Load Env Variables
from dotenv import load_dotenv
load_dotenv()

from langchain_ollama import OllamaEmbeddings
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from course_chat import create_chat_model

# For Ollama
#from langchain_community.embeddings import HuggingFaceEmbeddings
#from langchain_community.llms import Ollama

repo_url = 'https://github.com/juice-shop/juice-shop.git'
local_path = './repo'

if os.path.isdir(local_path) and os.path.isdir(os.path.join(local_path, '.git')):
    print("Directory already contains a git repository.")
else:
    try:
        repo = git.Repo.clone_from(repo_url, local_path)
        print(f"Repository cloned into: {local_path}")
    except Exception as e:
        print(f"An error occurred while cloning the repository: {e}")

docs = []
for dirpath, dirnames, filenames in os.walk(local_path):
    for file in filenames:
        extension = Path(file).suffix 
        if (
            extension in {'.ts', '.js', '.py'} or
            file in {'package.json', 'requirements.txt'}
            ):
            try:
                print(f"Processing {file}")
                loader = TextLoader(os.path.join(dirpath, file), encoding='utf-8')
                docs.extend(loader.load_and_split())
            except Exception as e:
                pass

# UNCOMMENT FOR LLAMA
#embeddings = HuggingFaceEmbeddings()

embeddings = OllamaEmbeddings(model="embeddinggemma")

splitter = RecursiveCharacterTextSplitter(
    chunk_size=2000,
    chunk_overlap=20
)

texts = splitter.split_documents(docs)

system_prompt_template = """
You are a helpful code review assistant who is proficient
in both security as well as functional review. You will be
provided source code of a web application and tasked with
answering questions about it.

<context>
{context}
</context>
"""

# CORRECT/FORMAL WAY TO PERFORM PROMPTING
prompt = ChatPromptTemplate.from_messages(
            [
                ("system", system_prompt_template),
                ("human", """<question>{question}</question>""")
            ]
)

# UNCOMMENT FOR OLLAMA/LLAMA
#llm = Ollama(model="llama3.1", temperature=0.6)

llm = create_chat_model(
    format=None,
    temperature=0.6,
)

batch_size = 16
db = FAISS.from_documents(texts[:batch_size], embeddings)
for start in range(batch_size, len(texts), batch_size):
    db.add_documents(texts[start:start + batch_size])

retriever = db.as_retriever(
    search_type="mmr", # Also test "similarity"
    search_kwargs={"k": 8},
)

chain = (
    {"context": retriever, "question": RunnablePassthrough()}
    | prompt
    | llm
    | StrOutputParser()
)

# This is an optional addition to stream the output in chunks
# for a chat-like experience
for chunk in chain.stream(
    """Tell me the following information about the code base I am providing to you:
- What is the main purpose of the application?
- Web technologies used in the application?
- Any security concerns you can identify based on the code provided?
    """
    ):
    print(chunk, end="", flush=True)
