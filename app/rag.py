import os
from pathlib import Path
from threading import Lock
from dotenv import load_dotenv
from langchain_community.vectorstores import Chroma
from langchain_core.embeddings import Embeddings
from openai import OpenAI

BASE_DIR = Path(__file__).resolve().parent.parent
CHROMA_DIR = str(BASE_DIR / "chroma_db")

# Load environment variables if not already loaded (e.g. when executed directly)
load_dotenv(BASE_DIR / ".env")

# Global singleton references for lazy loading
_embeddings = None
_vectorstore = None
_client = None

_rag_lock = Lock()


class OpenRouterEmbeddings(Embeddings):
    """Lightweight API-based embeddings via OpenRouter (avoids PyTorch/local model RAM)."""

    def __init__(self, client: OpenAI, model: str = "openai/text-embedding-3-small"):
        self.client = client
        self.model = model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        resp = self.client.embeddings.create(model=self.model, input=texts)
        return [item.embedding for item in resp.data]

    def embed_query(self, text: str) -> list[float]:
        resp = self.client.embeddings.create(model=self.model, input=[text])
        return resp.data[0].embedding


def get_rag_resources():
    """
    Lazy singleton initialization to prevent blocking Django startup/reloads.
    Initializes OpenAI client, API embeddings, and vectorstore only on first call.
    """
    global _embeddings, _vectorstore, _client

    with _rag_lock:
        if _client is None:
            api_key = os.getenv("OPENROUTER_API_KEY")
            if not api_key:
                raise ValueError("OpenRouter API key is missing from environment variables")

            _client = OpenAI(
                base_url="https://openrouter.ai/api/v1",
                api_key=api_key
            )

        if _embeddings is None:
            embed_model = os.getenv("OPENROUTER_EMBED_MODEL", "openai/text-embedding-3-small")
            _embeddings = OpenRouterEmbeddings(client=_client, model=embed_model)

        if _vectorstore is None:
            _vectorstore = Chroma(
                persist_directory=CHROMA_DIR,
                embedding_function=_embeddings
            )

    return _vectorstore, _client

def query_rag(question: str, conversation_history: list = None) -> str:
    """
    Query the RAG pipeline with a user question, optional recent conversation history,
    and return the answer string.
    Retrieves unique relevant chunks from the persisted ChromaDB.
    """
    vectorstore, client = get_rag_resources()
    model = os.getenv("OPENROUTER_MODEL", "liquid/lfm-3-1.7b")

    # 1. Retrieve relevant chunks and deduplicate
    raw_results = vectorstore.similarity_search(question, k=5)
    seen_content = set()
    unique_results = []
    for doc in raw_results:
        content = doc.page_content.strip()
        if content not in seen_content:
            seen_content.add(content)
            unique_results.append(doc)
            if len(unique_results) >= 5:
                break

    # 2. Combine retrieved unique chunks
    context = "\n\n".join(result.page_content for result in unique_results)

    # 3. Format previous conversation context if provided (limit to recent messages)
    history_text = ""
    if conversation_history:
        formatted_history = []
        for msg in conversation_history[-6:]:  # Keep up to 3 round-trips
            role = "Employee" if msg.get("role") in ["user", "employee"] else "Policy Assistant"
            content = msg.get("content", "").strip()
            if content:
                formatted_history.append(f"{role}: {content}")
        if formatted_history:
            history_text = "Recent Conversation History:\n" + "\n".join(formatted_history) + "\n\n"

    # 4. Create prompt
    prompt = f"""You are a company policy assistant for TechNova.

Answer the user's question using ONLY the provided policy context and recent discussion flow.

Instructions:
- Give a concise and professional answer in 2-3 sentences.
- Apply the policy rules to the user's specific situation (e.g. if an employee joined recently or has not completed the required waiting period, state their eligibility clearly).
- Never invent or assume company policies.
- Do not mention or explain RAG, retrieved context, chunks, embeddings, or technical implementation details.
- If the requested policy information is NOT mentioned or found in the provided context, clearly state that the current TechNova policy does not mention it and advise the employee to contact HR for guidance.
- When an employee is not yet eligible under policy rules, advise them to contact HR if they need leave or assistance during this period.

Company Policy Context:
{context}

{history_text}Current Question:
{question}
"""

    # 5. Query OpenRouter LLM
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "user", "content": prompt}
        ]
    )

    answer = response.choices[0].message.content
    return answer.strip() if answer else "I don't know."

# Allow running from terminal if executed directly
if __name__ == "__main__":
    q = input("Ask your question: ")
    print(query_rag(q))
