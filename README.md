# Dump-ster Diver

![Dump-ster Diver](d-diver.png)

[![Docker](https://img.shields.io/badge/Docker-Ready-blue.svg)](https://www.docker.com/)
[![Python](https://img.shields.io/badge/Python-3.11-green.svg)](https://www.python.org/)
[![Neo4j](https://img.shields.io/badge/Neo4j-5.13-brightgreen.svg)](https://neo4j.com/)
[![Flask](https://img.shields.io/badge/Flask-3.0-lightgrey.svg)](https://flask.palletsprojects.com/)

**A Knowledge Graph Forensics System for Document Analysis**

Dump-ster Diver is an AI-powered document analysis system that extracts entities, relationships, and insights from large document collections. This tool transforms unstructured documents into an interconnected knowledge graph, making it easier to discover patterns, connections, and key information across thousands of files - whether you're analyzing legal documents, corporate archives, email dumps, or any other large-scale document repository.

## Table of Contents

- [Features](#features)
- [Architecture](#architecture)
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [Configuration](#configuration)
- [Usage Guide](#usage-guide)
- [Project Structure](#project-structure)
- [API Documentation](#api-documentation)
- [Advanced Topics](#advanced-topics)
- [Development](#development)
- [Credits & License](#credits--license)

## Features

### 🎯 Processing Mode

**Simple Processing Mode** (Recommended for Large Collections)
- Generates concise 1-2 sentence summaries for each document
- Automatic document type classification (email, memo, legal-document, chat, etc.)
- Intelligent tag extraction for easy filtering and search
- Faster processing ideal for initial document review
- Review status tracking and flagging system

### 📄 Supported Document Types

- **Text Files**: `.txt`
- **Images**: `.jpg`, `.jpeg`, `.png`, `.gif`, `.tif` (OCR via vision models)

### 🎨 Interactive Web Interface

- **Windows 95-inspired retro UI** for nostalgia and clarity
- Filter documents by type, tags, review status, and flags
- Document detail viewer with inline text/image display
- Real-time processing progress monitoring
- Dark/light mode toggle

### 🤖 Configurable AI Models
- Note: these are just what I used while testing this project
- **Text Models**: llama3.2:3b, qwen3:4b-instruct, qwen3:8b, qwen3:30b
- **Vision Models**: gemma3:4b, gemma3:12b, qwen3-vl:8b, qwen3-vl:32b
- Switch models on-the-fly through the UI
- Powered by [Ollama](https://ollama.ai/) for local, privacy-focused AI

### 💾 Graph Database Storage

- Neo4j 5.13 with APOC plugins for advanced graph operations
- Efficient querying of entity relationships
- Built-in similarity relationships between documents
- Persistent storage with Docker volumes

## Architecture

### Technology Stack

```
┌─────────────────────────────────────────────────────────┐
│                     Frontend (Nginx)                     │
│              HTML/CSS/JS - Windows 95 UI                 │
│                   Port: 4455                             │
└─────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│                   Backend (Flask)                       │
│      REST API • Document Processing Pipeline            │
│                   Port: 4456                            │
├─────────────────────────────────────────────────────────┤
│  • Document Ingestion                                   │
│  • Text/Image/PDF Processing                            │
│  • Document Summarization & Tagging                     │
│  • Deduplication & Similarity Analysis                  │
└─────────────────────────────────────────────────────────┘
            │                           │
            ▼                           ▼
┌──────────────────────┐    ┌────────────────────────┐
│   Neo4j Database     │    │   Ollama AI Models     │
│   Graph Storage      │    │   Local LLM Server     │
│   Port: 7474, 7687   │    │   Port: 11434          │
└──────────────────────┘    └────────────────────────┘
```

### Processing Pipeline

1. **Document Ingestion**: Scans `./data/documents/` for supported file types
2. **Content Extraction**: 
   - Text files: Direct read with encoding detection
   - Images: Vision model OCR (Ollama)
3. **Simple Mode**:
   - LLM generates summary and tags
   - Document type classification
   - Save to Neo4j with metadata
4. **State Management**: Tracks processed files to enable resume capability

### Key Components

- **Processors**: `text_processor.py`, `image_processor.py`, `simple_processor.py`, `document_summarizer.py`
- **Extractors**: `entity_extractor.py`, `relationship_extractor.py`
- **Deduplication**: `entity_matcher.py` (uses Levenshtein distance and semantic matching)
- **Similarity**: `document_similarity.py` (sentence transformers embeddings)
- **Database**: `neo4j_client.py` (Neo4j Cypher queries)
- **State**: `state_manager.py` (JSON-based processing state)

## Prerequisites

Before getting started, ensure you have:

- **Docker** (v20.10+) and **Docker Compose** (v2.0+)
- **Ollama** running locally ([download here](https://ollama.ai/))
- **System Resources**: 8GB+ RAM recommended, GPU optional but helpful
- **Disk Space**: ~5GB for Docker images + space for your documents

### Install Ollama Models

After installing Ollama, pull the recommended models:

```bash
# Text model (required) - choose one or more
ollama pull qwen3:4b-instruct     # Balanced (recommended)
ollama pull llama3.2:3b           # Fastest
ollama pull qwen3:8b              # Higher quality

# Vision model (for images/PDFs) - choose one or more
ollama pull gemma3:4b             # Fast (recommended)
ollama pull qwen3-vl:8b-instruct  # Higher quality vision
```

## Quick Start

Get up and running in under 5 minutes:

```bash
# 1. Clone the repository
git clone https://github.com/yourusername/knowledge-graph.git
cd knowledge-graph

# 2. Ensure Ollama is running
ollama serve  # In a separate terminal

# 3. Place your documents in the data directory
mkdir -p data/documents
cp /path/to/your/documents/* data/documents/

# 4. Start all services
chmod +x start.sh
./start.sh
```

The startup script will:
- Check Docker and Ollama availability
- Verify installed models
- Start Neo4j, backend, and frontend containers
- Run health checks
- Display access URLs

**Access the application:**
- 📊 **Web UI**: http://localhost:4455
- 🔌 **API**: http://localhost:4456
- 🗄️ **Neo4j Browser**: http://localhost:7474

Default Neo4j credentials: `neo4j` / `knowledge_graph_2024`

## Configuration

### Environment Variables

Create a `.env` file in the project root to customize settings:

```bash
# Neo4j Configuration
NEO4J_USER=neo4j
NEO4J_PASSWORD=knowledge_graph_2024

# Ollama Configuration
OLLAMA_HOST=http://host.docker.internal:11434
TEXT_MODEL=qwen3:4b-instruct
VISION_MODEL=gemma3:4b

# Processing Configuration
CONFIDENCE_THRESHOLD=0.5    # Entity extraction confidence (0.0-1.0)
SIMILARITY_THRESHOLD=0.7    # Document similarity threshold (0.0-1.0)
BATCH_SIZE=1                # Number of files to process concurrently

# Flask Configuration
FLASK_ENV=development
FLASK_DEBUG=1
```

### Model Selection

You can change models at runtime through the UI or via API:

**Via Web UI:**
1. Navigate to "Simple Process" tab
2. Use the dropdown menus to select models
3. Changes apply immediately to new processing jobs

**Via API:**
```bash
# Change text model
curl -X POST http://localhost:4456/config/model \
  -H "Content-Type: application/json" \
  -d '{"model": "qwen3:8b"}'

# Change vision model
curl -X POST http://localhost:4456/config/vision-model \
  -H "Content-Type: application/json" \
  -d '{"model": "qwen3-vl:8b-instruct"}'
```

### Data Directory Structure

Organize your documents however you like within `./data/documents/`:

```
data/
└── documents/
    ├── emails/
    │   ├── message1.eml
    │   └── message2.msg
    ├── images/
    │   ├── scan001.jpg
    │   └── scan002.tif
    └── reports/
        └── document.pdf
```

The system recursively scans all subdirectories.

## Usage Guide

### Using the Web Interface

#### Library View

The **Library** tab provides a document browser with powerful filtering:

1. **Document Type Filter**: Click on a document type to show only those documents
2. **Review Status**: Filter by reviewed/unreviewed documents
3. **Flags**: Filter by flagged documents (important, needs-review, follow-up)
4. **Tags**: Click any tag to filter documents by that tag
5. **Document Cards**: Click any document card to view full details

**Document Detail View:**
- Read full summary and tags
- View original document content (text files) or image (for scans)
- Mark as reviewed/unreviewed
- Add flags (⭐ Important, 🔍 Needs Review, 📌 Follow-up)
- See processing metadata

#### Simple Processing View

Use the **Simple Process** tab to process documents:

1. **Select Models**: Choose text and vision models from dropdowns
2. **Start Processing**: Click "Start Simple Processing"
3. **Monitor Progress**: View real-time progress bar and activity log
4. **Control Processing**: Stop at any time; progress is saved
5. **Reset Options**:
   - **Reset Failed**: Retry only failed documents
   - **Reset All**: Reprocess all documents
   - **Clear Database**: Delete all data (use with caution!)

### Using the API

Common API workflows:

#### Get Processing Status

```bash
curl http://localhost:4456/simple/process/status
```

#### List Documents with Filters

```bash
# All documents
curl http://localhost:4456/simple/documents

# Filter by tag
curl "http://localhost:4456/simple/documents?tag=correspondence"

# Filter by document type
curl "http://localhost:4456/simple/documents?document_type=email"

# Filter by review status
curl "http://localhost:4456/simple/documents?review_status=unreviewed"
```

#### View Document Details

```bash
curl http://localhost:4456/simple/document/data/documents/example.txt
```

#### Mark Document as Reviewed

```bash
curl -X PATCH http://localhost:4456/simple/document/data/documents/example.txt/review \
  -H "Content-Type: application/json" \
  -d '{"reviewed": true}'
```

#### Flag a Document

```bash
curl -X PATCH http://localhost:4456/simple/document/data/documents/example.txt/flag \
  -H "Content-Type: application/json" \
  -d '{"flag": "important"}'
```

Valid flags: `important`, `needs-review`, `follow-up`, or `null` to remove flag

## Project Structure

```
knowledge-graph/
├── backend/
│   ├── app.py                    # Flask application & API routes
│   ├── config.py                 # Configuration management
│   ├── models.py                 # Data models (Entity, Document, Relationship)
│   ├── state_manager.py          # Processing state tracking
│   ├── requirements.txt          # Python dependencies
│   ├── Dockerfile                # Backend container config
│   │
│   ├── db/
│   │   └── neo4j_client.py       # Neo4j database operations
│   │
│   ├── processors/
│   │   ├── text_processor.py     # Text file processing
│   │   ├── image_processor.py    # Image OCR via vision models
│   │   ├── simple_processor.py   # Summary + tag generation
│   │   └── document_summarizer.py
│   │
│   ├── extractors/
│   │   ├── entity_extractor.py   # Named entity extraction
│   │   └── relationship_extractor.py
│   │
│   ├── deduplication/
│   │   └── entity_matcher.py     # Entity deduplication logic
│   │
│   └── similarity/
│       └── document_similarity.py # Embedding-based similarity
│
├── frontend/
│   ├── index.html                # Main UI
│   ├── css/
│   │   └── style.css            # Windows 95-style CSS
│   └── js/
│       ├── app.js               # Core UI logic
│       ├── library.js           # Library view
│       └── simple-processing.js  # Processing view
│
├── data/
│   └── documents/               # Place your documents here
│
├── state/
│   └── processed_state.json     # Processing state (auto-generated)
│
├── docker-compose.yml           # Container orchestration
├── start.sh                     # Startup script
└── README.md                    # This file
```

## API Documentation

### Processing Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/simple/process/start` | Start simple document processing |
| `POST` | `/simple/process/stop` | Stop processing (saves progress) |
| `GET` | `/simple/process/status` | Get current processing status |
| `GET` | `/simple/process/activity` | Get recent processing activity log |

### Document Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/simple/documents` | List all documents (supports filters) |
| `GET` | `/simple/document/<path>` | Get document details |
| `GET` | `/documents/view/<path>` | View document raw content (text) |
| `GET` | `/documents/image/<path>` | View document image |
| `PATCH` | `/simple/document/<path>/review` | Update review status |
| `PATCH` | `/simple/document/<path>/flag` | Update document flag |

### Metadata Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/simple/tags` | Get all tags with document counts |
| `GET` | `/simple/document-types` | Get all document types with counts |
| `GET` | `/stats` | Get database and processing statistics |

### Configuration Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/config/model` | Get current text model |
| `POST` | `/config/model` | Set text model |
| `GET` | `/config/vision-model` | Get current vision model |
| `POST` | `/config/vision-model` | Set vision model |

### Database Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/database/clear` | Clear entire database and reset state |
| `POST` | `/database/clean-entities` | Remove entities, keep documents |
| `POST` | `/state/reset` | Reset processing state |
| `POST` | `/state/reset-failed` | Reset only failed files |

### Query Parameters for `/simple/documents`

- `tag` - Filter by tag name
- `document_type` - Filter by document type
- `review_status` - Filter by review status (`reviewed`, `unreviewed`)
- `flag_filter` - Filter by flag status (`flagged`, `unflagged`, `important`, `needs-review`, `follow-up`)
- `limit` - Maximum number of results (default: 1000)

## Advanced Topics

### Entity Deduplication Strategy

The system uses a multi-stage deduplication approach:

1. **Within-Document Merging**: Duplicate entities in the same document are merged by type and normalized name
2. **Cross-Document Matching**: New entities are compared against existing database entities using:
   - Levenshtein distance for name similarity
   - Type matching (Person vs Organization, etc.)
   - Confidence scoring
3. **Canonical Names**: When duplicates are found, the system uses the highest-confidence canonical name

The deduplication logic is in `backend/deduplication/entity_matcher.py`.

### Document Similarity Using Embeddings

Document similarity is calculated using sentence transformers:

1. **Embedding Generation**: Documents are converted to 384-dimensional vectors using `sentence-transformers/all-MiniLM-L6-v2`
2. **Similarity Computation**: Cosine similarity between embeddings
3. **Threshold Filtering**: Only similarities above `SIMILARITY_THRESHOLD` (default: 0.7) are stored
4. **Graph Relationships**: Similar documents are connected via `SIMILAR_TO` relationships in Neo4j

This enables:
- Finding related documents
- Detecting duplicate or near-duplicate content
- Clustering documents by topic

### Custom Model Configuration

You can use any Ollama-compatible model:

1. Pull the model: `ollama pull model-name:tag`
2. Update via API or UI
3. Models must support text generation for text models or vision capabilities for vision models

**Recommended models by use case:**

- **Speed priority**: llama3.2:3b (text), gemma3:4b (vision)
- **Balanced**: qwen3:4b-instruct (text), gemma3:12b (vision)
- **Quality priority**: qwen3:8b or qwen3:30b (text), qwen3-vl:32b (vision)

### State Management and Resume Capability

The system tracks processing state in `state/processed_state.json`:

```json
{
  "files": {
    "/data/documents/example.txt": {
      "status": "completed",
      "file_hash": "abc123...",
      "timestamp": "2024-11-16T10:30:00",
      "processing_time": 2.5,
      "entities_count": 12
    }
  }
}
```

**Benefits:**
- Resume interrupted processing
- Skip already-processed files
- Track failures for retry
- Detect file changes via hash comparison

**Reset options:**
- `Reset Failed`: Retry only failed files
- `Reset All`: Clear all state, reprocess everything

## Development

### Viewing Logs

```bash
# All services
docker compose logs -f

# Specific service
docker compose logs -f backend
docker compose logs -f neo4j
docker compose logs -f frontend

# Last 100 lines
docker compose logs --tail=100 backend
```

### Stopping Services

```bash
# Stop containers (preserves data)
docker compose stop

# Stop and remove containers (preserves data volumes)
docker compose down

# Stop and remove everything including data
docker compose down -v
```

### Accessing Neo4j Browser

Navigate to http://localhost:7474 and login with:
- Username: `neo4j`
- Password: `knowledge_graph_2024`

Useful Cypher queries:

```cypher
// Count all nodes by type
MATCH (n) RETURN labels(n) as Type, count(n) as Count

// View sample documents
MATCH (d:Document) RETURN d LIMIT 10

// Find all tags and their document counts
MATCH (d:Document)
UNWIND d.tags as tag
RETURN tag, count(*) as count
ORDER BY count DESC

// View similar documents
MATCH (d1:Document)-[s:SIMILAR_TO]->(d2:Document)
WHERE s.similarity > 0.8
RETURN d1.file_name, d2.file_name, s.similarity

// Find most-connected entities
MATCH (e)-[r]-()
RETURN labels(e)[0] as Type, e.name as Name, count(r) as Connections
ORDER BY Connections DESC
LIMIT 20
```

### Rebuilding Containers

After code changes:

```bash
docker compose build
docker compose up -d
```

### Testing on Different Machines

The system can be accessed from other computers on your network:

1. Find your machine's IP address:
   ```bash
   # Linux/Mac
   ip addr show
   # or
   hostname -I
   ```

2. On other devices, replace `localhost` with your IP:
   - Web UI: http://YOUR_IP:4455
   - API: http://YOUR_IP:4456

## Credits & License

### Inspiration

This project addresses the growing need for tools to efficiently analyze and discover connections across large collections of unstructured documents. Whether you're investigating legal cases, researching corporate communications, analyzing leaked document dumps, or organizing historical archives, Dump-ster Diver provides a powerful, AI-driven approach to extracting meaningful insights from document chaos.

### Built With

- **[Neo4j](https://neo4j.com/)** - Graph database
- **[Flask](https://flask.palletsprojects.com/)** - Web framework
- **[Ollama](https://ollama.ai/)** - Local LLM inference
- **[Sentence Transformers](https://www.sbert.net/)** - Document embeddings
- **[Docker](https://www.docker.com/)** - Containerization
- **[Nginx](https://nginx.org/)** - Web server

### Python Libraries

- `neo4j` - Neo4j driver
- `ollama` - Ollama Python client
- `sentence-transformers` - Embedding models
- `scikit-learn` - ML utilities
- `python-Levenshtein` - String similarity
- `pillow` - Image processing
- `beautifulsoup4` - HTML parsing
- And more (see `backend/requirements.txt`)

### License

This project is provided as-is for educational and research purposes. Please ensure compliance with applicable laws and regulations when processing sensitive or confidential documents.

---

