import { useState, useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { getReport, getInsights, getRecommendations } from '../api'

const TABS = [
    { key: 'overview', label: '📊 Overview' },
    { key: 'insights', label: '💡 Insights' },
    { key: 'recommendations', label: '✅ Actions' },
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
                    <button className="btn-primary" onClick={() => navigate('/')}>← Back</button>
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
                <div className="stat" onClick={() => setActiveTab('recommendations')}>
                    <span className="stat-num">{report.recommendations.length}</span>
                    <span className="stat-label">Actions</span>
                </div>
                <div className="stat">
                    <span className="stat-num">{report.competitors_analyzed.length}</span>
                    <span className="stat-label">Competitors</span>
                </div>
                <div className="stat">
                    <span className="stat-num" style={{ fontSize: '1.2rem' }}>🤖</span>
                    <span className="stat-label">Gemini Analysis</span>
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
                {activeTab === 'recommendations' && <RecommendationsTab data={sectionData.recommendations || report} />}
            </div>
        </div>
    )
}


// ── Overview Tab (ONLY show Insights and Actions) ──
function OverviewTab({ report, setActiveTab }) {
    const topInsight = report.insights.sort((a, b) => b.final_score - a.final_score)[0]
    const topRec = report.recommendations.sort((a, b) => b.priority - a.priority)[0]

    return (
        <div className="overview-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))' }}>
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
                ) : <p className="empty">No insights generated yet</p>}
            </div>

            <div className="overview-card clickable" onClick={() => setActiveTab('recommendations')}>
                <h4>✅ Top Strategic Action</h4>
                {topRec ? (
                    <>
                        <p className="rec-action-text">{topRec.recommendation}</p>
                        <p className="rec-reason" style={{ fontSize: '0.85rem', color: '#94a3b8', marginTop: '0.5rem' }}>{topRec.reason}</p>
                        <span className="rec-priority-badge" style={{ color: topRec.priority >= 0.7 ? '#22c55e' : '#eab308' }}>
                            Priority: {(topRec.priority * 100).toFixed(0)}%
                        </span>
                    </>
                ) : <p className="empty">No strategic and recommendations generated</p>}
            </div>
        </div>
    )
}


// ── Insights Tab ──
function InsightsTab({ data }) {
    const insights = data.insights || []
    return (
        <section className="panel">
            <h3>💡 Competitive Insights</h3>
            <p className="panel-desc">Powered by Gemini AI. These insights are extracted by comparing recent market data and news against current website positioning.</p>
            <div className="insights-grid">
                {insights.sort((a, b) => b.final_score - a.final_score).map((ins) => (
                    <div key={ins.insight_id} className="insight-card">
                        <div className="insight-header">
                            <span className="insight-company">{ins.company}</span>
                            <span className={`tag tag-${ins.type}`}>{ins.type.replace('_', ' ')}</span>
                            <span className="score-badge">{(ins.final_score * 100).toFixed(0)}%</span>
                        </div>
                        <p className="insight-text">{ins.insight}</p>
                    </div>
                ))}
                {insights.length === 0 && <p className="empty-panel">No insights available to display.</p>}
            </div>
        </section>
    )
}


// ── Recommendations Tab (Actions) ──
function RecommendationsTab({ data }) {
    const recs = data.recommendations || []
    return (
        <section className="panel recommendations-panel">
            <h3>✅ Strategic Actions</h3>
            <p className="panel-desc">Actionable recommendations generated from the competitive intelligence pipeline.</p>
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
                            </div>
                        </div>
                    </div>
                ))}
                {recs.length === 0 && <p className="empty-panel">No actions generated for this report.</p>}
            </div>
        </section>
    )
}

export default ReportPage
