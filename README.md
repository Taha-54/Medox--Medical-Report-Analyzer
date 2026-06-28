🩺 MedReport Analyzer
An AI-powered clinical literacy tool that translates complex, unstructured medical lab reports (PDF/TXT) into clear, patient-friendly Markdown summaries.

 Features
Multimodal Parsing: Accurately processes dense tables and multi-column clinical layouts.

Jargon Decoder: Automatically translates complex medical terminology into plain language.

Metric Flagging: Compiles results into an organized comparison table highlighting abnormal values.

Safety-First Design: Implements strict system constraints to prevent diagnostic hallucinations.

 Tech Stack
Backend & AI: Python, Google GenAI SDK (gemini-2.0-flash)

Frontend UI: Streamlit

 Getting Started
1. Installation
Clone the repository and install dependencies:

Bash
git clone https://github.com/YOUR_USERNAME/MedReport-Analyzer.git
cd MedReport-Analyzer
pip install -r requirements.txt
2. Run the App
Launch the local development server:

Bash
streamlit run app.py
3. Usage
Obtain a free API Key from Google AI Studio.

Paste the key into the app's secure sidebar.

Upload a lab report PDF or text file and click Analyze Report.

⚠️ Disclaimer: This tool provides AI-generated summaries for consumer educational purposes only. It does not provide medical advice or diagnoses. Always consult a licensed healthcare professional.
