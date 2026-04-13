GLOBAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Sora:wght@400;600;700;800&family=Inter:ital,opsz,wght@0,14..32,300;0,14..32,400;0,14..32,500;0,14..32,600;0,14..32,700;1,14..32,400&display=swap');

/* ── Design tokens ── */
:root {
    --fd-bg:          #050810;
    --fd-bg-1:        #080c18;
    --fd-surface:     #0d1220;
    --fd-elevated:    #111828;
    --fd-border:      rgba(255,255,255,0.06);
    --fd-border-2:    rgba(255,255,255,0.10);
    --fd-border-h:    rgba(86,171,248,0.40);
    --fd-primary:     #56abf8;
    --fd-accent:      #8b7fff;
    --fd-teal:        #2dd4bf;
    --fd-success:     #34d399;
    --fd-warning:     #fbbf24;
    --fd-danger:      #f87171;
    --fd-fg:          #eef2ff;
    --fd-fg2:         #94a3b8;
    --fd-fg3:         #475569;
    --fd-fg4:         #1e293b;
    --fd-grad:        linear-gradient(135deg, #56abf8 0%, #8b7fff 100%);
    --fd-grad-card:   linear-gradient(145deg, rgba(255,255,255,0.035) 0%, rgba(255,255,255,0.008) 100%);
    --fd-shadow-sm:   0 1px 3px rgba(0,0,0,0.5);
    --fd-shadow-md:   0 4px 16px rgba(0,0,0,0.5), 0 1px 4px rgba(0,0,0,0.3);
    --fd-shadow-glow: 0 0 40px rgba(86,171,248,0.12);
    --fd-radius:      14px;
    --fd-radius-sm:   8px;
    --fd-radius-lg:   20px;
    --fd-ease:        cubic-bezier(0.4, 0, 0.2, 1);
}

/* ── Ocultar elementos default de Streamlit ── */
#MainMenu, footer { visibility: hidden; }
[data-testid="stDecoration"],
[data-testid="stHeader"],
[data-testid="stToolbar"] { display: none !important; }

/* ── Fondo y fuente base ── */
.stApp {
    background: var(--fd-bg);
    font-family: 'Inter', sans-serif;
    -webkit-font-smoothing: antialiased;
}
.block-container {
    padding-top: 1rem !important;
    padding-bottom: 3rem !important;
    max-width: 1440px;
}

/* ── Sidebar ── */
[data-testid="stSidebar"] {
    background: var(--fd-bg-1) !important;
    border-right: 1px solid var(--fd-border) !important;
}
[data-testid="stSidebarContent"] { padding: 1.5rem 1rem; }

/* ── Sidebar — brand ── */
.fd-sidebar-brand {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    padding: 0.5rem 0.25rem 1.4rem;
    border-bottom: 1px solid var(--fd-border);
    margin-bottom: 1rem;
}
.fd-sidebar-logo {
    width: 34px; height: 34px;
    border-radius: 9px;
    background: var(--fd-grad);
    display: flex; align-items: center; justify-content: center;
    flex-shrink: 0;
    box-shadow: 0 0 18px rgba(86,171,248,0.30);
}
.fd-sidebar-title {
    font-family: 'Sora', sans-serif;
    font-size: 1.1rem; font-weight: 800;
    background: var(--fd-grad);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    background-clip: text; letter-spacing: -0.02em; line-height: 1.2;
}
.fd-sidebar-sub {
    font-size: 0.6rem; color: var(--fd-fg3);
    letter-spacing: 0.18em; text-transform: uppercase;
    font-weight: 600; margin-top: 2px;
}

/* ── Sidebar — etiqueta de sección ── */
.fd-nav-label {
    font-size: 0.65rem !important;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.18em;
    color: var(--fd-fg3) !important;
    margin: 0 0 0.4rem !important;
    padding: 0 !important;
}

/* ── Sidebar — radio como menú de navegación ── */
[data-testid="stSidebar"] .stRadio > div {
    gap: 3px;
}
[data-testid="stSidebar"] .stRadio label {
    padding: 0.55rem 0.9rem !important;
    border-radius: var(--fd-radius-sm) !important;
    color: var(--fd-fg2) !important;
    font-size: 0.875rem !important;
    font-weight: 500 !important;
    cursor: pointer !important;
    transition: background 0.18s var(--fd-ease), color 0.18s var(--fd-ease) !important;
    border: 1px solid transparent !important;
    width: 100% !important;
}
[data-testid="stSidebar"] .stRadio label:hover {
    background: rgba(255,255,255,0.04) !important;
    color: var(--fd-fg) !important;
}
[data-testid="stSidebar"] .stRadio label[data-baseweb="radio"]:has(input:checked),
[data-testid="stSidebar"] [aria-checked="true"] ~ div {
    background: rgba(86,171,248,0.08) !important;
    color: var(--fd-primary) !important;
    border-color: rgba(86,171,248,0.18) !important;
}

/* ── Scrollbar ── */
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: var(--fd-bg); }
::-webkit-scrollbar-thumb { background: var(--fd-fg4); border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: var(--fd-fg3); }

/* ── Tabs ── */
.stTabs [data-baseweb="tab-list"] {
    gap: 4px;
    background: var(--fd-surface);
    padding: 6px;
    border-radius: var(--fd-radius);
    border: 1px solid var(--fd-border);
    margin-bottom: 1.2rem;
    box-shadow: var(--fd-shadow-sm);
}
.stTabs [data-baseweb="tab"] {
    border-radius: var(--fd-radius-sm);
    color: var(--fd-fg2);
    font-weight: 500;
    font-size: 0.875rem;
    padding: 0.55rem 1.3rem;
    border: none;
    background: transparent;
    transition: all 0.2s var(--fd-ease);
}
.stTabs [data-baseweb="tab"]:hover {
    color: var(--fd-fg);
    background: rgba(255,255,255,0.04);
}
.stTabs [aria-selected="true"] {
    background: linear-gradient(135deg, rgba(86,171,248,0.14), rgba(139,127,255,0.08)) !important;
    color: var(--fd-primary) !important;
    border: 1px solid rgba(86,171,248,0.28) !important;
    box-shadow: 0 0 14px rgba(86,171,248,0.12);
}

/* ── Botones primarios ── */
.stButton > button {
    background: var(--fd-grad);
    color: #050810 !important;
    border: none;
    border-radius: var(--fd-radius-sm);
    font-weight: 700;
    font-size: 0.875rem;
    padding: 0.55rem 1.8rem;
    transition: all 0.22s var(--fd-ease);
    box-shadow: 0 4px 18px rgba(86,171,248,0.28);
    letter-spacing: 0.02em;
}
.stButton > button:hover {
    transform: translateY(-2px);
    box-shadow: 0 8px 28px rgba(86,171,248,0.45);
}
.stButton > button:active { transform: translateY(0); }

/* ── Botones de descarga ── */
.stDownloadButton > button {
    background: transparent !important;
    color: var(--fd-primary) !important;
    border: 1px solid rgba(86,171,248,0.30) !important;
    border-radius: var(--fd-radius-sm) !important;
    font-weight: 600 !important;
    transition: all 0.2s var(--fd-ease) !important;
}
.stDownloadButton > button:hover {
    background: rgba(86,171,248,0.07) !important;
    border-color: var(--fd-primary) !important;
    box-shadow: 0 0 14px rgba(86,171,248,0.15) !important;
}

/* ── Métricas ── */
[data-testid="stMetric"] {
    background: var(--fd-grad-card);
    border: 1px solid var(--fd-border);
    border-radius: var(--fd-radius);
    padding: 1.2rem 1.4rem;
    transition: border-color 0.22s, box-shadow 0.22s, transform 0.22s;
    position: relative;
    overflow: hidden;
}
[data-testid="stMetric"]::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 2px;
    background: var(--fd-grad);
    opacity: 0;
    transition: opacity 0.22s;
}
[data-testid="stMetric"]:hover {
    border-color: var(--fd-border-h);
    box-shadow: var(--fd-shadow-glow);
    transform: translateY(-2px);
}
[data-testid="stMetric"]:hover::before { opacity: 1; }
[data-testid="stMetricLabel"] > div {
    color: var(--fd-fg2) !important;
    font-size: 0.7rem !important;
    text-transform: uppercase;
    letter-spacing: 0.12em;
    font-weight: 600;
}
[data-testid="stMetricValue"] > div {
    color: var(--fd-fg) !important;
    font-size: 1.5rem !important;
    font-weight: 700;
    font-family: 'Sora', sans-serif;
    letter-spacing: -0.02em;
}
[data-testid="stMetricDelta"] > div {
    font-size: 0.78rem !important;
    font-weight: 600;
}

/* ── Expanders ── */
[data-testid="stExpander"] {
    border: 1px solid var(--fd-border) !important;
    border-radius: var(--fd-radius) !important;
    background: var(--fd-grad-card) !important;
    overflow: hidden;
    transition: border-color 0.2s;
}
[data-testid="stExpander"]:hover {
    border-color: var(--fd-border-2) !important;
}
[data-testid="stExpander"] summary {
    color: var(--fd-primary) !important;
    font-weight: 600;
    font-size: 0.9rem;
}
[data-testid="stExpander"] summary:hover {
    background: rgba(86,171,248,0.04) !important;
}

/* ── DataFrames ── */
[data-testid="stDataFrame"] {
    border-radius: var(--fd-radius) !important;
    overflow: hidden;
    border: 1px solid var(--fd-border) !important;
    box-shadow: var(--fd-shadow-sm);
}
[data-testid="stDataFrame"] th {
    background: rgba(86,171,248,0.06) !important;
    color: var(--fd-fg2) !important;
    font-size: 0.72rem !important;
    font-weight: 700 !important;
    text-transform: uppercase;
    letter-spacing: 0.1em;
    border-bottom: 1px solid var(--fd-border) !important;
}
[data-testid="stDataFrame"] td {
    color: var(--fd-fg) !important;
    font-size: 0.875rem !important;
    border-bottom: 1px solid var(--fd-border) !important;
}

/* ── Inputs ── */
.stTextInput input, .stTextArea textarea {
    background: var(--fd-surface) !important;
    border: 1px solid var(--fd-border) !important;
    border-radius: var(--fd-radius-sm) !important;
    color: var(--fd-fg) !important;
    transition: border-color 0.2s, box-shadow 0.2s;
}
.stTextInput input:focus, .stTextArea textarea:focus {
    border-color: rgba(86,171,248,0.5) !important;
    box-shadow: 0 0 0 3px rgba(86,171,248,0.10) !important;
}
.stSelectbox > div > div, .stMultiSelect > div > div {
    background: var(--fd-surface) !important;
    border: 1px solid var(--fd-border) !important;
    border-radius: var(--fd-radius-sm) !important;
    color: var(--fd-fg) !important;
}

/* ── Progress bar ── */
.stProgress > div > div > div > div {
    background: linear-gradient(90deg, var(--fd-primary), var(--fd-accent)) !important;
    border-radius: 99px;
    box-shadow: 0 0 8px rgba(86,171,248,0.3);
}
.stProgress > div > div {
    background: var(--fd-elevated) !important;
    border-radius: 99px;
    border: 1px solid var(--fd-border);
}

/* ── Divider ── */
hr {
    border: none !important;
    border-top: 1px solid var(--fd-border) !important;
    margin: 1.8rem 0 !important;
}

/* ── Alertas & notificaciones ── */
[data-testid="stNotification"],
[data-testid="stAlert"] {
    border-radius: var(--fd-radius-sm) !important;
    border-left-width: 3px !important;
}

/* ── Spinner ── */
[data-testid="stSpinner"] > div {
    border-top-color: var(--fd-primary) !important;
}

/* ── Info boxes ── */
[data-testid="stInfo"] {
    background: rgba(86,171,248,0.06) !important;
    border-color: rgba(86,171,248,0.25) !important;
    color: var(--fd-fg) !important;
}
[data-testid="stSuccess"] {
    background: rgba(52,211,153,0.06) !important;
    border-color: rgba(52,211,153,0.25) !important;
}
[data-testid="stWarning"] {
    background: rgba(251,191,36,0.06) !important;
    border-color: rgba(251,191,36,0.25) !important;
}
[data-testid="stError"] {
    background: rgba(248,113,113,0.06) !important;
    border-color: rgba(248,113,113,0.25) !important;
}

/* ── Tipografía ── */
h1, h2, h3, h4, h5, h6 { font-family: 'Sora', sans-serif; }
h2 { color: var(--fd-fg) !important; font-weight: 700; letter-spacing: -0.025em; font-size: 1.5rem !important; }
h3 { color: var(--fd-fg2) !important; font-weight: 600; font-size: 1.1rem !important; }
h4 {
    color: var(--fd-primary) !important; font-size: 0.72rem !important; font-weight: 700;
    text-transform: uppercase; letter-spacing: 0.14em;
}
p, li { color: var(--fd-fg2); font-size: 0.9rem; line-height: 1.65; }
.stCaption { color: var(--fd-fg3) !important; font-size: 0.78rem !important; }
code {
    background: rgba(86,171,248,0.08) !important;
    color: var(--fd-primary) !important;
    border: 1px solid rgba(86,171,248,0.15);
    border-radius: 4px;
    padding: 1px 7px;
    font-size: 0.85em;
}

/* ── Score cards SEO ── */
.seo-score-card {
    background: var(--fd-grad-card);
    border: 1px solid var(--fd-border);
    border-radius: var(--fd-radius-lg);
    padding: 1.6rem 1.2rem 1.4rem;
    text-align: center;
    transition: border-color 0.22s, transform 0.22s, box-shadow 0.22s;
    position: relative;
    overflow: hidden;
}
.seo-score-card::after {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 2px;
    background: var(--fd-grad);
    opacity: 0;
    transition: opacity 0.22s;
}
.seo-score-card:hover {
    transform: translateY(-3px);
    border-color: var(--fd-border-h);
    box-shadow: var(--fd-shadow-glow);
}
.seo-score-card:hover::after { opacity: 1; }
.seo-score-card .sc-nombre {
    font-size: 0.68rem; font-weight: 700;
    text-transform: uppercase; letter-spacing: 0.14em;
    color: var(--fd-fg3); margin-bottom: 0.8rem;
}
.seo-score-card .sc-valor {
    font-size: 3rem; font-weight: 800; line-height: 1;
    margin-bottom: 0.4rem;
    font-family: 'Sora', sans-serif;
    letter-spacing: -0.04em;
}
.seo-score-card .sc-label {
    font-size: 0.68rem; color: var(--fd-fg3);
    letter-spacing: 0.06em; margin-bottom: 0.7rem;
}
.seo-score-card .sc-badge {
    display: inline-block; font-size: 0.68rem;
    padding: 3px 12px; border-radius: 20px;
    font-weight: 700; letter-spacing: 0.06em;
    margin-bottom: 0.5rem;
}
.seo-score-card .sc-issues {
    font-size: 0.75rem; color: var(--fd-fg3); margin-top: 0.5rem;
}
.sc-green  { color: #34d399; }
.sc-orange { color: #fbbf24; }
.sc-red    { color: #f87171; }
.badge-green  { background: rgba(52,211,153,0.10); color: #34d399; border: 1px solid rgba(52,211,153,0.25); }
.badge-orange { background: rgba(251,191,36,0.10);  color: #fbbf24; border: 1px solid rgba(251,191,36,0.25); }
.badge-red    { background: rgba(248,113,113,0.10);  color: #f87171; border: 1px solid rgba(248,113,113,0.25); }

/* ── Pill badges genéricos ── */
.fd-pill {
    display: inline-block;
    padding: 2px 10px; border-radius: 100px;
    font-size: 0.68rem; font-weight: 700;
    letter-spacing: 0.04em;
}
.fd-pill-up   { background: rgba(52,211,153,0.10);  color: #34d399; border: 1px solid rgba(52,211,153,0.2); }
.fd-pill-dn   { background: rgba(248,113,113,0.10); color: #f87171; border: 1px solid rgba(248,113,113,0.2); }
.fd-pill-neu  { background: rgba(86,171,248,0.08);  color: #56abf8; border: 1px solid rgba(86,171,248,0.18); }
.fd-pill-warn { background: rgba(251,191,36,0.08);  color: #fbbf24; border: 1px solid rgba(251,191,36,0.18); }

/* ── Cursor pointer en interactivos ── */
.stButton > button,
.stDownloadButton > button,
[data-testid="stExpander"] summary,
[data-baseweb="tab"],
[data-testid="baseButton-secondary"],
[data-testid="baseButton-primary"],
.stRadio label,
.stCheckbox label,
.stSelectbox [data-baseweb="select"],
.stMultiSelect [data-baseweb="select"] {
    cursor: pointer !important;
    touch-action: manipulation;
}

/* ── Focus visible (accesibilidad teclado) ── */
.stButton > button:focus-visible,
.stDownloadButton > button:focus-visible {
    outline: 2px solid var(--fd-primary) !important;
    outline-offset: 2px !important;
    box-shadow: 0 0 0 4px rgba(86,171,248,0.20) !important;
}
[data-baseweb="tab"]:focus-visible {
    outline: 2px solid var(--fd-primary) !important;
    outline-offset: -2px !important;
    border-radius: var(--fd-radius-sm) !important;
}
.stTextInput input:focus-visible,
.stTextArea textarea:focus-visible {
    outline: 2px solid var(--fd-primary) !important;
    outline-offset: 0 !important;
}

/* ── Estado disabled en botones ── */
.stButton > button:disabled,
.stButton > button[disabled] {
    opacity: 0.45 !important;
    cursor: not-allowed !important;
    transform: none !important;
    box-shadow: none !important;
}

/* ── Transiciones consistentes en interactivos ── */
[data-testid="stExpander"] summary {
    transition: background 0.18s var(--fd-ease), color 0.18s var(--fd-ease) !important;
}
.stSelectbox > div > div:hover,
.stMultiSelect > div > div:hover {
    border-color: var(--fd-border-h) !important;
    box-shadow: 0 0 0 2px rgba(86,171,248,0.10) !important;
}

/* ── prefers-reduced-motion ── */
@media (prefers-reduced-motion: reduce) {
    *,
    *::before,
    *::after {
        animation-duration: 0.01ms !important;
        animation-iteration-count: 1 !important;
        transition-duration: 0.01ms !important;
    }
    [data-testid="stMetric"]:hover {
        transform: none !important;
    }
    .stButton > button:hover {
        transform: none !important;
    }
    .seo-score-card:hover {
        transform: none !important;
    }
}
</style>
"""

BRAND_HEADER = """
<div style="
    background: linear-gradient(145deg, rgba(86,171,248,0.06) 0%, rgba(139,127,255,0.04) 100%);
    border: 1px solid rgba(86,171,248,0.14);
    border-radius: 20px;
    padding: 1.2rem 1.8rem;
    margin-bottom: 1.6rem;
    display: flex; align-items: center; justify-content: space-between; gap: 1.6rem;
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    box-shadow: 0 4px 24px rgba(0,0,0,0.3), 0 0 40px rgba(86,171,248,0.06);">
  <div style="display:flex; align-items:center; gap:1rem;">
    <div style="
        width:38px; height:38px; border-radius:10px;
        background: linear-gradient(135deg, #56abf8 0%, #8b7fff 100%);
        display:flex; align-items:center; justify-content:center;
        flex-shrink:0;
        box-shadow: 0 0 20px rgba(86,171,248,0.3);">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#050810" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>
    </div>
    <div>
      <div style="
          font-family:'Sora',sans-serif;
          font-size:1.45rem; font-weight:800;
          background: linear-gradient(135deg, #56abf8, #8b7fff);
          -webkit-background-clip: text; -webkit-text-fill-color: transparent;
          background-clip: text; letter-spacing:-0.025em; line-height:1.1;">
        FullDash
      </div>
      <div style="font-size:0.65rem; color:#475569; letter-spacing:0.2em; text-transform:uppercase; margin-top:3px; font-weight:600;">
        Market Intelligence &nbsp;·&nbsp; SEO &amp; Trends
      </div>
    </div>
  </div>
  <div style="display:flex; gap:8px; align-items:center; flex-shrink:0;">
    <span style="
        background: rgba(52,211,153,0.10); color:#34d399;
        border: 1px solid rgba(52,211,153,0.22);
        border-radius:100px; padding:4px 14px;
        font-size:0.65rem; font-weight:800; letter-spacing:0.12em; text-transform:uppercase;
        display:inline-flex; align-items:center; gap:6px;">
      <span style="width:6px;height:6px;background:#34d399;border-radius:50%;box-shadow:0 0 6px #34d399;display:inline-block;animation:blink 2.4s ease-in-out infinite;"></span>
      Live
    </span>
  </div>
</div>
<style>@keyframes blink{0%,100%{opacity:1}50%{opacity:.25}}</style>
"""
