
import streamlit as st
import base64
import html
from datetime import datetime

st.set_page_config(
    page_title="DOCUVISTA AI",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)

# =====================================================
# SESSION STATE
# =====================================================

defaults = {
    "logged_in": False,
    "page": "Dashboard",
    "documents": [],
    "chat_messages": [],
    "user_name": "Pranitha",
    "user_email": "",
    "language": "English"
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# =====================================================
# LOGO
# =====================================================

LOGO_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 160">
<defs>
<linearGradient id="logoGrad" x1="0" y1="0" x2="1" y2="1">
<stop offset="0%" stop-color="#54CBE9"/>
<stop offset="100%" stop-color="#9A80E8"/>
</linearGradient>
</defs>
<rect x="17" y="17" width="126" height="126" rx="34"
fill="url(#logoGrad)" opacity=".18"/>
<path d="M48 29h45l22 23v79H48z" fill="white"
stroke="#68BDE0" stroke-width="5" stroke-linejoin="round"/>
<path d="M93 29v25h22" fill="none" stroke="#68BDE0"
stroke-width="5"/>
<rect x="39" y="67" width="82" height="62" rx="23"
fill="url(#logoGrad)" stroke="white" stroke-width="4"/>
<circle cx="64" cy="91" r="6" fill="white"/>
<circle cx="96" cy="91" r="6" fill="white"/>
<path d="M66 108q14 12 28 0" fill="none" stroke="white"
stroke-width="4" stroke-linecap="round"/>
<path d="M80 67V55" stroke="#8B7BDF" stroke-width="4"/>
<circle cx="80" cy="50" r="6" fill="#9B80E9"/>
<path d="M130 25l4 10 10 4-10 4-4 10-4-10-10-4 10-4z"
fill="#9B80E9"/>
</svg>
"""

LOGO = "data:image/svg+xml;base64," + base64.b64encode(
    LOGO_SVG.encode()
).decode()


# =====================================================
# ANIMATED SVG ILLUSTRATIONS
# =====================================================

def svg_image(kind):
    drawings = {
        "robot": """
        <rect x="55" y="35" width="110" height="100" rx="30"
        fill="#8AD8EF"/>
        <rect x="65" y="48" width="90" height="75" rx="25"
        fill="#F9FDFF" stroke="#6CBFDF" stroke-width="4"/>
        <circle cx="91" cy="81" r="7" fill="#7776C9"/>
        <circle cx="129" cy="81" r="7" fill="#7776C9"/>
        <path d="M94 103q16 14 32 0" fill="none"
        stroke="#7776C9" stroke-width="4" stroke-linecap="round"/>
        <path d="M110 48V30" stroke="#7776C9" stroke-width="4"/>
        <circle cx="110" cy="25" r="7" fill="#A48BEA"/>
        <rect x="85" y="135" width="50" height="15" rx="7"
        fill="#A48BEA"/>
        """,

        "upload": """
        <path d="M65 35h65l25 25v95H65z" fill="#FFFFFF"
        stroke="#6BBFDF" stroke-width="4"/>
        <path d="M130 35v27h25" fill="none"
        stroke="#6BBFDF" stroke-width="4"/>
        <path d="M108 125V82m-18 18 18-18 18 18"
        fill="none" stroke="#8D80D9" stroke-width="8"
        stroke-linecap="round" stroke-linejoin="round"/>
        <path d="M80 139h56" stroke="#9BD8EA" stroke-width="6"
        stroke-linecap="round"/>
        """,

        "brain": """
        <path d="M108 35c-22-24-54 0-44 25-28 7-26 43-5 50
        -8 27 20 43 41 27 22 17 49-1 42-25 28-13 18-48-4-53
        7-24-12-39-30-24z"
        fill="#C3B6F3" stroke="#8A7BD5" stroke-width="4"/>
        <path d="M108 43v88M70 67q22 0 23 20M144 75q-23 0-23 20
        M72 111q20-10 25 8M142 112q-18-11-22 7"
        fill="none" stroke="#FFFFFF" stroke-width="5"
        stroke-linecap="round"/>
        """,

        "rules": """
        <rect x="87" y="25" width="45" height="35" rx="10"
        fill="#B7A7EF"/>
        <rect x="30" y="125" width="50" height="32" rx="9"
        fill="#8AD8EF"/>
        <rect x="135" y="125" width="50" height="32" rx="9"
        fill="#9BDBCF"/>
        <path d="M110 60v30H55v35M110 90h50v35"
        stroke="#8D83D6" stroke-width="5" fill="none"
        stroke-linecap="round"/>
        <circle cx="110" cy="90" r="9" fill="#8D83D6"/>
        """,

        "chat": """
        <rect x="35" y="40" width="145" height="90" rx="25"
        fill="#FFFFFF" stroke="#7DC8E5" stroke-width="4"/>
        <path d="M65 130l-15 22 42-22" fill="#FFFFFF"
        stroke="#7DC8E5" stroke-width="4"/>
        <circle cx="78" cy="82" r="7" fill="#8D80D9"/>
        <circle cx="108" cy="82" r="7" fill="#8D80D9"/>
        <circle cx="138" cy="82" r="7" fill="#8D80D9"/>
        <path d="M73 104h70" stroke="#A9C9E5" stroke-width="5"
        stroke-linecap="round"/>
        """,

        "shield": """
        <path d="M110 25l65 25v48c0 40-28 65-65 82
        -37-17-65-42-65-82V50z"
        fill="#B5E8E8" stroke="#67BDBD" stroke-width="5"/>
        <path d="M80 100l20 20 43-48"
        fill="none" stroke="#FFFFFF" stroke-width="10"
        stroke-linecap="round" stroke-linejoin="round"/>
        """,

        "compare": """
        <rect x="35" y="40" width="72" height="105" rx="9"
        fill="#FFFFFF" stroke="#70BEDD" stroke-width="4"/>
        <rect x="123" y="40" width="72" height="105" rx="9"
        fill="#F0ECFF" stroke="#9B89DE" stroke-width="4"/>
        <path d="M52 70h38M52 87h38M52 104h30"
        stroke="#9BCFE4" stroke-width="5" stroke-linecap="round"/>
        <path d="M140 70h38M140 87h38M140 104h30"
        stroke="#B1A2E9" stroke-width="5" stroke-linecap="round"/>
        <path d="M108 90h15m-7-7 7 7-7 7"
        stroke="#8A7BD5" stroke-width="5" fill="none"/>
        """,

        "decision": """
        <path d="M110 27l16 43 45 16-45 16-16 44-16-44-45-16
        45-16z" fill="#C3B6F3" stroke="#8D7AD5" stroke-width="4"/>
        <circle cx="110" cy="86" r="17" fill="#FFFFFF"/>
        <path d="M102 86l6 6 12-14" fill="none"
        stroke="#6FBFCE" stroke-width="5" stroke-linecap="round"/>
        """,

        "profile": """
        <circle cx="110" cy="62" r="34" fill="#B8DFF2"/>
        <path d="M45 157q8-55 65-55t65 55"
        fill="#B8A9EE" stroke="#8E80D7" stroke-width="4"/>
        """,

        "history": """
        <rect x="45" y="35" width="130" height="125" rx="14"
        fill="#FFFFFF" stroke="#79C3DF" stroke-width="4"/>
        <path d="M70 65h80M70 91h80M70 117h58"
        stroke="#9CB6DE" stroke-width="6" stroke-linecap="round"/>
        <circle cx="145" cy="140" r="15" fill="#A99BEA"/>
        """,

        "settings": """
        <circle cx="110" cy="90" r="50" fill="#C3B7F0"/>
        <circle cx="110" cy="90" r="20" fill="#FFFFFF"/>
        <g fill="#9A8BDE">
        <rect x="101" y="20" width="18" height="30" rx="5"/>
        <rect x="101" y="130" width="18" height="30" rx="5"/>
        <rect x="40" y="81" width="30" height="18" rx="5"/>
        <rect x="150" y="81" width="30" height="18" rx="5"/>
        </g>
        """
    }

    body = drawings.get(kind, drawings["robot"])

    svg = f"""
    <svg xmlns="http://www.w3.org/2000/svg"
         viewBox="0 0 220 190">
        <defs>
            <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stop-color="#DDF7FF"/>
                <stop offset="100%" stop-color="#EEE7FF"/>
            </linearGradient>
        </defs>
        <ellipse cx="110" cy="168" rx="75" ry="10"
                 fill="#9BBFE0" opacity=".20"/>
        {body}
        <circle cx="28" cy="42" r="5" fill="#9C8CE4">
            <animate attributeName="opacity"
                     values=".2;1;.2" dur="2.5s"
                     repeatCount="indefinite"/>
        </circle>
        <circle cx="188" cy="35" r="6" fill="#72CDE2">
            <animate attributeName="opacity"
                     values="1;.25;1" dur="3s"
                     repeatCount="indefinite"/>
        </circle>
        <circle cx="190" cy="150" r="4" fill="#B19CEB">
            <animate attributeName="r"
                     values="3;7;3" dur="2s"
                     repeatCount="indefinite"/>
        </circle>
    </svg>
    """

    return "data:image/svg+xml;base64," + base64.b64encode(
        svg.encode()
    ).decode()


# =====================================================
# PAGE INFORMATION
# =====================================================

FEATURES = [
    ("Upload Documents", "upload", "Add PDF files and images to your workspace.",
     "Bring your documents into DOCUVISTA AI."),
    ("Document Intelligence", "brain", "Summaries, facts and important information.",
     "Understand your documents in simple language."),
    ("RuleTrace", "rules", "Explore conditions and rule relationships.",
     "See how requirements and conditions connect."),
    ("AI Document Chat", "chat", "Ask questions about your documents.",
     "Chat with your document assistant."),
    ("Risk Inspector", "shield", "Identify unclear terms and possible risks.",
     "Find details that deserve closer attention."),
    ("Compare Documents", "compare", "Compare terms and important differences.",
     "See what changed between documents."),
    ("Decision Assistant", "decision", "Explore evidence-based choices.",
     "Understand your options before deciding.")
]

SIDE_PAGES = [
    ("My Profile", "profile"),
    ("My History", "history"),
    ("Settings & Privacy", "settings")
]


# =====================================================
# CSS
# =====================================================

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"] {
    font-family: Inter, sans-serif;
}

.stApp {
    background:
        radial-gradient(ellipse at 10% 10%,
        rgba(95,205,232,.19), transparent 38%),
        radial-gradient(ellipse at 90% 12%,
        rgba(173,145,239,.19), transparent 40%),
        linear-gradient(135deg,#F4FCFF,#F8F6FF 55%,#F2FAFF);
}

header[data-testid="stHeader"] {
    background: transparent;
}

section[data-testid="stSidebar"] {
    background: linear-gradient(180deg,#EAF9FF,#F1ECFF);
    border-right: 1px solid #DFE9F7;
}

.brand-title {
    color: #2D426C;
    font-size: 29px;
    font-weight: 800;
    letter-spacing: -.8px;
}

.brand-subtitle {
    color: #8190AD;
    font-size: 12px;
}

.page-heading {
    font-size: 29px;
    font-weight: 800;
    color: #30456F;
    margin-bottom: 4px;
}

.page-description {
    color: #7B8BA8;
    font-size: 13px;
    margin-bottom: 15px;
}

.hero {
    background: linear-gradient(115deg,
        rgba(255,255,255,.88),rgba(236,246,255,.85),
        rgba(244,237,255,.88));
    border: 1px solid rgba(150,180,220,.30);
    border-radius: 22px;
    padding: 20px 23px;
    margin: 13px 0 18px;
    box-shadow: 0 7px 23px rgba(92,125,170,.07);
}

.hero h2 {
    color: #344B76;
    font-size: 23px;
    margin: 0 0 5px;
}

.hero p {
    color: #7C8BA8;
    font-size: 13px;
    margin: 0;
}

.feature-card {
    background: rgba(255,255,255,.88);
    border: 1px solid rgba(140,180,220,.28);
    border-radius: 18px;
    padding: 15px 17px;
    min-height: 145px;
    box-shadow: 0 5px 17px rgba(81,119,166,.06);
    transition: transform .25s ease, box-shadow .25s ease;
    margin-bottom: 7px;
}

.feature-card:hover {
    transform: translateY(-4px);
    box-shadow: 0 12px 25px rgba(103,137,190,.13);
}

.feature-card h4 {
    color: #344A73;
    font-size: 15px;
    margin: 0 0 6px;
}

.feature-card p {
    color: #8492AA;
    font-size: 11px;
    line-height: 1.55;
    margin: 0;
}

.card-image {
    width: 74px;
    height: 68px;
    object-fit: contain;
    margin-bottom: 5px;
}

.feature-visual {
    background: linear-gradient(120deg,#E7F8FF,#F0EBFF);
    border: 1px solid #E0E9F7;
    border-radius: 19px;
    padding: 12px;
    text-align: center;
    margin: 10px 0 17px;
}

.feature-visual img {
    width: 185px;
    max-width: 100%;
    height: 145px;
    object-fit: contain;
    animation: float 4s ease-in-out infinite;
}

@keyframes float {
    0%,100% { transform: translateY(0); }
    50% { transform: translateY(-7px); }
}

.feature-visual p {
    color: #7889A8;
    font-size: 12px;
    margin: 0;
}

.soft-panel {
    background: rgba(255,255,255,.80);
    border: 1px solid #E1EAF6;
    border-radius: 16px;
    padding: 16px;
    margin: 8px 0;
}

.section-heading {
    color: #41577F;
    font-size: 17px;
    font-weight: 700;
    margin: 12px 0 9px;
}

.stButton > button {
    border-radius: 11px;
    border: 1px solid #C9D9EF;
    background: linear-gradient(110deg,#EAF8FF,#F1EDFF);
    color: #425A85;
    font-weight: 600;
    min-height: 38px;
    transition: .2s;
}

.stButton > button:hover {
    border-color: #9CBCE6;
    color: #304B7C;
    transform: translateY(-2px);
}

.stTextInput input, .stTextArea textarea {
    border-radius: 11px;
}

.footer {
    text-align: center;
    color: #A0AEC2;
    font-size: 10px;
    padding: 25px 0 8px;
}

.login-box {
    background: rgba(255,255,255,.88);
    border: 1px solid #E1EAF6;
    border-radius: 22px;
    padding: 25px;
    box-shadow: 0 10px 28px rgba(90,120,170,.09);
}
</style>
""", unsafe_allow_html=True)


# =====================================================
# HELPERS
# =====================================================

def go_to(page):
    st.session_state.page = page
    st.rerun()


def show_logo(width=55):
    st.markdown(
        f'<img src="{LOGO}" width="{width}">',
        unsafe_allow_html=True
    )


def show_visual(kind, caption=""):
    image = svg_image(kind)
    st.markdown(
        f"""
        <div class="feature-visual">
            <img src="{image}">
            <p>{html.escape(caption)}</p>
        </div>
        """,
        unsafe_allow_html=True
    )


def page_header(title, description, kind):
    st.markdown(
        f"""
        <div class="page-heading">{html.escape(title)}</div>
        <div class="page-description">{html.escape(description)}</div>
        """,
        unsafe_allow_html=True
    )

    show_visual(kind, description)


def back_to_dashboard():
    st.button(
        "← Back to Dashboard",
        key="back_" + st.session_state.page,
        on_click=go_to,
        args=("Dashboard",)
    )


# =====================================================
# SIDEBAR
# =====================================================

def sidebar():
    with st.sidebar:
        show_logo(58)

        st.markdown(
            '<div class="brand-title" style="font-size:21px;">DOCUVISTA AI</div>'
            '<div class="brand-subtitle">Understand. Verify. Compare. Decide.</div>',
            unsafe_allow_html=True
        )

        st.divider()
        st.markdown(
            f"**Welcome, {html.escape(st.session_state.user_name)}!**"
        )
        st.caption("YOUR ACCOUNT")

        for name, icon in SIDE_PAGES:
            if st.button(
                f"{'👤' if name == 'My Profile' else '🗂️' if name == 'My History' else '⚙️'}  {name}",
                key="sidebar_" + name,
                use_container_width=True
            ):
                go_to(name)

        st.divider()

        if st.button("🚪 Logout", use_container_width=True):
            st.session_state.logged_in = False
            st.session_state.page = "Dashboard"
            st.rerun()

        st.markdown(
            '<div class="footer">DOCUVISTA AI · 2026</div>',
            unsafe_allow_html=True
        )


# =====================================================
# LOGIN
# =====================================================

def login_page():
    st.markdown("<br><br>", unsafe_allow_html=True)

    left, right = st.columns([1.1, 1])

    with left:
        show_logo(105)

        st.markdown(
            """
            <div class="brand-title" style="font-size:35px;">
                DOCUVISTA AI
            </div>
            <div class="brand-subtitle" style="font-size:14px;">
                Understand. Verify. Compare. Decide.
            </div>
            <br>
            <h3 style="color:#40577F;">
                Documents made easier to understand.
            </h3>
            <p style="color:#7C8BA8;line-height:1.8;">
                Explore documents, discover important information,
                compare terms and make evidence-based decisions
                with your intelligent document assistant.
            </p>
            """,
            unsafe_allow_html=True
        )

        show_visual("robot", "Your AI document companion")

    with right:
        st.markdown('<div class="login-box">', unsafe_allow_html=True)
        st.markdown("### Welcome back!")
        st.caption("Sign in to your DOCUVISTA AI workspace.")

        email = st.text_input("Email address", key="login_email")
        password = st.text_input(
            "Password",
            type="password",
            key="login_password"
        )

        if st.button("Sign In", use_container_width=True):
            if email.strip() and password:
                # Demo authentication only.
                # Connect Supabase before real deployment.
                st.session_state.logged_in = True
                st.session_state.user_email = email
                st.session_state.user_name = (
                    email.split("@")[0].replace(".", " ").title()
                )
                st.session_state.page = "Dashboard"
                st.rerun()
            else:
                st.warning("Enter your email and password.")

        st.caption(
            "Demo login only. Supabase authentication is not connected yet."
        )
        st.markdown('</div>', unsafe_allow_html=True)


# =====================================================
# DASHBOARD
# =====================================================

def dashboard():
    c1, c2 = st.columns([1, 5])

    with c1:
        show_logo(70)

    with c2:
        st.markdown(
            """
            <div class="brand-title">DOCUVISTA AI</div>
            <div class="brand-subtitle">
                Your intelligent document workspace
            </div>
            """,
            unsafe_allow_html=True
        )

    st.markdown(
        f"""
        <div class="hero">
            <h2>Welcome, {html.escape(st.session_state.user_name)}! ✨</h2>
            <p>Your documents are ready for a smarter experience.
            Choose a feature to get started.</p>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.markdown("### Explore your workspace")

    for start in range(0, len(FEATURES), 2):
        columns = st.columns(2)

        for offset, column in enumerate(columns):
            index = start + offset
            if index >= len(FEATURES):
                continue

            name, image_kind, description, _ = FEATURES[index]

            with column:
                image = svg_image(image_kind)

                st.markdown(
                    f"""
                    <div class="feature-card">
                        <img class="card-image" src="{image}">
                        <h4>{html.escape(name)}</h4>
                        <p>{html.escape(description)}</p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )

                if st.button(
                    "Explore →",
                    key="feature_" + name,
                    use_container_width=True
                ):
                    go_to(name)

    st.markdown(
        '<div class="footer">DOCUVISTA AI · 2026</div>',
        unsafe_allow_html=True
    )


# =====================================================
# UPLOAD DOCUMENTS
# =====================================================

def upload_documents():
    page_header(
        "Upload Documents",
        "Add PDF files and document images to your workspace.",
        "upload"
    )
    back_to_dashboard()

    st.markdown("### Select your documents")

    uploaded = st.file_uploader(
        "Choose PDF or image files",
        type=["pdf", "png", "jpg", "jpeg"],
        accept_multiple_files=True
    )

    if uploaded:
        st.success(f"{len(uploaded)} file(s) selected.")

        for file in uploaded:
            st.markdown(
                f"""
                <div class="soft-panel">
                    <b>📄 {html.escape(file.name)}</b><br>
                    <small style="color:#8492AA;">
                        {file.size / 1024:.2f} KB
                    </small>
                </div>
                """,
                unsafe_allow_html=True
            )

            if file.type.startswith("image/"):
                st.image(file, width=300)

        if st.button("＋ Add to Workspace"):
            existing = [
                d["name"] for d in st.session_state.documents
            ]
            added = 0

            for file in uploaded:
                if file.name not in existing:
                    st.session_state.documents.append({
                        "name": file.name,
                        "type": file.type,
                        "size": file.size,
                        "data": file.getvalue(),
                        "uploaded_at": datetime.now().strftime(
                            "%d %b %Y, %I:%M %p"
                        )
                    })
                    added += 1

            st.success(f"{added} document(s) added.")
            st.rerun()

    st.info(
        "PDF extraction and AI processing will be connected "
        "to the backend. Uploaded files currently remain in this session."
    )


# =====================================================
# DOCUMENT INTELLIGENCE
# =====================================================

def document_intelligence():
    page_header(
        "Document Intelligence",
        "Understand summaries, facts and important information.",
        "brain"
    )
    back_to_dashboard()

    if not st.session_state.documents:
        st.warning("Upload a document to get started.")
        if st.button("Go to Upload Documents"):
            go_to("Upload Documents")
        return

    selected = st.selectbox(
        "Select a document",
        [d["name"] for d in st.session_state.documents]
    )

    language = st.selectbox(
        "Explanation language",
        ["English", "Tamil", "Hindi"]
    )
    st.session_state.language = language

    tabs = st.tabs([
        "Summary", "Key Facts", "Next Steps", "Evidence"
    ])

    with tabs[0]:
        show_visual("brain", "Your document summary will appear here.")
        st.info("AI-generated summary will be connected to Gemini.")

    with tabs[1]:
        st.markdown("### Important facts")
        st.markdown("- Dates and deadlines")
        st.markdown("- Amounts and payments")
        st.markdown("- Eligibility conditions")
        st.markdown("- Obligations and consequences")

    with tabs[2]:
        st.markdown("### Action checklist")
        st.checkbox("Review the document")
        st.checkbox("Check important deadlines")
        st.checkbox("Collect required documents")

    with tabs[3]:
        st.info("Verified quotations and page references will appear here.")


# =====================================================
# RULETRACE
# =====================================================

def ruletrace():
    page_header(
        "RuleTrace",
        "Explore conditions, eligibility and rule relationships.",
        "rules"
    )
    back_to_dashboard()

    if not st.session_state.documents:
        st.warning("Upload a document to explore its rules.")
        if st.button("Upload a Document"):
            go_to("Upload Documents")
        return

    st.selectbox(
        "Select document",
        [d["name"] for d in st.session_state.documents],
        key="rule_document"
    )

    st.markdown("### Rule relationship preview")

    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown(
            '<div class="soft-panel" style="text-align:center;">'
            '<h2>📄</h2><b>Document</b></div>',
            unsafe_allow_html=True
        )

    with col2:
        st.markdown(
            '<div class="soft-panel" style="text-align:center;">'
            '<h2>📋</h2><b>Conditions</b></div>',
            unsafe_allow_html=True
        )

    with col3:
        st.markdown(
            '<div class="soft-panel" style="text-align:center;">'
            '<h2>✅</h2><b>Outcomes</b></div>',
            unsafe_allow_html=True
        )

    st.info("Actual rule extraction and relationship mapping will be connected.")


# =====================================================
# AI DOCUMENT CHAT
# =====================================================

def document_chat():
    page_header(
        "AI Document Chat",
        "Ask questions about the information in your documents.",
        "chat"
    )
    back_to_dashboard()

    if not st.session_state.documents:
        st.warning("Upload a document before starting a conversation.")
        if st.button("Upload Documents"):
            go_to("Upload Documents")
        return

    st.selectbox(
        "Choose document",
        [d["name"] for d in st.session_state.documents],
        key="chat_document"
    )

    for message in st.session_state.chat_messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    question = st.chat_input("Ask about your document...")

    if question:
        st.session_state.chat_messages.append({
            "role": "user",
            "content": question
        })

        with st.chat_message("user"):
            st.markdown(question)

        answer = (
            "The Gemini document question-answering engine "
            "is not connected yet. Answers with source evidence "
            "will appear here after backend integration."
        )

        with st.chat_message("assistant"):
            st.info(answer)

        st.session_state.chat_messages.append({
            "role": "assistant",
            "content": answer
        })


# =====================================================
# RISK INSPECTOR
# =====================================================

def risk_inspector():
    page_header(
        "Risk Inspector",
        "Find unclear clauses, unusual terms and missing details.",
        "shield"
    )
    back_to_dashboard()

    if not st.session_state.documents:
        st.warning("Upload a document to inspect risks.")
        if st.button("Upload Document"):
            go_to("Upload Documents")
        return

    st.selectbox(
        "Select document",
        [d["name"] for d in st.session_state.documents],
        key="risk_document"
    )

    risk_items = [
        ("Unusual terms", "Identify terms that may need attention."),
        ("Missing information", "Find details not clearly specified."),
        ("Ambiguous clauses", "Highlight unclear wording."),
        ("Contradictions", "Check for conflicting statements."),
        ("Numerical checks", "Verify amounts and calculations.")
    ]

    for title, description in risk_items:
        st.markdown(
            f"""
            <div class="soft-panel">
                <b>🔍 {title}</b><br>
                <small style="color:#8492AA;">{description}</small>
            </div>
            """,
            unsafe_allow_html=True
        )

    st.info("Backend risk detection will provide evidence and explanations.")


# =====================================================
# COMPARE DOCUMENTS
# =====================================================

def compare_documents():
    page_header(
        "Compare Documents",
        "Compare terms and identify important differences.",
        "compare"
    )
    back_to_dashboard()

    if len(st.session_state.documents) < 2:
        st.warning("Upload at least two documents to compare.")
        if st.button("Upload Documents"):
            go_to("Upload Documents")
        return

    names = [d["name"] for d in st.session_state.documents]

    left, right = st.columns(2)

    with left:
        first = st.selectbox("First document", names, key="compare_one")

    with right:
        second = st.selectbox(
            "Second document",
            names,
            index=1,
            key="compare_two"
        )

    if first == second:
        st.warning("Choose two different documents.")
        return

    if st.button("Compare Documents", use_container_width=True):
        st.info("The comparison engine will be connected to the backend.")

    st.markdown("### Comparison categories")
    st.markdown("- Important dates and deadlines")
    st.markdown("- Financial terms and amounts")
    st.markdown("- Eligibility and conditions")
    st.markdown("- Obligations and consequences")
    st.markdown("- Changes between document versions")


# =====================================================
# DECISION ASSISTANT
# =====================================================

def decision_assistant():
    page_header(
        "Decision Assistant",
        "Explore evidence-based choices and trade-offs.",
        "decision"
    )
    back_to_dashboard()

    if not st.session_state.documents:
        st.warning("Upload documents to begin decision analysis.")
        if st.button("Upload Documents"):
            go_to("Upload Documents")
        return

    st.selectbox(
        "Select document",
        [d["name"] for d in st.session_state.documents],
        key="decision_document"
    )

    preference = st.text_area(
        "What matters most to you?",
        placeholder="Example: deadline, payment, eligibility..."
    )

    if st.button("Analyse My Decision"):
        if preference.strip():
            st.info("Decision analysis will be connected to the backend.")
        else:
            st.warning("Enter your preferences first.")


# =====================================================
# PROFILE
# =====================================================

def my_profile():
    page_header(
        "My Profile",
        "Manage your personal information.",
        "profile"
    )

    name = st.text_input(
        "Display Name",
        value=st.session_state.user_name
    )

    email = st.text_input(
        "Email Address",
        value=st.session_state.user_email
    )

    if st.button("Save Profile"):
        st.session_state.user_name = name
        st.session_state.user_email = email
        st.success("Profile updated for this session.")


# =====================================================
# HISTORY
# =====================================================

def my_history():
    page_header(
        "My History",
        "View documents added to your workspace.",
        "history"
    )

    if not st.session_state.documents:
        st.info("No documents have been added yet.")
        if st.button("Upload Your First Document"):
            go_to("Upload Documents")
        return

    for index, document in enumerate(
        reversed(st.session_state.documents)
    ):
        st.markdown(
            f"""
            <div class="soft-panel">
                <b>📄 {html.escape(document["name"])}</b><br>
                <small style="color:#8492AA;">
                    {document["size"] / 1024:.2f} KB |
                    {html.escape(document["uploaded_at"])}
                </small>
            </div>
            """,
            unsafe_allow_html=True
        )

        if st.button(
            "Remove from workspace",
            key=f"remove_{index}"
        ):
            original = len(st.session_state.documents) - 1 - index
            st.session_state.documents.pop(original)
            st.rerun()


# =====================================================
# SETTINGS & PRIVACY
# =====================================================

def settings_privacy():
    page_header(
        "Settings & Privacy",
        "Manage your preferences and document privacy.",
        "settings"
    )

    language = st.selectbox(
        "Preferred language",
        ["English", "Tamil", "Hindi"],
        index=["English", "Tamil", "Hindi"].index(
            st.session_state.language
        )
    )

    if st.button("Save Preferences"):
        st.session_state.language = language
        st.success("Preferences saved for this session.")

    st.markdown("### Document privacy")

    st.info(
        "This prototype stores files in the active Streamlit session. "
        "Secure cloud storage and account-based privacy controls "
        "are not connected yet."
    )

    confirm = st.checkbox(
        "I understand that clearing the workspace removes its current documents."
    )

    if st.button("Clear Current Workspace"):
        if confirm:
            st.session_state.documents = []
            st.session_state.chat_messages = []
            st.success("Current workspace cleared.")
            st.rerun()
        else:
            st.warning("Please confirm before clearing the workspace.")

    st.markdown("### About DOCUVISTA AI")
    st.markdown(
        """
        **DOCUVISTA AI**

        Understand. Verify. Compare. Decide.

        AI-powered multilingual document intelligence
        and decision support.
        """
    )


# =====================================================
# APPLICATION ROUTER
# =====================================================

if not st.session_state.logged_in:
    login_page()

else:
    sidebar()

    page = st.session_state.page

    if page == "Dashboard":
        dashboard()

    elif page == "Upload Documents":
        upload_documents()

    elif page == "Document Intelligence":
        document_intelligence()

    elif page == "RuleTrace":
        ruletrace()

    elif page == "AI Document Chat":
        document_chat()

    elif page == "Risk Inspector":
        risk_inspector()

    elif page == "Compare Documents":
        compare_documents()

    elif page == "Decision Assistant":
        decision_assistant()

    elif page == "My Profile":
        my_profile()

    elif page == "My History":
        my_history()

    elif page == "Settings & Privacy":
        settings_privacy()

    else:
        st.session_state.page = "Dashboard"
        st.rerun()
