const API_BASE_URL = 'http://localhost:8000/api';

export const fetchData = async () => {
    const response = await fetch(`${API_BASE_URL}/data`);
    if (!response.ok) {
        throw new Error('Failed to fetch data');
    }
    return response.json();
};

export const triggerIngestion = async () => {
    const response = await fetch(`${API_BASE_URL}/ingest`, {
        method: 'POST',
    });
    if (!response.ok) {
        throw new Error('Failed to trigger ingestion');
    }
    return response.json();
};

export const scrapeUrl = async (url) => {
    let response;
    try {
        response = await fetch(`${API_BASE_URL}/scrape`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ url }),
        });
    } catch (networkError) {
        throw new Error('Network error: Could not reach the backend server.');
    }

    if (!response.ok) {
        try {
            const errorData = await response.json();
            throw new Error(errorData.detail || `Server error: ${response.status}`);
        } catch (parseError) {
            if (parseError.message.startsWith('Server error') || parseError.message.includes('detail')) {
                throw parseError;
            }
            throw new Error(`Server returned error ${response.status}`);
        }
    }
    return response.json();
};
