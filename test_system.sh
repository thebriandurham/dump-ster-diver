#!/bin/bash

# System Verification Script

echo "🧪 Knowledge Graph System Verification"
echo "======================================"
echo ""

# Colors for output
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Test counter
PASSED=0
FAILED=0

# Function to test endpoint
test_endpoint() {
    local name=$1
    local url=$2
    local expected=$3
    
    echo -n "Testing $name... "
    
    if curl -s "$url" | grep -q "$expected"; then
        echo -e "${GREEN}✓ PASS${NC}"
        ((PASSED++))
        return 0
    else
        echo -e "${RED}✗ FAIL${NC}"
        ((FAILED++))
        return 1
    fi
}

# Check if services are running
echo "1. Checking if services are running..."
echo ""

# Check Docker Compose version
if command -v docker compose &> /dev/null; then
    COMPOSE_CMD="docker compose"
elif command -v docker-compose &> /dev/null; then
    COMPOSE_CMD="docker-compose"
else
    echo -e "${RED}Docker Compose not found!${NC}"
    exit 1
fi

if ! $COMPOSE_CMD ps | grep -q "Up"; then
    echo -e "${RED}Services are not running!${NC}"
    echo "Start with: $COMPOSE_CMD up -d"
    exit 1
fi

echo -e "${GREEN}Docker services are running${NC}"
echo ""

# Test endpoints
echo "2. Testing API endpoints..."
echo ""

test_endpoint "Health Check" "http://localhost:4456/health" "healthy"
test_endpoint "Statistics" "http://localhost:4456/stats" "database"
test_endpoint "Entities List" "http://localhost:4456/entities" "entities"
test_endpoint "Documents List" "http://localhost:4456/documents" "documents"
test_endpoint "Processing Status" "http://localhost:4456/process/status" "active"

echo ""

# Test frontend
echo "3. Testing frontend..."
echo ""

if curl -s http://localhost:4455 | grep -q "Knowledge Graph"; then
    echo -e "${GREEN}✓ Frontend is accessible${NC}"
    ((PASSED++))
else
    echo -e "${RED}✗ Frontend test failed${NC}"
    ((FAILED++))
fi

echo ""

# Test Neo4j
echo "4. Testing Neo4j..."
echo ""

if curl -s http://localhost:7474 | grep -q "neo4j"; then
    echo -e "${GREEN}✓ Neo4j is accessible${NC}"
    ((PASSED++))
else
    echo -e "${RED}✗ Neo4j test failed${NC}"
    ((FAILED++))
fi

echo ""

# Test Ollama connection
echo "5. Testing Ollama connection..."
echo ""

if curl -s http://localhost:11434/api/tags > /dev/null 2>&1; then
    echo -e "${GREEN}✓ Ollama is accessible${NC}"
    ((PASSED++))
    
    # Check for required models
    if curl -s http://localhost:11434/api/tags | grep -q "qwen3:4b-instruct"; then
        echo -e "${GREEN}✓ Text model (qwen3:4b-instruct) is installed${NC}"
        ((PASSED++))
    else
        echo -e "${YELLOW}⚠ Text model not found${NC}"
        echo "  Install with: ollama pull qwen3:4b-instruct"
        echo "  (Or use: llama3.2:3b or qwen3:8b)"
    fi
    
    if curl -s http://localhost:11434/api/tags | grep -q "qwen3-vl:8b"; then
        echo -e "${GREEN}✓ Vision model (qwen3-vl:8b) is installed${NC}"
        ((PASSED++))
    else
        echo -e "${YELLOW}⚠ Vision model not found${NC}"
        echo "  Install with: ollama pull qwen3-vl:8b"
    fi
else
    echo -e "${RED}✗ Cannot connect to Ollama${NC}"
    echo "  Make sure Ollama is running: ollama serve"
    ((FAILED++))
fi

echo ""

# Summary
echo "======================================"
echo "Test Results:"
echo -e "${GREEN}Passed: $PASSED${NC}"
if [ $FAILED -gt 0 ]; then
    echo -e "${RED}Failed: $FAILED${NC}"
fi
echo "======================================"
echo ""

if [ $FAILED -eq 0 ]; then
    echo -e "${GREEN}✓ All tests passed! System is working correctly.${NC}"
    echo ""
    echo "Next steps:"
    echo "1. Add documents to ./data/documents/"
    echo "2. Open http://localhost:4455"
    echo "3. Go to Processing tab and click 'Start Processing'"
else
    echo -e "${RED}✗ Some tests failed. Check the output above.${NC}"
    echo ""
    echo "Troubleshooting:"
    echo "- Check logs: docker compose logs"
    echo "- Verify Ollama: curl http://localhost:11434/api/tags"
    echo "- Restart: docker compose restart"
fi

