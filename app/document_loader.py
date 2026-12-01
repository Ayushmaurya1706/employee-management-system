from langchain_community.document_loaders import PyPDFLoader

loader = PyPDFLoader("data/Employee_Leave_Policy.pdf")

documents = loader.load()

print("Number of pages:", len(documents))

for document in documents:
    print(document.page_content)