import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px

# SECTION 1: CONFIGURE THE PAGE TITLE & LAYOUT

st.set_page_config(page_title = "Kenya Household Kerosene Shock & Clean-Transition Monitor (2011–2026)", layout = "wide")



@st.cache_data
def load_and_prep_data():
    # 1. Read CSV, parse dates, extract year into a new column
    df = pd.read_csv("epra.csv", parse_dates= ["From", "To"], dayfirst = True)
    df["Year"] = df["From"].dt.year

    # 2. Sort chronologically and reset index
    df = df.sort_values (by = "From").reset_index(drop = True)

    # 3. Create your 5 engineered columns (wedge, pct_change, gap, regime)

    # Feature 1:The Domestic Policy & Margin Wedge (domestic_wedge)
    # Step 1: Calculate the domestic wedge
    df["domestic_wedge"] = df["Local Price in KSH"] - df["Int Price in KSH"]

    # Step 2: Compute the wedge share perecentage (what percentage of the pump price is local taxes/margins vs actual oil)
    df["wedge_share_pct"] = (df["domestic_wedge"]/df["Local Price in KSH"]) * 100



    # Feature 2: Pass-Through Elasticity/Month-over-Month shocks

    # 1. Absolute change in KSH from the previous review cycle (month) per fuel
    # Step 1: Calculate how much global crude (Int Price in KSH) changed from last month
    df["Int_Price_Change"] = df["Int Price in KSH"].diff()

    # Step 2: Calculate how much local pump price (Local Price in KSH) changed from last month
    df["Local_Price_Change"] = df["Local Price in KSH"].diff()


    # 2. Percentage change per fuel (useful for elasticity)
    # Step 1: Calculate percentage change of global crude (Int Price in KSH) from last month
    df["Int_Price_Pct_Change"] = df["Int Price in KSH"].pct_change()

    # Step 2: Calculate percentage change of local pump price (Local Price in KSH) from last month
    df["Local_Price_Pct_Change"] = df["Local Price in KSH"].pct_change()

    # 3. Calculate Pass-Through Elasticity (% change in local price / % change in global price)
    df["Pass_Through_Elasticity"] = (df["Local_Price_Pct_Change"] / df["Int_Price_Pct_Change"]).replace ([np.inf, -np.inf], np.nan)


    # 4. Display the results for each
    cols_to_show = [
        "From",
        "Int_Price_Change",
        "Local_Price_Change",
        "Pass_Through_Elasticity"
    ]



    # Feature 3: Regressive Fuel Gap (kero_diesel_gap)

    # Step 1: Calculate the gap
    df["kero_diesel_gap"] = df["Diesel (AGO)"] - df["Kerosene (IK)"]


    # Feature 4: Policy Regime Classification (policy_regime)
    # """
    # Categorize each row into Kenya's 3 distinct real-world fiscal regimes (so analysts can compare eras with one click)

    # 1. "2011–2017: Pre-VAT Era" (Year <= 2017)
    # 2. "2018–2021: VAT Intro & Subsidy Buffer" (2018 <= Year <= 2021)
    # 3. "2022–2026: Subsidy Removal & Full Pass-Through" (Year >= 2022)

    # """

    # Step 1: Write the True/False tests using the Year column
    conditions = [
        df["Year"] <= 2017,
        (df["Year"] >= 2018) & (df["Year"] <= 2021),
        df["Year"] >= 2022
    ]

    # Step 2: Match the list of labels
    choices = [
        "2011 - 2017: Pre-VAT Era",
        "2018 - 2021: VAT Intro & Subsidy Buffer",
        "2022 - 2026: Subsidy Removal & Full Pass-Through"
    ]

    # Step 3: Create the new column on the dataframe
    df["policy_regime"] = np.select(conditions, choices, default = "Unknown")


    # Feature 5: Within-Year Volatilty Metric
    # """
    # Grouping by policy_regime (and/or Year) to compute Mean, Standard Deviation (std), and Coefficient of Variation (CV%) for each fuel.

    # This will aid in comparing price instability across eras with different price levels.
    # """

    # Defining a custom helper function for CV% then passing the function name directly within .agg() without quotes.

    # Step 1: Define the CV% formula
    def cv_pct(x):
        return (x.std() / x.mean()) * 100  # Formula for coefficent of variation (Standard Deviation / Mean) * 100

    # Step 2: Calculate the volatility summary
    volatility_summary = df.groupby("policy_regime")[["Super (PMS)", "Diesel (AGO)", "Kerosene (IK)"]].agg(["mean", "std", cv_pct]).round(2)


    # 4. Return the clean DataFrame
    return df, volatility_summary




# SECTION 2 — ZONE 1: SIDEBAR CONTROLS + FILTER + PAGE TITLE
# =============================================================

# This block runs at MODULE LEVEL (no indentation, outside any
# function). Streamlit runs it top-to-bottom every time the user
# moves a slider, so every widget below re-renders on each rerun.

df, volatility_summary = load_and_prep_data()
# We unpack TWO values because your function returns TWO things:
#   df                -> the full engineered dataframe
#   volatility_summary -> the CV% table (used later in Zone 4)

# 1. Set the header for the sidebar control panel
st.sidebar.header("Dashboard Controls")

# 2. Policy regime selector
selected_era = st.sidebar.selectbox(
    "Policy Regime",
    options = [
        "All Eras",                                         # Shows Everything
        "2011 - 2017: Pre-VAT Era",                         # Shows regime 1
        "2018 - 2021: VAT Intro & Subsidy Buffer",          # Shows regime 2
        "2022 - 2026: Subsidy Removal & Full Pass-Through"  # Shows regime 3
    ]
)

# 3) Monthly kerosene usage (litres)
litres = st.sidebar.slider(
    "Monthly Household Kerosene Usage (Litres)",
    min_value = 5,                                  # Lowest selectable (low-income urban household)
    max_value = 60,                                 # Highest selectable (small food vendor)
    value = 20                                      # DEFAULT position when the app first loads
)

# 4. Clean alternative cost (Ksh/month)
clean_cost = st.sidebar.number_input(           # renders a numeric text box in the sidebar. The user's chosen KSh value is stored in `clean_cost`.
    "Clean Alternative Monthly Cost (KSh)",
    min_value = 0,                                  # Can't type a negative amount
    value = 1800,                                   # DEFAULT (typical bioethanol/LPG spend)
    step = 100                                      # Arrow buttons increment by Ksh 100 at a time
)
# The `clean_cost` value is used in Zone 2 to compute the delta
# on the "Monthly Bill" metric:
# savings_delta = monthly_bill - clean_cost
# Positive delta => kerosene is more expensive than clean fuel.



# 5. Apply The Filter
# """ This is the heart of Zone 1. We create `view` — a filtered copy
# of `df` that Zones 2, 3, and 4 will use.

# Why create `view` instead of filtering `df` in place?
#   - `df` stays untouched (full dataset, needed for baseline
#     comparisons like "vs Pre-VAT baseline" in Zone 2)
#   - `view` reflects ONLY the era the user picked

# Logic:
#   - If "All Eras" -> use the full df (no filtering)
#   - Otherwise     -> keep only rows where policy_regime
#                      equals the chosen label
# """
# Use all rows for "All Eras" otherwise filter by the exact regime label
if selected_era == "All Eras":
    view = df
else:
    view = df[df["policy_regime"] == selected_era]


# Page Title
st.title("Kenya Household Kerosene Shock & Clean-Transition Monitor (2011–2026)")
st.caption("A policy dashboard for clean-cooking transition analysis — built from EPRA monthly pump price data (2011–2026).")

# =============================================================
# ZONE 2: THREE EXECUTIVE KPI CARDS
# =============================================================
# """
# We need 3 numbers for the KPIs:
# 1. Mean Kerosene price in the selected era (+ delta vs Pre-VAT)
# 2. Monthly household bill (litres * price) (+ delta vs clean fuel)
# 3. Mean domestic wedge share % in the selected era

# 'st.columns splits the page into 3 equal side by side slots.
# - Each st.metric(...) renders one big number + label + delta.

# # --- FIXED BASELINE (always Pre-VAT, regardless of selected era) ---
# # We pull this from `df`, NOT `view`, so the comparison never changes
# # when the user picks a different era. This is the "anchor" number.

# """

# Step 1: Get PRE-VAT Kerosene
pre_vat_kerosene = df.loc[df["policy_regime"] == "2011 - 2017: Pre-VAT Era",
                          "Kerosene (IK)"].mean()

# Step 2: ERA-FILTERED Numbers (conme from 'view') --- 
era_mean_kerosene = view["Kerosene (IK)"].mean()
era_mean_wedge_pct = view["wedge_share_pct"].mean()

# Step 3: Monthly bill: slider litres * mean price in the selected era
monthly_kerosene_bill = litres * era_mean_kerosene

# Step 4: Delta vs Clean fuel:
# Positive = kerosene is more expensive than clean fuel
# (This shows as red on the card if positive, green if negative — which is
#  what we want: red = "you're paying MORE for dirty fuel", the policy story)
savings_delta = monthly_kerosene_bill - clean_cost

# Step 5: Delta for the price card: current era price minus Pre-VAT baseline
price_delta = era_mean_kerosene - pre_vat_kerosene

# --- RENDER THE 3 CARDS SIDE BY SIDE ---
col1, col2, col3 = st.columns(3)

with col1:
    st.metric(
        label="Avg Kerosene Price (KSh/L)",
        value=f"{era_mean_kerosene:,.2f}",
        delta=f"{price_delta:+,.2f} vs Pre-VAT",
        delta_color= "inverse"
    )
    # f"{x:+,.2f}" -> forces a +/- sign and 2 decimals, e.g. "+85.59"
    # Positive delta = more expensive than Pre-VAT (red arrow up)
    # Negative delta = cheaper than Pre-VAT (green arrow down)

with col2:
    st.metric(
        label="Monthly Household Kerosene Bill (KSh)",
        value=f"{monthly_kerosene_bill:,.0f}",
        delta=f"{savings_delta:+,.0f} vs Clean Fuel",
        delta_color = "inverse"
    )
    # Positive delta = kerosene bill exceeds clean fuel cost (bad for household)
    # This delta responds to BOTH slider (litres) and number_input (clean_cost)

with col3:
    st.metric(
        label="Domestic Tax & Margin Wedge (%)",
        value=f"{era_mean_wedge_pct:,.1f}%",
        delta=None   # no delta for this one as it's already a percentage
    )
    latest_wedge = view.sort_values("From")["wedge_share_pct"].iloc[-1]
    st.caption(f"Latest month in view: {latest_wedge:,.1f}%")

# =============================================================
# ZONE 3: TWO CORE INTERACTIVE CHARTS (SIDE BY SIDE)
# =============================================================
# st.columns(2) splits the page into two equal halves so both
# charts are visible at once — no scrolling needed.
# Both charts use `view` so they respect the policy-regime dropdown.

chart_col1, chart_col2 = st.columns(2)

# --- CHART 1: KEROSENE vs DIESEL PARITY COMPRESSION ---
with chart_col1:
    fig_line = px.line(
        view,
        x="From",
        y=["Kerosene (IK)", "Diesel (AGO)"],
        title="Kerosene vs Diesel: The Vanishing Social Cushion",
        labels={"value": "KSh / Litre", "From": "Pricing Cycle", "variable": "Fuel"}
    )
    st.plotly_chart(fig_line, use_container_width=True)

# --- CHART 2: PUMP PRICE DECOMPOSITION BY YEAR ---
with chart_col2:
    # Yearly means because the raw data is monthly.
    yearly_decomp = view.groupby("Year", as_index=False).agg(
        Raw_Oil_KSH=("Int Price in KSH", "mean"),
        Domestic_Wedge_KSH=("domestic_wedge", "mean")
    )

    fig_bar = px.bar(
        yearly_decomp,
        x="Year",
        y=["Raw_Oil_KSH", "Domestic_Wedge_KSH"],
        title="Who Sets the Pump Price? Raw Oil vs Domestic Policy Wedge",
        labels={"value": "KSh / Litre", "variable": "Component"},
        barmode="stack"
    )
    st.plotly_chart(fig_bar, use_container_width=True)



# =============================================================
# ZONE 4: TOGGLEABLE RESEARCH EXPANDER
# =============================================================
# Everything below lives inside a collapsed expander at the bottom.
# The main dashboard stays clean for KOKO/Burn ops managers;
# researchers click open to read the legislative analysis + stats.

with st.expander("📜 Historical Policy Catalysts & Structural Breaks (2011–2026)"):

    st.markdown("""
### Prologue: Why the Timeline Starts in January 2011

**December 2010 — Deregulation → Price Capping (Legal Notice No. 196):**
Before December 2010, Kenya's petroleum market was fully deregulated — Oil Marketing Companies (OMCs) set prices at will based on their own corporate margins, producing high volatility and regional cartels. The government then enacted the Energy (Petroleum Pricing) Regulations under **Legal Notice No. 196**, mandating EPRA (then ERC) to set strict maximum retail prices on the 14th of every month.

**2010 is deliberately excluded from this analysis**: pre-2011 data operates under a fundamentally different economic regime (fully deregulated OMC pricing) and would corrupt a continuous time-series model. January 2011 marks the true, uninterrupted launch of the formula-driven era, and this dashboard's dataset begins there by design.

---

### The 9 In-Series Structural Breaks

1. **Sept 2018 — 8% VAT Introduction:** VAT on petroleum products introduced, partially absorbed by a subsidy buffer.
2. **2018–2021 — 8% VAT & Anti-Adulteration Convergence:** Pump prices insulated by the 2021 PDL subsidy, while the anti-adulteration levy pushed Kerosene to near-parity with Diesel in 2019 (KSh 100.70 vs 100.85)
3. **2021–22 — PDL Flatline:** Petroleum Development Levy held flat while global crude surged, compressing margins.
4. **Sept 2022 — Subsidy Removal:** Full pass-through restored; kerosene prices jumped sharply.
5. **April 2023 — G2G Import Deal:** Government-to-government fuel import arrangement altered procurement and margin structure.
6. **July 2023 — 16% VAT Restored:** Full VAT reinstated on petroleum products.
7. **Oct 2026 — PDL Stabilization Fund Exhaustion:** Treasury hit its subsidy budget ceiling and withdrew cushioning during a global winter procurement spike, passing 100% of the shock overnight (Kerosene +KSh 28.49/L to KSh 219.87)
8. **Kero–Diesel Gap Collapse:** Social cushion for the poor shrank from >KSh 20/L to KSh 7.89/L by Oct 2026.
9. **Wedge Share Takeover:** Domestic taxes, levies & margins grew from ~44% (2011) to ~70%+ (2026) of the pump price.

---
""")

    st.markdown("### Supporting Evidence: Price Volatility by Regime")
    st.caption("CV% = coefficient of variation (std ÷ mean). Lower CV% = more stable prices within that era.")
    st.dataframe(volatility_summary, use_container_width=True)

