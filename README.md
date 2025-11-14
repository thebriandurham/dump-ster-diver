# Knowledge Graph Forensics System

A powerful forensics and intelligence analysis tool that processes document dumps (text files, emails, images) to build a knowledge graph of entities, relationships, and events. Built for analyzing large document releases like those from Congressional oversight committees.

## Features

### Core Capabilities
- **Document Processing**: Sequential processing of text files, emails (`.eml`, `.msg`), and images
- **Entity Extraction**: Automated extraction of people, organizations, events, and locations using local LLMs
- **Relationship Mapping**: Identifies connections between entities (SENT_TO, WORKS_FOR, MENTIONED_IN, etc.)
- **Resume Capability**: Tracks processing state to resume after interruptions or crashes
- **Entity Deduplication**: Fuzzy matching and merging of duplicate entities (e.g., "John Smith", "J. Smith")
- **Confidence Scoring**: All extractions include confidence scores for assessment
- **Document Similarity**: Find related documents using semantic embeddings
- **Timeline Visualization**: Chronological view of events and communications
- **Manual Annotation**: Correct, enhance, or merge entities through the UI
- **Full-Text Search**: Search across all entities and documents with faceted filtering

### Technical Stack
- **Backend**: Flask (Python)
- **Database**: Neo4j (graph database)
- **LLM**: Ollama (qwen2.5:3b for text, llama3.2-vision:11b for images)
- **Frontend**: Vanilla JavaScript + D3.js/vis.js
- **Deployment**: Docker Compose (fully sandboxed)

## Architecture

```
knowledge-graph/
├── docker-compose.yml          # Docker orchestration
├── backend/                    # Flask API server
│   ├── app.py                 # Main application
│   ├── config.py              # Configuration
│   ├── models.py              # Data models
│   ├── state_manager.py       # Resume/recovery
│   ├── processors/            # Document processors
│   ├── extractors/            # Entity/relationship extraction
│   ├── deduplication/         # Entity matching
│   ├── similarity/            # Document similarity
│   └── db/                    # Neo4j client
├── frontend/                  # Web UI
│   ├── index.html
│   ├── css/
│   └── js/
└── data/
    └── documents/             # Place your files here
```

## Prerequisites

### Required Software
1. **Docker & Docker Compose** - For running Neo4j and the application
2. **Ollama** - For local LLM inference
   - Install from: https://ollama.ai
   - Must be running on host machine (not in Docker)

### Required Models
After installing Ollama, pull the required models:

```bash
# Text analysis model
ollama pull qwen2.5:3b

# Vision model for image processing
ollama pull llama3.2-vision:11b
```

## Installation & Setup

### 1. Clone or Extract Project
```bash
cd /home/b/code/knowledge-graph
```

### 2. Verify Ollama is Running
```bash
# Check if Ollama is running
curl http://localhost:11434/api/tags

# If not running, start it
ollama serve
```

### 3. Configure Environment (Optional)
Copy `.env.example` to `.env` and adjust if needed:

```bash
# Example .env (defaults should work for most setups)
NEO4J_USER=neo4j
NEO4J_PASSWORD=knowledge_graph_2024
OLLAMA_HOST=http://host.docker.internal:11434
```

### 4. Start the System
```bash
# Start all services (Neo4j, backend, frontend)
docker-compose up -d

# View logs
docker-compose logs -f
```

### 5. Access the Application
- **Web UI**: http://localhost:4455
- **API**: http://localhost:4456
- **Neo4j Browser**: http://localhost:7474

**Accessing from another machine?** Replace `localhost` with the host's IP address. See [NETWORK_ACCESS.md](NETWORK_ACCESS.md) for detailed network configuration.

## Usage

### 1. Add Documents
Place your document files in the `data/documents/` directory:

```bash
cp /path/to/your/documents/* data/documents/
```

Supported file types:
- Text: `.txt`, `.text`
- Email: `.eml`, `.msg`
- Images: `.jpg`, `.jpeg`, `.png`, `.gif`, `.bmp`, `.tiff`, `.webp`

### 2. Start Processing
1. Open the web UI at http://localhost:8080
2. Navigate to the "Processing" tab
3. Click "Start Processing"
4. Monitor progress in real-time

Processing is sequential (one file at a time) to prevent data loss and resource exhaustion.

### 3. View Document Summaries
Each processed document automatically gets an LLM-generated summary (stored in document metadata). Summaries help you quickly understand document content without reading the full text.

### 4. Explore the Knowledge Graph
Once processing begins, explore the data in different views:

#### Graph View
- Interactive network visualization
- Color-coded by entity type
- Click nodes to see details
- Adjust confidence threshold
- Filter by entity type

#### Timeline View
- Chronological view of events and emails
- Filter by date range
- See related entities

#### Search
- Full-text search across all entities and documents
- Filter by entity type
- Click results for details

#### Annotation
- Edit entity properties
- Merge duplicate entities
- Mark entities as verified
- Add notes

## API Reference

**Base URL**: `http://localhost:4456`

### Core Endpoints

#### Health Check
```bash
GET /health
```

#### Statistics
```bash
GET /stats
# Returns: document counts, entity counts, relationships, processing stats
```

### Processing

#### Start Processing
```bash
POST /process/start
```

#### Stop Processing
```bash
POST /process/stop
```

#### Get Processing Status
```bash
GET /process/status
```

### Data Access

#### Get Entities
```bash
GET /entities?type=Person&confidence=0.7&limit=100
```

#### Get Specific Entity
```bash
GET /entities/{name}?type=Person
```

#### Get Relationships
```bash
GET /relationships?entity={name}
```

#### Get Graph Data
```bash
GET /graph?confidence=0.5
```

#### Get Timeline
```bash
GET /timeline?start=2024-01-01&end=2024-12-31
```

#### Search
```bash
GET /search?q={query}&types=Person,Organization
```

#### Get Similar Documents
```bash
GET /similar/{file_path}?threshold=0.7&limit=10
```

### Annotation

#### Update Entity
```bash
POST /annotate
{
  "action": "update",
  "name": "John Smith",
  "type": "Person",
  "updates": {
    "confidence": 0.95,
    "verified": true,
    "notes": "Confirmed identity"
  }
}
```

#### Merge Entities
```bash
POST /annotate
{
  "action": "merge",
  "source": "J. Smith",
  "target": "John Smith",
  "type": "Person"
}
```

## Network Access from Other Machines

Since Flask binds to `0.0.0.0` and nginx serves on all interfaces, you can access the system from other machines on your network:

1. Find your host's IP: `hostname -I | awk '{print $1}'`
2. Replace `localhost` with the IP: `http://192.168.1.100:4455`
3. Ensure firewall allows ports 4455, 4456, 7474

See [NETWORK_ACCESS.md](NETWORK_ACCESS.md) for complete network configuration guide.

## Port Configuration

The system uses these ports (configurable in `docker-compose.yml`):

| Service | Internal Port | External Port | Purpose |
|---------|--------------|---------------|---------|
| Frontend | 80 | **4455** | Web UI |
| Backend | 5000 | **4456** | REST API |
| Neo4j HTTP | 7474 | 7474 | Database UI |
| Neo4j Bolt | 7687 | 7687 | Database Protocol |
| Ollama | 11434 | 11434 | LLM API (host) |

**Note**: Ports 4455/4456 chosen to avoid conflicts with common services.

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `NEO4J_USER` | neo4j | Neo4j username |
| `NEO4J_PASSWORD` | knowledge_graph_2024 | Neo4j password |
| `NEO4J_URI` | bolt://neo4j:7687 | Neo4j connection URI |
| `OLLAMA_HOST` | http://host.docker.internal:11434 | Ollama API endpoint |
| `TEXT_MODEL` | qwen2.5:3b | Model for text analysis |
| `VISION_MODEL` | llama3.2-vision:11b | Model for image processing |
| `CONFIDENCE_THRESHOLD` | 0.5 | Minimum confidence for entities |
| `SIMILARITY_THRESHOLD` | 0.7 | Document similarity threshold |

### Processing Configuration

The system processes files sequentially to ensure:
- **Data integrity**: Each file is fully processed before moving to the next
- **Resource management**: Prevents overwhelming the LLM or database
- **Resume capability**: Can restart after interruption without data loss

## Troubleshooting

### Ollama Connection Issues

**The configuration includes `extra_hosts: host.docker.internal:host-gateway` which should work on Linux.**

```bash
# Test Ollama connectivity from host
curl http://localhost:11434/api/tags

# Test from inside container
docker exec kg_backend curl http://host.docker.internal:11434/api/tags
```

If you have issues, see [NETWORK_ACCESS.md](NETWORK_ACCESS.md) for detailed troubleshooting, including:
- Configuring Ollama to listen on 0.0.0.0
- Using Docker bridge network IP
- Alternative network configurations

### Neo4j Connection Issues
```bash
# Check Neo4j is running
docker-compose ps

# View Neo4j logs
docker-compose logs neo4j

# Reset Neo4j (WARNING: deletes all data)
docker-compose down -v
docker-compose up -d
```

### Processing Errors
```bash
# View backend logs
docker-compose logs -f backend

# Reset failed files via API
curl -X POST http://localhost:5000/state/reset-failed

# Reset all state (fresh start)
curl -X POST http://localhost:5000/state/reset
```

### Out of Memory
If processing large images or documents:
1. Increase Docker memory limits
2. Process in smaller batches
3. Use lower resolution for images

## Advanced Usage

### Direct Neo4j Queries
Access Neo4j Browser at http://localhost:7474 to run Cypher queries:

```cypher
// Find all connections for a person
MATCH (p:Person {name: "John Smith"})-[r]-(connected)
RETURN p, r, connected

// Find email communication chains
MATCH path = (p1:Person)-[:SENT_TO*1..3]-(p2:Person)
RETURN path

// Find organizations by entity count
MATCH (o:Organization)<-[:WORKS_FOR]-(p:Person)
RETURN o.name, count(p) as employee_count
ORDER BY employee_count DESC
```

### Custom Prompts
Edit the LLM prompts in `backend/extractors/entity_extractor.py` and `backend/extractors/relationship_extractor.py` to customize extraction behavior.

### Batch Processing
For very large document sets:
1. Process in batches (move files in/out of `data/documents/`)
2. Use the resume capability to process incrementally
3. Monitor `processed_state.json` for progress

## Performance Considerations

### Processing Speed
- Text files: ~5-15 seconds each
- Images: ~20-60 seconds each (depending on size and content)
- Speed depends on LLM model and hardware

### Hardware Recommendations
- **Minimum**: 16GB RAM, 4 CPU cores
- **Recommended**: 32GB RAM, 8 CPU cores, GPU for LLM inference
- **Storage**: 1GB per 1000 documents (varies by size)

### Optimization Tips
1. Use smaller LLM models for faster processing (e.g., `qwen2.5:1.5b`)
2. Increase confidence threshold to reduce noise
3. Process text files first (faster), then images
4. Use SSD for Docker volumes

## Security Notes

- **Sandboxed**: Everything runs in Docker, no host installation required
- **Local Processing**: All data stays on your machine, no cloud services
- **Private**: LLMs run locally via Ollama, no external API calls
- **Access Control**: Add authentication if exposing to network

## Cleanup

To completely remove the system:

```bash
# Stop all services
docker-compose down

# Remove data volumes (WARNING: deletes all data)
docker-compose down -v

# Remove images
docker-compose down --rmi all -v
```

## Development

### Adding New Features
1. Backend: Modify Flask app in `backend/`
2. Frontend: Edit HTML/CSS/JS in `frontend/`
3. Restart: `docker-compose restart backend`

### Debug Mode
```bash
# Enable Flask debug mode
export FLASK_DEBUG=1
docker-compose up
```

## License

This project is provided as-is for forensics and intelligence analysis purposes.

## Support

For issues, questions, or feature requests:
1. Check logs: `docker-compose logs`
2. Review API responses for error details
3. Verify Ollama models are installed
4. Check system resources (RAM, disk space)

## Acknowledgments

Built with:
- Flask (API framework)
- Neo4j (graph database)
- Ollama (local LLM inference)
- vis.js (network visualization)
- sentence-transformers (document embeddings)

