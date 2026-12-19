# ChatPDF

A full-stack Retrieval-Augmented Generation (RAG) web application for uploading PDF documents and querying them with page-referenced answers.

**Live Demo:** [askchatpdf.onrender.com](https://askchatpdf.onrender.com/)  
*(Hosted on Render's free tier — initial load may take ~30–50 seconds on cold start.)*

![ChatPDF demo screenshot](screenshot.png)

## Architecture & How It Works

1. **Document Ingestion (`/upload`)**
   - Accepts a PDF upload along with a client-generated `conversation_id` (UUID).
   - Streams real-time processing status (`Reading PDF pages`, `Splitting into chunks`, `Making embeddings`, `Done`) back to the frontend using FastAPI's `StreamingResponse`.
   - Parses pages with `PyPDFLoader` and splits text using `RecursiveCharacterTextSplitter` (`chunk_size=1000`, `chunk_overlap=400`).
   - Attaches `conversation_id` to each chunk's metadata and indexes it as a `KEYWORD` payload field in Qdrant for fast isolated filtering.

2. **Vector Storage & Retrieval (`/chat`)**
   - Uses **Qdrant Cloud Inference** (`sentence-transformers/all-minilm-l6-v2`) to generate 384-dimensional embeddings directly on Qdrant's servers.
   - Queries the most relevant chunks filtered strictly by `metadata.conversation_id`.
   - Passes the retrieved context and page numbers to **Gemini (`gemini-3.5-flash-lite`)** via the OpenAI-compatible SDK to generate markdown-formatted answers with page references.

3. **Client-Side Session Persistence**
   - To keep the app frictionless without mandatory sign-up, each uploaded PDF gets a UUID stored in `localStorage` and mapped to Qdrant metadata filters.


4. **Single-Service Deployment**
   - The React + TypeScript frontend is built with Vite and served directly as static files (`Backend/dist`) from FastAPI, avoiding CORS overhead and separate hosting.




## Tech Stack

- **Frontend:** React, TypeScript, Tailwind CSS, Vite, React Router, `react-markdown`
- **Backend:** FastAPI, Uvicorn, LangChain (`pypdf`, text splitters), OpenAI Python SDK (Gemini endpoint)
- **Vector Database & Embeddings:** Qdrant Cloud + Qdrant Cloud Inference (`all-minilm-l6-v2`)
- **LLM:** Google Gemini (`gemini-3.5-flash-lite`)




## Run locally

### 1. Environment Variables
Create a `.env` file inside `Backend/`:

```env
GEMINI_API_KEY=your_gemini_api_key
QDRANT_URL=your_qdrant_cluster_url
QDRANT_API_KEY=your_qdrant_api_key
```

### 2. Run Backend
```bash
cd Backend
pip install -r requirement.txt
uvicorn main:app --reload
```

### 3. Run Frontend 
```bash
cd Frontend
npm install
npm run dev
```



## Future Improvements

- **Background Job Queue:** Large PDFs are currently processed synchronously inside the streaming HTTP request. Moving ingestion to an async worker queue (e.g., Redis + Celery/RQ) is planned for better concurrency.
- **Persistent Multi-Device History:** Replacing `localStorage` with user authentication and a database (MongoDB/Postgres) for cross-device chat history and conversational memory.