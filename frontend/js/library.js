// Library view for browsing documents with summaries and tags

let currentTagFilter = null;
let currentDocumentTypeFilter = null;
let allDocuments = [];

// Initialize library view
function initializeLibraryView() {
    console.log('Initializing library view');
    
    // Setup refresh button
    document.getElementById('refreshLibrary').addEventListener('click', loadLibrary);
    
    // Load library on first view
    loadLibrary();
}

// Load library (documents, tags, and document types)
async function loadLibrary() {
    await Promise.all([
        loadDocumentTypes(),
        loadTags(),
        loadDocuments()
    ]);
}

// Load all document types
async function loadDocumentTypes() {
    const typeListContainer = document.getElementById('documentTypeFilterList');
    
    try {
        typeListContainer.innerHTML = '<div class="spinner"></div>';
        
        const response = await fetch(`${window.app.API_BASE_URL}/simple/document-types`);
        const data = await response.json();
        
        if (data.error) {
            typeListContainer.innerHTML = `<div class="error-message">${data.error}</div>`;
            return;
        }
        
        const types = data.document_types || [];
        
        if (types.length === 0) {
            typeListContainer.innerHTML = '<div class="empty-state">No documents yet.</div>';
            return;
        }
        
        // Create type list
        typeListContainer.innerHTML = '';
        
        // Add "All Types" option
        const allType = createDocumentTypeButton('All Types', null, true);
        typeListContainer.appendChild(allType);
        
        // Add each type with friendly names
        types.forEach(type => {
            const friendlyName = getDocumentTypeName(type.type);
            const typeButton = createDocumentTypeButton(friendlyName, type.count, false, type.type);
            typeListContainer.appendChild(typeButton);
        });
        
    } catch (error) {
        console.error('Error loading document types:', error);
        typeListContainer.innerHTML = `<div class="error-message">Error loading types: ${error.message}</div>`;
    }
}

// Get friendly name for document type
function getDocumentTypeName(type) {
    const typeNames = {
        'email': '📧 Email',
        'imessage': '💬 iMessage',
        'article': '📰 Article',
        'memo': '📋 Memo',
        'legal-document': '⚖️ Legal Document',
        'chat': '💭 Chat',
        'notes': '📝 Notes',
        'report': '📊 Report',
        'letter': '✉️ Letter',
        'generic-document': '📄 Document'
    };
    return typeNames[type] || type;
}

// Create a document type filter button
function createDocumentTypeButton(name, count, isAll, typeValue) {
    const button = document.createElement('button');
    button.className = 'document-type-filter-button';
    
    if (isAll) {
        button.classList.add('active');
        button.innerHTML = `<span class="type-name">${name}</span>`;
    } else {
        button.innerHTML = `
            <span class="type-name">${name}</span>
            <span class="type-count">${count}</span>
        `;
    }
    
    button.addEventListener('click', () => {
        // Update active state
        document.querySelectorAll('.document-type-filter-button').forEach(btn => {
            btn.classList.remove('active');
        });
        button.classList.add('active');
        
        // Update filter and reload documents
        currentDocumentTypeFilter = isAll ? null : typeValue;
        loadDocuments();
    });
    
    return button;
}

// Load all tags
async function loadTags() {
    const tagListContainer = document.getElementById('tagFilterList');
    
    try {
        tagListContainer.innerHTML = '<div class="spinner"></div>';
        
        const response = await fetch(`${window.app.API_BASE_URL}/simple/tags`);
        const data = await response.json();
        
        if (data.error) {
            tagListContainer.innerHTML = `<div class="error-message">${data.error}</div>`;
            return;
        }
        
        const tags = data.tags || [];
        
        if (tags.length === 0) {
            tagListContainer.innerHTML = '<div class="empty-state">No tags yet.</div>';
            return;
        }
        
        // Create tag list
        tagListContainer.innerHTML = '';
        
        // Add "All Tags" option
        const allTag = createTagButton('All Tags', null, true);
        tagListContainer.appendChild(allTag);
        
        // Add each tag
        tags.forEach(tag => {
            const tagButton = createTagButton(tag.name, tag.count, false);
            tagListContainer.appendChild(tagButton);
        });
        
    } catch (error) {
        console.error('Error loading tags:', error);
        tagListContainer.innerHTML = `<div class="error-message">Error loading tags: ${error.message}</div>`;
    }
}

// Create a tag filter button
function createTagButton(name, count, isAll) {
    const button = document.createElement('button');
    button.className = 'tag-filter-button';
    
    if (isAll) {
        button.classList.add('active');
        button.innerHTML = `<span class="tag-name">${name}</span>`;
    } else {
        button.innerHTML = `
            <span class="tag-name">${name}</span>
            <span class="tag-count">${count}</span>
        `;
    }
    
    button.addEventListener('click', () => {
        // Update active state
        document.querySelectorAll('.tag-filter-button').forEach(btn => {
            btn.classList.remove('active');
        });
        button.classList.add('active');
        
        // Update filter and reload documents
        currentTagFilter = isAll ? null : name;
        loadDocuments();
    });
    
    return button;
}

// Load documents (with optional tag and document type filters)
async function loadDocuments() {
    const documentListContainer = document.getElementById('libraryDocumentList');
    const docCountSpan = document.getElementById('libraryDocCount');
    
    try {
        documentListContainer.innerHTML = '<div class="spinner"></div>';
        
        let url = `${window.app.API_BASE_URL}/simple/documents?limit=1000`;
        if (currentTagFilter) {
            url += `&tag=${encodeURIComponent(currentTagFilter)}`;
        }
        if (currentDocumentTypeFilter) {
            url += `&document_type=${encodeURIComponent(currentDocumentTypeFilter)}`;
        }
        
        const response = await fetch(url);
        const data = await response.json();
        
        if (data.error) {
            documentListContainer.innerHTML = `<div class="error-message">${data.error}</div>`;
            return;
        }
        
        allDocuments = data.documents || [];
        
        if (allDocuments.length === 0) {
            let emptyMessage = 'No documents found';
            const filters = [];
            if (currentDocumentTypeFilter) filters.push(`type "${getDocumentTypeName(currentDocumentTypeFilter)}"`);
            if (currentTagFilter) filters.push(`tag "${currentTagFilter}"`);
            if (filters.length > 0) {
                emptyMessage += ` with ${filters.join(' and ')}.`;
            } else {
                emptyMessage = 'No documents yet. Use the Simple Processing tab to process documents.';
            }
            documentListContainer.innerHTML = `<div class="empty-state">${emptyMessage}</div>`;
            docCountSpan.textContent = '0 documents';
            return;
        }
        
        // Update count
        const filterParts = [];
        if (currentDocumentTypeFilter) filterParts.push(getDocumentTypeName(currentDocumentTypeFilter));
        if (currentTagFilter) filterParts.push(`"${currentTagFilter}"`);
        const filterText = filterParts.length > 0 ? ` (${filterParts.join(' + ')})` : '';
        docCountSpan.textContent = `${allDocuments.length} document${allDocuments.length === 1 ? '' : 's'}${filterText}`;
        
        // Render documents
        documentListContainer.innerHTML = '';
        allDocuments.forEach(doc => {
            const docCard = createDocumentCard(doc);
            documentListContainer.appendChild(docCard);
        });
        
    } catch (error) {
        console.error('Error loading documents:', error);
        documentListContainer.innerHTML = `<div class="error-message">Error loading documents: ${error.message}</div>`;
    }
}

// Create a document card
function createDocumentCard(doc) {
    const card = document.createElement('div');
    card.className = 'document-card';
    
    // Format date
    const date = doc.processing_timestamp ? new Date(doc.processing_timestamp).toLocaleDateString() : 'Unknown date';
    
    // Format file size
    const fileSize = window.app.formatFileSize(doc.file_size || 0);
    
    card.innerHTML = `
        <div class="document-card-header">
            <h3 class="document-title">${escapeHtml(doc.file_name)}</h3>
            <span class="document-meta">${date} • ${fileSize}</span>
        </div>
        <div class="document-summary">${escapeHtml(doc.summary || 'No summary available')}</div>
        <div class="document-tags">
            ${(doc.tags || []).map(tag => `<span class="tag-badge">${escapeHtml(tag)}</span>`).join('')}
        </div>
    `;
    
    // Click to view details
    card.addEventListener('click', () => {
        showDocumentModal(doc);
    });
    
    return card;
}

// Show document details in modal
async function showDocumentModal(doc) {
    const modal = document.getElementById('documentModal');
    const modalTitle = document.getElementById('modalDocumentTitle');
    const modalBody = document.getElementById('modalDocumentBody');
    
    // Show modal
    modal.classList.remove('hidden');
    
    // Set title
    modalTitle.textContent = doc.file_name;
    
    // Show loading
    modalBody.innerHTML = '<div class="spinner"></div>';
    
    try {
        // Fetch full document details (including content if available)
        // Use encoding to handle paths with special characters
        const encodedPath = encodeURIComponent(doc.file_path);
        const url = `${window.app.API_BASE_URL}/simple/document/${encodedPath}`;
        
        console.log('Document fetch details:', {
            original_path: doc.file_path,
            encoded_path: encodedPath,
            full_url: url,
            api_base: window.app.API_BASE_URL
        });
        
        const response = await fetch(url);
        
        if (!response.ok) {
            console.error('Document fetch failed:', response.status, response.statusText);
            // If fetch fails, show what we have from the list view
            showDocumentFromListData(doc, modalBody);
            return;
        }
        
        const fullDoc = await response.json();
        
        if (fullDoc.error) {
            console.error('Document detail error:', fullDoc.error);
            // Show what we have from the list view
            showDocumentFromListData(doc, modalBody);
            return;
        }
        
        // Format metadata
        const metadata = fullDoc.metadata || {};
        const date = fullDoc.processing_timestamp ? new Date(fullDoc.processing_timestamp).toLocaleString() : 'Unknown';
        
        // Build modal content
        let content = `
            <div class="document-detail">
                <div class="detail-section">
                    <div style="margin-bottom: 10px;">
                        <button id="viewDocumentContent" class="btn btn-primary" style="width: 100%;">
                            📄 View Original Document
                        </button>
                    </div>
                    <h3>Summary</h3>
                    <p>${escapeHtml(fullDoc.summary || 'No summary available')}</p>
                </div>
                
                <div class="detail-section">
                    <h3>Tags</h3>
                    <div class="document-tags">
                        ${(fullDoc.tags || []).map(tag => `<span class="tag-badge">${escapeHtml(tag)}</span>`).join('')}
                    </div>
                </div>
                
                <div class="detail-section">
                    <h3>Document Information</h3>
                    <table class="info-table">
                        <tr><td><strong>File Name:</strong></td><td>${escapeHtml(fullDoc.file_name)}</td></tr>
                        <tr><td><strong>File Path:</strong></td><td>${escapeHtml(fullDoc.file_path)}</td></tr>
                        <tr><td><strong>File Size:</strong></td><td>${window.app.formatFileSize(fullDoc.file_size || 0)}</td></tr>
                        <tr><td><strong>Processed:</strong></td><td>${date}</td></tr>
        `;
        
        // Add email-specific metadata if available
        if (metadata.type === 'email') {
            content += `
                        <tr><td><strong>From:</strong></td><td>${escapeHtml(formatEmailAddress(metadata.from))}</td></tr>
                        <tr><td><strong>To:</strong></td><td>${escapeHtml(formatEmailAddressList(metadata.to))}</td></tr>
            `;
            if (metadata.subject) {
                content += `<tr><td><strong>Subject:</strong></td><td>${escapeHtml(metadata.subject)}</td></tr>`;
            }
            if (metadata.date) {
                content += `<tr><td><strong>Date:</strong></td><td>${escapeHtml(metadata.date)}</td></tr>`;
            }
        }
        
        content += `
                    </table>
                </div>
                
                <div class="detail-section" id="documentContentSection" style="display: none;">
                    <h3>Original Document Content</h3>
                    <div id="documentContentDisplay" class="document-content-display">
                        <div class="spinner"></div>
                    </div>
                </div>
            </div>
        `;
        
        modalBody.innerHTML = content;
        
        // Add event listener for view content button
        document.getElementById('viewDocumentContent').addEventListener('click', () => {
            viewDocumentContent(fullDoc.file_path);
        });
        
    } catch (error) {
        console.error('Error loading document details:', error);
        // Show what we have from the list view
        showDocumentFromListData(doc, modalBody);
    }
}

// View the original document content
async function viewDocumentContent(filePath) {
    const contentSection = document.getElementById('documentContentSection');
    const contentDisplay = document.getElementById('documentContentDisplay');
    const viewButton = document.getElementById('viewDocumentContent');
    
    // Show the section
    contentSection.style.display = 'block';
    contentDisplay.innerHTML = '<div class="spinner"></div>';
    
    // Disable button while loading
    viewButton.disabled = true;
    viewButton.textContent = '⏳ Loading...';
    
    try {
        // Remove leading slash to avoid double-slash in URL (same as graph-view.js)
        const cleanPath = filePath.startsWith('/') ? filePath.substring(1) : filePath;
        const url = `${window.app.API_BASE_URL}/documents/view/${cleanPath}`;
        
        console.log('Fetching document content:', {
            original_path: filePath,
            clean_path: cleanPath,
            full_url: url
        });
        
        const response = await fetch(url);
        
        if (!response.ok) {
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }
        
        const data = await response.json();
        
        if (data.error) {
            contentDisplay.innerHTML = `<div class="error-message">${escapeHtml(data.error)}</div>`;
            return;
        }
        
        // Display the content
        const content = data.content || 'No content available';
        const lineCount = data.line_count || 0;
        
        contentDisplay.innerHTML = `
            <div class="content-header">
                <span class="content-info">${lineCount} lines</span>
            </div>
            <pre class="document-content-text">${escapeHtml(content)}</pre>
        `;
        
        // Change button to hide
        viewButton.textContent = '🔼 Hide Document';
        viewButton.onclick = () => {
            contentSection.style.display = 'none';
            viewButton.textContent = '📄 View Original Document';
            viewButton.onclick = () => viewDocumentContent(filePath);
        };
        
    } catch (error) {
        console.error('Error loading document content:', error);
        contentDisplay.innerHTML = `<div class="error-message">Error loading document content: ${escapeHtml(error.message)}</div>`;
    } finally {
        viewButton.disabled = false;
    }
}

// Fallback function to show document data from the list view when detail fetch fails
function showDocumentFromListData(doc, modalBody) {
    const metadata = doc.metadata || {};
    const date = doc.processing_timestamp ? new Date(doc.processing_timestamp).toLocaleString() : 'Unknown';
    
    let content = `
        <div class="document-detail">
            <div class="detail-section">
                <div class="error-message">⚠️ Could not load full document details from database. Showing cached information.</div>
            </div>
            
            <div class="detail-section">
                <div style="margin-bottom: 10px;">
                    <button id="viewDocumentContent" class="btn btn-primary" style="width: 100%;">
                        📄 View Original Document
                    </button>
                </div>
                <h3>Summary</h3>
                <p>${escapeHtml(doc.summary || 'No summary available')}</p>
            </div>
            
            <div class="detail-section">
                <h3>Tags</h3>
                <div class="document-tags">
                    ${(doc.tags || []).map(tag => `<span class="tag-badge">${escapeHtml(tag)}</span>`).join('')}
                </div>
            </div>
            
            <div class="detail-section">
                <h3>Document Information</h3>
                <table class="info-table">
                    <tr><td><strong>File Name:</strong></td><td>${escapeHtml(doc.file_name)}</td></tr>
                    <tr><td><strong>File Path:</strong></td><td>${escapeHtml(doc.file_path)}</td></tr>
                    <tr><td><strong>File Size:</strong></td><td>${window.app.formatFileSize(doc.file_size || 0)}</td></tr>
                    <tr><td><strong>Processed:</strong></td><td>${date}</td></tr>
    `;
    
    // Add email-specific metadata if available
    if (metadata.type === 'email') {
        content += `
                    <tr><td><strong>From:</strong></td><td>${escapeHtml(formatEmailAddress(metadata.from))}</td></tr>
                    <tr><td><strong>To:</strong></td><td>${escapeHtml(formatEmailAddressList(metadata.to))}</td></tr>
        `;
        if (metadata.subject) {
            content += `<tr><td><strong>Subject:</strong></td><td>${escapeHtml(metadata.subject)}</td></tr>`;
        }
        if (metadata.date) {
            content += `<tr><td><strong>Date:</strong></td><td>${escapeHtml(metadata.date)}</td></tr>`;
        }
    }
    
    content += `
                </table>
            </div>
            
            <div class="detail-section" id="documentContentSection" style="display: none;">
                <h3>Original Document Content</h3>
                <div id="documentContentDisplay" class="document-content-display">
                    <div class="spinner"></div>
                </div>
            </div>
        </div>
    `;
    
    modalBody.innerHTML = content;
    
    // Add event listener for view content button
    document.getElementById('viewDocumentContent').addEventListener('click', () => {
        viewDocumentContent(doc.file_path);
    });
}

// Close modal
document.addEventListener('DOMContentLoaded', () => {
    const modal = document.getElementById('documentModal');
    const closeBtn = document.getElementById('closeModal');
    
    closeBtn.addEventListener('click', () => {
        modal.classList.add('hidden');
    });
    
    // Close on background click
    modal.addEventListener('click', (e) => {
        if (e.target === modal) {
            modal.classList.add('hidden');
        }
    });
    
    // Close on Escape key
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && !modal.classList.contains('hidden')) {
            modal.classList.add('hidden');
        }
    });
});

// Helper functions
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function formatEmailAddress(addr) {
    if (!addr) return 'N/A';
    if (typeof addr === 'string') return addr;
    if (addr.name && addr.email) return `${addr.name} <${addr.email}>`;
    if (addr.email) return addr.email;
    if (addr.name) return addr.name;
    return 'N/A';
}

function formatEmailAddressList(addrs) {
    if (!addrs) return 'N/A';
    if (Array.isArray(addrs)) {
        return addrs.map(formatEmailAddress).join(', ');
    }
    return formatEmailAddress(addrs);
}

// Export for use in other modules
window.library = {
    loadLibrary,
    loadDocumentTypes,
    loadTags,
    loadDocuments
};

