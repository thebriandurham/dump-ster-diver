// Search functionality
function initializeSearchView() {
    const searchInput = document.getElementById('searchInput');
    const searchButton = document.getElementById('searchButton');
    const typeFilters = document.querySelectorAll('.type-filter');
    
    // Search on button click
    searchButton.addEventListener('click', () => {
        performSearch();
    });
    
    // Search on Enter key
    searchInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') {
            performSearch();
        }
    });
    
    // Debounced search on input
    const debouncedSearch = window.app.debounce(performSearch, 500);
    searchInput.addEventListener('input', debouncedSearch);
}

async function performSearch() {
    const query = document.getElementById('searchInput').value.trim();
    
    if (!query) {
        document.getElementById('entityResults').innerHTML = '<p>Enter a search query...</p>';
        document.getElementById('documentResults').innerHTML = '<p>Enter a search query...</p>';
        return;
    }
    
    // Get selected types
    const selectedTypes = Array.from(document.querySelectorAll('.type-filter:checked'))
        .map(cb => cb.value);
    
    try {
        window.app.showLoading('entityResults');
        window.app.showLoading('documentResults');
        
        let url = `${window.app.API_BASE_URL}/search?q=${encodeURIComponent(query)}`;
        if (selectedTypes.length > 0 && selectedTypes.length < 4) {
            url += `&types=${selectedTypes.join(',')}`;
        }
        
        const response = await fetch(url);
        const data = await response.json();
        
        renderEntityResults(data.entities || []);
        renderDocumentResults(data.documents || []);
    } catch (error) {
        console.error('Error performing search:', error);
        window.app.showError('entityResults', error.message);
        window.app.showError('documentResults', error.message);
    }
}

function renderEntityResults(entities) {
    const container = document.getElementById('entityResults');
    
    if (entities.length === 0) {
        container.innerHTML = '<p>No entities found.</p>';
        return;
    }
    
    let html = '';
    entities.forEach(entity => {
        const confidence = entity.confidence ? (entity.confidence * 100).toFixed(0) + '%' : 'N/A';
        
        html += `
            <div class="result-item" data-name="${entity.name}" data-type="${entity.entity_type}">
                <div class="result-item-title">${entity.name}</div>
                <div class="result-item-meta">
                    Type: ${entity.entity_type} | Confidence: ${confidence}
                </div>
            </div>
        `;
    });
    
    container.innerHTML = html;
    
    // Add click handlers
    container.querySelectorAll('.result-item').forEach(item => {
        item.addEventListener('click', () => {
            showEntityDetails(item.dataset.name, item.dataset.type);
        });
    });
}

function renderDocumentResults(documents) {
    const container = document.getElementById('documentResults');
    
    if (documents.length === 0) {
        container.innerHTML = '<p>No documents found.</p>';
        return;
    }
    
    let html = '';
    documents.forEach(doc => {
        const fileSize = window.app.formatFileSize(doc.file_size || 0);
        const date = doc.processing_timestamp ? 
            new Date(doc.processing_timestamp).toLocaleDateString() : 'Unknown';
        
        html += `
            <div class="result-item" data-path="${doc.file_path}">
                <div class="result-item-title">${doc.file_name}</div>
                <div class="result-item-meta">
                    Type: ${doc.file_type} | Size: ${fileSize} | Processed: ${date}
                </div>
            </div>
        `;
    });
    
    container.innerHTML = html;
    
    // Add click handlers
    container.querySelectorAll('.result-item').forEach(item => {
        item.addEventListener('click', () => {
            showDocumentDetails(item.dataset.path);
        });
    });
}

async function showEntityDetails(name, type) {
    try {
        const response = await fetch(
            `${window.app.API_BASE_URL}/entities/${encodeURIComponent(name)}?type=${type}`
        );
        const entity = await response.json();
        
        // Display in a modal or details panel
        console.log('Entity details:', entity);
        alert(`Entity: ${entity.name}\nType: ${entity.entity_type}\nConfidence: ${entity.confidence}`);
    } catch (error) {
        console.error('Error loading entity details:', error);
        alert('Error loading entity details');
    }
}

async function showDocumentDetails(path) {
    try {
        const response = await fetch(
            `${window.app.API_BASE_URL}/documents/${encodeURIComponent(path)}`
        );
        const doc = await response.json();
        
        // Display in a modal or details panel
        console.log('Document details:', doc);
        
        let details = `Document: ${doc.file_name}\n`;
        details += `Type: ${doc.file_type}\n`;
        details += `Size: ${window.app.formatFileSize(doc.file_size)}\n`;
        details += `Status: ${doc.status}\n`;
        if (doc.entity_count) {
            details += `Entities: ${doc.entity_count}\n`;
        }
        
        alert(details);
    } catch (error) {
        console.error('Error loading document details:', error);
        alert('Error loading document details');
    }
}

