// Manual annotation and entity management
let currentEntities = [];
let selectedEntity = null;

function initializeAnnotationView() {
    const loadButton = document.getElementById('loadEntities');
    const typeFilter = document.getElementById('annotationTypeFilter');
    const mergeButton = document.getElementById('mergeButton');
    
    loadButton.addEventListener('click', loadEntitiesForAnnotation);
    typeFilter.addEventListener('change', loadEntitiesForAnnotation);
    mergeButton.addEventListener('click', mergeEntities);
}

async function loadEntitiesForAnnotation() {
    const entityType = document.getElementById('annotationTypeFilter').value;
    
    try {
        const container = document.getElementById('entityList');
        container.innerHTML = '<div class="spinner"></div>';
        
        let url = `${window.app.API_BASE_URL}/entities?limit=100`;
        if (entityType) {
            url += `&type=${entityType}`;
        }
        
        const response = await fetch(url);
        const data = await response.json();
        
        currentEntities = data.entities || [];
        renderEntityList(currentEntities);
    } catch (error) {
        console.error('Error loading entities:', error);
        alert('Error loading entities');
    }
}

function renderEntityList(entities) {
    const container = document.getElementById('entityList');
    
    if (entities.length === 0) {
        container.innerHTML = '<p>No entities found.</p>';
        return;
    }
    
    let html = '';
    entities.forEach((entity, index) => {
        const confidence = (entity.confidence * 100).toFixed(0) + '%';
        
        html += `
            <div class="entity-item" data-index="${index}">
                <div><strong>${entity.name}</strong></div>
                <div style="font-size: 0.85rem; color: #8899a6;">
                    ${entity.entity_type} | ${confidence}
                </div>
            </div>
        `;
    });
    
    container.innerHTML = html;
    
    // Add click handlers
    container.querySelectorAll('.entity-item').forEach(item => {
        item.addEventListener('click', () => {
            selectEntity(parseInt(item.dataset.index));
        });
    });
}

function selectEntity(index) {
    selectedEntity = currentEntities[index];
    
    // Update UI
    document.querySelectorAll('.entity-item').forEach((item, i) => {
        if (i === index) {
            item.classList.add('selected');
        } else {
            item.classList.remove('selected');
        }
    });
    
    // Show entity editor
    showEntityEditor(selectedEntity);
}

function showEntityEditor(entity) {
    const editor = document.getElementById('entityEditor');
    
    let html = `
        <div class="form-group">
            <label>Name</label>
            <input type="text" id="editName" value="${entity.name}" readonly>
        </div>
        <div class="form-group">
            <label>Type</label>
            <input type="text" id="editType" value="${entity.entity_type}" readonly>
        </div>
        <div class="form-group">
            <label>Confidence</label>
            <input type="number" id="editConfidence" value="${entity.confidence}" 
                   min="0" max="1" step="0.01">
        </div>
        <div class="form-group">
            <label>Verified</label>
            <input type="checkbox" id="editVerified" ${entity.verified ? 'checked' : ''}>
        </div>
        <div class="form-group">
            <label>Notes</label>
            <textarea id="editNotes">${entity.notes || ''}</textarea>
        </div>
    `;
    
    // Show properties
    if (entity.properties && Object.keys(entity.properties).length > 0) {
        html += '<div class="form-group"><label>Properties</label>';
        for (const [key, value] of Object.entries(entity.properties)) {
            html += `<div><strong>${key}:</strong> ${value}</div>`;
        }
        html += '</div>';
    }
    
    // Show source documents
    if (entity.source_documents && entity.source_documents.length > 0) {
        html += `
            <div class="form-group">
                <label>Source Documents (${entity.source_documents.length})</label>
                <div style="max-height: 100px; overflow-y: auto; font-size: 0.85rem;">
        `;
        entity.source_documents.forEach(doc => {
            html += `<div>${doc.split('/').pop()}</div>`;
        });
        html += '</div></div>';
    }
    
    html += `
        <div class="form-group">
            <button id="saveEntity" class="btn btn-primary">Save Changes</button>
            <button id="deleteEntity" class="btn btn-danger">Delete Entity</button>
        </div>
    `;
    
    editor.innerHTML = html;
    
    // Add event handlers
    document.getElementById('saveEntity').addEventListener('click', saveEntityChanges);
    document.getElementById('deleteEntity').addEventListener('click', deleteEntity);
}

async function saveEntityChanges() {
    if (!selectedEntity) return;
    
    const updates = {
        confidence: parseFloat(document.getElementById('editConfidence').value),
        verified: document.getElementById('editVerified').checked,
        notes: document.getElementById('editNotes').value
    };
    
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/annotate`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                action: 'update',
                name: selectedEntity.name,
                type: selectedEntity.entity_type,
                updates: updates
            })
        });
        
        const data = await response.json();
        
        if (response.ok) {
            alert('Entity updated successfully');
            loadEntitiesForAnnotation();
        } else {
            alert(`Error: ${data.error}`);
        }
    } catch (error) {
        console.error('Error saving entity:', error);
        alert('Error saving entity');
    }
}

async function deleteEntity() {
    if (!selectedEntity) return;
    
    if (!confirm(`Delete entity "${selectedEntity.name}"?`)) {
        return;
    }
    
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/annotate`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                action: 'delete',
                name: selectedEntity.name,
                type: selectedEntity.entity_type
            })
        });
        
        const data = await response.json();
        
        if (response.ok) {
            alert('Entity deleted successfully');
            document.getElementById('entityEditor').innerHTML = 
                '<p>Select an entity from the list to edit.</p>';
            selectedEntity = null;
            loadEntitiesForAnnotation();
        } else {
            alert(`Error: ${data.error}`);
        }
    } catch (error) {
        console.error('Error deleting entity:', error);
        alert('Error deleting entity');
    }
}

async function mergeEntities() {
    const source = document.getElementById('mergeSource').value.trim();
    const target = document.getElementById('mergeTarget').value.trim();
    const type = document.getElementById('mergeType').value;
    
    if (!source || !target) {
        alert('Please enter both source and target entity names');
        return;
    }
    
    if (source === target) {
        alert('Source and target must be different');
        return;
    }
    
    if (!confirm(`Merge "${source}" into "${target}"?\n\nThis will delete ${source} and transfer all its relationships to ${target}.`)) {
        return;
    }
    
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/annotate`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                action: 'merge',
                source: source,
                target: target,
                type: type
            })
        });
        
        const data = await response.json();
        
        if (response.ok) {
            alert('Entities merged successfully');
            document.getElementById('mergeSource').value = '';
            document.getElementById('mergeTarget').value = '';
            loadEntitiesForAnnotation();
        } else {
            alert(`Error: ${data.error}`);
        }
    } catch (error) {
        console.error('Error merging entities:', error);
        alert('Error merging entities');
    }
}

