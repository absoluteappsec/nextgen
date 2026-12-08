import requests
from langchain_core.documents import Document
#from langchain_community.llms import Ollama
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from course_chat import create_chat_model

# Load Env Variables
from dotenv import load_dotenv
load_dotenv()

# UNCOMMENT FOR OLLAMA
#llm = Ollama(model="gemma3", temperature=0.6)
llm = create_chat_model(
    format=None,
    temperature=0.6,
)

question = """
QUESTION
========
{question}

CONTEXT
=======
{context}
"""
prompt = ChatPromptTemplate.from_template(template=question)
README_URL = 'https://raw.githubusercontent.com/juice-shop/juice-shop/master/README.md'
response = requests.get(README_URL)
if response.status_code == 200:
    readme_content = response.text
    doc = Document(
        page_content=readme_content, 
        metadata={"source": "README.md"}
    )
    chain = (
        prompt
        | llm
        | StrOutputParser()
    )
    # Stream the output in chunks for a chat-like experience
    for chunk in chain.stream({
        "question":"You are being provided the README file from a software project. Please provide a summary of the purpose of the application and any other relevant details you can think to share.", 
        "context": doc
    }):
        print(chunk, end="", flush=True)
