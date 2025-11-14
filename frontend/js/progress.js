// Processing progress monitoring
let progressRefreshInterval = null;

function initializeProgressView() {
    const startButton = document.getElementById('startProcessing');
    const stopButton = document.getElementById('stopProcessing');
    const resetFailedButton = document.getElementById('resetFailed');
    const resetAllButton = document.getElementById('resetAll');
    const clearDatabaseButton = document.getElementById('clearDatabase');
    const modelSelector = document.getElementById('modelSelector');
    
    startButton.addEventListener('click', startProcessing);
    stopButton.addEventListener('click', stopProcessing);
    resetFailedButton.addEventListener('click', resetFailedFiles);
    resetAllButton.addEventListener('click', resetAllState);
    clearDatabaseButton.addEventListener('click', clearDatabase);
    modelSelector.addEventListener('change', changeModel);
    
    // Initial status check
    updateProcessingStatus();
    
    // Load current model
    loadCurrentModel();
}

async function startProcessing() {
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/process/start`, {
            method: 'POST'
        });
        
        const data = await response.json();
        
        if (response.ok) {
            console.log('Processing started');
            document.getElementById('startProcessing').disabled = true;
            document.getElementById('stopProcessing').disabled = false;
            
            // Start polling for status
            progressRefreshInterval = setInterval(updateProcessingStatus, 2000);
            
            addLogEntry('Processing started...');
        } else {
            alert(`Error: ${data.error}`);
        }
    } catch (error) {
        console.error('Error starting processing:', error);
        alert('Error starting processing');
    }
}

async function stopProcessing() {
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/process/stop`, {
            method: 'POST'
        });
        
        const data = await response.json();
        
        if (response.ok) {
            console.log('Processing stopped');
            document.getElementById('startProcessing').disabled = false;
            document.getElementById('stopProcessing').disabled = true;
            
            // Stop polling
            if (progressRefreshInterval) {
                clearInterval(progressRefreshInterval);
                progressRefreshInterval = null;
            }
            
            addLogEntry('Processing stopped by user');
        } else {
            alert(`Error: ${data.error}`);
        }
    } catch (error) {
        console.error('Error stopping processing:', error);
        alert('Error stopping processing');
    }
}

async function resetFailedFiles() {
    if (!confirm('Reset all failed files to allow reprocessing?')) {
        return;
    }
    
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/state/reset-failed`, {
            method: 'POST'
        });
        
        const data = await response.json();
        
        if (response.ok) {
            alert(data.message);
            updateProcessingStatus();
        } else {
            alert(`Error: ${data.error}`);
        }
    } catch (error) {
        console.error('Error resetting failed files:', error);
        alert('Error resetting failed files');
    }
}

async function resetAllState() {
    if (!confirm('Reset ALL processing state? This will clear all processed files and allow complete reprocessing. This cannot be undone!')) {
        return;
    }
    
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/state/reset-all`, {
            method: 'POST'
        });
        
        const data = await response.json();
        
        if (response.ok) {
            alert(data.message);
            updateProcessingStatus();
        } else {
            alert(`Error: ${data.error}`);
        }
    } catch (error) {
        console.error('Error resetting all state:', error);
        alert('Error resetting all state');
    }
}

async function clearDatabase() {
    if (!confirm('⚠️ WARNING: Clear ENTIRE DATABASE?\n\nThis will DELETE ALL:\n- Entities\n- Relationships\n- Documents\n- Processing state\n\nThis action CANNOT be undone!\n\nAre you absolutely sure?')) {
        return;
    }
    
    // Double confirmation for such a destructive action
    if (!confirm('Last chance! This will permanently delete ALL data from the database. Continue?')) {
        return;
    }
    
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/database/clear`, {
            method: 'POST'
        });
        
        const data = await response.json();
        
        if (response.ok) {
            alert(data.message + '\n\nPage will now reload.');
            // Reload the page to refresh all views
            window.location.reload();
        } else {
            alert(`Error: ${data.error}`);
        }
    } catch (error) {
        console.error('Error clearing database:', error);
        alert('Error clearing database');
    }
}

async function updateProcessingStatus() {
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/process/status`);
        const data = await response.json();
        
        // Update status
        document.getElementById('processStatus').textContent = 
            data.active ? 'Running' : 'Idle';
        
        // Update current file
        document.getElementById('currentFile').textContent = 
            data.current_file ? data.current_file.split('/').pop() : '-';
        
        // Update stats
        if (data.stats) {
            const stats = data.stats;
            
            document.getElementById('processProgress').textContent = 
                stats.progress_percentage ? stats.progress_percentage.toFixed(1) + '%' : '0%';
            
            document.getElementById('completedCount').textContent = 
                stats.completed || 0;
            
            document.getElementById('failedCount').textContent = 
                stats.failed || 0;
            
            // Update ETA
            if (stats.eta_seconds && stats.eta_seconds > 0) {
                document.getElementById('etaTime').textContent = 
                    window.app.formatDuration(stats.eta_seconds);
            } else {
                document.getElementById('etaTime').textContent = '-';
            }
            
            // Update progress bar
            const progressBar = document.getElementById('progressBar');
            progressBar.style.width = (stats.progress_percentage || 0) + '%';
        }
        
        // Update button states
        if (data.active) {
            document.getElementById('startProcessing').disabled = true;
            document.getElementById('stopProcessing').disabled = false;
            
            // Start polling if not already
            if (!progressRefreshInterval) {
                progressRefreshInterval = setInterval(updateProcessingStatus, 2000);
            }
        } else {
            document.getElementById('startProcessing').disabled = false;
            document.getElementById('stopProcessing').disabled = true;
            
            // Stop polling
            if (progressRefreshInterval) {
                clearInterval(progressRefreshInterval);
                progressRefreshInterval = null;
            }
        }
        
        // Update activity log
        updateActivityLog();
        
    } catch (error) {
        console.error('Error updating processing status:', error);
    }
}

async function updateActivityLog() {
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/process/activity?limit=20`);
        const data = await response.json();
        
        if (data.activities && data.activities.length > 0) {
            const logContainer = document.getElementById('processingLog');
            logContainer.innerHTML = ''; // Clear existing
            
            data.activities.forEach(activity => {
                const entry = document.createElement('div');
                entry.className = 'log-entry';
                if (activity.level === 'error') {
                    entry.style.color = '#ff6b6b';
                } else if (activity.level === 'success') {
                    entry.style.color = '#51cf66';
                }
                
                const timestamp = new Date(activity.timestamp).toLocaleTimeString();
                entry.textContent = `[${timestamp}] ${activity.message}`;
                logContainer.appendChild(entry);
            });
        }
    } catch (error) {
        console.error('Error updating activity log:', error);
    }
}

function addLogEntry(message) {
    const logContainer = document.getElementById('processingLog');
    const timestamp = new Date().toLocaleTimeString();
    
    const entry = document.createElement('div');
    entry.className = 'log-entry';
    entry.textContent = `[${timestamp}] ${message}`;
    
    logContainer.insertBefore(entry, logContainer.firstChild);
    
    // Keep only last 50 entries
    while (logContainer.children.length > 50) {
        logContainer.removeChild(logContainer.lastChild);
    }
}

async function loadCurrentModel() {
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/config/model`);
        const data = await response.json();
        
        if (response.ok) {
            const modelSelector = document.getElementById('modelSelector');
            modelSelector.value = data.current_model;
            console.log(`Current model: ${data.current_model}`);
        }
    } catch (error) {
        console.error('Error loading current model:', error);
    }
}

async function changeModel() {
    const modelSelector = document.getElementById('modelSelector');
    const newModel = modelSelector.value;
    
    try {
        const response = await fetch(`${window.app.API_BASE_URL}/config/model`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ model: newModel })
        });
        
        const data = await response.json();
        
        if (response.ok) {
            addLogEntry(`✓ Model changed to ${newModel}`);
            console.log(data.message);
        } else {
            alert(`Error changing model: ${data.error}`);
            // Reload the current model to reset the selector
            loadCurrentModel();
        }
    } catch (error) {
        console.error('Error changing model:', error);
        alert('Error changing model');
        // Reload the current model to reset the selector
        loadCurrentModel();
    }
}

// Cleanup on page unload
window.addEventListener('beforeunload', () => {
    if (progressRefreshInterval) {
        clearInterval(progressRefreshInterval);
    }
});

