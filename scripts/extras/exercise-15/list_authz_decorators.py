from pathlib import Path
import os
import git
import warnings
warnings.filterwarnings("ignore", message=".*langchain-community.*")
from langchain_community.document_loaders.generic import GenericLoader
from langchain_community.document_loaders.parsers import LanguageParser
# UNCOMMENT FOR OLLAMA
#from langchain_community.embeddings import HuggingFaceEmbeddings
#from langchain_community.llms import Ollama
from langchain_ollama import OllamaEmbeddings
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from course_chat import create_chat_model
from langchain_community.vectorstores import FAISS
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.prompts import PromptTemplate
from langchain_core.runnables import RunnablePassthrough
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

# Load Env Variables
from dotenv import load_dotenv
load_dotenv()

repo_url = 'https://github.com/redpointsec/vtm.git'
local_path = 'exercise-15/repo'

embeddings = OllamaEmbeddings(model="embeddinggemma")

faiss_db_path = str(Path(__file__).resolve().parents[3] / "vector_databases/vtm_code_ollama.faiss")
db = FAISS.load_local(
    faiss_db_path, 
    embeddings,
    allow_dangerous_deserialization=True
)

system_prompt_template = """
You are a helpful code assistant who is given acess to a
code base stored in vector format. You will be asked questions about that code.
Please provide helpful and accurate responses to the best of your ability.

</context>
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
retriever = db.as_retriever(
    search_type="mmr", # Also test "similarity"
    search_kwargs={"k": 8},
)

#llm = Ollama(model="llama3", temperature=0.6)
llm = create_chat_model(
    format=None,
    temperature=0.6,
)

chain = (
    {"context": retriever, "question": RunnablePassthrough()}
    | prompt
    | llm
    | StrOutputParser()
)

# This is an optional addition to stream the output in chunks
# for a chat-like experience
question = """
Which Django authorization decorators are used in this 
application code base and where are they located?
"""
for chunk in chain.stream(question):
    print(chunk, end="", flush=True)

