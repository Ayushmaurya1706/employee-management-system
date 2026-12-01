from langchain_community.vectorstores import Chroma
from langchain_community.embeddings import HuggingFaceEmbeddings
import time
embeddings = HuggingFaceEmbeddings(
    model_name="all-MiniLM-L6-v2"
)

vectorstore = Chroma(
    persist_directory="chroma_db",
    embedding_function=embeddings
)

question = "How many casual leaves do employees get?"

results = vectorstore.similarity_search(
    question,
    k=2
)

for result in results:
    print("\n--- Relevant Chunk ---")
    print(result.page_content)



start = time.time()

results = vectorstore.similarity_search(
    question,
    k=2
)

print("Search time:", time.time() - start)