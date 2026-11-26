import os
import uuid
import json
import shutil
import asyncio
import uvicorn
import tempfile
from openai import OpenAI
from pydantic import BaseModel
from dotenv import load_dotenv
from qdrant_client import QdrantClient, models
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI, File, UploadFile,Form
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

load_dotenv()

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  
    allow_methods=["*"],
    allow_headers=["*"],  
)


q_client = QdrantClient(
    url=os.getenv("QDRANT_URL"),
    api_key=os.getenv("QDRANT_API_KEY"),
    cloud_inference=True, 
)


client = OpenAI(
    api_key=os.getenv("GEMINI_API_KEY"),
    base_url="https://generativelanguage.googleapis.com/v1beta/"
)

class ChatRequest(BaseModel):
    question: str
    conversation_id: str



@app.post("/upload")
async def catch_file(
    file: UploadFile = File(...),
    conversation_id: str = Form(...)
    ):

    if file is None:
        return {"error": "No file uploaded"}
    
    async def progress():
        tempFilePath = None
        try:
            yield json.dumps({"status": "Processing file..."}) + "\n"
            await asyncio.sleep(0.1)
    

            with tempfile.NamedTemporaryFile(delete=False,suffix=".pdf") as tempPdf:
                shutil.copyfileobj(file.file, tempPdf)
                tempFilePath = tempPdf.name

            yield json.dumps({"status": "Reading PDF pages..."}) + "\n"
            await asyncio.sleep(0.1)

            
            loader = PyPDFLoader(tempFilePath)
            documents = loader.load()

            yield json.dumps({"status": "Splitting into chunks..."}) + "\n"
            await asyncio.sleep(0.1)

            # pages = loader.load_and_split()
            textSplitter = RecursiveCharacterTextSplitter(
                chunk_size=1000, chunk_overlap=400
            )
            chunks = textSplitter.split_documents(documents)
            
            for chunk in chunks:
                chunk.metadata["conversation_id"] = conversation_id
                
            print(f"Loaded {len(chunks)} chunks from the PDF.")

            yield json.dumps({"status": "Making embeddings..."}) + "\n"
            await asyncio.sleep(0.1)


            q_client.upsert(
                collection_name="chatpdf",
                points=[
                    models.PointStruct(
                        id=str(uuid.uuid4()),
                        vector=models.Document(
                            text=chunk.page_content,
                            model="sentence-transformers/all-minilm-l6-v2",
                        ),
                        payload={
                            "page_content": chunk.page_content,
                            "metadata": chunk.metadata,
                        },
                    )
                    for chunk in chunks
                ],
            )

            q_client.create_payload_index(
                collection_name="chatpdf",
                field_name="metadata.conversation_id",
                field_schema=models.PayloadSchemaType.KEYWORD,
            )


            yield json.dumps({
                "status": "Done!", 
                "complete": True,
                "chunks_created": len(chunks)
            }) + "\n"

        except Exception as e:
            print(f"Error processing PDF: {e}")
            # return {"error": "Failed to process PDF"}
            yield json.dumps({"error": "Failed to process PDF"}) + "\n"

        finally:
            if os.path.exists(tempFilePath):
                os.remove(tempFilePath)
        
    return StreamingResponse(progress(), media_type="application/json")

@app.post("/chat")
async def chatWithPdf(request: ChatRequest):
    try:

        question = request.question.strip()

        
        searchResult = q_client.query_points(
            collection_name="chatpdf",
            query=models.Document(
                text=question,
                model="sentence-transformers/all-minilm-l6-v2",
            ),
            query_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="metadata.conversation_id",
                        match=models.MatchValue(value=request.conversation_id),
                    )
                ]
            ),
            with_payload=True,
            limit=4,
        ).points

        context = "\n\n\n".join([
            f"Page Content: {result.payload['page_content']}\nPage Number: {result.payload['metadata'].get('page_label', 'N/A')}\nFile Location: {result.payload['metadata'].get('source', 'N/A')}"
            for result in searchResult
        ])    


        SYSTEM_PROMPT = f"""
        You are a helpfull AI Assistant who answers user query based on the available context retrieved from a PDF file along with page_contents and page number.

        You should only answer the user based on the following context and navigate the user to open the right page number to know more.

        You should give good formatted markdown response with a new lines, blank line, small or big headings based on markdown, numbers in lists, and proper line breaks, code blocks, tables, and lists if needed.
        You should use a extra blank line between paragraphs and headings. You should use proper markdown formatting for headings, lists, code blocks, tables, and links.

        Context:
        {context}
        """

        
        response = client.chat.completions.create(
            model="gemini-3.5-flash-lite",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": question}
            ]
        )

        return {"answer": response.choices[0].message.content}

    except Exception as e:
        print(f"Error during chat: {e}")
        return {"error": "Failed to process chat request"}


BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DIST_DIR = os.path.join(BASE_DIR, "dist")
ASSETS_DIR = os.path.join(DIST_DIR, "assets")

app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")

@app.get("/{catchall:path}")
async def serve_react_app(catchall: str):
    file_path = os.path.join(DIST_DIR, catchall)
    if os.path.isfile(file_path):
        return FileResponse(file_path)
    
    return FileResponse(os.path.join(DIST_DIR, "index.html"))




if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)