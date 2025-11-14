#!/bin/bash

# Document Extraction Helper for Knowledge Graph System
# Helps manage large document dumps by extracting in batches

set -e

ZIP_DIR="data-zips"
DEST_DIR="data/documents"
LOG_FILE="extraction.log"

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo "📦 Knowledge Graph Document Extraction Helper"
echo "=============================================="
echo ""

# Check if data-zips exists
if [ ! -d "$ZIP_DIR" ]; then
    echo -e "${RED}Error: $ZIP_DIR directory not found${NC}"
    echo "Please create it and place your ZIP files there"
    exit 1
fi

# Count ZIP files
ZIP_COUNT=$(find "$ZIP_DIR" -name "*.zip" | wc -l)
echo "Found $ZIP_COUNT ZIP files in $ZIP_DIR"

# Estimate total size
TOTAL_SIZE=$(du -sh "$ZIP_DIR" | cut -f1)
echo "Total compressed size: $TOTAL_SIZE"

# Check available disk space
AVAILABLE=$(df -h . | tail -1 | awk '{print $4}')
echo "Available disk space: $AVAILABLE"
echo ""

# Menu
echo "What would you like to do?"
echo ""
echo "1) Extract ONE sample ZIP (test the system first) - RECOMMENDED"
echo "2) Extract FIRST 5 ZIPs (small batch)"
echo "3) Extract by pattern (e.g., TEXT-only or IMAGES-only)"
echo "4) Extract ALL ZIPs (this might take a while)"
echo "5) Show ZIP file details"
echo "6) Cancel"
echo ""

read -p "Enter your choice (1-6): " choice

case $choice in
    1)
        echo ""
        echo -e "${GREEN}Extracting ONE sample ZIP...${NC}"
        echo ""
        
        # Get first ZIP
        FIRST_ZIP=$(find "$ZIP_DIR" -name "*.zip" | head -1)
        
        if [ -z "$FIRST_ZIP" ]; then
            echo -e "${RED}No ZIP files found!${NC}"
            exit 1
        fi
        
        echo "Extracting: $(basename $FIRST_ZIP)"
        unzip -q "$FIRST_ZIP" -d "$DEST_DIR"
        
        # Count files
        FILE_COUNT=$(find "$DEST_DIR" -type f | wc -l)
        echo ""
        echo -e "${GREEN}✓ Extracted $FILE_COUNT files${NC}"
        echo ""
        echo "Next steps:"
        echo "1. Start the system: ./start.sh"
        echo "2. Open http://localhost:4455"
        echo "3. Process these files to test the system"
        echo "4. Run this script again to extract more"
        ;;
        
    2)
        echo ""
        echo -e "${GREEN}Extracting FIRST 5 ZIPs...${NC}"
        echo ""
        
        COUNT=0
        for ZIP in $(find "$ZIP_DIR" -name "*.zip" | head -5); do
            echo "[$((COUNT+1))/5] Extracting: $(basename $ZIP)"
            unzip -q "$ZIP" -d "$DEST_DIR" 2>&1 | tee -a "$LOG_FILE"
            ((COUNT++))
        done
        
        FILE_COUNT=$(find "$DEST_DIR" -type f | wc -l)
        echo ""
        echo -e "${GREEN}✓ Extracted $FILE_COUNT total files${NC}"
        ;;
        
    3)
        echo ""
        echo "Available patterns in your files:"
        find "$ZIP_DIR" -name "*.zip" -exec basename {} \; | cut -d'-' -f1-2 | sort -u
        echo ""
        read -p "Enter pattern to extract (e.g., TEXT, IMAGES): " PATTERN
        
        echo ""
        echo -e "${GREEN}Extracting ZIPs matching '$PATTERN'...${NC}"
        echo ""
        
        COUNT=0
        for ZIP in $(find "$ZIP_DIR" -name "*${PATTERN}*.zip"); do
            echo "Extracting: $(basename $ZIP)"
            unzip -q "$ZIP" -d "$DEST_DIR" 2>&1 | tee -a "$LOG_FILE"
            ((COUNT++))
        done
        
        echo ""
        echo -e "${GREEN}✓ Extracted $COUNT ZIPs${NC}"
        FILE_COUNT=$(find "$DEST_DIR" -type f | wc -l)
        echo -e "${GREEN}✓ Total files: $FILE_COUNT${NC}"
        ;;
        
    4)
        echo ""
        echo -e "${YELLOW}⚠️  WARNING: This will extract ALL ZIPs${NC}"
        echo ""
        read -p "Are you sure? This might take a long time (y/N): " confirm
        
        if [[ $confirm =~ ^[Yy]$ ]]; then
            echo ""
            echo -e "${GREEN}Extracting ALL ZIPs...${NC}"
            echo "This might take a while. Progress logged to $LOG_FILE"
            echo ""
            
            COUNT=0
            TOTAL=$ZIP_COUNT
            for ZIP in $(find "$ZIP_DIR" -name "*.zip"); do
                ((COUNT++))
                echo "[$COUNT/$TOTAL] Extracting: $(basename $ZIP)"
                unzip -q "$ZIP" -d "$DEST_DIR" 2>&1 | tee -a "$LOG_FILE"
            done
            
            FILE_COUNT=$(find "$DEST_DIR" -type f | wc -l)
            echo ""
            echo -e "${GREEN}✓ Done! Extracted $FILE_COUNT total files${NC}"
        else
            echo "Cancelled."
        fi
        ;;
        
    5)
        echo ""
        echo "ZIP File Details:"
        echo "================="
        echo ""
        
        for ZIP in $(find "$ZIP_DIR" -name "*.zip" | sort); do
            BASENAME=$(basename "$ZIP")
            SIZE=$(du -h "$ZIP" | cut -f1)
            
            # Try to get file count without extracting
            FILECOUNT=$(unzip -l "$ZIP" 2>/dev/null | tail -1 | awk '{print $2}')
            
            printf "%-50s %10s %8s files\n" "$BASENAME" "$SIZE" "$FILECOUNT"
        done
        echo ""
        ;;
        
    6)
        echo "Cancelled."
        exit 0
        ;;
        
    *)
        echo -e "${RED}Invalid choice${NC}"
        exit 1
        ;;
esac

echo ""
echo "=============================================="
echo ""
echo "💡 Tips:"
echo "- The system has resume capability - you can add more files anytime"
echo "- Processing is sequential - it won't overwhelm your system"
echo "- Check disk usage: du -sh $DEST_DIR"
echo "- View processing status in the web UI"
echo ""

