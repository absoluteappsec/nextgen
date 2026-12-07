# Supplement · Build a repository index
## Objective
Learn to transform code repositories, documents, and other content into searchable vector databases using FAISS. This foundational technique enables semantic search across documents, making it possible to find relevant code snippets and text based on meaning rather than exact keyword matches.

## Instructions
### 1. Open the Script
Open _scripts/exercise-04/embed\_and\_store.py_ and view the process taken to parse identify relevant source code files, parse them appropriately, and store them in a vector database utilizing AI embeddings.

The initial script focuses on the Bridge Troll open source application. Since we know this is Ruby on Rails application, the loader script checks for .rb files for analysis.

```py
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
```

Once loaded into a document array, each file is parsed using a language-focused splitter, which maintains overlap to keep files and functions together.
```py
splitter = RecursiveCharacterTextSplitter.from_language(
    language=Language.RUBY, chunk_size=2000, chunk_overlap=100
)
texts = splitter.split_documents(documents)
```

The script embeds chunks with Ollama's `embeddinggemma` in batches and adds them to one FAISS index.

```py
db_name = "bridge_troll"

batch_size = 16
db = FAISS.from_documents(texts[:batch_size], embeddings)
for start in range(batch_size, len(texts), batch_size):
    db.add_documents(texts[start:start + batch_size])
```

The script saves the index at `vector_databases/bridge_troll.faiss/` in the repository. Start local Ollama and run the commands from the repository root. The first run downloads the embedding model and clones Bridge Troll if the checkout is absent.

```sh
ollama pull embeddinggemma
python scripts/exercise-04/embed_and_store.py
```

### 2. Modify Script
This script was built to be run against a Ruby on Rails application. Pick out another open source project from GitHub that is built using a different language (e.g. Python, PHP, Java).

Adapt [embed_and_store.py](embed_and_store.py) and the [Juice Shop context script](../exercise-02/building_with_context.py) to use the same approved open source project. Configure both scripts to use `OllamaEmbeddings(model="embeddinggemma")` and point the context script at the new FAISS index. Follow the [Juice Shop setup](../exercise-02/JUICE_SHOP_SUPPLEMENT.md) to pull the local models. Load only an index you generated locally or whose provenance you explicitly trust.

Note that creating vector databases can be a lengthy process when you are analyzing millions of lines of code. The targeted application in this case should be of reasonable size (let's stay away from the linux kernel and kubernetes for now) to allow for completion.
