// Graph visualization using vis.js
let network = null;
let graphData = { nodes: [], edges: [] };

function initializeGraphView() {
    // Setup controls
    const confidenceSlider = document.getElementById('confidenceSlider');
    const confidenceValue = document.getElementById('confidenceValue');
    const refreshButton = document.getElementById('refreshGraph');
    const entityTypeFilter = document.getElementById('entityTypeFilter');
    const closeDetailsBtn = document.getElementById('closeDetails');
    
    confidenceSlider.addEventListener('input', (e) => {
        const value = parseFloat(e.target.value) / 100;
        confidenceValue.textContent = value.toFixed(2);
    });
    
    confidenceSlider.addEventListener('change', () => {
        refreshGraph();
    });
    
    entityTypeFilter.addEventListener('change', () => {
        refreshGraph();
    });
    
    refreshButton.addEventListener('click', () => {
        refreshGraph();
    });
    
    closeDetailsBtn.addEventListener('click', () => {
        document.getElementById('nodeDetails').classList.add('hidden');
    });
    
    // Load initial graph
    refreshGraph();
}

async function refreshGraph() {
    const confidence = parseFloat(document.getElementById('confidenceSlider').value) / 100;
    const entityType = document.getElementById('entityTypeFilter').value;
    
    try {
        window.app.showLoading('graphContainer');
        
        const url = `${window.app.API_BASE_URL}/graph?confidence=${confidence}`;
        const response = await fetch(url);
        const data = await response.json();
        
        graphData = processGraphData(data, entityType);
        renderGraph(graphData);
    } catch (error) {
        console.error('Error loading graph:', error);
        window.app.showError('graphContainer', error.message);
    }
}

function processGraphData(data, entityTypeFilter) {
    let nodes = data.nodes || [];
    let edges = data.edges || [];
    
    // Filter by entity type if specified
    if (entityTypeFilter) {
        nodes = nodes.filter(node => node.type === entityTypeFilter);
        const nodeIds = new Set(nodes.map(n => n.id));
        edges = edges.filter(edge => 
            nodeIds.has(edge.source_id) && nodeIds.has(edge.target_id)
        );
    }
    
    // Transform nodes for vis.js
    const visNodes = nodes.map(node => ({
        id: node.id,
        label: node.name,
        title: `${node.type}\nConfidence: ${node.confidence.toFixed(2)}\nConnections: ${node.degree}`,
        group: node.type,
        value: node.degree,
        confidence: node.confidence
    }));
    
    // Transform edges for vis.js
    const visEdges = edges.map(edge => ({
        from: edge.source_id,
        to: edge.target_id,
        label: edge.type,
        title: `${edge.type}\nConfidence: ${edge.confidence ? edge.confidence.toFixed(2) : 'N/A'}`,
        arrows: 'to'
    }));
    
    return { nodes: visNodes, edges: visEdges };
}

function renderGraph(data) {
    const container = document.getElementById('graphContainer');
    container.innerHTML = '';
    
    // Check if dark mode is enabled
    const isDarkMode = document.body.classList.contains('dark-mode');
    
    const options = {
        nodes: {
            shape: 'dot',
            size: 16,
            font: {
                size: 14,
                color: isDarkMode ? '#00ff00' : '#000000',
                face: 'MS Sans Serif, Arial'
            },
            borderWidth: 2,
            shadow: true
        },
        edges: {
            width: 2,
            color: { 
                color: isDarkMode ? '#333' : '#000000', 
                highlight: isDarkMode ? '#00ff00' : '#000080'
            },
            smooth: {
                type: 'continuous'
            },
            font: {
                size: 12,
                color: '#000000',
                background: isDarkMode ? '#2b2b2b' : '#ffffff',
                strokeWidth: 3,
                strokeColor: isDarkMode ? '#2b2b2b' : '#ffffff',
                face: 'MS Sans Serif, Arial'
            }
        },
        groups: {
            Person: { 
                color: { 
                    background: isDarkMode ? '#0066cc' : '#1DA1F2', 
                    border: isDarkMode ? '#003d7a' : '#0d8bd9' 
                } 
            },
            Organization: { 
                color: { 
                    background: isDarkMode ? '#00aa00' : '#17bf63', 
                    border: isDarkMode ? '#006600' : '#14a854' 
                } 
            },
            Event: { 
                color: { 
                    background: isDarkMode ? '#cc8800' : '#ffad1f', 
                    border: isDarkMode ? '#996600' : '#e69a1a' 
                } 
            },
            Location: { 
                color: { 
                    background: isDarkMode ? '#cc0044' : '#e0245e', 
                    border: isDarkMode ? '#880033' : '#c41e50' 
                } 
            }
        },
        physics: {
            enabled: true,
            barnesHut: {
                gravitationalConstant: -8000,
                centralGravity: 0.3,
                springLength: 150,
                springConstant: 0.04,
                damping: 0.09
            },
            stabilization: {
                iterations: 200
            }
        },
        interaction: {
            hover: true,
            tooltipDelay: 100,
            zoomView: true,
            dragView: true
        }
    };
    
    const networkData = {
        nodes: new vis.DataSet(data.nodes),
        edges: new vis.DataSet(data.edges)
    };
    
    network = new vis.Network(container, networkData, options);
    
    // Event handlers
    network.on('click', (params) => {
        if (params.nodes.length > 0) {
            const nodeId = params.nodes[0];
            showNodeDetails(nodeId);
        }
    });
    
    network.on('doubleClick', (params) => {
        if (params.nodes.length > 0) {
            network.focus(params.nodes[0], {
                scale: 1.5,
                animation: true
            });
        }
    });
}

async function showNodeDetails(nodeId) {
    const node = graphData.nodes.find(n => n.id === nodeId);
    if (!node) return;
    
    const detailsPanel = document.getElementById('nodeDetails');
    const detailsContent = document.getElementById('nodeDetailsContent');
    
    detailsPanel.classList.remove('hidden');
    detailsContent.innerHTML = '<div class="spinner"></div>';
    
    try {
        // Get full entity details
        const response = await fetch(
            `${window.app.API_BASE_URL}/entities/${encodeURIComponent(node.label)}`
        );
        const entity = await response.json();
        
        let html = `
            <div class="entity-detail">
                <h4>${entity.name}</h4>
                <p><strong>Type:</strong> ${entity.entity_type}</p>
                <p><strong>Confidence:</strong> ${entity.confidence.toFixed(2)}</p>
        `;
        
        if (entity.properties && Object.keys(entity.properties).length > 0) {
            html += '<p><strong>Properties:</strong></p><ul>';
            for (const [key, value] of Object.entries(entity.properties)) {
                html += `<li><strong>${key}:</strong> ${value}</li>`;
            }
            html += '</ul>';
        }
        
        if (entity.source_documents && entity.source_documents.length > 0) {
            html += `<p><strong>Source Documents (${entity.source_documents.length}):</strong></p><ul>`;
            entity.source_documents.slice(0, 5).forEach(docPath => {
                const fileName = docPath.split('/').pop();
                html += `<li><a href="#" class="view-doc-link" data-path="${docPath}" style="color: #74c0fc; text-decoration: underline;">${fileName}</a></li>`;
            });
            if (entity.source_documents.length > 5) {
                html += `<li style="color: #aaa; font-style: italic;">... and ${entity.source_documents.length - 5} more</li>`;
            }
            html += '</ul>';
        }
        
        html += '</div>';
        
        // Get relationships
        const relResponse = await fetch(
            `${window.app.API_BASE_URL}/relationships?entity=${encodeURIComponent(node.label)}`
        );
        const relData = await relResponse.json();
        
        if (relData.relationships && relData.relationships.length > 0) {
            html += '<h4>Relationships</h4>';
            relData.relationships.slice(0, 10).forEach((rel, idx) => {
                html += `<div class="relationship-item" style="margin-bottom: 15px; padding: 10px; background: #2a2d3a; border-radius: 4px;">`;
                html += `<div><strong>${rel.source}</strong> → <span style="color: #51cf66;">${rel.type}</span> → <strong>${rel.target}</strong></div>`;
                if (rel.confidence) {
                    html += `<div style="font-size: 0.9em; color: #aaa;">Confidence: ${(rel.confidence * 100).toFixed(0)}%</div>`;
                }
                if (rel.evidence) {
                    html += `<div style="font-size: 0.9em; font-style: italic; color: #adb5bd; margin-top: 5px;">"${rel.evidence}"</div>`;
                }
                if (rel.source_document) {
                    const fileName = rel.source_document.split('/').pop();
                    const evidenceText = rel.evidence || '';
                    html += `<div style="font-size: 0.9em; margin-top: 5px;">`;
                    html += `<span style="color: #aaa;">Source:</span> <a href="#" class="view-doc-link" data-path="${rel.source_document}" data-evidence="${encodeURIComponent(evidenceText)}" style="color: #74c0fc; text-decoration: underline;">${fileName}</a>`;
                    html += `</div>`;
                }
                html += `</div>`;
            });
        }
        
        detailsContent.innerHTML = html;
        
        // Add event listeners for "View Document" links
        const viewDocLinks = detailsContent.querySelectorAll('.view-doc-link');
        viewDocLinks.forEach(link => {
            link.addEventListener('click', async (e) => {
                e.preventDefault();
                const docPath = link.getAttribute('data-path');
                const evidenceText = decodeURIComponent(link.getAttribute('data-evidence') || '');
                await showDocumentViewer(docPath, evidenceText);
            });
        });
    } catch (error) {
        console.error('Error loading entity details:', error);
        detailsContent.innerHTML = `<p>Error loading details: ${error.message}</p>`;
    }
}

async function showDocumentViewer(docPath, searchQuery = '') {
    try {
        // Create modal if it doesn't exist
        let modal = document.getElementById('documentViewerModal');
        if (!modal) {
            modal = document.createElement('div');
            modal.id = 'documentViewerModal';
            modal.style.cssText = `
                display: none;
                position: fixed;
                top: 0;
                left: 0;
                width: 100%;
                height: 100%;
                background: rgba(0,0,0,0.8);
                z-index: 10000;
                overflow: auto;
            `;
            modal.innerHTML = `
                <div style="max-width: 1200px; margin: 50px auto; background: #1e1e2e; border-radius: 8px; box-shadow: 0 4px 20px rgba(0,0,0,0.5);">
                    <div style="padding: 20px; border-bottom: 1px solid #444;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <h3 id="docViewerTitle" style="margin: 0; color: #fff;">Document Viewer</h3>
                            <button id="closeDocViewer" style="background: #dc3545; color: white; border: none; padding: 8px 16px; border-radius: 4px; cursor: pointer;">Close</button>
                        </div>
                        <div id="searchInfo" style="margin-top: 10px; font-size: 0.9em; color: #aaa;"></div>
                    </div>
                    <div id="docViewerContent" style="padding: 0; max-height: 70vh; overflow-y: auto; color: #ddd; font-family: 'Courier New', monospace; font-size: 13px; line-height: 1.5;">
                        Loading...
                    </div>
                </div>
            `;
            document.body.appendChild(modal);
            
            // Close button handler
            document.getElementById('closeDocViewer').addEventListener('click', () => {
                modal.style.display = 'none';
            });
            
            // Click outside to close
            modal.addEventListener('click', (e) => {
                if (e.target === modal) {
                    modal.style.display = 'none';
                }
            });
        }
        
        // Show modal
        modal.style.display = 'block';
        
        // Fetch document content - remove leading slash to avoid double-slash in URL
        const cleanPath = docPath.startsWith('/') ? docPath.substring(1) : docPath;
        const response = await fetch(`${window.app.API_BASE_URL}/documents/view/${cleanPath}`);
        const data = await response.json();
        
        if (response.ok) {
            document.getElementById('docViewerTitle').textContent = data.file_name || 'Document Viewer';
            
            const contentDiv = document.getElementById('docViewerContent');
            const fullContent = data.content || '';
            const lines = data.lines || fullContent.split('\n');
            
            // Find all occurrences of the search query (case-insensitive)
            let matchPositions = [];
            let firstMatchLine = -1;
            let matchLines = new Set();
            
            if (searchQuery && searchQuery.trim().length >= 10) {
                // Strip quotes from search query - LLM might include them but document won't have them
                let searchText = searchQuery.trim();
                // Remove leading/trailing quotes
                searchText = searchText.replace(/^["']|["']$/g, '');
                
                const searchLower = searchText.toLowerCase().trim();
                const searchClean = searchLower.replace(/['"◆]/g, '').replace(/\s+/g, ' ').trim();
                
                // Build cleaned version of full content to check if match exists at all
                const contentClean = fullContent.toLowerCase().replace(/['"◆]/g, '').replace(/\s+/g, ' ');
                
                // Check if the search text exists anywhere in the document
                if (contentClean.includes(searchClean)) {
                    matchPositions.push(1); // Just mark that we found at least one match
                    
                    // Now find which specific lines contain (part of) the match
                    // We need to search for substrings of the search query in each line
                    for (let i = 0; i < lines.length; i++) {
                        const lineClean = lines[i].toLowerCase().replace(/['"◆]/g, '').replace(/\s+/g, ' ').trim();
                        
                        // Check if this line contains any substantial part of the search
                        // For long quotes, check if line contains at least a meaningful chunk
                        const words = searchClean.split(' ');
                        
                        // Check for full match first
                        if (lineClean.includes(searchClean)) {
                            matchLines.add(i);
                        } else if (words.length > 3) {
                            // For multi-word searches, check if line has consecutive words from the search
                            // This handles multi-line quotes
                            for (let j = 0; j < words.length - 2; j++) {
                                const chunk = words.slice(j, Math.min(j + 5, words.length)).join(' ');
                                if (chunk.length > 15 && lineClean.includes(chunk)) {
                                    matchLines.add(i);
                                    break;
                                }
                            }
                        }
                    }
                    
                    // Set first match line for scrolling
                    if (matchLines.size > 0) {
                        firstMatchLine = Math.min(...matchLines);
                    }
                }
                
                // Update search info
                const searchInfo = document.getElementById('searchInfo');
                if (matchPositions.length > 0) {
                    searchInfo.textContent = `Found ${matchPositions.length} match${matchPositions.length > 1 ? 'es' : ''} for evidence quote`;
                    searchInfo.style.color = '#51cf66';
                } else {
                    searchInfo.textContent = 'Evidence quote not found in document (may be paraphrased)';
                    searchInfo.style.color = '#ffd43b';
                }
            } else {
                document.getElementById('searchInfo').textContent = '';
            }
            
            // Build HTML with highlighting
            let html = '<div style="display: flex;">';
            
            // Line numbers column
            html += '<div style="background: #15151f; padding: 20px 10px; text-align: right; color: #666; user-select: none; border-right: 1px solid #333;">';
            for (let i = 1; i <= lines.length; i++) {
                html += `<div style="line-height: 1.5;">${i}</div>`;
            }
            html += '</div>';
            
            // Content column with search highlighting
            html += '<div style="flex: 1; padding: 20px; overflow-x: auto;">';
            
            if (searchQuery && searchQuery.trim().length >= 10 && matchPositions.length > 0) {
                // Highlight matches in the content using the matchLines we found
                // Strip quotes from search for highlighting (same as we did for searching)
                let searchText = searchQuery.trim().replace(/^["']|["']$/g, '');
                const searchLower = searchText.toLowerCase().trim();
                const searchClean = searchLower.replace(/['"◆]/g, '');
                
                lines.forEach((line, idx) => {
                    const lineNum = idx + 1;
                    const lineLower = line.toLowerCase();
                    const lineClean = lineLower.replace(/['"◆]/g, '');
                    
                    // Check if this line was identified as containing a match
                    if (matchLines.has(idx)) {
                        // Find where in this line the match might be (or part of it)
                        const matchIndex = lineClean.indexOf(searchClean);
                        
                        if (matchIndex !== -1) {
                            // Full match found in this line - highlight it
                            // Map back to original line position (accounting for removed quotes)
                            let actualIndex = 0;
                            let cleanCharCount = 0;
                            for (let i = 0; i < line.length && cleanCharCount < matchIndex; i++) {
                                if (!['"', "'", '◆'].includes(line[i])) {
                                    cleanCharCount++;
                                }
                                actualIndex = i + 1;
                            }
                            
                            // Find match length in original (might include quotes we're ignoring)
                            let matchEnd = actualIndex;
                            let matchedCleanChars = 0;
                            for (let i = actualIndex; i < line.length && matchedCleanChars < searchClean.length; i++) {
                                if (!['"', "'", '◆'].includes(line[i])) {
                                    matchedCleanChars++;
                                }
                                matchEnd = i + 1;
                            }
                            
                            const before = line.substring(0, actualIndex);
                            const match = line.substring(actualIndex, matchEnd);
                            const after = line.substring(matchEnd);
                            
                            const escapeBefore = before.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/ /g, '&nbsp;');
                            const escapeMatch = match.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/ /g, '&nbsp;');
                            const escapeAfter = after.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/ /g, '&nbsp;');
                            
                            html += `<div id="line-${lineNum}" style="line-height: 1.5; background: #3d3d00; padding: 2px 4px; margin: -2px -4px; border-left: 3px solid #ffd43b;">${escapeBefore}<mark style="background: #ffd43b; color: #000; padding: 1px 2px; font-weight: bold;">${escapeMatch}</mark>${escapeAfter}</div>`;
                        } else {
                            // Partial match (multi-line quote) - just highlight the whole line
                            const escapedLine = line.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/ /g, '&nbsp;');
                            html += `<div id="line-${lineNum}" style="line-height: 1.5; background: #3d3d00; padding: 2px 4px; margin: -2px -4px; border-left: 3px solid #ffd43b;">${escapedLine}</div>`;
                        }
                    } else {
                        const escapedLine = line.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/ /g, '&nbsp;');
                        html += `<div id="line-${lineNum}" style="line-height: 1.5;">${escapedLine || '&nbsp;'}</div>`;
                    }
                });
            } else {
                // No search - just render normally
                lines.forEach((line, idx) => {
                    const lineNum = idx + 1;
                    const escapedLine = line.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/ /g, '&nbsp;');
                    html += `<div id="line-${lineNum}" style="line-height: 1.5;">${escapedLine || '&nbsp;'}</div>`;
                });
            }
            
            html += '</div></div>';
            contentDiv.innerHTML = html;
            
            // Auto-scroll to first match
            if (firstMatchLine >= 0) {
                setTimeout(() => {
                    const targetLine = document.getElementById(`line-${firstMatchLine + 1}`);
                    if (targetLine) {
                        targetLine.scrollIntoView({ behavior: 'smooth', block: 'center' });
                    }
                }, 100);
            }
        } else {
            document.getElementById('docViewerContent').textContent = `Error: ${data.error}`;
        }
    } catch (error) {
        console.error('Error viewing document:', error);
        alert(`Error viewing document: ${error.message}`);
    }
}

// Export for other modules
window.refreshGraph = refreshGraph;

