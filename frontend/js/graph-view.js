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
    
    const options = {
        nodes: {
            shape: 'dot',
            size: 16,
            font: {
                size: 14,
                color: '#e1e8ed'
            },
            borderWidth: 2,
            shadow: true
        },
        edges: {
            width: 2,
            color: { color: '#38444d', highlight: '#667eea' },
            smooth: {
                type: 'continuous'
            },
            font: {
                size: 11,
                color: '#8899a6',
                background: '#15202b'
            }
        },
        groups: {
            Person: { color: { background: '#1DA1F2', border: '#0d8bd9' } },
            Organization: { color: { background: '#17bf63', border: '#14a854' } },
            Event: { color: { background: '#ffad1f', border: '#e69a1a' } },
            Location: { color: { background: '#e0245e', border: '#c41e50' } }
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
            html += `<p><strong>Source Documents:</strong> ${entity.source_documents.length}</p>`;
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
                    html += `<div style="font-size: 0.9em; margin-top: 5px;">`;
                    html += `<span style="color: #aaa;">Source:</span> <a href="#" class="view-doc-link" data-path="${rel.source_document}" style="color: #74c0fc; text-decoration: underline;">${fileName}</a>`;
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
                await showDocumentViewer(docPath);
            });
        });
    } catch (error) {
        console.error('Error loading entity details:', error);
        detailsContent.innerHTML = `<p>Error loading details: ${error.message}</p>`;
    }
}

async function showDocumentViewer(docPath) {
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
                <div style="max-width: 900px; margin: 50px auto; background: #1e1e2e; border-radius: 8px; box-shadow: 0 4px 20px rgba(0,0,0,0.5);">
                    <div style="padding: 20px; border-bottom: 1px solid #444;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <h3 id="docViewerTitle" style="margin: 0; color: #fff;">Document Viewer</h3>
                            <button id="closeDocViewer" style="background: #dc3545; color: white; border: none; padding: 8px 16px; border-radius: 4px; cursor: pointer;">Close</button>
                        </div>
                    </div>
                    <div id="docViewerContent" style="padding: 20px; max-height: 70vh; overflow-y: auto; color: #ddd; font-family: monospace; white-space: pre-wrap; line-height: 1.6;">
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
        
        // Fetch document content
        const response = await fetch(`${window.app.API_BASE_URL}/documents/view/${docPath}`);
        const data = await response.json();
        
        if (response.ok) {
            document.getElementById('docViewerTitle').textContent = data.file_name || 'Document Viewer';
            document.getElementById('docViewerContent').textContent = data.content || 'No content available';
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

