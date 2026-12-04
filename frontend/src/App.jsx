/** Service operations dashboard with usage filters, KPIs, and reliability insights. */

import { useEffect, useMemo, useState } from 'react'
import { Activity, ChevronLeft, ChevronRight, CircleAlert, Clock3, Coins, RefreshCw, Search, Server, TrendingUp, X, Zap } from 'lucide-react'

const number = new Intl.NumberFormat('en-US')
const money = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 })
const compact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 })

/** Format an ISO calendar date for concise dashboard labels. */
const prettyDate = (value) => new Date(`${value}T00:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
const PAGE_SIZE = 10

/** Load dashboard data and render the filters, insight, metrics, chart, and table. */
function App() {
  const [services, setServices] = useState([])
  const [service, setService] = useState('all')
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [page, setPage] = useState(1)
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')

  useEffect(() => {
    fetch('/api/services').then((response) => {
      if (!response.ok) throw new Error('Could not load services')
      return response.json()
    }).then((result) => setServices(result.services)).catch((cause) => setError(cause.message))
  }, [])

  useEffect(() => {
    const timeout = window.setTimeout(() => setDebouncedSearch(search.trim()), 250)
    return () => window.clearTimeout(timeout)
  }, [search])

  useEffect(() => {
    let active = true
    setLoading(true)
    const params = new URLSearchParams({ service })
    if (startDate) params.set('start_date', startDate)
    if (endDate) params.set('end_date', endDate)
    if (debouncedSearch) params.set('q', debouncedSearch)
    fetch(`/api/dashboard?${params.toString()}`)
      .then((response) => {
        if (!response.ok) throw new Error('Could not load dashboard data')
        return response.json()
      })
      .then((result) => { if (active) { setData(result); setError('') } })
      .catch((cause) => { if (active) setError(cause.message) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [service, startDate, endDate, debouncedSearch])

  const rows = data?.daily ?? []
  const pageCount = Math.max(1, Math.ceil(rows.length / PAGE_SIZE))
  const currentPage = Math.min(page, pageCount)
  const visibleRows = rows.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE)
  const firstVisibleRow = rows.length ? (currentPage - 1) * PAGE_SIZE + 1 : 0
  const lastVisibleRow = Math.min(currentPage * PAGE_SIZE, rows.length)
  const metrics = data?.metrics
  const dailyRollup = useMemo(() => {
    const grouped = new Map()
    rows.forEach((row) => {
      const point = grouped.get(row.date) ?? { date: row.date, requests: 0, errors: 0, costUsd: 0 }
      point.requests += row.requests
      point.errors += row.errors
      point.costUsd += row.costUsd
      grouped.set(row.date, point)
    })
    return [...grouped.values()].sort((a, b) => a.date.localeCompare(b.date))
  }, [rows])

  const maxRequests = Math.max(1, ...dailyRollup.map((day) => day.requests))
  const titleService = service === 'all' ? 'All services' : service

  return (
    <main className="shell">
      <header className="topbar">
        <div className="brand" aria-label="Service operations"><span className="brand-mark"><Activity size={19} /></span><span>Northstar<span className="brand-light"> / operations</span></span></div>
        <div className="top-right"><span className="live-dot" />Daily snapshot <span className="top-divider" />{data?.daysInPeriod ?? 30} days in view</div>
      </header>

      <section className="intro" id="top">
        <div><div className="eyebrow"><span className="eyebrow-line" />OPERATIONS OVERVIEW</div><h1>Service health, at a glance.</h1><p className="subtitle">Usage, reliability and spend across your infrastructure.</p></div>
      </section>

      <section className="filter-toolbar" aria-label="Dashboard filters">
        <label className="filter"><span>Service</span><span className="select-wrap"><Server size={16} /><select value={service} onChange={(event) => { setPage(1); setService(event.target.value) }} aria-label="Filter by service"><option value="all">All services</option>{services.map((name) => <option key={name} value={name}>{name}</option>)}</select><span className="chevron">⌄</span></span></label>
        <label className="date-filter"><span>From</span><input type="date" value={startDate} max={endDate || undefined} onChange={(event) => { setPage(1); setStartDate(event.target.value) }} aria-label="Start date" /></label>
        <label className="date-filter"><span>To</span><input type="date" value={endDate} min={startDate || undefined} onChange={(event) => { setPage(1); setEndDate(event.target.value) }} aria-label="End date" /></label>
        <label className="search-box"><Search size={16} /><input type="search" value={search} onChange={(event) => { setPage(1); setSearch(event.target.value) }} placeholder="Search service or region" aria-label="Search service or region" /></label>
        <button className="clear-filters" type="button" onClick={() => { setPage(1); setService('all'); setStartDate(''); setEndDate(''); setSearch('') }}><X size={14} />Clear</button>
      </section>

      {error && <div className="error-banner"><CircleAlert size={18} />{error}. Check that the API is running and try refreshing.</div>}

      <section className="kpi-grid" aria-label="Key metrics">
        <MetricCard icon={<Zap size={17} />} label="TOTAL REQUESTS" value={metrics ? compact.format(metrics.requests) : '—'} detail={metrics ? `${number.format(metrics.requests)} requests in period` : 'Loading usage'} accent="blue" loading={loading} />
        <MetricCard icon={<Activity size={17} />} label="ERROR RATE" value={metrics?.errorRate == null ? '—' : `${(metrics.errorRate * 100).toFixed(2)}%`} detail={metrics ? `${number.format(metrics.errors)} errors recorded` : 'Loading reliability'} accent="orange" loading={loading} />
        <MetricCard icon={<Coins size={17} />} label="TOTAL SPEND" value={metrics ? money.format(metrics.costUsd) : '—'} detail={metrics ? `${data.periodStart} — ${data.periodEnd}` : 'Loading spend'} accent="green" loading={loading} />
      </section>

      {data?.insight && <aside className="insight-banner"><span className="insight-icon"><TrendingUp size={18} /></span><div><div className="insight-label">SERVICE NEEDS A LOOK</div><strong>{data.insight.service} error rate is trending up</strong><p>{(data.insight.previousErrorRate * 100).toFixed(2)}% ({prettyDate(data.insight.previousStart)}–{prettyDate(data.insight.previousEnd)}) → {(data.insight.recentErrorRate * 100).toFixed(2)}% ({prettyDate(data.insight.recentStart)}–{prettyDate(data.insight.recentEnd)}), up {data.insight.changePercentagePoints.toFixed(2)} percentage points.</p></div></aside>}

      <section className="panel trend-panel">
        <div className="panel-heading"><div><div className="panel-title">Request volume</div><div className="panel-subtitle">Daily total · {titleService}</div></div><div className="legend"><span className="legend-dot" />Requests <span className="trend-period"><Clock3 size={14} />{data?.daysInPeriod ?? 30} days</span></div></div>
        <div className="chart" role="img" aria-label="Bar chart of daily requests over the selected period">
          {dailyRollup.map((day) => <div className="bar-column" key={day.date} title={`${prettyDate(day.date)} · ${number.format(day.requests)} requests`}><div className="bar-value">{compact.format(day.requests)}</div><div className="bar-track"><div className="bar" style={{ height: `${Math.max(4, day.requests / maxRequests * 100)}%` }} /></div><span className="bar-label">{prettyDate(day.date)}</span></div>)}
          {!dailyRollup.length && <div className="empty-chart">{loading ? 'Loading daily usage…' : 'No usage found for this selection.'}</div>}
        </div>
      </section>

      <section className="panel table-panel">
        <div className="panel-heading table-heading"><div><div className="panel-title">Daily service breakdown</div><div className="panel-subtitle">A closer look at usage and reliability by day</div></div><span className="row-count">{rows.length} records</span></div>
        <div className="table-scroll"><table><thead><tr><th>DATE</th><th>SERVICE</th><th className="numeric">REQUESTS</th><th className="numeric">ERRORS</th><th className="numeric">ERROR RATE</th><th className="numeric">P95 LATENCY</th><th className="numeric">COST</th></tr></thead>
          <tbody>{visibleRows.map((row) => <tr key={`${row.date}-${row.service}`}><td className="date-cell">{prettyDate(row.date)} <span>{row.date.slice(0, 4)}</span></td><td><span className="service-name"><i />{row.service}</span></td><td className="numeric">{number.format(row.requests)}</td><td className="numeric">{number.format(row.errors)}</td><td className="numeric"><span className={`rate ${row.errorRate > 0.01 ? 'rate-warn' : ''}`}>{row.errorRate == null ? '—' : `${(row.errorRate * 100).toFixed(2)}%`}</span></td><td className="numeric">{row.p95Ms == null ? <span className="muted">—</span> : <>{number.format(row.p95Ms)} <span className="unit">ms</span></>}</td><td className="numeric">{money.format(row.costUsd)}{row.excludedCostRows > 0 && <span className="cost-flag" title="Negative source cost excluded from totals"><CircleAlert size={13} /></span>}</td></tr>)}
            {!rows.length && <tr><td colSpan="7" className="empty-table">{loading ? 'Loading records…' : 'No records to show.'}</td></tr>}
          </tbody></table></div>
        <div className="table-foot"><span><i className="foot-dot" />Showing {firstVisibleRow}–{lastVisibleRow} of {rows.length} daily service records</span><span>Latency shows the highest reported regional p95 for each day</span></div>
        {rows.length > PAGE_SIZE && <nav className="pagination" aria-label="Daily service table pages"><button type="button" onClick={() => setPage((value) => Math.max(1, value - 1))} disabled={currentPage === 1} aria-label="Previous page"><ChevronLeft size={15} />Previous</button><span>Page <strong>{currentPage}</strong> of {pageCount}</span><button type="button" onClick={() => setPage((value) => Math.min(pageCount, value + 1))} disabled={currentPage === pageCount} aria-label="Next page">Next<ChevronRight size={15} /></button></nav>}
      </section>

      <footer><span>Northstar Operations</span><span><RefreshCw size={12} />Data snapshot: {data?.periodStart ?? '—'} to {data?.periodEnd ?? '—'}</span></footer>
    </main>
  )
}

/** Render a single labeled dashboard KPI card. */
function MetricCard({ icon, label, value, detail, accent, loading }) {
  return <article className={`metric-card ${accent}`}><div className="metric-top"><span className="metric-label">{label}</span><span className="metric-icon">{icon}</span></div><div className={`metric-value ${loading ? 'value-loading' : ''}`}>{value}</div><div className="metric-detail">{detail}</div></article>
}

export default App
