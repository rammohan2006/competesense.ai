import { useState, useEffect } from 'react'
import { fetchData, triggerIngestion, scrapeUrl } from './api'
import './App.css'

function App() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [ingesting, setIngesting] = useState(false)

  // New state for detailed scrape
  const [targetUrl, setTargetUrl] = useState('')
  const [scrapedData, setScrapedData] = useState(null)
  const [scraping, setScraping] = useState(false)
  const [scrapeError, setScrapeError] = useState(null)

  const loadData = async () => {
    try {
      setLoading(true)
      const result = await fetchData()
      setData(result)
      setError(null)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleIngest = async () => {
    try {
      setIngesting(true)
      await triggerIngestion()
      await loadData()
    } catch (err) {
      alert(`Ingestion failed: ${err.message}`)
    } finally {
      setIngesting(false)
    }
  }

  const handleScrape = async (e) => {
    e.preventDefault()
    if (!targetUrl) return

    try {
      setScraping(true)
      setScrapedData(null)
      setScrapeError(null)
      const result = await scrapeUrl(targetUrl)
      setScrapedData(result)
    } catch (err) {
      setScrapeError(err.message)
    } finally {
      setScraping(false)
    }
  }

  useEffect(() => {
    loadData()
  }, [])

  if (loading && !data) {
    return <div className="loading">Initializing Dashboard...</div>
  }

  return (
    <div className="dashboard">
      <header style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div>
          <h1>CompeteSense AI</h1>
          <p style={{ color: '#94a3b8' }}>Real-time Market Intelligence & Competitive Analysis</p>
        </div>
        <button onClick={handleIngest} disabled={ingesting}>
          {ingesting ? 'Ingesting...' : 'Refresh Intelligence'}
        </button>
      </header>

      {error && <div style={{ color: '#f43f5e', padding: '1rem', background: 'rgba(244, 63, 94, 0.1)', borderRadius: '8px' }}>Error: {error}</div>}

      {/* Main Stats */}
      <div className="stats-grid">
        <div className="card">
          <h3 style={{ margin: '0 0 0.5rem 0', color: '#94a3b8', fontSize: '0.875rem' }}>Snapshot ID</h3>
          <p style={{ fontSize: '1.25rem', fontWeight: '600', margin: 0 }}>{data?.snapshot_id}</p>
        </div>
        <div className="card">
          <h3 style={{ margin: '0 0 0.5rem 0', color: '#94a3b8', fontSize: '0.875rem' }}>Total Data Points</h3>
          <p style={{ fontSize: '1.25rem', fontWeight: '600', margin: 0 }}>{data?.data_points?.length || 0}</p>
        </div>
        <div className="card">
          <h3 style={{ margin: '0 0 0.5rem 0', color: '#94a3b8', fontSize: '0.875rem' }}>Last Updated</h3>
          <p style={{ fontSize: '1.25rem', fontWeight: '600', margin: 0 }}>{data?.timestamp ? new Date(data.timestamp).toLocaleString() : 'N/A'}</p>
        </div>
      </div>

      {/* Custom Scraper Section */}
      <section className="card" style={{ textAlign: 'left' }}>
        <h2 style={{ marginTop: 0 }}>Analyze Competitor Website</h2>
        <form onSubmit={handleScrape} style={{ display: 'flex', gap: '1rem', marginBottom: '1.5rem' }}>
          <input
            type="url"
            placeholder="https://competitor.com"
            value={targetUrl}
            onChange={(e) => setTargetUrl(e.target.value)}
            style={{
              flex: 1,
              padding: '0.8rem',
              borderRadius: '8px',
              border: '1px solid rgba(255,255,255,0.1)',
              background: 'rgba(0,0,0,0.2)',
              color: 'white'
            }}
            required
          />
          <button type="submit" disabled={scraping}>
            {scraping ? 'Analyzing...' : 'Extract Insights'}
          </button>
        </form>

        {scrapeError && (
          <div style={{ color: '#f43f5e', padding: '1rem', background: 'rgba(244, 63, 94, 0.1)', borderRadius: '8px', marginBottom: '1rem' }}>
            ⚠️ {scrapeError}
          </div>
        )}

        {scrapedData && (
          <div className="scraped-results" style={{
            background: 'rgba(0,0,0,0.2)',
            padding: '1.5rem',
            borderRadius: '12px',
            border: '1px solid rgba(96, 165, 250, 0.2)'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '1rem' }}>
              <h3 style={{ margin: 0, color: '#60a5fa' }}>{scrapedData.company}</h3>
              <span className="tag">{scrapedData.page_type}</span>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.5rem' }}>
              <div>
                <h4 style={{ color: '#94a3b8', fontSize: '0.8rem', textTransform: 'uppercase' }}>Headline</h4>
                <p style={{ fontWeight: '600' }}>{scrapedData.sections.headline[0] || 'No headline found'}</p>

                <h4 style={{ color: '#94a3b8', fontSize: '0.8rem', textTransform: 'uppercase', marginTop: '1rem' }}>Features</h4>
                <ul style={{ paddingLeft: '1.2rem', fontSize: '0.875rem' }}>
                  {scrapedData.sections.features.map((f, i) => <li key={i}>{f}</li>)}
                </ul>
              </div>
              <div>
                <h4 style={{ color: '#94a3b8', fontSize: '0.8rem', textTransform: 'uppercase' }}>Pricing Plans</h4>
                {scrapedData.sections.pricing.length > 0 ? (
                  scrapedData.sections.pricing.map((p, i) => (
                    <div key={i} style={{ marginBottom: '0.5rem', padding: '0.5rem', background: 'rgba(255,255,255,0.05)', borderRadius: '4px' }}>
                      <strong>{p.plan}</strong>: {p.price}
                    </div>
                  ))
                ) : <p style={{ fontSize: '0.875rem', color: '#64748b' }}>No structured pricing data found.</p>}

                <h4 style={{ color: '#94a3b8', fontSize: '0.8rem', textTransform: 'uppercase', marginTop: '1rem' }}>CTAs</h4>
                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                  {scrapedData.sections.cta.map((c, i) => <span key={i} className="tag tag-market" style={{ fontSize: '0.7rem' }}>{c}</span>)}
                </div>
              </div>
            </div>
          </div>
        )}
      </section>

      {/* Snapshot History Table */}
      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        <table className="data-table">
          <thead>
            <tr>
              <th>Competitor</th>
              <th>Type</th>
              <th>Source</th>
              <th>Key Insight</th>
            </tr>
          </thead>
          <tbody>
            {data?.data_points?.map((dp, idx) => (
              <tr key={idx}>
                <td style={{ fontWeight: '500' }}>{dp.competitor_name}</td>
                <td>
                  <span className={`tag ${dp.data_type === 'market_trend' ? 'tag-market' : dp.data_type === 'social_sentiment' ? 'tag-social' : ''}`}>
                    {dp.data_type.replace('_', ' ')}
                  </span>
                </td>
                <td style={{ color: '#94a3b8', fontSize: '0.875rem' }}>{dp.source.name}</td>
                <td style={{ fontSize: '0.875rem' }}>
                  {dp.content.title || dp.content.keyword || 'Insight available'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export default App
