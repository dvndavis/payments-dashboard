import streamlit as st
import sqlite3
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

st.set_page_config(
    page_title="Devin Davis — Analytics Portfolio",
    page_icon="📊",
    layout="wide"
)

# ── Load data ──────────────────────────────────────────────
@st.cache_data
def load_payments_data():
    conn = sqlite3.connect("payments.db")
    fraud_by_category = pd.read_sql_query("""
        SELECT m.category,
            COUNT(*) AS total_transactions,
            SUM(t.is_fraud) AS fraud_count,
            ROUND(AVG(t.is_fraud) * 100, 2) AS fraud_rate_pct,
            ROUND(SUM(CASE WHEN t.is_fraud = 1 THEN t.amount ELSE 0 END), 2) AS total_fraud_exposure
        FROM transactions t
        JOIN merchants m ON t.merchant_id = m.merchant_id
        GROUP BY m.category
        ORDER BY fraud_rate_pct DESC
    """, conn)

    settlement = pd.read_sql_query("""
        SELECT payment_rail,
            ROUND(AVG(settlement_delay_minutes), 1) AS avg_delay_minutes,
            COUNT(*) AS total_settled
        FROM transactions
        WHERE status = 'approved' AND settlement_delay_minutes IS NOT NULL
        GROUP BY payment_rail
        ORDER BY avg_delay_minutes ASC
    """, conn)

    declines = pd.read_sql_query("""
        SELECT payment_rail, decline_reason, COUNT(*) AS total_declines
        FROM transactions
        WHERE status = 'declined'
        GROUP BY payment_rail, decline_reason
        ORDER BY total_declines DESC
    """, conn)

    rail_perf = pd.read_sql_query("""
        SELECT payment_rail,
            ROUND(AVG(CASE WHEN status = 'approved' THEN 1.0 ELSE 0 END) * 100, 2) AS approval_rate_pct,
            ROUND(AVG(is_fraud) * 100, 2) AS fraud_rate_pct,
            ROUND(SUM(CASE WHEN status = 'approved' THEN amount ELSE 0 END), 2) AS total_volume
        FROM transactions
        GROUP BY payment_rail
    """, conn)
    conn.close()
    return fraud_by_category, settlement, declines, rail_perf

@st.cache_data
def load_leads_data():
    conn = sqlite3.connect("leads.db")
    scored = pd.read_sql_query("""
        SELECT l.lead_id, l.contact_name, l.contact_title,
            c.name AS company, c.industry, c.size,
            l.lead_source, l.lifecycle_stage,
            l.estimated_deal_size, l.has_responded, l.days_in_stage,
            CASE c.industry
                WHEN 'payments' THEN 35 WHEN 'fintech' THEN 33
                WHEN 'banking' THEN 30 WHEN 'lending' THEN 27
                WHEN 'insurance' THEN 24 WHEN 'wealth_mgmt' THEN 20
                WHEN 'retail' THEN 10 WHEN 'healthcare' THEN 8
                WHEN 'manufacturing' THEN 5 ELSE 3
            END +
            CASE c.size
                WHEN '201-500' THEN 25 WHEN '501-1000' THEN 23
                WHEN '51-200' THEN 18 WHEN '1000+' THEN 15
                WHEN '11-50' THEN 10 ELSE 5
            END +
            CASE l.lead_source
                WHEN 'referral' THEN 20 WHEN 'inbound_form' THEN 16
                WHEN 'conference' THEN 14 WHEN 'partner' THEN 12
                WHEN 'linkedin' THEN 8 WHEN 'cold_outreach' THEN 5
                ELSE 3
            END +
            CASE l.has_responded WHEN 1 THEN 10 ELSE 0 END +
            MIN(ROUND(l.estimated_deal_size / 6000.0), 10) AS icp_score
        FROM leads l
        JOIN companies c ON l.company_id = c.company_id
        WHERE l.lifecycle_stage NOT IN ('closed_won', 'closed_lost')
    """, conn)

    source_roi = pd.read_sql_query("""
        SELECT lead_source,
            COUNT(*) AS total_leads,
            ROUND(AVG(has_responded) * 100, 1) AS response_rate_pct,
            ROUND(AVG(estimated_deal_size), 0) AS avg_deal_size
        FROM leads
        GROUP BY lead_source
        ORDER BY response_rate_pct DESC
    """, conn)

    velocity = pd.read_sql_query("""
        SELECT lifecycle_stage,
            COUNT(*) AS leads_in_stage,
            ROUND(AVG(days_in_stage), 1) AS avg_days,
            SUM(CASE WHEN days_in_stage > 30 THEN 1 ELSE 0 END) AS stalled
        FROM leads
        WHERE lifecycle_stage NOT IN ('closed_won', 'closed_lost')
        GROUP BY lifecycle_stage
        ORDER BY CASE lifecycle_stage
            WHEN 'new' THEN 1 WHEN 'contacted' THEN 2
            WHEN 'qualified' THEN 3 WHEN 'demo_scheduled' THEN 4
            WHEN 'proposal' THEN 5 ELSE 6 END
    """, conn)
    conn.close()
    return scored, source_roi, velocity

# ── Sidebar ────────────────────────────────────────────────
st.sidebar.title("Devin Davis")
st.sidebar.caption("Analytics Portfolio")
st.sidebar.markdown("---")
page = st.sidebar.radio(
    "Select project",
    ["Payments Fraud Analysis", "GTM Pipeline Analysis"]
)
st.sidebar.markdown("---")
st.sidebar.markdown("[GitHub](https://github.com/dvndavis) · [LinkedIn](https://linkedin.com/in/dvndavis)")

# ── Page 1: Payments ───────────────────────────────────────
if page == "Payments Fraud Analysis":
    fraud_by_cat, settlement, declines, rail_perf = load_payments_data()

    st.title("Payments Fraud Analysis")
    st.caption("Synthetic dataset · 10,000 transactions · 200 merchants · 5 payment rails")
    st.markdown("---")

    # KPI row
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Transactions", "10,000")
    col2.metric("Overall Fraud Rate", "3.03%")
    col3.metric("Total Fraud Exposure", "$398,175")
    col4.metric("Projected Chargeback Cost", "$457,901")

    st.markdown("---")

    # Fraud by category
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Fraud rate by merchant category")
        fig = px.bar(
            fraud_by_cat,
            x="fraud_rate_pct",
            y="category",
            orientation="h",
            color="fraud_rate_pct",
            color_continuous_scale="Reds",
            labels={"fraud_rate_pct": "Fraud rate (%)", "category": ""},
        )
        fig.update_layout(coloraxis_showscale=False, height=350)
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.subheader("Total fraud exposure by category")
        fig = px.bar(
            fraud_by_cat.sort_values("total_fraud_exposure", ascending=True),
            x="total_fraud_exposure",
            y="category",
            orientation="h",
            color="total_fraud_exposure",
            color_continuous_scale="Oranges",
            labels={"total_fraud_exposure": "Exposure ($)", "category": ""},
        )
        fig.update_layout(coloraxis_showscale=False, height=350)
        st.plotly_chart(fig, use_container_width=True)

    st.info("💡 Travel has a mid-tier fraud rate but accounts for 55.6% of total dollar exposure — driven by avg transaction values of $2,591.")

    st.markdown("---")

    # Settlement latency
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Settlement latency by payment rail")
        fig = px.bar(
            settlement,
            x="payment_rail",
            y="avg_delay_minutes",
            color="payment_rail",
            labels={"avg_delay_minutes": "Avg delay (minutes)", "payment_rail": ""},
        )
        fig.update_layout(showlegend=False, height=350)
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.subheader("Approval rate vs fraud rate by rail")
        fig = px.scatter(
            rail_perf,
            x="approval_rate_pct",
            y="fraud_rate_pct",
            text="payment_rail",
            size="total_volume",
            labels={
                "approval_rate_pct": "Approval rate (%)",
                "fraud_rate_pct": "Fraud rate (%)"
            },
        )
        fig.update_traces(textposition="top center")
        fig.update_layout(height=350)
        st.plotly_chart(fig, use_container_width=True)

    st.info("💡 RTP settles in 5.5 minutes on average vs 1,500+ minutes for card rails — zero transactions delayed over 24 hours.")

# ── Page 2: GTM Pipeline ───────────────────────────────────
else:
    scored, source_roi, velocity = load_leads_data()

    def get_segment(score):
        if score >= 75:   return "A — Hot"
        elif score >= 55: return "B — Warm"
        elif score >= 35: return "C — Cool"
        else:             return "D — Low fit"

    scored["segment"] = scored["icp_score"].apply(get_segment)

    st.title("GTM Pipeline Analysis")
    st.caption("Synthetic dataset · 500 leads · 300 companies · 6 reps")
    st.markdown("---")

    # KPI row
    hot  = scored[scored["segment"] == "A — Hot"]
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Active Leads", len(scored))
    col2.metric("Hot Leads (A)", len(hot))
    col3.metric("Hot Pipeline Value", f"${int(hot['estimated_deal_size'].sum()):,}")
    col4.metric("Stalled Leads", int((scored["days_in_stage"] > 30).sum()))

    st.markdown("---")

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Lead segment distribution")
        seg_counts = scored["segment"].value_counts().reset_index()
        seg_counts.columns = ["segment", "count"]
        fig = px.pie(
            seg_counts,
            names="segment",
            values="count",
            color_discrete_sequence=px.colors.sequential.RdBu
        )
        fig.update_layout(height=350)
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.subheader("ICP score distribution")
        fig = px.histogram(
            scored,
            x="icp_score",
            nbins=20,
            color_discrete_sequence=["#636EFA"],
            labels={"icp_score": "ICP Score", "count": "Leads"}
        )
        fig.update_layout(height=350)
        st.plotly_chart(fig, use_container_width=True)

    st.markdown("---")

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Pipeline velocity — avg days in stage")
        fig = px.bar(
            velocity,
            x="lifecycle_stage",
            y="avg_days",
            color="stalled",
            color_continuous_scale="Reds",
            labels={"avg_days": "Avg days", "lifecycle_stage": "", "stalled": "Stalled leads"},
        )
        fig.update_layout(height=350)
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.subheader("Source ROI — response rate vs avg deal size")
        fig = px.scatter(
            source_roi,
            x="response_rate_pct",
            y="avg_deal_size",
            text="lead_source",
            size="total_leads",
            color="response_rate_pct",
            color_continuous_scale="Greens",
            labels={
                "response_rate_pct": "Response rate (%)",
                "avg_deal_size": "Avg deal size ($)"
            }
        )
        fig.update_traces(textposition="top center")
        fig.update_layout(coloraxis_showscale=False, height=350)
        st.plotly_chart(fig, use_container_width=True)

    st.info("💡 Referral produces 3.2x more expected value than cold outreach ($38k vs $12k per lead). Top 10 hot leads shown below.")

    st.markdown("---")
    st.subheader("Top 10 leads to contact today")
    top10 = scored.sort_values("icp_score", ascending=False).head(10)[
        ["lead_id", "contact_name", "company", "industry", "size", "lead_source", "icp_score", "segment"]
    ]
    st.dataframe(top10, use_container_width=True, hide_index=True)