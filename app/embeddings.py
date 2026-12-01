from sentence_transformers import SentenceTransformer

model = SentenceTransformer("all-MiniLM-L6-v2")

text = "Employees receive 12 casual leaves per year."

embedding = model.encode(text)

print("Embedding length:", len(embedding))
print("First 5 values:", embedding[:5])