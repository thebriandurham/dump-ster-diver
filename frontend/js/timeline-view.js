// Timeline visualization
let timelineData = [];

function initializeTimelineView() {
    // Setup controls
    const refreshButton = document.getElementById('refreshTimeline');
    const startDateInput = document.getElementById('timelineStart');
    const endDateInput = document.getElementById('timelineEnd');
    
    refreshButton.addEventListener('click', () => {
        refreshTimeline();
    });
    
    // Set default date range (last 30 days)
    const today = new Date();
    const thirtyDaysAgo = new Date(today.getTime() - 30 * 24 * 60 * 60 * 1000);
    
    endDateInput.valueAsDate = today;
    startDateInput.valueAsDate = thirtyDaysAgo;
}

async function refreshTimeline() {
    const startDate = document.getElementById('timelineStart').value;
    const endDate = document.getElementById('timelineEnd').value;
    
    try {
        window.app.showLoading('timelineContainer');
        
        let url = `${window.app.API_BASE_URL}/timeline`;
        const params = [];
        if (startDate) params.push(`start=${startDate}`);
        if (endDate) params.push(`end=${endDate}`);
        if (params.length > 0) {
            url += '?' + params.join('&');
        }
        
        const response = await fetch(url);
        const data = await response.json();
        
        timelineData = data.timeline || [];
        renderTimeline(timelineData);
    } catch (error) {
        console.error('Error loading timeline:', error);
        window.app.showError('timelineContainer', error.message);
    }
}

function renderTimeline(data) {
    const container = document.getElementById('timelineContainer');
    
    if (!data || data.length === 0) {
        container.innerHTML = '<p class="text-center">No timeline events found.</p>';
        return;
    }
    
    // Sort by date
    data.sort((a, b) => {
        const dateA = new Date(a.date || 0);
        const dateB = new Date(b.date || 0);
        return dateA - dateB;
    });
    
    let html = '<div class="timeline-items">';
    
    data.forEach(item => {
        const date = item.date ? new Date(item.date).toLocaleDateString() : 'Unknown Date';
        const type = item.type || 'Event';
        const name = item.name || 'Unnamed';
        
        html += `
            <div class="timeline-item" data-id="${item.name}">
                <div class="timeline-item-date">${date}</div>
                <div class="timeline-item-type">${type}</div>
                <div class="timeline-item-title">${name}</div>
        `;
        
        // Show related entities
        if (item.related_entities && item.related_entities.length > 0) {
            html += '<div class="timeline-item-entities">';
            html += '<strong>Related:</strong> ';
            html += item.related_entities.map(e => 
                `<span class="entity-tag">${e.name} (${e.type})</span>`
            ).join(', ');
            html += '</div>';
        }
        
        // Show properties
        if (item.subject) {
            html += `<div class="timeline-item-content">Subject: ${item.subject}</div>`;
        }
        
        html += '</div>';
    });
    
    html += '</div>';
    
    container.innerHTML = html;
    
    // Add click handlers
    container.querySelectorAll('.timeline-item').forEach(item => {
        item.addEventListener('click', () => {
            showTimelineItemDetails(item.dataset.id);
        });
    });
}

function showTimelineItemDetails(itemId) {
    const item = timelineData.find(i => i.name === itemId);
    if (!item) return;
    
    // Could open a modal or details panel here
    console.log('Timeline item details:', item);
}

// Export for other modules
window.refreshTimeline = refreshTimeline;

