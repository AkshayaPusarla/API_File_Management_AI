
# FileFlow AI

**An AI-powered file management and document intelligence platform.**

FileFlow AI is a web-based application that combines intelligent file management with AI-powered document processing. It allows users to upload, organize, search, merge, convert, summarize, and interact with their documents through a conversational AI assistant.

The application provides a centralized workspace for managing different file formats while using AI to understand document content and execute file operations through natural language commands.

---

## Features

### 1. File Management

- Upload individual files.
- Upload multiple files.
- View all uploaded files in a centralized file library.
- View file details and descriptions.
- Update file descriptions.
- Rename files.
- Delete files.
- Download uploaded files.
- View file categories and organize files by type.

### 2. AI-Powered File Assistant

FileFlow AI includes a conversational AI assistant that understands natural language instructions and helps users manage their files.

Users can request operations using commands such as:

- "Show all my PDF files."
- "Find my latest report."
- "How many files have I uploaded?"
- "Which is my largest file?"
- "Merge report1.pdf and report2.pdf."
- "Convert my document into PDF."
- "Summarize this document."
- "Extract the key points from this file."

The AI assistant interprets commands, identifies the requested operation, resolves relevant files from the database, and executes supported operations.

### 3. AI-Based File Operations

The assistant supports file operations through a confirmation-based workflow.

Supported operations include:

- File renaming.
- Description updates.
- File deletion.
- Multi-file merging.
- File conversion.

For supported operations, the assistant identifies the target files and presents a confirmation step before executing changes.

This helps prevent unintended modifications to stored files.

### 4. Multi-Format File Merging

Merge multiple files of the same supported format into one output file.

| Format | Supported operation |
|---|---|
| PDF | Merge PDF documents |
| Word (DOCX) | Combine Word documents |
| Excel (XLSX) | Combine worksheets into one workbook |

The merge functionality is available through both the file management interface and AI-powered commands.

**Note:** Word merging does not preserve every embedded object or external relationship. Excel merging does not currently preserve charts, images, macros, pivot tables, or external links.

Mixed-format merge requests are not supported.

### 5. File Conversion

Convert documents and images between supported formats.

| Source format | Available target formats |
|---|---|
| PDF | DOCX, PNG, JPG, TXT |
| DOCX | PDF, TXT |
| XLSX | CSV, PDF |
| CSV | XLSX |
| PNG | JPG, PDF |
| JPG / JPEG | PNG, PDF |

The conversion service validates the requested format and checks the generated output before returning it.

### 6. Document Intelligence

FileFlow AI uses AI to understand and process document content.

Available capabilities include:

- Document summarization.
- Key-point extraction.
- Document question answering.
- Context-aware responses using relevant document content.
- Conversational follow-up questions.

Users can ask questions about uploaded documents instead of manually searching through their contents.

### 7. Multimodal Document Processing

The application includes processing services for documents containing both text and visual content.

Capabilities include:

- PDF text and visual-content processing.
- DOCX content processing.
- Image analysis.
- Extraction of relevant information from supported document types.
- Processing of supported ZIP archives containing documents and images.

Image analysis uses a vision-capable model through the configured Groq API.

### 8. File Categories and Workspace

The frontend provides a workspace with dedicated sections:

- All Files
- Categories
- Merge Files
- Convert Files
- AI Assistant

The interface provides file upload, file browsing, file selection, document operations, and AI interaction in one application.

---

## Technology Stack

### Frontend

- React 19
- JavaScript
- Vite
- HTML5
- CSS3
- React Markdown

### Backend

- Python
- FastAPI
- Uvicorn
- SQLAlchemy
- SQLite
- Pydantic

### Artificial Intelligence

- Groq API
- Groq-hosted language models
- Vision-capable AI model
- Natural language command interpretation
- AI-powered document question answering

### Document Processing and Libraries

| Library | Purpose |
|---|---|
| PyMuPDF | PDF processing and merging |
| PyMuPDF4LLM | PDF content extraction |
| python-docx | Word document processing |
| openpyxl | Excel workbook processing |
| pdf2docx | PDF to Word conversion |
| Pillow | Image processing and conversion |
| python-multipart | File upload handling |
| HTTPX | HTTP client functionality |
| python-dotenv | Environment variable management |

---

## Project Architecture

The project follows a separate frontend and backend architecture.

```text
API_File_Management_AI/
│
├── backend/
│   ├── main.py
│   ├── database.py
│   ├── model.py
│   ├── schemas.py
│   ├── requirements.txt
│   │
│   ├── routes/
│   │   ├── files.py
│   │   └── ai.py
│   │
│   ├── services/
│   │   ├── ai_service.py
│   │   ├── ai_operation_service.py
│   │   ├── conversion_service.py
│   │   ├── document_service.py
│   │   ├── document_qa_service.py
│   │   ├── merge_service.py
│   │   ├── multimodal_pdf_service.py
│   │   ├── retrieval_service.py
│   │   ├── text_chunker.py
│   │   ├── text_extractor.py
│   │   └── vision_service.py
│   │
│   ├── tests/
│   ├── utils/
│   │   └── file_validator.py
│   │
│   └── uploads/
│
├── database/
│   └── files_management.db
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/
│   │   ├── services/
│   │   │   └── fileService.js
│   │   ├── App.jsx
│   │   ├── App.css
│   │   ├── index.css
│   │   └── main.jsx
│   │
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
│
└── README.md
```

### Backend Architecture

The backend is organized into three main layers:

**Routes**

Handles incoming HTTP requests and exposes API endpoints for file management and AI operations.

- `routes/files.py` – File upload, listing, download, update, deletion, merging, and conversion.
- `routes/ai.py` – AI document operations, natural language commands, file resolution, and confirmation workflows.

**Services**

Contains the application's core processing logic.

- `ai_service.py` – AI response generation and natural language command interpretation.
- `ai_operation_service.py` – AI file-operation service.
- `document_service.py` – Document summarization and key-point extraction.
- `document_qa_service.py` – Document question answering and relevant-content retrieval.
- `merge_service.py` – PDF, Word, and Excel merging.
- `conversion_service.py` – Document and image conversion.
- `multimodal_pdf_service.py` – Multimodal PDF processing.
- `text_extractor.py` – Text extraction from supported file formats.
- `text_chunker.py` – Splitting document content into manageable chunks.
- `retrieval_service.py` – Retrieving relevant document content.
- `vision_service.py` – AI-powered image analysis.

**Database**

SQLite stores file metadata and pending file-operation records. SQLAlchemy manages database models and sessions.

### Frontend Architecture

The React application provides a centralized dashboard and communicates with the FastAPI backend through the file service layer.

- `App.jsx` – Main application layout and navigation.
- `AIWorkspace.jsx` – Conversational AI workspace.
- `FileUpload.jsx` – File upload interface.
- `FileList.jsx` – File listing and management.
- `FileDetails.jsx` – File information and details.
- `Categories.jsx` – File categories.
- `MergeFiles.jsx` – Manual file merging.
- `ConvertFiles.jsx` – File conversion.
- `ConversionWorkspace.jsx` – Conversion workspace.
- `fileService.js` – API communication between frontend and backend.

---

## Installation and Setup

### Prerequisites

Install the following before running the application:

- Python 3.10 or later.
- Node.js and npm.
- Git.
- A Groq API key.

### 1. Clone the Repository

```bash
git clone https://github.com/AkshayaPusarla/API_File_Management_AI.git
cd API_File_Management_AI
```

### 2. Backend Setup

Navigate to the backend directory:

```bash
cd backend
```

Create a Python virtual environment:

```bash
python -m venv venv
```

Activate the virtual environment.

**Windows PowerShell:**

```powershell
.\venv\Scripts\Activate.ps1
```

Install the dependencies:

```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Create a `.env` file inside the `backend` directory.

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b
GROQ_VISION_MODEL=qwen/qwen3.8-27b
```

Replace the placeholder API key with your own Groq API key.

Never commit the `.env` file or expose API credentials in the repository.

### 4. Start the Backend

Make sure you are inside the `backend` directory.

Run:

```bash
uvicorn main:app --reload
```

The backend will be available at:

```text
http://127.0.0.1:8000
```

FastAPI interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

The SQLite database directory is created automatically by the database initialization code.

### 5. Frontend Setup

Open another terminal and navigate to the frontend directory:

```bash
cd frontend
```

Install frontend dependencies:

```bash
npm install
```

Start the Vite development server:

```bash
npm run dev
```

The frontend will typically be available at:

```text
http://localhost:5173
```

If Vite selects another available port, use the URL shown in the terminal.

**CORS configuration:** The current backend configuration allows `http://localhost:5174`. If your frontend runs on a different port, update the `allow_origins` list in `backend/main.py` to include the exact frontend origin.

---

## API Endpoints

The FastAPI backend exposes the following main endpoint groups.

### File Management

Base URL: `/files`

| Method | Endpoint | Description |
|---|---|---|
| POST | `/files/upload` | Upload a file |
| POST | `/files/upload-multiple` | Upload multiple files |
| GET | `/files/` | Retrieve all files |
| GET | `/files/{file_id}` | Retrieve file details |
| GET | `/files/{file_id}/download` | Download a file |
| PUT | `/files/{file_id}` | Update file description |
| PATCH | `/files/{file_id}/rename` | Rename a file |
| DELETE | `/files/{file_id}` | Delete a file |
| POST | `/files/merge` | Merge selected files |
| POST | `/files/convert/{file_id}` | Convert an existing file |

### AI Operations

Base URL: `/ai`

| Method | Endpoint | Description |
|---|---|---|
| POST | `/ai/file-command/interpret` | Interpret a natural language file command |
| POST | `/ai/file-command/resolve` | Resolve the command against stored files |
| POST | `/ai/file-command/confirm` | Confirm and execute a pending operation |
| POST | `/ai/ask/{file_id}` | Ask questions about a document |
| POST | `/ai/summarize/{file_id}` | Generate a document summary |
| POST | `/ai/key-points/{file_id}` | Extract key points |
| POST | `/ai/analyze-image/{file_id}` | Analyze an uploaded image |

For complete request and response schemas, run the application and open `/docs`.

---

## Database

The application uses SQLite with SQLAlchemy.

The database stores file metadata, including:

- File ID
- Original filename
- Stored filename
- File path
- Content type
- File size
- Description

It also stores pending file operations for confirmation workflows.

The database is initialized automatically when the backend starts.

A fresh database is created when no existing database file is present.

**Note:** The local SQLite database is runtime data. Do not commit production or personal database files to source control. Each developer should generate their own local database.

---

## Security and Validation

The application includes several safeguards:

- File validation before processing.
- File-operation confirmation before execution.
- Expiring confirmation tokens.
- Hashed storage of confirmation tokens.
- One-time operation confirmation.
- Validation of supported merge and conversion formats.
- File existence checks before processing.
- Environment-based API key configuration.
- CORS middleware configuration.

---

## Current Limitations

Some document-processing operations have format-specific limitations.

- Word merging does not currently preserve all embedded images, charts, and external relationships.
- Excel merging does not currently preserve charts, images, macros, pivot tables, or external links.
- Mixed-format merging is not supported.
- Conversion availability depends on the source and target formats listed in the conversion service.
- AI responses depend on the configured Groq model and the content successfully extracted from uploaded files.
- The current frontend API URL is configured for local development.

---

## Running the Application

Start the backend:

```bash
cd backend
uvicorn main:app --reload
```

Start the frontend in a separate terminal:

```bash
cd frontend
npm run dev
```

Open the frontend URL displayed by Vite.

---

## Future Enhancements

Potential areas for further development include:

- Advanced document formatting preservation during merging.
- Expanded document conversion support.
- Improved document retrieval and semantic search.
- More advanced AI-assisted file organization.
- Authentication and user-specific workspaces.
- Cloud storage integration.
- Background processing for large documents.
- Automated testing and deployment pipelines.

---

## Repository

**GitHub:** https://github.com/AkshayaPusarla/API_File_Management_AI

**Branch:** `upgradeai`
