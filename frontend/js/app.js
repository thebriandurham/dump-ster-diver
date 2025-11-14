// Main application controller
// Use current hostname instead of hardcoded localhost for network access
const API_BASE_URL = `http://${window.location.hostname}:4456`;

// Global state
let currentView = 'graph';
let statsRefreshInterval = null;

// Initialize application
document.addEventListener('DOMContentLoaded', () => {
    console.log('Epstein Explorer initialized');
    
    // Setup navigation
    setupNavigation();
    
    // Setup dark mode
    setupDarkMode();
    
    // Load initial stats
    loadStats();
    
    // Setup stats refresh
    statsRefreshInterval = setInterval(loadStats, 10000); // Refresh every 10 seconds
    
    // Initialize views
    initializeGraphView();
    initializeTimelineView();
    initializeSearchView();
    initializeLibraryView();
    initializeSimpleProcessingView();
    initializeProgressView();
    initializeAnnotationView();
});

// Navigation
function setupNavigation() {
    const navTabs = document.querySelectorAll('.nav-tab');
    
    navTabs.forEach(tab => {
        tab.addEventListener('click', () => {
            const viewName = tab.dataset.view;
            switchView(viewName);
        });
    });
}

function switchView(viewName) {
    // Update active tab
    document.querySelectorAll('.nav-tab').forEach(tab => {
        tab.classList.remove('active');
        if (tab.dataset.view === viewName) {
            tab.classList.add('active');
        }
    });
    
    // Update active view
    document.querySelectorAll('.view').forEach(view => {
        view.classList.remove('active');
    });
    
    const targetView = document.getElementById(`${viewName}View`);
    if (targetView) {
        targetView.classList.add('active');
        currentView = viewName;
        
        // Trigger view-specific initialization
        if (viewName === 'graph') {
            refreshGraph();
        } else if (viewName === 'timeline') {
            refreshTimeline();
        } else if (viewName === 'simple') {
            // Check status immediately when switching to simple view
            if (window.simpleProcessing && window.simpleProcessing.checkSimpleProcessingStatus) {
                window.simpleProcessing.checkSimpleProcessingStatus();
            }
        } else if (viewName === 'library') {
            // Refresh library when switching to it
            if (window.library && window.library.loadLibrary) {
                window.library.loadLibrary();
            }
        }
    }
}

// Stats loading
async function loadStats() {
    try {
        const response = await fetch(`${API_BASE_URL}/stats`);
        const data = await response.json();
        
        if (data.database) {
            document.getElementById('docCount').textContent = data.database.documents || 0;
            
            const totalEntities = (data.database.persons || 0) + 
                                 (data.database.organizations || 0) + 
                                 (data.database.events || 0) + 
                                 (data.database.locations || 0);
            document.getElementById('entityCount').textContent = totalEntities;
            document.getElementById('relCount').textContent = data.database.relationships || 0;
        }
    } catch (error) {
        console.error('Error loading stats:', error);
    }
}

// Utility functions
function showLoading(containerId) {
    const container = document.getElementById(containerId);
    if (container) {
        container.innerHTML = '<div class="spinner"></div>';
    }
}

function showError(containerId, message) {
    const container = document.getElementById(containerId);
    if (container) {
        container.innerHTML = `<div class="error-message">Error: ${message}</div>`;
    }
}

function formatDate(dateStr) {
    if (!dateStr) return 'Unknown';
    const date = new Date(dateStr);
    return date.toLocaleString();
}

function formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
}

function formatDuration(seconds) {
    if (seconds < 60) {
        return `${Math.round(seconds)}s`;
    } else if (seconds < 3600) {
        return `${Math.round(seconds / 60)}m`;
    } else {
        return `${Math.round(seconds / 3600)}h`;
    }
}

function debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            clearTimeout(timeout);
            func(...args);
        };
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
    };
}

// Dark Mode
function setupDarkMode() {
    const darkModeToggle = document.getElementById('darkModeToggle');
    
    // Load saved preference
    const savedMode = localStorage.getItem('darkMode');
    if (savedMode === 'enabled') {
        enableDarkMode();
    }
    
    // Setup toggle
    darkModeToggle.addEventListener('click', () => {
        const isDarkMode = document.body.classList.contains('dark-mode');
        if (isDarkMode) {
            disableDarkMode();
        } else {
            enableDarkMode();
        }
    });
}

function enableDarkMode() {
    document.body.classList.add('dark-mode');
    localStorage.setItem('darkMode', 'enabled');
    const toggle = document.getElementById('darkModeToggle');
    if (toggle) {
        toggle.textContent = '🌙 Dark Mode';
    }
    // Refresh graph if in graph view to update colors
    if (currentView === 'graph' && typeof window.refreshGraph === 'function') {
        window.refreshGraph();
    }
}

function disableDarkMode() {
    document.body.classList.remove('dark-mode');
    localStorage.setItem('darkMode', 'disabled');
    const toggle = document.getElementById('darkModeToggle');
    if (toggle) {
        toggle.textContent = '☀️ Light Mode';
    }
    // Refresh graph if in graph view to update colors
    if (currentView === 'graph' && typeof window.refreshGraph === 'function') {
        window.refreshGraph();
    }
}

// Export for use in other modules
window.app = {
    API_BASE_URL,
    showLoading,
    showError,
    formatDate,
    formatFileSize,
    formatDuration,
    debounce,
    loadStats
};

