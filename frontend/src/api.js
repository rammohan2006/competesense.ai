const API_BASE_URL = 'http://localhost:8000/api';

export const fetchData = async () => {
    const response = await fetch(`${API_BASE_URL}/data`);
    if (!response.ok) throw new Error('Failed to fetch data');
    return response.json();
};

export const triggerIngestion = async () => {
    const response = await fetch(`${API_BASE_URL}/ingest`, { method: 'POST' });
    if (!response.ok) throw new Error('Failed to trigger ingestion');
    return response.json();
};

export const scrapeUrl = async (url) => {
    const response = await fetch(`${API_BASE_URL}/scrape`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url }),
    });
    if (!response.ok) {
        const err = await response.json().catch(() => ({ detail: `Error ${response.status}` }));
        throw new Error(err.detail || `Server error: ${response.status}`);
    }
    return response.json();
};

// ── Analysis Pipeline ──

export const analyzeCompetitors = async (myCompany, competitors) => {
    const response = await fetch(`${API_BASE_URL}/analyze`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ my_company: myCompany, competitors }),
    });
    if (!response.ok) {
        const err = await response.json().catch(() => ({ detail: `Error ${response.status}` }));
        throw new Error(err.detail || `Server error: ${response.status}`);
    }
    return response.json(); // { report_id, status }
};

// ── Report Endpoints ──

export const getReport = async (reportId) => {
    const response = await fetch(`${API_BASE_URL}/reports/${reportId}`);
    if (!response.ok) throw new Error('Report not found');
    return response.json();
};

export const getInsights = async (reportId) => {
    const response = await fetch(`${API_BASE_URL}/reports/${reportId}/insights`);
    if (!response.ok) throw new Error('Failed to fetch insights');
    return response.json();
};

export const getTrends = async (reportId) => {
    const response = await fetch(`${API_BASE_URL}/reports/${reportId}/trends`);
    if (!response.ok) throw new Error('Failed to fetch trends');
    return response.json();
};

export const getPredictions = async (reportId) => {
    const response = await fetch(`${API_BASE_URL}/reports/${reportId}/predictions`);
    if (!response.ok) throw new Error('Failed to fetch predictions');
    return response.json();
};

export const getRecommendations = async (reportId) => {
    const response = await fetch(`${API_BASE_URL}/reports/${reportId}/recommendations`);
    if (!response.ok) throw new Error('Failed to fetch recommendations');
    return response.json();
};
