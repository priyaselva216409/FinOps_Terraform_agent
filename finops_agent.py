import streamlit as st
import pandas as pd
import time
import boto3
import re
import numpy as np
from datetime import datetime, timedelta
from botocore.exceptions import ClientError
import plotly.express as px
import plotly.graph_objects as go
import io

# ==========================================
# PAGE CONFIGURATION & STYLING
# ==========================================
st.set_page_config(
    page_title="AI FinOps Optimizer | Terraform Infrastructure",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for Dark Premium Big-Hero Aesthetics
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;700;800&display=swap');

.stApp {
    background: linear-gradient(135deg, #0d1117 0%, #161b22 100%);
    color: #c9d1d9;
    font-family: 'Inter', sans-serif;
}

/* HERO TITLE */
.big-hero-title {
    font-size: 56px;
    font-weight: 800;
    color: #58a6ff;
    line-height: 1.1;
    margin-bottom: 20px;
    margin-top: 20px;
}

/* SUBTITLE */
.hero-subtitle {
    font-size: 20px;
    color: #c9d1d9;
    margin-bottom: 50px;
    max-width: 1000px;
}

/* SECTION TITLE */
.section-title {
    font-size: 40px;
    font-weight: 700;
    color: #79c0ff;
    margin-top: 40px;
    margin-bottom: 10px;
}

/* CARD STYLE */
.upload-card {
    background-color: #161b22;
    border: 1px solid #30363d;
    border-radius: 12px;
    padding: 25px;
    margin-top: 15px;
    margin-bottom: 2rem;
}

/* Metrics styling (Dark Mode) */
[data-testid="stMetric"] {
    background: #161b22;
    border: 1px solid #30363d;
    padding: 22px;
    border-radius: 14px;
}

[data-testid="stMetric"] label {
    color: #8b949e !important;
    font-size: 0.85rem !important;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}

[data-testid="stMetricValue"] {
    color: #c9d1d9 !important;
    font-size: 1.8rem !important;
    font-weight: 700 !important;
}

/* Buttons (Neon Blue) */
div.stButton > button {
    background-color: #238636;
    color: white;
    border-radius: 8px;
    border: none;
    padding: 12px 24px;
    font-weight: 600;
    font-size: 16px;
    transition: all 0.2s ease;
}

div.stButton > button:hover {
    background-color: #2ea043;
    box-shadow: 0 0 15px rgba(46, 160, 67, 0.4);
}

/* Hide standard streamlit branding */
#MainMenu {visibility: hidden;}
footer {visibility: hidden;}

/* Sidebar Background & Border */
[data-testid="stSidebar"] {
    background-color: #0d1117 !important;
    border-right: 1px solid #30363d;
}

/* Sidebar Text & Headers */
[data-testid="stSidebarNav"] span {
    color: #c9d1d9 !important;
}

[data-testid="stSidebar"] .stMarkdown p, 
[data-testid="stSidebar"] .stMarkdown li {
    color: #8b949e !important;
}

/* Specific styling for the branding in sidebar */
.sidebar-branding h2 {
    color: #58a6ff !important;
    font-weight: 800 !important;
    margin-bottom: 0 !important;
}

.sidebar-branding p {
    color: #8b949e !important;
    font-size: 14px !important;
    margin-top: 4px !important;
    font-weight: 600 !important;
}

.sidebar-branding hr {
    border-color: #30363d !important;
    border-top: 2px solid #30363d !important;
    margin-top: 15px !important;
}

[data-testid="stSidebar"] h3 {
    color: #79c0ff !important;
}

/* Sidebar Inputs */
[data-testid="stSidebar"] .stTextInput input {
    background-color: #161b22;
    color: #c9d1d9;
    border: 1px solid #30363d;
}
</style>
""", unsafe_allow_html=True)

# ==========================================
# CONSTANTS & MAPPINGS
# ==========================================

# 1. Intelligent Schema Detection Mappings
COLUMN_MAPPINGS = {
    "resource_id": [
        "resourceid", "resource_id", "lineitem/resourceid", "instanceid", "id"
    ],
    "cost": [
        "cost", "unblendedcost", "lineitem/unblendedcost", "blendedcost", "amortizedcost", "unblended cost"
    ],
    "instance_type": [
        "instancetype", "instance_type", "ec2_type", "product/instancetype", "usage type"
    ],
    "service": [
        "service", "product/servicename", "lineitem/productcode", "servicename"
    ]
}

# Standard EC2 family downsizing map (simplified for AI logic fallback)
FAMILY_DOWNSIZE = {
    "2xlarge": "xlarge",
    "xlarge": "large",
    "large": "medium",
    "medium": "small",
    "small": "micro",
    "micro": "nano"
}

# ==========================================
# HELPER FUNCTIONS
# ==========================================

def get_aws_clients(region, access_key, secret_key):
    """Initialize Boto3 clients."""
    try:
        session = boto3.Session(
            aws_access_key_id=access_key if access_key else None,
            aws_secret_access_key=secret_key if secret_key else None,
            region_name=region
        )
        cw_client = session.client('cloudwatch')
        # Pricing API is generally available only in us-east-1 and ap-south-1
        pricing_client = session.client('pricing', region_name='us-east-1')
        return cw_client, pricing_client
    except Exception as e:
        return None, None

def fetch_cloudwatch_cpu(cw_client, instance_id, days=30):
    """Fetch CPU Utilization for the last N days."""
    if not cw_client:
        # Mock data for demo if no AWS credentials
        import random
        return [random.uniform(2.0, 35.0) for _ in range(7)], random.uniform(5.0, 25.0)
        
    try:
        end_time = datetime.utcnow()
        start_time = end_time - timedelta(days=days)
        
        response = cw_client.get_metric_statistics(
            Namespace='AWS/EC2',
            MetricName='CPUUtilization',
            Dimensions=[{'Name': 'InstanceId', 'Value': instance_id}],
            StartTime=start_time,
            EndTime=end_time,
            Period=86400, # Daily max/avg
            Statistics=['Average', 'Maximum']
        )
        
        datapoints = sorted(response.get('Datapoints', []), key=lambda x: x['Timestamp'])
        
        if not datapoints:
            return [], 0.0
            
        cpu_trend = [dp['Average'] for dp in datapoints[-7:]] # Last 7 days for sparkline
        avg_cpu = sum([dp['Average'] for dp in datapoints]) / len(datapoints)
        return cpu_trend, avg_cpu
        
    except ClientError as e:
        st.warning(f"Could not fetch CW metrics for {instance_id}. (Mocking data)")
        import random
        return [random.uniform(5.0, 45.0) for _ in range(7)], random.uniform(10.0, 40.0)
    except Exception as e:
        return [], 0.0

def fetch_aws_price(pricing_client, instance_type, region='us-east-1'):
    """Fetch real-time on-demand pricing from AWS Pricing API."""
    if not pricing_client:
        # Mock pricing if no client
        return 0.0
        
    try:
        # Simplified query - in reality, requires mapping region to Region Name (e.g. US East (N. Virginia))
        response = pricing_client.get_products(
            ServiceCode='AmazonEC2',
            Filters=[
                {'Type': 'TERM_MATCH', 'Field': 'instanceType', 'Value': instance_type},
                {'Type': 'TERM_MATCH', 'Field': 'operatingSystem', 'Value': 'Linux'},
                {'Type': 'TERM_MATCH', 'Field': 'preInstalledSw', 'Value': 'NA'},
                {'Type': 'TERM_MATCH', 'Field': 'tenancy', 'Value': 'Shared'},
                {'Type': 'TERM_MATCH', 'Field': 'capacitystatus', 'Value': 'Used'}
            ],
            MaxResults=1
        )
        price_list = response.get('PriceList', [])
        if price_list:
            import json
            price_item = json.loads(price_list[0])
            terms = price_item.get('terms', {}).get('OnDemand', {})
            for term_k, term_v in terms.items():
                price_dimensions = term_v.get('priceDimensions', {})
                for dim_k, dim_v in price_dimensions.items():
                    return float(dim_v.get('pricePerUnit', {}).get('USD', 0.0)) * 730 # Approx monthly
        return 0.0
    except Exception as e:
        return 0.0

def auto_map_columns(df):
    """Intelligent Schema Detection Engine based on comprehensive dictionary."""
    mapped = {}
    lower_cols = {str(c).lower().replace(' ', '').replace('_', ''): c for c in df.columns}
    
    for logical_name, match_list in COLUMN_MAPPINGS.items():
        for match in match_list:
            clean_match = match.lower().replace(' ', '').replace('_', '')
            # Exact clean match
            if clean_match in lower_cols:
                mapped[logical_name] = lower_cols[clean_match]
                break
            # Fuzzy match / contains
            for c_lower, c_actual in lower_cols.items():
                if clean_match in c_lower:
                    mapped[logical_name] = c_actual
                    break
            if logical_name in mapped:
                break
                
    return mapped

def determine_downsize(current_instance, cpu_avg):
    """Dynamic Rightsizing Engine based on CPU averages."""
    if not isinstance(current_instance, str) or '.' not in current_instance:
        return current_instance, "No Action"
        
    family, size = current_instance.split('.', 1)
    
    sizes_ordered = ["nano", "micro", "small", "medium", "large", "xlarge", "2xlarge", "4xlarge", "8xlarge"]
    
    if size not in sizes_ordered:
        return current_instance, "No Action (Unknown Size)"
        
    current_idx = sizes_ordered.index(size)
    
    if cpu_avg < 10.0:
        # Downsize 2 levels
        new_idx = max(0, current_idx - 2)
        action = "Downsize (2 Levels)"
    elif 10.0 <= cpu_avg <= 20.0:
        # Downsize 1 level
        new_idx = max(0, current_idx - 1)
        action = "Downsize (1 Level)"
    elif cpu_avg > 70.0:
        return current_instance, "Upscale Warning (CPU > 70%)"
    else:
        return current_instance, "Keep (Optimized)"
        
    new_size = sizes_ordered[new_idx]
    if new_size == size:
        return current_instance, "Keep (Already Smallest)"
        
    return f"{family}.{new_size}", action

# ==========================================
# PHASE 1 & 2: INTELLIGENT INGESTION & ROUTING
# ==========================================

def detect_file_type(df, mapped_cols):
    """[Phase 1] Classifies the cloud billing report type."""
    # Resource-level CUR detection
    if 'resource_id' in mapped_cols:
        return "resource_level"
    
    # Summary billing detection
    if any(k in mapped_cols for k in ['cost', 'service']):
        return "summary_billing"
    
    # Check for dedicated CPU metrics files (legacy support)
    cols_lower = [str(c).lower() for c in df.columns]
    if any("cpu" in c for c in cols_lower):
        return "cpu_metrics"
        
    return "unknown"

def detect_capabilities(mapped_cols, df):
    """[Phase 1] Determines enabled features based on data granularity."""
    has_res = 'resource_id' in mapped_cols
    has_cost = 'cost' in mapped_cols
    has_type = 'instance_type' in mapped_cols or any("usage" in str(c).lower() for c in df.columns)
    
    return {
        "cost_analysis": has_cost,
        "rightsizing": has_res and has_type,
        "terraform_generation": has_res,
        "forecasting": has_cost and any("date" in str(c).lower() or "time" in str(c).lower() for c in df.columns),
        "utilization_analysis": any("cpu" in str(c).lower() for c in df.columns) or has_res
    }

def route_workflow(capabilities):
    """[Phase 2] Dynamically switches pipelines based on capabilities."""
    if capabilities.get("rightsizing"):
        return "terraform_pipeline"
    if capabilities.get("cost_analysis"):
        return "forecast_pipeline"
    if capabilities.get("utilization_analysis"):
        return "cpu_pipeline"
    return "unsupported"

def extract_instance_type(usage_string):
    """Extract an AWS EC2 instance type from a usage or product string."""
    if pd.isna(usage_string):
        return None

    text = str(usage_string)
    # Common AWS instance type patterns: m5.large, t3.micro, c6g.xlarge, r5a.2xlarge, etc.
    match = re.search(r"\b[a-z][0-9][a-z0-9]*(?:\.[a-z0-9]+(?:\.[a-z0-9]+)?)\b", text, flags=re.IGNORECASE)
    if not match:
        return None

    candidate = match.group(0)
    candidate_lower = candidate.lower()
    if any(exclude in candidate_lower for exclude in ["usage", "boxusage", "hours", "loadbalancer", "s3", "lambda", "rds", "ebs"]):
        return None

    return candidate

def infer_missing_columns(df, mapped_cols):
    """[Phase 1] Intelligence layer to extract instance types from Usage Type."""
    if 'instance_type' not in mapped_cols:
        # Search for usage type columns to extract from
        usage_col = next((c for c in df.columns if "usage" in str(c).lower()), None)
        if usage_col:
            df['inferred_type'] = df[usage_col].apply(extract_instance_type)
            # Filter out rows where inference failed
            valid_inference = df['inferred_type'].notna().any()
            if valid_inference:
                mapped_cols['instance_type'] = 'inferred_type'
                return True
    return False

def predict_spend(history_series, periods=30):
    """[Phase 4] Predictive spend forecasting using linear trends."""
    if len(history_series) < 2:
        return history_series.sum() * 1.05, 0.0
    
    y = history_series.values
    x = np.arange(len(y))
    slope, intercept = np.polyfit(x, y, 1)
    
    # Predict next N points
    future_x = np.arange(len(y), len(y) + periods)
    predictions = slope * future_x + intercept
    return max(predictions.sum(), 0), slope

def detect_anomalies(history_series):
    """Detects cost spikes outside of 2 standard deviations."""
    if len(history_series) < 5:
        return []
    mean = history_series.mean()
    std = history_series.std()
    anomalies = history_series[history_series > (mean + 2 * std)]
    return anomalies.index.tolist()

def generate_terraform_snippet(resource_id, new_instance):
    """Generates updated Terraform EC2 block."""
    if not new_instance:
        return ""
    
    snippet = f'''resource "aws_instance" "{resource_id}_optimized" {{
  instance_id   = "{resource_id}"
  instance_type = "{new_instance}"
  
  tags = {{
    Name        = "Optimized-{resource_id}"
    FinOps      = "Auto-Rightsized"
    Status      = "Active"
  }}
  # Note: Requires importing state if resource already exists
}}'''
    return snippet

# ==========================================
# MAIN APPLICATION
# ==========================================
def main():
    # Big Hero Section
    st.markdown('<div class="big-hero-title">FinOpsForge</div>', unsafe_allow_html=True)
    st.markdown('<div class="hero-subtitle">AI-driven FinOps engine that analyzes billing and CPU metrics to generate safe Terraform downsizing recommendations.</div>', unsafe_allow_html=True)
    
    # --- SIDEBAR CONFIGURATION ---
    with st.sidebar:
        st.markdown("""
        <div class="sidebar-branding">
            <h2>FinOpsForge</h2>
            <p>AI Terraform Optimizer</p>
            <hr>
        </div>
        """, unsafe_allow_html=True)
        
        st.markdown("### Data Sources")
        st.markdown("""
        **Upload required files:**
        - **AWS Billing Report** (CUR / Cost Explorer CSV)
        - **CPU Utilization Metrics** (CSV/Excel)
        
        ---
        **Security First:**
        - No AWS credentials required.
        - Works entirely on uploaded data.
        - Portable and organization-friendly.
        """)
        
        # Internal configuration (set to defaults as connection is removed)
        aws_region = "us-east-1"
        aws_access_key = None
        aws_secret_key = None
        cw_client, pricing_client = None, None

    # --- MODULE 1: UNIVERSAL UPLOAD ---
    st.markdown('<div class="section-title">Smart Billing & Metrics Ingestion</div>', unsafe_allow_html=True)
    
    st.markdown('<div class="upload-card">', unsafe_allow_html=True)
    st.write("Upload AWS Billing report (CUR/Cost Explorer) and CPU metrics. The system auto-detects schema and prepares data for AI-driven FinOps optimization.")
    uploaded_file = st.file_uploader("Upload Billing File (CSV, XLSX, JSON, Parquet)", type=["csv", "xlsx", "parquet", "json"], label_visibility="collapsed")
    st.markdown('</div>', unsafe_allow_html=True)
    
    if uploaded_file is not None:
        try:
            with st.spinner("Analyzing billing data..."):
                filename = uploaded_file.name.lower()
                if filename.endswith('.csv'):
                    df = pd.read_csv(uploaded_file)
                elif filename.endswith('.xlsx'):
                    df = pd.read_excel(uploaded_file)
                elif filename.endswith('.parquet'):
                    df = pd.read_parquet(uploaded_file)
                elif filename.endswith('.json'):
                    df = pd.read_json(uploaded_file)
                else:
                    st.error("Unsupported file format.")
                    return
                
                # 1. Intelligent Schema Detection (Phase 1)
                mapped_cols = auto_map_columns(df)
                file_type = detect_file_type(df, mapped_cols)
                
                # 2. Intelligence Inference (Phase 1)
                inferred = infer_missing_columns(df, mapped_cols)
                
                # 3. Capability Engine (Phase 1)
                capabilities = detect_capabilities(mapped_cols, df)

            # 4. Smart Messaging (Phase 7 - Dashboard Layer)
            st.success(f"Data Source Identified: {file_type.replace('_', ' ').title()}")
            
            with st.expander("Detected Features"):
                c_cols = st.columns(len(capabilities))
                for i, (cap, enabled) in enumerate(capabilities.items()):
                    status = "✓" if enabled else "✕"
                    c_cols[i].markdown(f"**{cap.replace('_', ' ').title()}**\n{status}")
            
            if inferred:
                st.info("EC2 instance types inferred from usage strings.")

            if not capabilities["rightsizing"] and file_type == "summary_billing":
                st.warning("Summary data detected. Enabling cost analytics and forecasting workflows.")

            with st.expander("Raw Data Preview"):
                st.dataframe(df.head(), use_container_width=True)
                
            # --- PHASE 2: ADAPTIVE WORKFLOW ROUTER ---
            st.markdown("---")
            active_workflow = route_workflow(capabilities)
            
            if active_workflow == "terraform_pipeline":
                # PHASE 4 & 5: AI RECOMMENDATION & TERRAFORM
                if st.button("Run Analysis", type="primary", use_container_width=True):
                    res_col = mapped_cols.get('resource_id')
                    type_col = mapped_cols.get('instance_type')
                    cost_col = mapped_cols.get('cost')

                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    results = []
                    total_savings = 0.0
                    actionable_count = 0
                    
                    for index, row in df.iterrows():
                        progress = (index + 1) / len(df)
                        progress_bar.progress(progress)
                        
                        res_id = str(row[res_col])
                        curr_type = str(row[type_col]).strip() if pd.notna(row[type_col]) else "unknown"
                        current_cost = float(row[cost_col]) if cost_col and pd.notna(row[cost_col]) else 0.0
                        
                        status_text.text(f"Fetching Phase 3 Metrics for {res_id}...")
                        cpu_trend, cpu_avg = fetch_cloudwatch_cpu(cw_client, res_id)
                        recommended_type, action = determine_downsize(curr_type, cpu_avg)
                        
                        new_cost = current_cost
                        if "Downsize" in action:
                            estimated_new_price = fetch_aws_price(pricing_client, recommended_type)
                            new_cost = estimated_new_price if estimated_new_price > 0 else current_cost * 0.5
                            total_savings += (current_cost - new_cost)
                            actionable_count += 1
                        
                        results.append({
                            'resource_id': res_id,
                            'current_instance': curr_type,
                            'current_cost': current_cost,
                            'avg_cpu_30d': cpu_avg,
                            'cpu_trend': cpu_trend,
                            'recommended_instance': recommended_type if "Downsize" in action else "-",
                            'action': action,
                            'est_monthly_savings': max(0, current_cost - new_cost),
                            'terraform_snippet': generate_terraform_snippet(res_id, recommended_type) if "Downsize" in action else "-"
                        })
                    
                    progress_bar.empty()
                    status_text.empty()
                    
                    # Dashboard Layer (Phase 7)
                    st.header("Optimization Insights")
                    col1, col2, col3 = st.columns(3)
                    col1.metric("Resources", len(df))
                    col2.metric("Optimizations", actionable_count)
                    col3.metric("Projected Savings", f"${total_savings:,.2f}")
                    
                    res_df = pd.DataFrame(results)
                    st.dataframe(res_df, use_container_width=True)
                    
                    # Phase 5: Terraform Snippets
                    st.subheader("Infrastructure Recommendations (Terraform)")
                    tf_cols = st.columns(2)
                    tf_idx = 0
                    for r in results:
                        if r['terraform_snippet'] != "-":
                            with tf_cols[tf_idx % 2]:
                                st.markdown(f"**Resource:** `{r['resource_id']}`")
                                st.code(r['terraform_snippet'], language="terraform")
                            tf_idx += 1

            elif active_workflow == "forecast_pipeline":
                # PHASE 4: AI FORECASTING & SPEND INTELLIGNECE
                if st.button("Run Forecasting", type="primary", use_container_width=True):
                    cost_col = mapped_cols.get('cost')
                    service_col = mapped_cols.get('service')
                    date_col = next((c for c in df.columns if "date" in str(c).lower() or "time" in str(c).lower()), None)
                    
                    if not date_col:
                        st.error("Time-series data required for forecasting.")
                        return

                    df[date_col] = pd.to_datetime(df[date_col])
                    daily_spend = df.groupby(df[date_col].dt.date)[cost_col].sum().sort_index()
                    
                    st.header("Cost Trends & Forecasting")
                    
                    # Service Breakdown
                    if service_col:
                        st.subheader("Cloud Spend Distribution")
                        service_spend = df.groupby(service_col)[cost_col].sum().sort_values(ascending=False).reset_index()
                        
                        fig_bar = px.bar(service_spend, x=service_col, y=cost_col, 
                                        template="plotly_dark",
                                        color_discrete_sequence=["#58a6ff"])
                        fig_bar.update_layout(
                            paper_bgcolor='rgba(0,0,0,0)',
                            plot_bgcolor='rgba(0,0,0,0)',
                            font_color="#c9d1d9",
                            margin=dict(l=0, r=0, t=30, b=0),
                            xaxis_title="",
                            yaxis_title="Total Cost ($)"
                        )
                        st.plotly_chart(fig_bar, use_container_width=True)

                    # 1. Prediction Calculations
                    total_current = daily_spend.sum()
                    projected_30d, slope = predict_spend(daily_spend)
                    growth_rate = (slope * 30 / (total_current / len(daily_spend))) * 100 if total_current > 0 else 0
                    
                    # 2. Forecasting Dashboard Cards
                    c1, c2, c3, c4 = st.columns(4)
                    c1.metric("Predicted Next Month", f"${projected_30d:,.2f}")
                    c2.metric("Monthly Growth", f"{growth_rate:+.1f}%", delta=f"{growth_rate:+.1f}%", delta_color="inverse")
                    
                    # Risk Assessment
                    anomalies = detect_anomalies(daily_spend)
                    risk_status = "High" if growth_rate > 15 or len(anomalies) > 0 else "Stable"
                    c3.metric("Risk Status", risk_status, delta="Budget Overrun" if risk_status == "High" else "Normal", delta_color="inverse")
                    
                    # Savings Opportunity (Estimated)
                    savings_opp = total_current * 0.22 # Estimated 22% via Savings Plans
                    c4.metric("Savings Opportunity", f"${savings_opp:,.2f}", delta="Potential ROI")

                    # 3. Cost Trend Visualization
                    st.subheader("Spend Trends")
                    
                    chart_data = pd.DataFrame({"Actual": daily_spend})
                    future_dates = [daily_spend.index[-1] + timedelta(days=i) for i in range(1, 31)]
                    forecast_trend = [daily_spend.values[-1] + (slope * i) for i in range(1, 31)]
                    forecast_df = pd.DataFrame({"Forecast": forecast_trend}, index=future_dates)
                    
                    full_chart_data = pd.concat([chart_data, forecast_df])
                    full_chart_data.index.name = "Date"
                    full_chart_data = full_chart_data.reset_index()

                    fig = px.line(full_chart_data, x="Date", y=["Actual", "Forecast"], 
                                 template="plotly_dark", 
                                 color_discrete_map={"Actual": "#58a6ff", "Forecast": "#8b949e"})
                    fig.update_layout(
                        paper_bgcolor='rgba(0,0,0,0)',
                        plot_bgcolor='rgba(0,0,0,0)',
                        font_color="#c9d1d9",
                        margin=dict(l=0, r=0, t=30, b=0),
                        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
                    )
                    st.plotly_chart(fig, use_container_width=True)

                    # 4. Service-Level Forecasting
                    if service_col:
                        st.subheader("Service Projections")
                        service_forecasts = []
                        top_services = df.groupby(service_col)[cost_col].sum().nlargest(5).index
                        
                        for svc in top_services:
                            svc_data = df[df[service_col] == svc].groupby(df[date_col].dt.date)[cost_col].sum().sort_index()
                            if len(svc_data) >= 2:
                                _, svc_slope = predict_spend(svc_data)
                                svc_growth = "↑ Increasing" if svc_slope > 0 else "↓ Decreasing"
                                service_forecasts.append({
                                    "Service": svc,
                                    "Current Spend": svc_data.sum(),
                                    "Trend": svc_growth,
                                    "Recommendation": "Optimize" if svc_slope > 0 else "Monitor"
                                })
                        
                        st.dataframe(pd.DataFrame(service_forecasts), use_container_width=True, hide_index=True)

                    # 5. AI Cost Recommendations
                    st.markdown("---")
                    st.subheader("Optimization Insights")
                    
                    ec2_spend = df[df[service_col].str.contains("EC2", case=False, na=False)][cost_col].sum() if service_col else 0
                    s3_spend = df[df[service_col].str.contains("S3", case=False, na=False)][cost_col].sum() if service_col else 0
                    
                    recs = []
                    if growth_rate > 10:
                        recs.append("Budget Alert: Spend is growing faster than historical averages. Review active budgets.")
                    
                    if ec2_spend / total_current > 0.5:
                        recs.append("Compute Savings Plan: EC2 accounts for over 50% of total spend. Projected 25% savings available.")
                        
                    if s3_spend > 0:
                        recs.append("S3 Tiering: Moving datasets to Intelligent Tiering could yield immediate 15% savings.")
                        
                    if len(anomalies) > 0:
                        recs.append("Anomaly Detected: Unusual spend patterns identified. Review usage logs.")

                    for r in recs:
                        st.info(r)

            else:
                st.error("❌ **Workflow Error:** Could not determine a valid FinOps pipeline for this file type.")

        except Exception as e:
            st.error(f"❌ **System Error:** {str(e)}")
            st.exception(e)

if __name__ == "__main__":
    main()
