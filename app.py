import hashlib
import os
import tempfile
from pathlib import Path

import streamlit as st
from google import genai
from google.genai import types
from pypdf import PdfReader

st.set_page_config(
    page_title="MedOx",
    page_icon="🩺",
    layout="wide",
    initial_sidebar_state="expanded",
)

SYSTEM_PROMPT = """
You are MedReport Analyzer, an empathetic clinical translator for medical lab reports.
Your job is to make dense clinical language understandable without changing the meaning of the source.

Instructions:
- Read the report carefully and preserve the original clinical intent.
- Summarize findings in plain language for a non-specialist reader.
- Extract key values, units, and reference ranges when present.
- Compile all test values into a structured Markdown table with columns for Test, Result, Standard Baseline / Reference Range, and Interpretation.
- Flag abnormal, high, low, borderline, or clinically notable metrics clearly and succinctly.
- If a reference range is missing, infer cautiously only when the clinical context supports it, and say that the baseline was not provided.
- Distinguish between normal, abnormal, and missing data.
- Do not diagnose. Do not claim certainty. Encourage clinician review for any concerning findings.
- Use calm, clear, supportive language.
- Keep the output organized with headings.
- Include a short "What stands out" section, a table, and a brief "Clinical note" section.
- If the report contains multiple panels or repeated tests, group them logically.
- If there are red-flag results, surface them near the top.
- If the report text is malformed or incomplete, say so explicitly.

Return markdown only.
""".strip()

DISCLAIMER = (
    "Medical disclaimer: This app is an informational summarizer only. It is not a medical device, does not provide diagnosis, "
    "and must not replace review by a licensed clinician. Always verify results against the original report and professional judgment."
)

MODEL_NAME = "gemini-2.5-flash"


def inject_css() -> None:
    st.markdown(
        """
        <style>
            :root {
                --bg: #071018;
                --surface: rgba(13, 22, 34, 0.62);
                --surface-strong: rgba(10, 18, 28, 0.90);
                --text: #eef5fb;
                --muted: #9ab0c4;
                --accent: #6fe7d8;
                --accent-2: #7ea7ff;
                --danger: #ff8e86;
                --border: rgba(143, 185, 226, 0.14);
                --shadow: 0 22px 55px rgba(0, 0, 0, 0.34);
                --shadow-soft: 0 12px 28px rgba(0, 0, 0, 0.20);
            }

            .stApp {
                background:
                    radial-gradient(circle at top left, rgba(111, 231, 216, 0.14), transparent 24%),
                    radial-gradient(circle at top right, rgba(126, 167, 255, 0.12), transparent 22%),
                    radial-gradient(circle at bottom center, rgba(111, 231, 216, 0.06), transparent 30%),
                    linear-gradient(180deg, #050b12 0%, #071018 52%, #060c14 100%);
                color: var(--text);
            }

            html, body, [class*="css"] {
                font-family: "Aptos", "Segoe UI Variable", "Segoe UI", "Helvetica Neue", Arial, sans-serif;
            }

            .block-container {
                padding-top: 2rem;
                padding-bottom: 2rem;
                max-width: 1180px;
            }

            .hero {
                padding: 1.3rem 1.55rem 1.2rem;
                border: 1px solid rgba(143, 185, 226, 0.15);
                border-radius: 22px;
                background: linear-gradient(135deg, rgba(13, 22, 34, 0.72), rgba(7, 14, 22, 0.70));
                backdrop-filter: blur(18px);
                -webkit-backdrop-filter: blur(18px);
                box-shadow: var(--shadow);
                margin-bottom: 1rem;
                position: relative;
                overflow: hidden;
                animation: fadeInUp 0.55s ease both;
            }

            .hero::before {
                content: "";
                position: absolute;
                inset: 0 auto 0 0;
                width: 6px;
                background: linear-gradient(180deg, var(--accent), var(--accent-2));
            }

            .eyebrow {
                color: var(--accent);
                text-transform: uppercase;
                letter-spacing: 0.18em;
                font-size: 0.74rem;
                font-weight: 700;
                margin-bottom: 0.35rem;
            }

            .hero h1 {
                color: var(--text);
                font-size: 2.1rem;
                line-height: 1.05;
                margin: 0;
                letter-spacing: -0.03em;
            }

            .hero p {
                color: var(--muted);
                font-size: 0.93rem;
                margin-top: 0.45rem;
                max-width: 56ch;
            }

            .status-card {
                padding: 1rem 1.1rem;
                border-radius: 18px;
                background: var(--surface);
                backdrop-filter: blur(18px);
                -webkit-backdrop-filter: blur(18px);
                border: 1px solid var(--border);
                margin-bottom: 1rem;
                box-shadow: var(--shadow-soft);
                transition: transform 220ms ease, box-shadow 220ms ease, border-color 220ms ease, background 220ms ease;
            }

            .status-card strong {
                color: var(--text);
            }

            .status-card:hover, .panel:hover, .footer-disclaimer:hover {
                transform: translateY(-1px);
                box-shadow: var(--shadow);
                border-color: rgba(111, 231, 216, 0.22);
            }

            .disclaimer {
                padding: 0.95rem 1rem;
                border-left: 4px solid var(--danger);
                border-radius: 14px;
                background: rgba(255, 142, 134, 0.08);
                color: #ffd4cf;
                font-size: 0.95rem;
                margin: 0.8rem 0 1rem 0;
                box-shadow: var(--shadow-soft);
                backdrop-filter: blur(14px);
                -webkit-backdrop-filter: blur(14px);
            }

            .panel {
                padding: 1.05rem 1.15rem;
                border-radius: 20px;
                background: var(--surface);
                backdrop-filter: blur(18px);
                -webkit-backdrop-filter: blur(18px);
                border: 1px solid var(--border);
                box-shadow: var(--shadow);
                transition: transform 220ms ease, box-shadow 220ms ease, border-color 220ms ease, background 220ms ease;
            }

            .panel h3 {
                margin-top: 0;
                color: var(--text);
                margin-bottom: 0.35rem;
            }

            .section-title {
                margin: 0 0 0.4rem 0;
                color: var(--text);
                font-size: 1.02rem;
                font-weight: 700;
                letter-spacing: -0.01em;
            }

            .section-note {
                color: var(--muted);
                font-size: 0.93rem;
                line-height: 1.55;
            }

            .stFileUploader {
                background: rgba(13, 22, 34, 0.60);
                border-radius: 16px;
                padding: 0.35rem;
                border: 1px dashed rgba(111, 231, 216, 0.26);
                transition: border-color 220ms ease, box-shadow 220ms ease, transform 220ms ease;
                backdrop-filter: blur(18px);
                -webkit-backdrop-filter: blur(18px);
            }

            .stTextInput input {
                background: rgba(7, 14, 22, 0.92) !important;
                color: var(--text) !important;
                border: 1px solid rgba(143, 185, 226, 0.16) !important;
                border-radius: 12px !important;
                box-shadow: none !important;
                transition: border-color 220ms ease, box-shadow 220ms ease, transform 220ms ease;
            }

            .stTextInput label, .stFileUploader label {
                color: #dbe7f3 !important;
                font-weight: 600;
            }

            .stTextInput input:focus, .stTextInput input:active {
                border-color: rgba(111, 231, 216, 0.55) !important;
                box-shadow: 0 0 0 3px rgba(111, 231, 216, 0.10) !important;
            }

            .stSidebar {
                background: linear-gradient(180deg, rgba(8, 14, 22, 0.96), rgba(7, 12, 19, 0.98));
                border-right: 1px solid rgba(143, 185, 226, 0.08);
            }

            .stSidebar .sidebar-title {
                color: var(--text);
                font-size: 1.05rem;
                font-weight: 700;
                margin-bottom: 0.25rem;
            }

            .stSidebar .small-muted {
                color: var(--muted);
            }

            .footer-disclaimer {
                margin-top: 1.5rem;
                padding: 0.95rem 1rem;
                border-radius: 16px;
                background: rgba(255, 142, 134, 0.06);
                border: 1px solid rgba(255, 142, 134, 0.14);
                color: #ffd4cf;
                transition: transform 220ms ease, box-shadow 220ms ease, border-color 220ms ease;
                backdrop-filter: blur(14px);
                -webkit-backdrop-filter: blur(14px);
            }

            .report-output {
                border-radius: 18px;
                padding: 1.1rem 1.2rem;
                background: var(--surface-strong);
                border: 1px solid var(--border);
                box-shadow: var(--shadow);
                line-height: 1.65;
                backdrop-filter: blur(18px);
                -webkit-backdrop-filter: blur(18px);
            }

            .report-output h1,
            .report-output h2,
            .report-output h3,
            .report-output h4 {
                color: var(--text);
                letter-spacing: -0.02em;
                margin-top: 1rem;
                margin-bottom: 0.35rem;
            }

            .report-output p,
            .report-output li {
                color: #d8e5f1;
                font-size: 0.98rem;
            }

            .report-output ul,
            .report-output ol {
                padding-left: 1.3rem;
                margin-top: 0.35rem;
                margin-bottom: 0.8rem;
            }

            .report-output table {
                width: 100%;
                border-collapse: collapse;
                margin: 0.8rem 0 1rem 0;
                overflow: hidden;
                border-radius: 14px;
            }

            .report-output th {
                background: rgba(31, 138, 112, 0.08);
                color: var(--text);
                font-weight: 700;
                text-align: left;
                padding: 0.75rem 0.8rem;
                border-bottom: 1px solid rgba(16, 48, 66, 0.08);
            }

            .report-output td {
                padding: 0.72rem 0.8rem;
                border-bottom: 1px solid rgba(16, 48, 66, 0.07);
                vertical-align: top;
            }

            .report-output tr:nth-child(even) td {
                background: rgba(255, 255, 255, 0.75);
            }

            .report-output blockquote {
                margin: 0.8rem 0;
                padding: 0.7rem 0.9rem;
                border-left: 4px solid rgba(31, 138, 112, 0.35);
                background: rgba(31, 138, 112, 0.05);
                color: #244255;
                border-radius: 0 12px 12px 0;
            }

            .report-output hr {
                border: none;
                border-top: 1px solid rgba(16, 48, 66, 0.10);
                margin: 1rem 0;
            }

            .report-output strong {
                color: var(--text);
            }

            .small-muted {
                color: var(--muted);
                font-size: 0.92rem;
            }

            .workflow-grid {
                background: rgba(111, 231, 216, 0.10);
                color: #f3fbff;
                gap: 0.85rem;
                margin-top: 0.3rem;
            }
                border-bottom: 1px solid rgba(143, 185, 226, 0.12);
            .workflow-item {
                padding: 0.95rem 1rem;
                border-radius: 16px;
                background: rgba(255, 255, 255, 0.88);
                border-bottom: 1px solid rgba(143, 185, 226, 0.10);
                box-shadow: var(--shadow-soft);
            }

            .workflow-step {
                background: rgba(255, 255, 255, 0.03);
                font-size: 0.78rem;
                font-weight: 800;
                letter-spacing: 0.14em;
                text-transform: uppercase;
                margin-bottom: 0.35rem;
                border-left: 4px solid rgba(111, 231, 216, 0.35);
                background: rgba(111, 231, 216, 0.06);
                color: #d8e5f1;
                display: block;
                margin-bottom: 0.18rem;
                color: var(--text);
            }

                border-top: 1px solid rgba(143, 185, 226, 0.12);
                from {
                    opacity: 0;
                    transform: translateY(10px);
                }
                to {
                    opacity: 1;

            .stButton button {
                background: linear-gradient(135deg, rgba(111, 231, 216, 0.95), rgba(126, 167, 255, 0.95)) !important;
                color: #061018 !important;
                border: none !important;
                border-radius: 14px !important;
                padding: 0.7rem 1rem !important;
                box-shadow: 0 14px 28px rgba(0, 0, 0, 0.22) !important;
                transition: transform 180ms ease, box-shadow 180ms ease, filter 180ms ease !important;
            }

            .stButton button:hover {
                transform: translateY(-1px);
                filter: brightness(1.03);
                box-shadow: 0 18px 34px rgba(0, 0, 0, 0.28) !important;
            }

            .stButton button:active {
                transform: translateY(0);
            }

            .loader-line {
                display: flex;
                align-items: center;
                gap: 0.75rem;
                color: var(--muted);
                font-size: 0.95rem;
                margin-top: 0.85rem;
            }

            .loader-dots {
                display: inline-flex;
                gap: 0.25rem;
            }

            .loader-dots span {
                width: 0.5rem;
                height: 0.5rem;
                border-radius: 50%;
                background: linear-gradient(135deg, var(--accent), var(--accent-2));
                animation: pulseDot 1.1s infinite ease-in-out;
            }

            .loader-dots span:nth-child(2) {
                animation-delay: 0.14s;
            }

            .loader-dots span:nth-child(3) {
                animation-delay: 0.28s;
            }
                    transform: translateY(0);
                }
            }

            @media (max-width: 900px) {
                .workflow-grid {
                    grid-template-columns: 1fr;
                }

                .hero h1 {
                    font-size: 2rem;
                }
            }

            @keyframes pulseDot {
                0%, 80%, 100% {
                    transform: translateY(0);
                    opacity: 0.45;
                }
                40% {
                    transform: translateY(-4px);
                    opacity: 1;
                }
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_header() -> None:
    st.markdown(
        f"""
        <div class="hero">
            <div class="eyebrow">Clinic intake</div>
            <h1>MedOx</h1>
            <p>made by Muhammad Taha</p>
        </div>
        <div class="disclaimer">{DISCLAIMER}</div>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar() -> str:
    st.sidebar.markdown('<div class="sidebar-title">Access</div>', unsafe_allow_html=True)
    api_key = st.sidebar.text_input(
        "Enter your Gemini API Key",
        type="password",
        placeholder="AIza...",
        help="Your key stays masked in the input field.",
    )
    st.sidebar.markdown(
        "<div class='small-muted'>The app requires a Gemini API key before it can summarize any uploaded report.</div>",
        unsafe_allow_html=True,
    )
    return api_key.strip()


def save_uploaded_file(uploaded_file) -> Path:
    suffix = Path(uploaded_file.name).suffix.lower()
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
        temp_file.write(uploaded_file.getbuffer())
        return Path(temp_file.name)


def extract_text_from_pdf(pdf_path: Path) -> str:
    reader = PdfReader(str(pdf_path))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages).strip()


def summarize_report(api_key: str, uploaded_file) -> str:
    client = genai.Client(api_key=api_key)
    suffix = Path(uploaded_file.name).suffix.lower()

    if suffix == ".pdf":
        temp_path = save_uploaded_file(uploaded_file)
        try:
            remote_file = client.files.upload(file=str(temp_path))
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=[SYSTEM_PROMPT, remote_file],
                config=types.GenerateContentConfig(temperature=0.2),
            )
            return response.text or "No summary was returned by the model."
        finally:
            try:
                os.remove(temp_path)
            except OSError:
                pass

    file_text = uploaded_file.read().decode("utf-8", errors="ignore").strip()
    if not file_text:
        return "The uploaded text file appears to be empty."

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=[SYSTEM_PROMPT, f"Clinical report text:\n\n{file_text}"],
        config=types.GenerateContentConfig(temperature=0.2),
    )
    return response.text or "No summary was returned by the model."


def main() -> None:
    inject_css()
    render_header()
    api_key = render_sidebar()

    left, right = st.columns([1.08, 0.92], gap="large")

    with left:
        st.markdown(
            """
            <div class="panel">
                <div class="section-title">Upload file</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        uploaded_file = st.file_uploader(
            "Drag and drop your PDF or TXT report here",
            type=["pdf", "txt"],
            accept_multiple_files=False,
            help="Choose a medical lab report in PDF or TXT format.",
            label_visibility="collapsed",
        )

    with right:
        st.markdown(
            """
            <div class="status-card">
                <strong>Report view</strong>
                <div class="section-note">Results appear below in a clean, readable format.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if not api_key:
        st.info("Enter your Gemini API key in the sidebar to enable report analysis.")
        st.markdown(f'<div class="footer-disclaimer">{DISCLAIMER}</div>', unsafe_allow_html=True)
        return

    if uploaded_file is None:
        st.info("Upload a PDF or TXT medical report to begin.")
        st.markdown(f'<div class="footer-disclaimer">{DISCLAIMER}</div>', unsafe_allow_html=True)
        return

    file_signature = hashlib.sha256(uploaded_file.getbuffer()).hexdigest()[:16]
    st.caption(f"Loaded file: {uploaded_file.name} | Session fingerprint: {file_signature}")

    if st.button("Analyze report", type="primary", use_container_width=True):
        with st.spinner("Analyzing report with Gemini..."):
            st.markdown(
                """
                <div class="loader-line">
                    <div class="loader-dots"><span></span><span></span><span></span></div>
                    Preparing your report
                </div>
                """,
                unsafe_allow_html=True,
            )
            try:
                summary = summarize_report(api_key, uploaded_file)
                st.markdown("<div class='report-output'>", unsafe_allow_html=True)
                st.markdown(summary)
                st.markdown("</div>", unsafe_allow_html=True)
            except Exception as exc:
                st.error(f"Analysis failed: {exc}")

    st.markdown(f'<div class="footer-disclaimer">{DISCLAIMER}</div>', unsafe_allow_html=True)


if __name__ == "__main__":
    main()
