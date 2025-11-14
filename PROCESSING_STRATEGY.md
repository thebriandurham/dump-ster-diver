# Processing Strategy for Large Document Dumps

## TL;DR - Recommended Approach

**Start small, process incrementally, leverage resume capability.**

```bash
# 1. Extract one ZIP to test
./extract_documents.sh  # Choose option 1

# 2. Start system and process that batch
./start.sh

# 3. Monitor processing, verify it works

# 4. Extract more batches as previous ones complete
./extract_documents.sh  # Choose option 2 or 3

# 5. Repeat until done
```

## Why This Approach?

### 1. **Test First** 🧪
- Verify the system works with your specific data format
- Check LLM extraction quality
- Ensure Ollama can handle the load
- Identify any file format issues early

### 2. **Resume Capability** 🔄
The system tracks processed files in `processed_state.json`:
- **Add files anytime** - system only processes new/changed files
- **Safe interruption** - can stop and resume without losing progress
- **Incremental processing** - no need to extract everything upfront

### 3. **Resource Management** 💾
Processing thousands of files takes:
- **Disk space**: Extracted files + embeddings + Neo4j data
- **RAM**: LLM inference (4-8GB)
- **Time**: 5-15 sec/text file, 20-60 sec/image

### 4. **Iterative Analysis** 🔍
You can start analyzing while processing:
- View graph as it builds
- Search early results
- Identify key entities/documents
- Decide if you need to process everything

## Extraction Strategies

### Strategy A: One Sample First (RECOMMENDED) ✅

```bash
./extract_documents.sh
# Choose option 1: Extract ONE sample ZIP

# Then:
./start.sh
# Process that batch
# Verify everything works
```

**Benefits:**
- Quick validation
- Low risk
- Fast feedback

### Strategy B: Batch by Type

Process text files first (faster), then images:

```bash
# Extract text-only ZIPs first
./extract_documents.sh
# Choose option 3, enter "TEXT"

# Process all text files (faster)
# Then extract images later

# Extract images
./extract_documents.sh  
# Choose option 3, enter "IMAGES"
```

**Benefits:**
- Faster initial results
- Text processing is quicker
- Can decide if you need images

### Strategy C: Small Batches

Extract 5 ZIPs at a time:

```bash
# Extract batch 1
./extract_documents.sh
# Choose option 2 (first 5 ZIPs)

# Process them
# Check results

# Extract batch 2
# Move processed ZIPs out of data-zips or rename
./extract_documents.sh
# Choose option 2 again (next 5)
```

**Benefits:**
- Controlled pace
- Easy to track progress
- Can adjust based on results

### Strategy D: All at Once (Use with Caution)

```bash
# Make sure you have enough disk space!
df -h .

./extract_documents.sh
# Choose option 4 (all ZIPs)

# This might take hours to extract
# Processing will take days/weeks depending on file count
```

**Only if:**
- You have plenty of disk space
- You're confident in the system
- You can leave it running for days

## Monitoring Progress

### Check Extraction Progress
```bash
# Count files extracted so far
find data/documents -type f | wc -l

# Check disk usage
du -sh data/documents
```

### Check Processing Progress
```bash
# Via API
curl http://localhost:4456/process/status | jq

# Or view the web UI: http://localhost:4455
# Processing tab shows real-time progress
```

### Check System Resources
```bash
# Disk space
df -h .

# Memory usage
free -h

# Docker container resources
docker stats
```

## Estimated Processing Times

Based on typical LLM performance:

| File Type | Processing Time | Files/Hour | Files/Day |
|-----------|----------------|------------|-----------|
| Text files | 5-15 sec | 240-720 | 5,760-17,280 |
| Emails | 8-20 sec | 180-450 | 4,320-10,800 |
| Images | 20-60 sec | 60-180 | 1,440-4,320 |

**For your dump:**
- If you have ~50,000 files mixed:
  - Optimistic: ~3-4 days continuous processing
  - Realistic: ~5-7 days (accounting for images, errors, system load)

## Disk Space Planning

Rough estimates:

| Component | Space Needed | Notes |
|-----------|--------------|-------|
| Extracted files | 1x original | Your documents |
| Neo4j database | 0.5-1x original | Graph data |
| Embeddings | 0.1-0.2x original | Document vectors |
| System overhead | 5-10 GB | Logs, temp files |

**Example:** 20GB of documents → ~35-50GB total disk usage

Check space before extracting:
```bash
# Available space
df -h .

# Compressed size
du -sh data-zips

# Estimate: 2-3x compressed size needed
```

## Troubleshooting Large Batches

### Running Out of Disk Space
```bash
# Check what's using space
du -sh data/* | sort -h

# Clean up old logs
docker system prune -a

# Process batch, then move processed files to archive
```

### Processing Too Slow
```bash
# Use smaller/faster models
# Edit .env:
TEXT_MODEL=qwen2.5:1.5b  # Faster, lower quality

# Or increase confidence threshold to reduce processing
CONFIDENCE_THRESHOLD=0.7  # Process less, higher quality
```

### System Crashes
```bash
# Resume processing - state is preserved!
docker-compose restart backend

# Check what was being processed
curl http://localhost:4456/process/status

# View failed files
grep "failed" processed_state.json
```

## Best Practice Workflow

```bash
# 1. Extract one sample ZIP
./extract_documents.sh  # Option 1

# 2. Start system
./start.sh

# 3. Start processing via web UI
# Open http://localhost:4455 → Processing tab → Start

# 4. Monitor for 30 minutes
# - Check processing speed
# - Verify extraction quality
# - Review graph building

# 5. If all looks good, extract more
./extract_documents.sh  # Option 2 or 3

# 6. System automatically processes new files
# No need to restart - just add files and it finds them

# 7. Repeat steps 5-6 until complete
```

## Advanced: Parallel Processing (Future)

Currently sequential for safety. If you want speed:

**Option 1**: Run multiple instances
- Separate directories
- Different ports
- Merge graphs later (manual)

**Option 2**: Modify code for parallel processing
- Risk: more complex error handling
- Benefit: ~3-4x faster with good hardware

For now, **sequential is safer and prevents data corruption**.

## Summary

✅ **DO:**
- Start with a sample
- Monitor the first batch
- Extract incrementally
- Use resume capability
- Check disk space

❌ **DON'T:**
- Extract everything without testing
- Run out of disk space
- Process without monitoring
- Panic if it takes days (it will)

The resume capability means you can **extract and process in chunks** safely. No need to commit to extracting everything upfront!

