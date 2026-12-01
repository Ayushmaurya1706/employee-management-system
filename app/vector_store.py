from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import Chroma
from langchain_community.embeddings import HuggingFaceEmbeddings

# Load PDF
from pathlib import Path
from langchain_community.document_loaders import PyPDFLoader

pdf_files = Path("data").glob("*.pdf")

documents = []

for pdf in pdf_files:
    loader = PyPDFLoader(str(pdf))
    documents.extend(loader.load())

print("Total pages:", len(documents))

# Split into chunks
splitter = RecursiveCharacterTextSplitter(
    chunk_size=500,
    chunk_overlap=50
)

chunks = splitter.split_documents(documents)

# Create embeddings
embeddings = HuggingFaceEmbeddings(
    model_name="all-MiniLM-L6-v2"
)

# Store in ChromaDB
vectorstore = Chroma.from_documents(
    documents=chunks,
    embedding=embeddings,
    persist_directory="chroma_db"
)

print("Stored", len(chunks), "chunks in ChromaDB")