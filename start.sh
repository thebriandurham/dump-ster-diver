#!/bin/bash

# Knowledge Graph Forensics System Startup Script

echo "🚀 Knowledge Graph Forensics System"
echo "===================================="
echo ""

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo "❌ Docker is not running. Please start Docker and try again."
    exit 1
fi

echo "✅ Docker is running"

# Check if Ollama is accessible
if ! curl -s http://localhost:11434/api/tags > /dev/null 2>&1; then
    echo "⚠️  Warning: Ollama is not accessible at http://localhost:11434"
    echo "   Please ensure Ollama is running: ollama serve"
    echo "   Or update OLLAMA_HOST in .env file"
    echo ""
fi

# Check if required models are installed
echo "Checking Ollama models..."
if curl -s http://localhost:11434/api/tags 2>/dev/null | grep -q "qwen3:4b-instruct"; then
    echo "✅ Text model (qwen3:4b-instruct) found"
else
    echo "⚠️  Text model not found. Install with: ollama pull qwen3:4b-instruct"
    echo "   (Or use: llama3.2:3b or qwen3:8b)"
fi

if curl -s http://localhost:11434/api/tags 2>/dev/null | grep -q "qwen3-vl:8b"; then
    echo "✅ Vision model (qwen3-vl:8b) found"
else
    echo "⚠️  Vision model not found. Install with: ollama pull qwen3-vl:8b"
fi

echo ""
echo "Starting services..."
echo ""

# Start Docker Compose (use 'docker compose' for v2, fallback to 'docker-compose' for v1)
if command -v docker compose &> /dev/null; then
    docker compose up -d
elif command -v docker-compose &> /dev/null; then
    docker-compose up -d
else
    echo "❌ Docker Compose not found. Please install Docker Compose."
    exit 1
fi

# Wait for services to be ready
echo "Waiting for services to start..."
sleep 5

# Check if Neo4j is ready
echo "Checking Neo4j..."
for i in {1..30}; do
    if curl -s http://localhost:7474 > /dev/null 2>&1; then
        echo "✅ Neo4j is ready"
        break
    fi
    if [ $i -eq 30 ]; then
        echo "⚠️  Neo4j may not be ready yet. Check logs: docker-compose logs neo4j"
    fi
    sleep 2
done

# Check if backend is ready
echo "Checking backend..."
for i in {1..30}; do
    if curl -s http://localhost:4456/health > /dev/null 2>&1; then
        echo "✅ Backend is ready"
        break
    fi
    if [ $i -eq 30 ]; then
        echo "⚠️  Backend may not be ready yet. Check logs: docker-compose logs backend"
    fi
    sleep 2
done

# Check if frontend is ready
echo "Checking frontend..."
for i in {1..10}; do
    if curl -s http://localhost:4455 > /dev/null 2>&1; then
        echo "✅ Frontend is ready"
        break
    fi
    if [ $i -eq 10 ]; then
        echo "⚠️  Frontend may not be ready yet. Check logs: docker-compose logs frontend"
    fi
    sleep 1
done

echo ""
echo "===================================="
echo "🎉 System is running!"
echo ""
echo "📊 Web UI:      http://localhost:4455"
echo "🔌 API:         http://localhost:4456"
echo "🗄️  Neo4j:      http://localhost:7474"
echo ""
echo "📁 Place documents in: ./data/documents/"
echo ""
echo "💡 Access from other machines:"
echo "   Replace 'localhost' with this machine's IP address"
echo ""
echo "To view logs:   docker compose logs -f"
echo "To stop:        docker compose down"
echo "===================================="

