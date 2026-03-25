import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { scrapeUrl, analyzeCompetitors } from '../api'

function HomePage() {
    const navigate = useNavigate()
    const [myCompany, setMyCompany] = useState('')
    const [competitors, setCompetitors] = useState([{ name: '', url: '' }])
    const [scraping, setScraping] = useState(false)
    const [analyzing, setAnalyzing] = useState(false)
    const [error, setError] = useState(null)
    const [scrapeResults, setScrapeResults] = useState(null) // { compName: scrapeData }

    const addCompetitor = () => setCompetitors([...competitors, { name: '', url: '' }])
    const removeCompetitor = (idx) => {
        if (competitors.length > 1) setCompetitors(competitors.filter((_, i) => i !== idx))
    }
    const updateCompetitor = (idx, field, value) => {
        const updated = [...competitors]
        updated[idx][field] = value
        setCompetitors(updated)
    }

    // Step 1: Scrape all competitors and show preview
    const handleScrape = async (e) => {
        e.preventDefault()
        if (!myCompany || competitors.some(c => !c.name || !c.url)) return

        try {
            setScraping(true)
            setError(null)
            setScrapeResults(null)

            const results = {}
            for (const comp of competitors) {
                try {
                    const data = await scrapeUrl(comp.url)
                    results[comp.name] = data
                } catch (err) {
                    results[comp.name] = { error: err.message }
                }
            }
            setScrapeResults(results)
        } catch (err) {
            setError(err.message)
        } finally {
            setScraping(false)
        }
    }

    // Step 2: Run full analysis pipeline
    const handleAnalyze = async () => {
        try {
            setAnalyzing(true)
            setError(null)
            const result = await analyzeCompetitors(myCompany, competitors)
            navigate(`/report/${result.report_id}`)
        } catch (err) {
            setError(err.message)
            setAnalyzing(false)
        }
    }

    return (
        <div className="dashboard">
            <header>
                <h1>Compete<span>Sense</span> AI</h1>
                <p className="subtitle">Market Intelligence & Competitive Analysis Engine</p>
            </header>

            <section className="card analysis-input-section">
                <h2>🎯 Competitive Analysis</h2>
                <p className="section-desc">
                    Enter your company and competitor URLs. First extract scraped data, then run the full intelligence pipeline.
                </p>

                <div className="model-info">
                    <span className="model-badge">🧠 Hybrid ML</span>
                    <span>Rule-based NLP + Keyword Clustering | Optional: Llama 3.3 70B / GPT-4o via API</span>
                </div>

                <form onSubmit={handleScrape}>
                    <div className="my-company-row">
                        <label>My Company</label>
                        <input
                            type="text"
                            placeholder="e.g. MyStartup"
                            value={myCompany}
                            onChange={(e) => setMyCompany(e.target.value)}
                            required
                        />
                    </div>

                    <label className="competitors-label">Competitors</label>
                    {competitors.map((comp, idx) => (
                        <div key={idx} className="competitor-row">
                            <input
                                type="text"
                                placeholder="Company name"
                                value={comp.name}
                                onChange={(e) => updateCompetitor(idx, 'name', e.target.value)}
                                required
                            />
                            <input
                                type="url"
                                placeholder="https://competitor.com"
                                value={comp.url}
                                onChange={(e) => updateCompetitor(idx, 'url', e.target.value)}
                                required
                            />
                            {competitors.length > 1 && (
                                <button type="button" className="btn-remove" onClick={() => removeCompetitor(idx)}>✕</button>
                            )}
                        </div>
                    ))}

                    <div className="action-row">
                        <button type="button" className="btn-secondary" onClick={addCompetitor}>+ Add Competitor</button>
                        <button type="submit" className="btn-primary" disabled={scraping || analyzing}>
                            {scraping ? '⏳ Scraping...' : '🌐 Extract Insights'}
                        </button>
                    </div>
                </form>

                {error && <div className="error-banner" style={{ marginTop: '1rem' }}>⚠️ {error}</div>}

                {scraping && (
                    <div className="scraping-status">
                        <div className="spinner"></div>
                        <p>Scraping competitor websites for headlines, features, pricing, and CTAs...</p>
                    </div>
                )}
            </section>

            {/* ── Scrape Preview ── */}
            {scrapeResults && (
                <section className="scrape-section">
                    <h3>🌐 Scraped Data Preview</h3>
                    {Object.entries(scrapeResults).map(([compName, data]) => (
                        <div key={compName} className="scrape-card">
                            {data.error ? (
                                <div className="error-banner">⚠️ {compName}: {data.error}</div>
                            ) : (
                                <>
                                    <h4>
                                        {compName}
                                        <span className="scrape-company-badge">scraped</span>
                                        {data.page_type && <span className="page-type-badge">{data.page_type}</span>}
                                    </h4>

                                    {/* Title */}
                                    {data.title && <p className="scrape-title">{data.title}</p>}

                                    <div className="scrape-grid">
                                        {/* Headline */}
                                        <div className="scrape-block">
                                            <label>Headline</label>
                                            {data.sections?.headline?.length > 0
                                                ? <p>{data.sections.headline[0]}</p>
                                                : <p style={{ color: 'var(--text-muted)' }}>No headline found</p>
                                            }
                                        </div>

                                        {/* Pricing */}
                                        <div className="scrape-block">
                                            <label>Pricing Plans</label>
                                            {data.sections?.pricing?.length > 0 ? (
                                                <div className="pricing-plans">
                                                    {data.sections.pricing.map((p, i) => (
                                                        <span key={i} className="pricing-pill">{p.plan}: {p.price}</span>
                                                    ))}
                                                </div>
                                            ) : <p style={{ color: 'var(--text-muted)' }}>No pricing data found</p>}
                                        </div>

                                        {/* Features */}
                                        <div className="scrape-block">
                                            <label>Features</label>
                                            {data.sections?.features?.length > 0 ? (
                                                <ul>
                                                    {data.sections.features.slice(0, 8).map((f, i) => <li key={i}>{f}</li>)}
                                                    {data.sections.features.length > 8 && (
                                                        <li style={{ color: 'var(--text-muted)', fontStyle: 'italic' }}>
                                                            +{data.sections.features.length - 8} more
                                                        </li>
                                                    )}
                                                </ul>
                                            ) : <p style={{ color: 'var(--text-muted)' }}>No features found</p>}
                                        </div>

                                        {/* CTAs */}
                                        <div className="scrape-block">
                                            <label>Call to Actions</label>
                                            {data.sections?.ctas?.length > 0 ? (
                                                <div className="cta-pills">
                                                    {data.sections.ctas.slice(0, 6).map((c, i) => (
                                                        <span key={i} className="cta-pill">{c}</span>
                                                    ))}
                                                </div>
                                            ) : <p style={{ color: 'var(--text-muted)' }}>No CTAs found</p>}
                                        </div>
                                    </div>
                                </>
                            )}
                        </div>
                    ))}

                    {/* Run Full Analysis button */}
                    <button className="btn-analyze" onClick={handleAnalyze} disabled={analyzing}>
                        {analyzing ? '⏳ Running Full Analysis Pipeline...' : '🚀 Run Full Analysis'}
                    </button>
                    {analyzing && (
                        <div className="analyzing-status">
                            <div className="spinner"></div>
                            <p>Extracting insights → Scoring → Aggregating trends → Predicting → Recommending...</p>
                        </div>
                    )}
                </section>
            )}

            {/* Pipeline info */}
            {!scrapeResults && !scraping && (
                <section className="card pipeline-info">
                    <h3>How It Works</h3>
                    <div className="pipeline-steps">
                        <div className="pipe-step"><span className="pipe-icon">🌐</span><span>Scrape</span></div>
                        <div className="pipe-arrow">→</div>
                        <div className="pipe-step"><span className="pipe-icon">💡</span><span>Extract</span></div>
                        <div className="pipe-arrow">→</div>
                        <div className="pipe-step"><span className="pipe-icon">📊</span><span>Score</span></div>
                        <div className="pipe-arrow">→</div>
                        <div className="pipe-step"><span className="pipe-icon">📈</span><span>Trends</span></div>
                        <div className="pipe-arrow">→</div>
                        <div className="pipe-step"><span className="pipe-icon">🔮</span><span>Predict</span></div>
                        <div className="pipe-arrow">→</div>
                        <div className="pipe-step"><span className="pipe-icon">✅</span><span>Recommend</span></div>
                    </div>
                </section>
            )}
        </div>
    )
}

export default HomePage
