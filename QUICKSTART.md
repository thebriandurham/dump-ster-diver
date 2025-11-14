# Quick Start Guide

## Step-by-Step Setup (5 minutes)

### 1. Install Prerequisites
```bash
# Install Docker Desktop (if not already installed)
# Download from: https://www.docker.com/products/docker-desktop

# Install Ollama (if not already installed)
# Download from: https://ollama.ai
```

### 2. Pull Required LLM Models
```bash
# Text analysis model (~2GB)
ollama pull qwen2.5:3b

# Vision model for images (~7GB)
ollama pull llama3.2-vision:11b
```

### 3. Start Ollama
```bash
# In a terminal window, start Ollama server
ollama serve

# Keep this running in the background
```

### 4. Start the Application
```bash
cd /home/b/code/knowledge-graph

# Easy way (uses startup script)
./start.sh

# Or manually
docker-compose up -d
```

### 5. Add Your Documents
```bash
# Copy documents to the data directory
cp /path/to/documents/* data/documents/

# Supported: .txt, .eml, .msg, .jpg, .png, .gif, etc.
```

### 6. Access the Web Interface
Open your browser to: **http://localhost:4455**

**Accessing from another machine?** Replace `localhost` with the host's IP address (e.g., `http://192.168.1.100:4455`). See [NETWORK_ACCESS.md](NETWORK_ACCESS.md) for details.

### 7. Start Processing
1. Click the **"Processing"** tab
2. Click **"Start Processing"**
3. Monitor progress in real-time
4. Processing is sequential and can be paused/resumed

### 8. Explore Results
- **Graph View**: Interactive network of entities and relationships
- **Timeline**: Chronological view of events
- **Search**: Find specific entities or documents
- **Annotation**: Edit and merge entities

## Common Commands

```bash
# View logs
docker-compose logs -f

# Stop the system
docker-compose down

# Restart services
docker-compose restart

# Full cleanup (deletes data)
docker-compose down -v

# Check Ollama models
ollama list
```

## Troubleshooting

### Can't Connect to Ollama
```bash
# Test Ollama
curl http://localhost:11434/api/tags

# On Linux, you may need to update OLLAMA_HOST in .env:
OLLAMA_HOST=http://172.17.0.1:11434
```

### Backend Won't Start
```bash
# Check logs
docker-compose logs backend

# Common issues:
# 1. Ollama not running
# 2. Models not installed
# 3. Port 5000 already in use
```

### Neo4j Connection Error
```bash
# Restart Neo4j
docker-compose restart neo4j

# Wait 30 seconds and try again
```

## First-Time Workflow

1. **Start small**: Test with 10-20 documents first
2. **Monitor**: Watch the Processing tab to see progress
3. **Adjust confidence**: Lower threshold (0.3) for more entities, higher (0.7) for quality
4. **Deduplicate**: Use Annotation tab to merge similar entities
5. **Explore**: Use Graph and Timeline views to find patterns

## Performance Tips

- Text files process in 5-15 seconds
- Images take 20-60 seconds (larger files = slower)
- Process text files first for quick results
- Use smaller models for speed: `qwen2.5:1.5b` instead of `qwen2.5:3b`

## Next Steps

- Read the full [README.md](README.md) for detailed documentation
- Explore the API at http://localhost:5000 (see README for endpoints)
- Access Neo4j Browser at http://localhost:7474 for advanced queries
- Check out the [knowledge-graph.plan.md](knowledge-graph.plan.md) for architecture details

## Getting Help

1. Check logs: `docker-compose logs`
2. Verify prerequisites are installed
3. Ensure Ollama models are pulled
4. Check system resources (16GB RAM recommended)

---

**Ready to analyze your documents? Start with `./start.sh`!**

