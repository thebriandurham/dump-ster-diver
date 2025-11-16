// Simple processing view controller

let simpleProcessingActive = false;
let simpleStatusCheckInterval = null;

// Initialize simple processing view
function initializeSimpleProcessingView() {
    console.log('Initializing simple processing view');
    
    // Setup buttons
    document.getElementById('startSimpleProcessing').addEventListener('click', startSimpleProcessing);
    document.getElementById('stopSimpleProcessing').addEventListener('click', stopSimpleProcessing);
    document.getElementById('simpleResetFailed').addEventListener('click', resetFailedFiles);
    document.getElementById('simpleResetAll').addEventListener('click', resetAllState);
    document.getElementById('simpleClearDatabase').addEventListener('click', clearDatabase);
    
    // Setup model selector
    document.getElementById('simpleModelSelector').addEventListener('change', handleSimpleModelChange);
    document.getElementById('visionModelSelector').addEventListener('change', handleVisionModelChange);
    
    // Check status immediately on load
    checkSimpleProcessingStatus();
}

// Start simple processing
async function startSimpleProcessing() {
    try {
        const startBtn = document.getElementById('startSimpleProcessing');
        const stopBtn = document.getElementById('stopSimpleProcessing');
        
        startBtn.disabled = true;
        
        const response = await fetch(`${window.app.API_BASE_URL}/simple/process/start`, {
            method: 'POST'
        });
        
        const data = await response.json();
        
        if (data.error) {
            alert(`Error: ${data.error}`);
            startBtn.disabled = false;
            return;
        }
        
        // Update UI
        simpleProcessingActive = true;
        startBtn.disabled = true;
        stopBtn.disabled = false;
        
        document.getElementById('simpleProcessStatus').textContent = 'Running';
        
        // Start polling for status
        simpleStatusCheckInterval = setInterval(checkSimpleProcessingStatus, 2000);
        
        console.log('Simple processing started');
        
    } catch (error) {
        console.error('Error starting simple processing:', error);
        alert(`Error starting simple processing: ${error.message}`);
        document.getElementById('startSimpleProcessing').disabled = false;
    }
}

// Stop simple processing
async function stopSimpleProcessing() {
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/simple/process/stop`, {
            method: 'POST'
        });
        
        const data = await response.json();
        
        if (data.error) {
            alert(`Error: ${data.error}`);
            return;
        }
        
        // Update UI
        simpleProcessingActive = false;
        document.getElementById('startSimpleProcessing').disabled = false;
        document.getElementById('stopSimpleProcessing').disabled = true;
        document.getElementById('simpleProcessStatus').textContent = 'Stopped';
        
        // Stop polling
        if (simpleStatusCheckInterval) {
            clearInterval(simpleStatusCheckInterval);
            simpleStatusCheckInterval = null;
        }
        
        console.log('Simple processing stopped');
        
    } catch (error) {
        console.error('Error stopping simple processing:', error);
        alert(`Error stopping simple processing: ${error.message}`);
    }
}

// Check processing status
async function checkSimpleProcessingStatus() {
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/simple/process/status`);
        const data = await response.json();
        
        if (data.error) {
            console.error('Error checking status:', data.error);
            return;
        }
        
        // Update status display
        const isActive = data.active;
        const stats = data.stats || {};
        const currentFile = data.current_file || '-';
        
        // If processing stopped on backend, update UI
        if (!isActive && simpleProcessingActive) {
            simpleProcessingActive = false;
            document.getElementById('startSimpleProcessing').disabled = false;
            document.getElementById('stopSimpleProcessing').disabled = true;
            document.getElementById('simpleProcessStatus').textContent = 'Completed';
            
            if (simpleStatusCheckInterval) {
                clearInterval(simpleStatusCheckInterval);
                simpleStatusCheckInterval = null;
            }
        }
        
        // Update stats
        document.getElementById('simpleProcessStatus').textContent = isActive ? 'Running' : 'Idle';
        
        // Update current file with truncation for long paths
        const currentFileElement = document.getElementById('simpleCurrentFile');
        currentFileElement.textContent = currentFile;
        currentFileElement.title = currentFile; // Show full path on hover
        
        const total = stats.total_files || 0;
        const completed = stats.completed || 0;
        const failed = stats.failed || 0;
        const progress = total > 0 ? Math.round((completed / total) * 100) : 0;
        
        document.getElementById('simpleProcessProgress').textContent = `${progress}%`;
        document.getElementById('simpleCompletedCount').textContent = completed;
        document.getElementById('simpleFailedCount').textContent = failed;
        
        // Update progress bar
        const progressBar = document.getElementById('simpleProgressBar');
        progressBar.style.width = `${progress}%`;
        
        // Update ETA
        const avgTime = stats.average_time || 0;
        const remaining = total - completed - failed;
        if (avgTime > 0 && remaining > 0) {
            const etaSeconds = avgTime * remaining;
            document.getElementById('simpleEtaTime').textContent = window.app.formatDuration(etaSeconds);
        } else {
            document.getElementById('simpleEtaTime').textContent = '-';
        }
        
        // Load activity log
        await loadSimpleActivityLog();
        
    } catch (error) {
        console.error('Error checking simple processing status:', error);
    }
}

// Load activity log
async function loadSimpleActivityLog() {
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/simple/process/activity?limit=20`);
        const data = await response.json();
        
        if (data.error) {
            console.error('Error loading activity log:', data.error);
            return;
        }
        
        const activities = data.activities || [];
        const logContainer = document.getElementById('simpleProcessingLog');
        
        if (activities.length === 0) {
            logContainer.innerHTML = '<div class="empty-state">No activity yet</div>';
            return;
        }
        
        // Render activity entries
        logContainer.innerHTML = activities.map(activity => {
            const timestamp = new Date(activity.timestamp).toLocaleTimeString();
            const levelClass = activity.level === 'error' ? 'log-error' : 
                               activity.level === 'success' ? 'log-success' : 'log-info';
            
            return `<div class="log-entry ${levelClass}">
                <span class="log-time">${timestamp}</span>
                <span class="log-message">${escapeHtml(activity.message)}</span>
            </div>`;
        }).join('');
        
        // Auto-scroll to bottom
        logContainer.scrollTop = logContainer.scrollHeight;
        
    } catch (error) {
        console.error('Error loading activity log:', error);
    }
}

// Handle model change
async function handleSimpleModelChange() {
    const selector = document.getElementById('simpleModelSelector');
    const newModel = selector.value;
    
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/config/model`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ model: newModel })
        });
        
        const data = await response.json();
        
        if (data.error) {
            alert(`Error changing model: ${data.error}`);
            return;
        }
        
        console.log(`Model changed to: ${newModel}`);
        
    } catch (error) {
        console.error('Error changing model:', error);
        alert(`Error changing model: ${error.message}`);
    }
}

// Handle vision model change
async function handleVisionModelChange() {
    const selector = document.getElementById('visionModelSelector');
    const newModel = selector.value;
    
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/config/vision-model`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ model: newModel })
        });
        
        const data = await response.json();
        
        if (data.error) {
            alert(`Error changing vision model: ${data.error}`);
            return;
        }
        
        console.log(`Vision model changed to: ${newModel}`);
        
    } catch (error) {
        console.error('Error changing vision model:', error);
        alert(`Error changing vision model: ${error.message}`);
    }
}

// Helper function
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// Reset failed files
async function resetFailedFiles() {
    if (!confirm('Reset all failed files? They will be reprocessed on the next run.')) {
        return;
    }
    
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/state/reset-failed`, {
            method: 'POST'
        });
        
        const data = await response.json();
        
        if (data.error) {
            alert(`Error: ${data.error}`);
            return;
        }
        
        alert(data.message || 'Failed files reset successfully');
        await checkSimpleProcessingStatus();
        
    } catch (error) {
        console.error('Error resetting failed files:', error);
        alert(`Error: ${error.message}`);
    }
}

// Reset all processing state
async function resetAllState() {
    if (!confirm('Reset ALL processing state? All files will be marked as unprocessed.')) {
        return;
    }
    
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/state/reset-all`, {
            method: 'POST'
        });
        
        const data = await response.json();
        
        if (data.error) {
            alert(`Error: ${data.error}`);
            return;
        }
        
        alert(data.message || 'Processing state reset successfully');
        await checkSimpleProcessingStatus();
        
    } catch (error) {
        console.error('Error resetting state:', error);
        alert(`Error: ${error.message}`);
    }
}

// Clear database
async function clearDatabase() {
    if (!confirm('⚠️ WARNING: This will DELETE ALL DATA from the database!\n\nThis includes:\n- All documents\n- All entities\n- All relationships\n- All tags\n- Processing state\n\nAre you absolutely sure?')) {
        return;
    }
    
    if (!confirm('This action CANNOT BE UNDONE. Clear database?')) {
        return;
    }
    
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/database/clear`, {
            method: 'POST'
        });
        
        const data = await response.json();
        
        if (data.error) {
            alert(`Error: ${data.error}`);
            return;
        }
        
        alert('Database cleared successfully');
        
        // Reload stats
        if (window.app && window.app.loadStats) {
            window.app.loadStats();
        }
        
        // Refresh library if available
        if (window.library && window.library.loadLibrary) {
            window.library.loadLibrary();
        }
        
        await checkSimpleProcessingStatus();
        
    } catch (error) {
        console.error('Error clearing database:', error);
        alert(`Error: ${error.message}`);
    }
}

// Export for use in other modules
window.simpleProcessing = {
    startSimpleProcessing,
    stopSimpleProcessing,
    checkSimpleProcessingStatus,
    resetFailedFiles,
    resetAllState,
    clearDatabase
};

