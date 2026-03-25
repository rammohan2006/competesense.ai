import { useState, useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { getReport, getInsights, getTrends, getPredictions, getRecommendations } from '../api'

const TABS = [
    { key: 'overview', label: '📊 Overview', endpoint: 'report' },
    { key: 'insights', label: '💡 Insights', endpoint: 'insights' },
    { key: 'trends', label: '📈 Trends', endpoint: 'trends' },
    { key: 'predictions', label: '🔮 Predictions', endpoint: 'predictions' },
    { key: 'recommendations', label: '✅ Actions', endpoint: 'recommendations' },
]

function ReportPage() {
    const { reportId } = useParams()
    const navigate = useNavigate()
    const [activeTab, setActiveTab] = useState('overview')
    const [report, setReport] = useState(null)
    const [sectionData, setSectionData] = useState({})
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState(null)

    // Load full report on mount
    useEffect(() => {
        const loadReport = async () => {
            try {
                setLoading(true)
                const data = await getReport(reportId)
                setReport(data)
                setError(null)
            } catch (err) {
                setError(err.message)
            } finally {
                setLoading(false)
            }
        }
        loadReport()
    }, [reportId])

    // Load section data when tab changes
    useEffect(() => {
        if (!reportId || activeTab === 'overview') return
        if (sectionData[activeTab]) return // Already loaded

        const loaders = {
            insights: () => getInsights(reportId),
            trends: () => getTrends(reportId),
            predictions: () => getPredictions(reportId),
            recommendations: () => getRecommendations(reportId),
        }

        const load = async () => {
            try {
                const data = await loaders[activeTab]()
                setSectionData(prev => ({ ...prev, [activeTab]: data }))
            } catch (err) {
                console.error(`Failed to load ${activeTab}:`, err)
            }
        }
        load()
    }, [activeTab, reportId])

    if (loading) {
        return (
            <div className="loading">
                <div className="spinner"></div>
                <p style={{ marginTop: '1rem', color: '#94a3b8' }}>Loading report...</p>
            </div>
        )
    }

    if (error) {
        return (
            <div className="dashboard">
                <div className="card" style={{ textAlign: 'center', padding: '3rem' }}>
                    <h2>Report Not Found</h2>
                    <p style={{ color: '#94a3b8', margin: '1rem 0' }}>{error}</p>
                    <button className="btn-primary" onClick={() => navigate('/')}>← Back to Analysis</button>
                </div>
            </div>
        )
    }

    return (
        <div className="dashboard">
            {/* Header */}
            <header className="report-page-header">
                <div>
                    <button className="btn-back" onClick={() => navigate('/')}>← New Analysis</button>
                    <h1>CompeteSense AI</h1>
                    <p className="subtitle">
                        Intelligence Report: <strong>{report.my_company}</strong> vs {report.competitors_analyzed.join(', ')}
                    </p>
                </div>
                <div className="report-id-badge">ID: {reportId}</div>
            </header>

            {/* Stats Bar */}
            <div className="stats-bar">
                <div className="stat" onClick={() => setActiveTab('insights')}>
                    <span className="stat-num">{report.insights.length}</span>
                    <span className="stat-label">Insights</span>
                </div>
                <div className="stat" onClick={() => setActiveTab('trends')}>
                    <span className="stat-num">{report.trends.length}</span>
                    <span className="stat-label">Trends</span>
                </div>
                <div className="stat" onClick={() => setActiveTab('predictions')}>
                    <span className="stat-num">{report.predictions.length}</span>
                    <span className="stat-label">Predictions</span>
                </div>
                <div className="stat" onClick={() => setActiveTab('recommendations')}>
                    <span className="stat-num">{report.recommendations.length}</span>
                    <span className="stat-label">Actions</span>
                </div>
            </div>

            {/* Tab Navigation */}
            <nav className="tab-nav">
                {TABS.map(tab => (
                    <button
                        key={tab.key}
                        className={`tab-btn ${activeTab === tab.key ? 'active' : ''}`}
                        onClick={() => setActiveTab(tab.key)}
                    >
                        {tab.label}
                    </button>
                ))}
            </nav>

            {/* Tab Content */}
            <div className="tab-content">
                {activeTab === 'overview' && <OverviewTab report={report} setActiveTab={setActiveTab} />}
                {activeTab === 'insights' && <InsightsTab data={sectionData.insights || report} />}
                {activeTab === 'trends' && <TrendsTab data={sectionData.trends || report} />}
                {activeTab === 'predictions' && <PredictionsTab data={sectionData.predictions || report} />}
                {activeTab === 'recommendations' && <RecommendationsTab data={sectionData.recommendations || report} />}
            </div>

            {/* Endpoint Info */}
            <div className="card endpoint-info">
                <h4>🔗 API Endpoints for this Report</h4>
                <div className="endpoint-list">
                    <code>GET /api/reports/{reportId}</code>
                    <code>GET /api/reports/{reportId}/insights</code>
                    <code>GET /api/reports/{reportId}/trends</code>
                    <code>GET /api/reports/{reportId}/predictions</code>
                    <code>GET /api/reports/{reportId}/recommendations</code>
                </div>
            </div>
        </div>
    )
}


// ── Overview Tab ──
function OverviewTab({ report, setActiveTab }) {
    const topInsight = report.insights.sort((a, b) => b.final_score - a.final_score)[0]
    const topTrend = report.trends.sort((a, b) => b.strength - a.strength)[0]
    const topPrediction = report.predictions.sort((a, b) => b.confidence - a.confidence)[0]
    const topRec = report.recommendations.sort((a, b) => b.priority - a.priority)[0]

    return (
        <div className="overview-grid">
            <div className="overview-card clickable" onClick={() => setActiveTab('insights')}>
                <h4>💡 Top Insight</h4>
                {topInsight ? (
                    <>
                        <div className="overview-meta">
                            <span className="insight-company">{topInsight.company}</span>
                            <span className={`tag tag-${topInsight.type}`}>{topInsight.type.replace('_', ' ')}</span>
                            <span className="score-badge">{(topInsight.final_score * 100).toFixed(0)}%</span>
                        </div>
                        <p>{topInsight.insight}</p>
                    </>
                ) : <p className="empty">No insights found</p>}
            </div>

            <div className="overview-card clickable" onClick={() => setActiveTab('trends')}>
                <h4>📈 Dominant Trend</h4>
                {topTrend ? (
                    <>
                        <div className="trend-header"><span className="trend-name">{topTrend.pattern}</span><span className="trend-strength">{(topTrend.strength * 100).toFixed(0)}%</span></div>
                        <div className="trend-bar"><div className="trend-bar-fill" style={{ width: `${topTrend.strength * 100}%` }}></div></div>
                        <span className="trend-companies">{topTrend.companies.join(', ')}</span>
                    </>
                ) : <p className="empty">No trends detected</p>}
            </div>

            <div className="overview-card clickable" onClick={() => setActiveTab('predictions')}>
                <h4>🔮 Top Prediction</h4>
                {topPrediction ? (
                    <>
                        <p>{topPrediction.signal}</p>
                        <div className="overview-meta">
                            <span className="confidence-badge" style={{ color: topPrediction.confidence >= 0.7 ? '#22c55e' : '#eab308' }}>
                                {(topPrediction.confidence * 100).toFixed(0)}% confidence
                            </span>
                            {topPrediction.timeframe && <span className="timeframe">⏱ {topPrediction.timeframe}</span>}
                        </div>
                    </>
                ) : <p className="empty">No predictions generated</p>}
            </div>

            <div className="overview-card clickable" onClick={() => setActiveTab('recommendations')}>
                <h4>✅ Top Action</h4>
                {topRec ? (
                    <>
                        <p className="rec-action-text">{topRec.recommendation}</p>
                        <span className="rec-priority-badge" style={{ color: topRec.priority >= 0.7 ? '#22c55e' : '#eab308' }}>
                            Priority: {(topRec.priority * 100).toFixed(0)}%
                        </span>
                    </>
                ) : <p className="empty">No recommendations generated</p>}
            </div>
        </div>
    )
}


// ── Insights Tab ──
function InsightsTab({ data }) {
    const insights = data.insights || []
    return (
        <section className="panel">
            <h3>💡 Insights & Scores</h3>
            <p className="panel-desc">Each insight is scored on Novelty, Impact, Frequency, and Source Weight using a weighted formula.</p>
            <div className="insights-grid">
                {insights.sort((a, b) => b.final_score - a.final_score).map((ins) => (
                    <div key={ins.insight_id} className="insight-card">
                        <div className="insight-header">
                            <span className="insight-company">{ins.company}</span>
                            <span className={`tag tag-${ins.type}`}>{ins.type.replace('_', ' ')}</span>
                            <span className="score-badge">{(ins.final_score * 100).toFixed(0)}%</span>
                        </div>
                        <p className="insight-text">{ins.insight}</p>
                        <div className="score-bars">
                            <div className="score-bar"><span>Novelty</span><div className="bar"><div className="bar-fill" style={{ width: `${ins.novelty * 100}%` }}></div></div><span className="bar-val">{(ins.novelty * 100).toFixed(0)}%</span></div>
                            <div className="score-bar"><span>Impact</span><div className="bar"><div className="bar-fill bar-impact" style={{ width: `${ins.impact * 100}%` }}></div></div><span className="bar-val">{(ins.impact * 100).toFixed(0)}%</span></div>
                            <div className="score-bar"><span>Frequency</span><div className="bar"><div className="bar-fill bar-freq" style={{ width: `${ins.frequency * 100}%` }}></div></div><span className="bar-val">{(ins.frequency * 100).toFixed(0)}%</span></div>
                        </div>
                    </div>
                ))}
            </div>
        </section>
    )
}


// ── Trends Tab ──
function TrendsTab({ data }) {
    const trends = data.trends || []
    return (
        <section className="panel">
            <h3>📈 Market Trends</h3>
            <p className="panel-desc">Insights are grouped by theme using keyword clustering. Strength indicates how dominant a trend is across competitors.</p>
            <div className="trends-grid">
                {trends.sort((a, b) => b.strength - a.strength).map((t) => (
                    <div key={t.trend_id} className="trend-card">
                        <div className="trend-header">
                            <span className="trend-name">{t.pattern}</span>
                            <span className="trend-strength">{(t.strength * 100).toFixed(0)}%</span>
                        </div>
                        <div className="trend-bar"><div className="trend-bar-fill" style={{ width: `${t.strength * 100}%` }}></div></div>
                        <div className="trend-meta">
                            <span>📊 {t.insight_count} insights</span>
                            <span>🏢 {t.companies.join(', ')}</span>
                        </div>
                    </div>
                ))}
            </div>
        </section>
    )
}


// ── Predictions Tab ──
function PredictionsTab({ data }) {
    const predictions = data.predictions || []
    return (
        <section className="panel">
            <h3>🔮 Future Predictions</h3>
            <p className="panel-desc">Generated from observed trends using rule-based templates with confidence adjustment based on trend strength.</p>
            <div className="predictions-list">
                {predictions.sort((a, b) => b.confidence - a.confidence).map((p) => (
                    <div key={p.prediction_id} className="prediction-card">
                        <div className="prediction-confidence">
                            <div className="confidence-circle" style={{
                                background: `conic-gradient(${p.confidence >= 0.7 ? '#22c55e' : p.confidence >= 0.4 ? '#eab308' : '#ef4444'} ${p.confidence * 360}deg, rgba(255,255,255,0.1) 0deg)`
                            }}>
                                <span>{(p.confidence * 100).toFixed(0)}%</span>
                            </div>
                        </div>
                        <div className="prediction-content">
                            <p className="prediction-signal">{p.signal}</p>
                            {p.timeframe && <span className="prediction-time">⏱ {p.timeframe}</span>}
                        </div>
                    </div>
                ))}
            </div>
        </section>
    )
}


// ── Recommendations Tab ──
function RecommendationsTab({ data }) {
    const recs = data.recommendations || []
    return (
        <section className="panel recommendations-panel">
            <h3>✅ Strategic Recommendations</h3>
            <p className="panel-desc">Actionable steps generated from insights and predictions. Each recommendation references specific evidence.</p>
            <div className="recommendations-list">
                {recs.sort((a, b) => b.priority - a.priority).map((rec, i) => (
                    <div key={rec.recommendation_id} className="recommendation-card">
                        <div className="rec-rank">#{i + 1}</div>
                        <div className="rec-content">
                            <p className="rec-action">{rec.recommendation}</p>
                            <p className="rec-reason">{rec.reason}</p>
                            <div className="rec-meta">
                                <span className="rec-priority" style={{
                                    color: rec.priority >= 0.7 ? '#22c55e' : rec.priority >= 0.4 ? '#eab308' : '#94a3b8'
                                }}>
                                    Priority: {(rec.priority * 100).toFixed(0)}%
                                </span>
                                <span className="rec-refs">Based on: {rec.based_on.length} insight(s)</span>
                            </div>
                        </div>
                    </div>
                ))}
            </div>
        </section>
    )
}

export default ReportPage
